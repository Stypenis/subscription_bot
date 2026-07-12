"""Tests for POST /api/subscriber/invite-link -- fresh-mint on tap for a
confirmed subscriber (closes 02-UAT.md Gaps: "A confirmed subscriber
tapping 'Перейти в канал' on the Mini App status screen can actually get
into the channel"), quick task 260712-sij.

Covers:
- Test 1 (fresh mint for a non-member confirmed subscriber): a confirmed
  (status=active) subscriber who is currently NOT a channel member gets a
  brand-new invite link, different from the one stored at original grant
  time, and the DB row is updated to the new link.
- Test 2 (already-a-member, no new link minted): a confirmed subscriber who
  IS currently a channel member gets {invite_link: null, already_member:
  true} and bot.create_chat_invite_link is never called.
- Test 3 (ownership/IDOR scoping): a second, distinct authenticated
  Telegram user with no Subscription row for this blogger gets 404 from the
  endpoint -- proving the route cannot leak another subscriber's link
  (there is no subscriber/subscription id parameter to forge in the first
  place) -- and the original confirmed subscriber's own request still
  succeeds.

Mirrors tests/test_join_detection.py's structure and mocking conventions
exactly (per-file duplication of small AsyncMock helpers is this codebase's
established convention).
"""
import base64
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import ChatMemberBanned, ChatMemberLeft, ChatMemberMember, User
from sqlalchemy import select

from app.db.models import Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service, subscription_service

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


async def _grant_confirmed_subscription(
    monkeypatch, *, blogger_slug: str, subscriber_telegram_id: int
) -> tuple[int, str]:
    """Shared setup: submit a clean receipt (provisional grant, PAY-04),
    then confirm it (PAY-05) so the linked Subscription.status becomes
    "active" -- the state every test in this file starts from. Returns
    (payment_id, original_invite_link) so callers can assert the fresh link
    minted later differs from this one."""
    from app.services import receipt_service

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id=blogger_slug,
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    assert outcome.outcome == "ok"
    assert outcome.invite_link is not None

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, outcome.payment_id)
        await subscription_service.confirm_payment(session, payment)

    return outcome.payment_id, outcome.invite_link


@pytest.mark.asyncio
async def test_invite_link_mints_fresh_link_for_non_member_confirmed_subscriber(
    monkeypatch, client, valid_init_data
):
    """Test 1: a confirmed, currently-not-a-member subscriber gets a
    brand-new invite link (different from the original), and the DB row is
    updated to the new link."""
    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=701000111, slug="invite-link-a", price=500,
        inn="1234567890", chat_id=-1003333111111,
    )
    subscriber_telegram_id = 701000999
    await _seed_subscriber(subscriber_telegram_id)

    _, original_invite_link = await _grant_confirmed_subscription(
        monkeypatch, blogger_slug="invite-link-a", subscriber_telegram_id=subscriber_telegram_id
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch, invite_link="https://t.me/+freshlink")

    response = await client.post(
        "/api/subscriber/invite-link",
        params={"blogger_slug": "invite-link-a"},
        headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_telegram_id)},
    )

    assert response.status_code == 200
    assert response.json() == {"invite_link": "https://t.me/+freshlink", "already_member": False}
    assert response.json()["invite_link"] != original_invite_link

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id)
        )
        subscription = result.scalar_one()
        assert subscription.invite_link == "https://t.me/+freshlink"


