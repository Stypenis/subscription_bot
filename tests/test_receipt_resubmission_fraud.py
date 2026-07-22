"""Tests for the receipt-resubmission fraud gate (Quick task 260722-692,
FRAUD-RESUB-01).

Covers:
- Rule 1 (unchanged): a pair's first-ever submission still auto-grants on
  outcome "ok".
- Rule 2 (new): a pair with >=1 prior rejected Payment persists a fresh
  pending_review Payment but never auto-grants, regardless of check outcome.
- Rule 3 (new): a pair with 3 prior rejected Payments is refused outright --
  TooManyRejectionsError, no new Payment row created.
- Handler-level: TooManyRejectionsError is turned into the
  permanently-blocked subscriber reply, and the blogger review DM is never
  reached.

Reuses the small local seeding/mocking helpers' shape from
tests/test_receipt_flow.py and tests/test_receipt_gate.py (copied here
rather than imported, per those files' own convention of not exposing
private test helpers across files).
"""
import base64
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import ChatMemberLeft, User
from sqlalchemy import select

from app.db.models import Payment
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

# A minimal valid 1x1 transparent PNG -- real image bytes so Pillow's
# Image.verify() genuinely succeeds (mirrors test_receipt_flow.py). Trailing
# bytes can be appended to produce distinct-but-still-valid screenshots so
# successive submissions are never flagged as duplicates by hash.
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
    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock()
    monkeypatch.setattr(_bot(), "send_message", mock)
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


async def _seed_rejected_payment(*, blogger_id: int, subscriber_id: int, price: int = 500) -> int:
    """Directly inserts a Payment row already at status "rejected" -- mirrors
    test_receipt_gate.py's convention of seeding prior state via a direct
    ORM row rather than driving the full submit_receipt flow, since only the
    resulting count (not the original submission mechanics) matters here."""
    async with async_session_maker() as session:
        payment = Payment(
            subscriber_id=subscriber_id,
            blogger_id=blogger_id,
            price_snapshot=price,
            kind="screenshot",
            file_bytes=_VALID_PNG_BYTES,
            file_content_type="image/jpeg",
            status="rejected",
            message_date=datetime.now(timezone.utc),
        )
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment.id


@pytest.mark.asyncio
async def test_first_submission_still_grants(monkeypatch):
    """Rule 1 (unchanged): a pair with zero prior rejections submitting a
    clean screenshot -> outcome "ok", invite_link set,
    create_chat_invite_link awaited once, one pending_review Payment."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=700000111, slug="fraud-slug-a", price=500,
        inn="1234567890", chat_id=-1003111111111,
    )
    subscriber_telegram_id = 700000999
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="fraud-slug-a",
            file_bytes=_VALID_PNG_BYTES + b"first",
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link == "https://t.me/+testlink"
    invite_mock.assert_awaited_once()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(
                Payment.blogger_id == blogger_id, Payment.subscriber_id == subscriber_id
            )
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "pending_review"


@pytest.mark.asyncio
async def test_second_submission_after_one_rejection_skips_grant(monkeypatch):
    """Rule 2: seed exactly one prior rejected Payment for the pair, then
    submit a fresh clean screenshot -> create_chat_invite_link is NEVER
    awaited, returned invite_link is None, and a NEW Payment row exists with
    status "pending_review"."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=700000222, slug="fraud-slug-b", price=500,
        inn="1234567890", chat_id=-1003111111112,
    )
    subscriber_telegram_id = 700000888
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    await _seed_rejected_payment(blogger_id=blogger_id, subscriber_id=subscriber_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="fraud-slug-b",
            file_bytes=_VALID_PNG_BYTES + b"second",
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link is None
    invite_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(
                Payment.blogger_id == blogger_id, Payment.subscriber_id == subscriber_id
            )
        )
        rows = result.scalars().all()
        assert len(rows) == 2  # the seeded rejected row + the new one
        new_rows = [r for r in rows if r.status == "pending_review"]
        assert len(new_rows) == 1

        # No Subscription was flipped to provisional by this call -- Rule 2
        # skips _upsert_provisional_subscription entirely, so no row exists.
        from app.db.models import Subscription

        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.blogger_id == blogger_id,
                Subscription.subscriber_id == subscriber_id,
            )
        )
        assert sub_result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_fourth_submission_after_three_rejections_refused(monkeypatch):
    """Rule 3: seed exactly three prior rejected Payments for the pair, then
    a 4th submit_receipt raises TooManyRejectionsError, and the Payment
    count for the pair is still exactly 3 (no new row). check/grant were
    never reached (create_chat_invite_link not awaited)."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=700000333, slug="fraud-slug-c", price=500,
        inn="1234567890", chat_id=-1003111111113,
    )
    subscriber_telegram_id = 700000777
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)
    for _ in range(3):
        await _seed_rejected_payment(blogger_id=blogger_id, subscriber_id=subscriber_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        with pytest.raises(receipt_service.TooManyRejectionsError):
            await receipt_service.submit_receipt(
                session,
                _bot(),
                telegram_user_id=subscriber_telegram_id,
                blogger_slug_or_id="fraud-slug-c",
                file_bytes=_VALID_PNG_BYTES + b"fourth",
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
        rows = result.scalars().all()
        assert len(rows) == 3


@pytest.mark.asyncio
async def test_handler_replies_with_too_many_rejections_message(monkeypatch):
    """Handler-level: when submit_receipt raises TooManyRejectionsError,
    _handle_incoming_receipt answers the subscriber with
    _TOO_MANY_REJECTIONS_MESSAGE and returns before _send_review_dm is ever
    reached."""
    from app.bot import handlers

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=700000111444, slug="fraud-slug-handler", price=500,
        inn="1234567890", chat_id=-1003111111199,
    )
    subscriber_telegram_id = 700000111555
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, subscriber_telegram_id
        )
        subscriber = await subscriber_service.set_active_blogger(
            session, subscriber, blogger_id
        )
        assert subscriber.active_blogger_id is not None

    submit_receipt_mock = AsyncMock(
        side_effect=handlers.receipt_service.TooManyRejectionsError()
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

    message.answer.assert_awaited_once_with(handlers._TOO_MANY_REJECTIONS_MESSAGE)
    review_dm_mock.assert_not_awaited()
