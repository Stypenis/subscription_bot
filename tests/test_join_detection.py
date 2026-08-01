"""Tests for join-detection revoke-on-join, the webhook allowed_updates fix,
and the resubmission-lapse revoke sweep (ACCESS-01/02, PAY-06 terminal) --
Plan 04.

Covers:
- Test A (revoke-on-join): a `chat_member` IS_NOT_MEMBER->MEMBER event for a
  subscriber with a stored Subscription.invite_link calls
  bot.revoke_chat_invite_link with that exact link and stamps
  Subscription.joined_at.
- Test B (ACCESS-02 no double-link, integration): after join+revoke, a
  subsequent channel_access.grant() for the same already-member subscriber
  returns None -- the join path and the is_member guard agree.
- Test C (PAY-06 terminal): subscription_service.sweep_expired_resubmissions
  revokes access for a rejected Payment whose resubmission_deadline has
  lapsed with no later valid resubmission, and leaves a payment still within
  its window untouched.
- Test D (allowed_updates): app.main.ALLOWED_UPDATES includes at least
  message/my_chat_member/chat_member/callback_query (RESEARCH.md Hard
  Problem 2 / Pitfall 3 -- the known webhook bug this plan fixes).

All Bot API calls are mocked via monkeypatch/AsyncMock on the real `bot`
instance (app.bot.bot.bot), mirroring test_receipt_flow.py/test_review_queue.py.
"""
import base64
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import (
    Chat,
    ChatMemberLeft,
    ChatMemberMember,
    ChatMemberUpdated,
    User,
)
from sqlalchemy import select

from app.db.models import Payment, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

# Phase 5 Plan 04 (D-10): subscription_service.sweep_expired_resubmissions no
# longer takes a shared `bot` argument -- it resolves each subscription's own
# blogger's bot internally via blogger_bot_service.get_blogger_bot. This test
# file monkeypatches that resolver to return the already-mocked platform
# `_bot()` instance so this file's existing send/revoke mocks stay valid
# without needing a real per-blogger BloggerBot row for every seeded
# blogger here (that resolution path is covered end-to-end by
# tests/test_blogger_bot.py).


def _mock_get_blogger_bot(monkeypatch) -> AsyncMock:
    from app.services import subscription_service

    async def _default(session, blogger_id):
        return _bot()

    mock = AsyncMock(side_effect=_default)
    monkeypatch.setattr(subscription_service.blogger_bot_service, "get_blogger_bot", mock)
    return mock

_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_not_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    member = ChatMemberLeft(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_already_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    member = ChatMemberMember(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+testlink") -> AsyncMock:
    from types import SimpleNamespace

    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


def _mock_revoke_invite_link(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "revoke_chat_invite_link", mock)
    return mock


def _mock_ban_chat_member(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "ban_chat_member", mock)
    return mock


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, inn: str, chat_id: int
):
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


async def _submit_first_receipt(
    monkeypatch, *, blogger_slug: str, subscriber_telegram_id: int, png_bytes: bytes = _VALID_PNG_BYTES
):
    """Shared setup: a clean receipt that grants provisional access (a
    Subscription row with an invite_link) and queues a Payment -- the state
    every test in this file starts from."""
    from app.services import receipt_service

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id=blogger_slug,
            file_bytes=png_bytes,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    assert outcome.outcome == "ok"
    assert outcome.invite_link is not None
    return outcome.payment_id, outcome.invite_link


@pytest.mark.asyncio
async def test_join_detection_revokes_the_exact_link_and_stamps_joined_at(monkeypatch):
    """Test A: a chat_member IS_NOT_MEMBER->MEMBER event for the subscriber
    calls bot.revoke_chat_invite_link with the exact stored invite_link and
    stamps Subscription.joined_at."""
    from app.bot.handlers import on_subscriber_joined

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=700000111, slug="join-slug-a", price=500,
        inn="1234567890", chat_id=-1002222111111,
    )
    subscriber_telegram_id = 700000999
    await _seed_subscriber(subscriber_telegram_id)

    _, invite_link = await _submit_first_receipt(
        monkeypatch, blogger_slug="join-slug-a", subscriber_telegram_id=subscriber_telegram_id
    )

    revoke_mock = _mock_revoke_invite_link(monkeypatch)

    chat_id = -1002222111111
    event = ChatMemberUpdated(
        chat=Chat(id=chat_id, type="channel"),
        from_user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub"),
        date=datetime.now(timezone.utc),
        old_chat_member=ChatMemberLeft(
            user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub")
        ),
        new_chat_member=ChatMemberMember(
            user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub")
        ),
    )

    await on_subscriber_joined(event, _bot())

    revoke_mock.assert_awaited_once()
    _, kwargs = revoke_mock.call_args
    assert kwargs.get("chat_id") == chat_id
    assert kwargs.get("invite_link") == invite_link

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id)
        )
        subscription = result.scalar_one()
        assert subscription.joined_at is not None


