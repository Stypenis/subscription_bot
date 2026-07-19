"""Tests for the receipt-intake legitimate-payment-expected gate (Quick task
260720-0fk, FIX-RECEIPT-GATE-01).

Covers:
- Service-level (Task 1): the blocked case (active + far-from-expiry ->
  SubscriptionAlreadyActiveError, no Payment, no grant) plus the five
  legitimate accept cases (no row; active-within-window; provisional;
  grace; revoked).
- Handler-level (Task 2): SubscriptionAlreadyActiveError is turned into the
  friendly no-payment-needed reply, and the blogger review DM is never
  reached.

Reuses the small local seeding/mocking helpers' shape from
tests/test_receipt_flow.py (copied here rather than imported, per that
file's own convention of not exposing private test helpers across files).
"""
import base64
from datetime import datetime, timedelta, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import ChatMemberLeft, User
from sqlalchemy import select

from app.db.models import Payment, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

# A minimal valid 1x1 transparent PNG -- real image bytes so Pillow's
# Image.verify() genuinely succeeds (mirrors test_receipt_flow.py).
_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_not_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    """The subscriber has never joined the channel -- is_member() must
    return False so grant() proceeds to mint a new invite link."""
    member = ChatMemberLeft(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+testlink") -> AsyncMock:
    from types import SimpleNamespace

    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


async def _seed_blogger_with_channel(
    *,
    telegram_user_id: int,
    slug: str,
    price: int,
    inn: str,
    chat_id: int,
):
    """Seed a published, payment-eligible blogger with a linked channel
    (reuses blogger_service exactly like test_receipt_flow.py)."""
    from app.db.models import ChannelLink

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.price = price
        blogger.slug = slug
        blogger.inn = inn
        blogger.self_employed_attested = True
        blogger.payment_link = "https://example.com/pay"
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)

        session.add(ChannelLink(chat_id=chat_id, blogger_id=blogger.id))
        await session.commit()
        return blogger.id, blogger.telegram_user_id


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, telegram_user_id
        )
        return subscriber.id


async def _seed_subscription(
    *,
    blogger_id: int,
    subscriber_id: int,
    status: str,
    expires_at_offset: timedelta | None,
    price: int = 500,
) -> Subscription:
    """Seed a Subscription row for a (subscriber, blogger) pair with a given
    status and an expires_at offset from now (None leaves expires_at NULL)."""
    async with async_session_maker() as session:
        expires_at = (
            datetime.now(timezone.utc) + expires_at_offset
            if expires_at_offset is not None
            else None
        )
        subscription = Subscription(
            blogger_id=blogger_id,
            subscriber_id=subscriber_id,
            price_paid=price,
            status=status,
            expires_at=expires_at,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription


@pytest.mark.asyncio
async def test_active_far_from_expiry_blocks_receipt_with_no_payment_or_grant(monkeypatch):
    """Blocked case: active + expires_at far in the future (15 days) ->
    SubscriptionAlreadyActiveError, zero Payment rows, invite-link mock
    never awaited."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000111, slug="gate-slug-a", price=500,
        inn="1234567890", chat_id=-1002111111111,
    )
    subscriber_telegram_id = 600000999
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        status="active",
        expires_at_offset=timedelta(days=15),
    )

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        with pytest.raises(receipt_service.SubscriptionAlreadyActiveError):
            await receipt_service.submit_receipt(
                session,
                _bot(),
                telegram_user_id=subscriber_telegram_id,
                blogger_slug_or_id="gate-slug-a",
                file_bytes=_VALID_PNG_BYTES,
                content_type="image/jpeg",
                kind="screenshot",
                message_date=datetime.now(timezone.utc),
            )

    invite_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(
                Payment.blogger_id == blogger_id, Payment.subscriber_id == subscriber_id
            )
        )
        assert result.scalars().all() == []


@pytest.mark.asyncio
async def test_active_within_renewal_window_still_accepts_receipt(monkeypatch):
    """Accept case: active + expires_at within RENEWAL_REQUEST_WINDOW
    (~12h) -> outcome="ok", Payment created, exactly as an ungated call
    would behave."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000222, slug="gate-slug-b", price=500,
        inn="1234567890", chat_id=-1002111111112,
    )
    subscriber_telegram_id = 600000888
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        status="active",
        expires_at_offset=timedelta(hours=12),
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="gate-slug-b",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"


