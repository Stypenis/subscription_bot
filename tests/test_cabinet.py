"""Tests for the cross-blogger subscriber cabinet (CAB-01 list, CAB-05 empty
state, D-04 IDOR isolation, expiry stamping) -- Plan 03-01.

Covers:
- Test A (CAB-01/D-04 cross-blogger): a subscriber with subscriptions under
  two different bloggers sees BOTH in GET /api/subscriber/cabinet, each
  carrying blogger channel name, state, expiry date, and auto_renew.
- Test B (D-04 IDOR isolation): the endpoint takes no subscriber/subscription
  id parameter at all -- identity is solely from initData. Subscriber X sees
  only X's own subscription; subscriber Y (no subscriptions) sees an empty
  list.
- Test C (CAB-05 empty): a subscriber row that exists but has zero
  subscriptions gets an empty list, not an error -- the shape the client
  renders as the empty state.
- Test D (expiry stamped): a Subscription created via receipt_service's
  provisional-grant path has a non-null expires_at roughly now + one
  SUBSCRIPTION_PERIOD, and auto_renew defaults True.

This is the RED step (TDD Task 1): get_cabinet_subscriptions, the
GET /api/subscriber/cabinet route, the new schemas, and the new Subscription
columns (expires_at, auto_renew) do not exist yet -- these tests are expected
to fail with a 404 (route missing) or AttributeError (column missing), not a
test-internal error. Task 2 makes them pass.
"""
import base64
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram.types import ChatMemberLeft, User
from sqlalchemy import select

from app.db.models import ChannelLink, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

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


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+cabinetlink") -> AsyncMock:
    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, chat_id: int, channel_title: str
) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.price = price
        blogger.slug = slug
        blogger.channel_title = channel_title
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)

        session.add(ChannelLink(chat_id=chat_id, blogger_id=blogger.id))
        await session.commit()
        return blogger.id


async def _seed_subscription(
    *, blogger_id: int, subscriber_telegram_id: int, price: int, status: str = "active"
) -> int:
    """Seed a Subscription row directly (not via the receipt flow) --
    mirrors tests/test_join_detection.py's direct-seeding style for tests
    that only need an existing subscription row, not the full receipt
    pipeline (Test D below goes through the real receipt flow instead)."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, subscriber_telegram_id
        )
        subscription = Subscription(
            blogger_id=blogger_id,
            subscriber_id=subscriber.id,
            price_paid=price,
            status=status,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription.id


@pytest.mark.asyncio
async def test_cabinet_lists_subscriptions_across_bloggers(client, valid_init_data):
    """Test A (CAB-01/D-04): a subscriber with subscriptions under two
    different bloggers sees BOTH in the cabinet list, each with blogger
    channel name, state, expiry date, and auto_renew."""
    blogger_a_id = await _seed_blogger_with_channel(
        telegram_user_id=800000111,
        slug="cab-blogger-a",
        price=500,
        chat_id=-1003333111111,
        channel_title="Канал А",
    )
    blogger_b_id = await _seed_blogger_with_channel(
        telegram_user_id=800000222,
        slug="cab-blogger-b",
        price=700,
        chat_id=-1003333111112,
        channel_title="Канал Б",
    )

    subscriber_telegram_id = 800000999
    await _seed_subscription(
        blogger_id=blogger_a_id, subscriber_telegram_id=subscriber_telegram_id, price=500
    )
    await _seed_subscription(
        blogger_id=blogger_b_id, subscriber_telegram_id=subscriber_telegram_id, price=700
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/cabinet", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    body = response.json()
    subscriptions = body["subscriptions"]
    assert len(subscriptions) == 2

    blogger_names = {row["blogger_name"] for row in subscriptions}
    assert blogger_names == {"Канал А", "Канал Б"}
    for row in subscriptions:
        assert "state" in row
        assert "expires_at" in row
        assert "auto_renew" in row


@pytest.mark.asyncio
async def test_cabinet_is_scoped_to_the_caller_identity_only(client, valid_init_data):
    """Test B (D-04 IDOR isolation): the endpoint accepts no subscriber/
    subscription id -- GET as subscriber Y (no subscriptions) returns an
    empty list; GET as subscriber X returns only X's own subscription."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=800000333,
        slug="cab-blogger-idor",
        price=500,
        chat_id=-1003333111113,
        channel_title="Канал X",
    )

    subscriber_x_telegram_id = 800000444
    subscriber_y_telegram_id = 800000555
    await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=subscriber_x_telegram_id, price=500
    )
    # Y exists as a subscriber row but has no subscription of their own.
    async with async_session_maker() as session:
        await subscriber_service.get_or_create_subscriber(session, subscriber_y_telegram_id)

    x_init_data = valid_init_data(user_id=subscriber_x_telegram_id)
    x_response = await client.get(
        "/api/subscriber/cabinet", headers={"X-Telegram-Init-Data": x_init_data}
    )
    assert x_response.status_code == 200
    x_subscriptions = x_response.json()["subscriptions"]
    assert len(x_subscriptions) == 1
    assert x_subscriptions[0]["blogger_name"] == "Канал X"

    y_init_data = valid_init_data(user_id=subscriber_y_telegram_id)
    y_response = await client.get(
        "/api/subscriber/cabinet", headers={"X-Telegram-Init-Data": y_init_data}
    )
    assert y_response.status_code == 200
    assert y_response.json()["subscriptions"] == []


@pytest.mark.asyncio
async def test_cabinet_empty_state_for_subscriber_with_no_subscriptions(client, valid_init_data):
    """Test C (CAB-05): a subscriber row that exists but has zero
    subscriptions gets an empty list shape the client renders as the empty
    state -- not an error."""
    subscriber_telegram_id = 800000666
    async with async_session_maker() as session:
        await subscriber_service.get_or_create_subscriber(session, subscriber_telegram_id)

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/cabinet", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["subscriptions"] == []


@pytest.mark.asyncio
async def test_provisional_grant_stamps_expiry_and_default_auto_renew(monkeypatch):
    """Test D (expiry stamped): a Subscription created via
    receipt_service's provisional-grant path has a non-null expires_at
    roughly now + one SUBSCRIPTION_PERIOD, and auto_renew defaults True."""
    from app.services import receipt_service, subscription_service

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=800000777,
        slug="cab-blogger-expiry",
        price=500,
        chat_id=-1003333111114,
        channel_title="Канал Expiry",
    )

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    subscriber_telegram_id = 800000888
    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="cab-blogger-expiry",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    assert outcome.outcome == "ok"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id)
        )
        subscription = result.scalar_one()
        assert subscription.expires_at is not None
        now = datetime.now(timezone.utc)
        expected = now + subscription_service.SUBSCRIPTION_PERIOD
        # Generous drift allowance for test wall-clock time.
        assert abs((subscription.expires_at - expected).total_seconds()) < 60
        assert subscription.auto_renew is True