@pytest.mark.asyncio
async def test_join_then_grant_never_mints_a_second_link(monkeypatch):
    """Test B (ACCESS-02 integration): after join+revoke, a subsequent
    channel_access.grant() for the same already-member subscriber returns
    None and never calls create_chat_invite_link again."""
    from app.bot.handlers import on_subscriber_joined
    from app.services import channel_access

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=700000222, slug="join-slug-b", price=500,
        inn="1234567890", chat_id=-1002222111112,
    )
    subscriber_telegram_id = 700000888
    await _seed_subscriber(subscriber_telegram_id)

    await _submit_first_receipt(
        monkeypatch, blogger_slug="join-slug-b", subscriber_telegram_id=subscriber_telegram_id
    )

    _mock_revoke_invite_link(monkeypatch)
    chat_id = -1002222111112
    event = ChatMemberUpdated(
        chat=Chat(id=chat_id, type="channel"),
        from_user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub"),
        date=datetime.now(timezone.utc),
        old_chat_member=ChatMemberLeft(
            user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub")
        ),
        new_chat_member=ChatMemberMember(
            user=User(id=subscriber_telegram_id, is_bot=False, first_name="Sub")
        ),
    )
    await on_subscriber_joined(event, _bot())

    _mock_already_a_member(monkeypatch)
    create_link_mock = _mock_create_invite_link(monkeypatch)

    result = await channel_access.grant(
        _bot(), chat_id, subscriber_telegram_id, blogger_telegram_id
    )

    assert result is None
    create_link_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched(
    monkeypatch,
):
    """Test C (PAY-06 terminal): sweep_expired_resubmissions revokes access
    for a rejected Payment whose resubmission_deadline is in the past with
    no later valid resubmission, and leaves a payment still within its
    window untouched."""
    from app.services import subscription_service

    # --- Lapsed payment: rejected, deadline in the past, no resubmission ---
    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=700000333, slug="join-slug-c", price=500,
        inn="1234567890", chat_id=-1002222111113,
    )
    lapsed_subscriber_telegram_id = 700000777
    await _seed_subscriber(lapsed_subscriber_telegram_id)

    lapsed_payment_id, _ = await _submit_first_receipt(
        monkeypatch, blogger_slug="join-slug-c", subscriber_telegram_id=lapsed_subscriber_telegram_id
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, lapsed_payment_id)
        await subscription_service.reject_payment(session, payment)

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == lapsed_payment_id))
        payment = result.scalar_one()
        payment.resubmission_deadline = datetime.now(timezone.utc) - timedelta(hours=1)
        session.add(payment)
        await session.commit()

    # --- In-window payment: rejected, deadline still in the future ---
    blogger_id2, blogger_telegram_id2 = await _seed_blogger_with_channel(
        telegram_user_id=700000444, slug="join-slug-d", price=500,
        inn="1234567890", chat_id=-1002222111114,
    )
    in_window_subscriber_telegram_id = 700000666
    await _seed_subscriber(in_window_subscriber_telegram_id)

    in_window_payment_id, _ = await _submit_first_receipt(
        monkeypatch,
        blogger_slug="join-slug-d",
        subscriber_telegram_id=in_window_subscriber_telegram_id,
        png_bytes=_VALID_PNG_BYTES + b"\x01",
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, in_window_payment_id)
        await subscription_service.reject_payment(session, payment)  # deadline ~= now+24h

    ban_mock = _mock_ban_chat_member(monkeypatch)
    _mock_send_message(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)

    async with async_session_maker() as session:
        revoked_ids = await subscription_service.sweep_expired_resubmissions(
            session, now=datetime.now(timezone.utc)
        )

    ban_mock.assert_awaited_once()
    _, ban_kwargs = ban_mock.call_args
    assert ban_kwargs.get("user_id") == lapsed_subscriber_telegram_id

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id)
        )
        lapsed_subscription = result.scalar_one()
        assert lapsed_subscription.status == "revoked"
        assert lapsed_subscription.id in revoked_ids

        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id2)
        )
        in_window_subscription = result.scalar_one()
        assert in_window_subscription.status == "provisional"  # untouched


def test_allowed_updates_includes_chat_member_and_prior_update_types():
    """Test D: app.main.ALLOWED_UPDATES is the single source of truth passed
    to set_webhook, and includes chat_member (the known bug this plan fixes)
    alongside everything Phase 1/2 already relied on."""
    from app.main import ALLOWED_UPDATES

    for required in ("message", "my_chat_member", "chat_member", "callback_query"):
        assert required in ALLOWED_UPDATES