@pytest.mark.asyncio
async def test_handler_replies_with_already_active_message_and_skips_review_dm(monkeypatch):
    """Handler-level (Task 2): when submit_receipt raises
    SubscriptionAlreadyActiveError, _handle_incoming_receipt answers the
    subscriber with _ALREADY_ACTIVE_MESSAGE and returns before
    _send_review_dm is ever reached."""
    from app.bot import handlers

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000111222, slug="gate-slug-handler", price=500,
        inn="1234567890", chat_id=-1002111111199,
    )
    subscriber_telegram_id = 600000111333
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, subscriber_telegram_id
        )
        subscriber = await subscriber_service.set_active_blogger(
            session, subscriber, blogger_id
        )
        assert subscriber.active_blogger_id is not None

    submit_receipt_mock = AsyncMock(
        side_effect=handlers.receipt_service.SubscriptionAlreadyActiveError()
    )
    monkeypatch.setattr(handlers.receipt_service, "submit_receipt", submit_receipt_mock)

    review_dm_mock = AsyncMock()
    monkeypatch.setattr(handlers, "_send_review_dm", review_dm_mock)

    download_mock = AsyncMock(return_value=BytesIO(_VALID_PNG_BYTES))
    monkeypatch.setattr(_bot(), "download", download_mock)

    message = SimpleNamespace(
        from_user=SimpleNamespace(
            id=subscriber_telegram_id,
            first_name="Test",
            last_name=None,
            username="test_subscriber",
        ),
        date=datetime.now(timezone.utc),
        answer=AsyncMock(),
    )

    await handlers._handle_incoming_receipt(
        message,
        _bot(),
        telegram_file=SimpleNamespace(file_id="FILEID123"),
        content_type="image/jpeg",
        kind="screenshot",
    )

    message.answer.assert_awaited_once_with(handlers._ALREADY_ACTIVE_MESSAGE)
    review_dm_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_no_existing_subscription_row_still_accepts_first_payment(monkeypatch):
    """Accept case: no existing Subscription row (unchanged first-payment
    path) -> outcome="ok"."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000333, slug="gate-slug-c", price=500,
        inn="1234567890", chat_id=-1002111111113,
    )
    subscriber_telegram_id = 600000777
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="gate-slug-c",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"


@pytest.mark.asyncio
async def test_provisional_subscription_still_accepts_resubmission(monkeypatch):
    """Accept case: existing Subscription status == "provisional"
    (resubmission-in-flight) -> outcome="ok"."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000444, slug="gate-slug-d", price=500,
        inn="1234567890", chat_id=-1002111111114,
    )
    subscriber_telegram_id = 600000666
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        status="provisional",
        expires_at_offset=timedelta(days=15),
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="gate-slug-d",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"


@pytest.mark.asyncio
async def test_grace_subscription_still_accepts_renewal_receipt(monkeypatch):
    """Accept case: existing Subscription status == "grace" -> outcome="ok"."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000555, slug="gate-slug-e", price=500,
        inn="1234567890", chat_id=-1002111111115,
    )
    subscriber_telegram_id = 600000555555
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        status="grace",
        expires_at_offset=-timedelta(hours=1),
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="gate-slug-e",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"


@pytest.mark.asyncio
async def test_revoked_subscription_still_accepts_resubscribe_receipt(monkeypatch):
    """Accept case: existing Subscription status == "revoked"
    (re-subscribe) -> outcome="ok"."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000666666, slug="gate-slug-f", price=500,
        inn="1234567890", chat_id=-1002111111116,
    )
    subscriber_telegram_id = 600000666777
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        status="revoked",
        expires_at_offset=-timedelta(days=5),
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="gate-slug-f",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