@pytest.mark.asyncio
async def test_invite_link_reports_already_member_without_minting(
    monkeypatch, client, valid_init_data
):
    """Test 2: a confirmed subscriber who IS currently a channel member gets
    {invite_link: null, already_member: true} and create_chat_invite_link is
    never called."""
    await _seed_blogger_with_channel(
        telegram_user_id=701000222, slug="invite-link-b", price=500,
        inn="1234567890", chat_id=-1003333111112,
    )
    subscriber_telegram_id = 701000888
    await _seed_subscriber(subscriber_telegram_id)

    await _grant_confirmed_subscription(
        monkeypatch, blogger_slug="invite-link-b", subscriber_telegram_id=subscriber_telegram_id
    )

    _mock_already_a_member(monkeypatch)
    create_link_mock = _mock_create_invite_link(monkeypatch)

    response = await client.post(
        "/api/subscriber/invite-link",
        params={"blogger_slug": "invite-link-b"},
        headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_telegram_id)},
    )

    assert response.status_code == 200
    assert response.json() == {"invite_link": None, "already_member": True}
    create_link_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_invite_link_scoped_to_callers_own_subscription(
    monkeypatch, client, valid_init_data
):
    """Test 3 (IDOR scoping): a second, distinct authenticated user with no
    Subscription row for this blogger gets 404 -- there is no subscriber/
    subscription id parameter to forge -- and subscriber A's own request
    still succeeds afterward, proving the 404 was a genuine ownership
    rejection and not a broken endpoint."""
    await _seed_blogger_with_channel(
        telegram_user_id=701000333, slug="invite-link-c", price=500,
        inn="1234567890", chat_id=-1003333111113,
    )
    subscriber_a_telegram_id = 701000777
    await _seed_subscriber(subscriber_a_telegram_id)

    await _grant_confirmed_subscription(
        monkeypatch, blogger_slug="invite-link-c", subscriber_telegram_id=subscriber_a_telegram_id
    )

    subscriber_b_telegram_id = 701000666
    response_b = await client.post(
        "/api/subscriber/invite-link",
        params={"blogger_slug": "invite-link-c"},
        headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_b_telegram_id)},
    )
    assert response_b.status_code == 404

    _mock_already_a_member(monkeypatch)

    response_a = await client.post(
        "/api/subscriber/invite-link",
        params={"blogger_slug": "invite-link-c"},
        headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_a_telegram_id)},
    )
    assert response_a.status_code == 200
    assert response_a.json()["already_member"] is True


def _mock_banned(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    member = ChatMemberBanned(
        user=User(id=bot_user_id, is_bot=False, first_name="Sub"),
        until_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_unban_chat_member(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "unban_chat_member", mock)
    return mock


@pytest.mark.asyncio
async def test_invite_link_unbans_kicked_subscriber_before_minting(
    monkeypatch, client, valid_init_data
):
    """Test 4 (regression, invite-link-still-expired debug session): a
    confirmed subscriber who was previously kicked (e.g. by the
    resubmission-lapse sweep, then later re-confirmed without ever being
    unbanned) is genuinely un-joinable via ANY invite link while banned --
    Telegram shows them 'Срок действия ссылки истёк' even for a brand-new
    link. grant() must lift the ban (unban_chat_member with
    only_if_banned=True) before minting, mirroring re_grant()'s
    reinstatement, or the fresh-link fix above is silently defeated for any
    subscriber who ever passed through a revoke."""
    await _seed_blogger_with_channel(
        telegram_user_id=701000444, slug="invite-link-d", price=500,
        inn="1234567890", chat_id=-1003333111114,
    )
    subscriber_telegram_id = 701000888
    await _seed_subscriber(subscriber_telegram_id)

    await _grant_confirmed_subscription(
        monkeypatch, blogger_slug="invite-link-d", subscriber_telegram_id=subscriber_telegram_id
    )

    _mock_banned(monkeypatch)
    unban_mock = _mock_unban_chat_member(monkeypatch)
    _mock_create_invite_link(monkeypatch, invite_link="https://t.me/+unbannedlink")

    response = await client.post(
        "/api/subscriber/invite-link",
        params={"blogger_slug": "invite-link-d"},
        headers={"X-Telegram-Init-Data": valid_init_data(user_id=subscriber_telegram_id)},
    )

    assert response.status_code == 200
    assert response.json() == {"invite_link": "https://t.me/+unbannedlink", "already_member": False}
    unban_mock.assert_awaited_once()
    assert unban_mock.await_args.kwargs["only_if_banned"] is True
