"""Tests for the subscription detail screen (Screen B) + ownership-scoped
auto-renew toggle + cancel (CAB-01 detail, CAB-02/03/04) -- Plan 03-02.

Covers:
- Test A (CAB-01 detail): GET .../subscription/{blogger_slug} as the owning
  subscriber returns the resolved state, expiry, auto_renew, price, blogger
  name.
- Test B (state resolution): the five display-state variants from
  _resolve_cabinet_state -- cancelled (auto_renew off, >3 days out), active
  (auto_renew on, >3 days out), expiring (<=3 days out), grace (status
  "grace", with hours_left), revoked (status "revoked").
- Test C (CAB-04 toggle): PATCH .../auto-renew flips auto_renew on the
  owning subscriber's row and returns the updated state; a second PATCH
  re-enables it.
- Test D (CAB-03 cancel): POST .../cancel sets auto_renew False, leaves
  status/access untouched, returns the expiry date for the success copy.
- Test E (IDOR): subscriber Y calling GET/PATCH/POST for a blogger_slug Y
  has no subscription under gets 404 on all three and mutates nothing --
  subscriber X's row is asserted unchanged afterward.

This is the RED step (TDD Task 1): the detail route, the auto-renew/cancel
mutation routes, the three subscription_service functions, and the new
schemas do not exist yet -- these tests are expected to fail with a 404
(route missing) or AttributeError (function/schema missing), not a
test-internal error. Task 2 makes them pass.
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.models import Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, chat_id: int, channel_title: str
) -> int:
    """Mirrors tests/test_cabinet.py's helper of the same name."""
    from app.db.models import ChannelLink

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
    *,
    blogger_id: int,
    subscriber_telegram_id: int,
    price: int,
    status: str = "active",
    auto_renew: bool = True,
    expires_at: datetime | None = None,
    grace_deadline: datetime | None = None,
) -> int:
    """Seed a Subscription row directly with explicit lifecycle fields --
    mirrors tests/test_cabinet.py's _seed_subscription, extended with the
    fields this plan's state-resolution tests need to control directly."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, subscriber_telegram_id
        )
        subscription = Subscription(
            blogger_id=blogger_id,
            subscriber_id=subscriber.id,
            price_paid=price,
            status=status,
            auto_renew=auto_renew,
            expires_at=expires_at,
            grace_deadline=grace_deadline,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription.id


@pytest.mark.asyncio
async def test_get_subscription_detail_returns_resolved_state(client, valid_init_data):
    """Test A (CAB-01 detail): the owning subscriber's GET returns the
    resolved state, expiry, auto_renew, price, and blogger name."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000111,
        slug="detail-blogger-a",
        price=500,
        chat_id=-1004444111111,
        channel_title="Канал Detail A",
    )
    subscriber_telegram_id = 810000999
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-a",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "active"
    assert body["auto_renew"] is True
    assert body["price"] == 500
    assert body["blogger_name"] == "Канал Detail A"
    assert body["expires_at"] is not None


@pytest.mark.asyncio
async def test_state_resolution_cancelled(client, valid_init_data):
    """Test B1: auto_renew False, expiry >3 days out -> cancelled."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000112,
        slug="detail-blogger-b1",
        price=500,
        chat_id=-1004444111112,
        channel_title="Канал B1",
    )
    subscriber_telegram_id = 810000221
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-b1",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    assert response.json()["state"] == "cancelled"


@pytest.mark.asyncio
async def test_state_resolution_active(client, valid_init_data):
    """Test B2: auto_renew True, expiry >3 days out -> active."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000113,
        slug="detail-blogger-b2",
        price=500,
        chat_id=-1004444111113,
        channel_title="Канал B2",
    )
    subscriber_telegram_id = 810000222
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-b2",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    assert response.json()["state"] == "active"


@pytest.mark.asyncio
async def test_state_resolution_expiring(client, valid_init_data):
    """Test B3: expiry <=3 days out -> expiring, regardless of auto_renew."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000114,
        slug="detail-blogger-b3",
        price=500,
        chat_id=-1004444111114,
        channel_title="Канал B3",
    )
    subscriber_telegram_id = 810000223
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=2),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-b3",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    assert response.json()["state"] == "expiring"


@pytest.mark.asyncio
async def test_state_resolution_grace(client, valid_init_data):
    """Test B4: status "grace" -> grace, with hours_left populated."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000115,
        slug="detail-blogger-b4",
        price=500,
        chat_id=-1004444111115,
        channel_title="Канал B4",
    )
    subscriber_telegram_id = 810000224
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="grace",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
        grace_deadline=datetime.now(timezone.utc) + timedelta(hours=5),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-b4",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "grace"
    assert body["hours_left"] is not None
    assert body["hours_left"] >= 0


@pytest.mark.asyncio
async def test_state_resolution_revoked(client, valid_init_data):
    """Test B5: status "revoked" -> revoked."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000116,
        slug="detail-blogger-b5",
        price=500,
        chat_id=-1004444111116,
        channel_title="Канал B5",
    )
    subscriber_telegram_id = 810000225
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="revoked",
        auto_renew=False,
        expires_at=datetime.now(timezone.utc) - timedelta(days=1),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.get(
        "/api/subscriber/subscription/detail-blogger-b5",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    assert response.json()["state"] == "revoked"


@pytest.mark.asyncio
async def test_patch_auto_renew_toggles_and_re_enables(client, valid_init_data):
    """Test C (CAB-04): PATCH .../auto-renew sets auto_renew False on the
    owning subscriber's row; a second PATCH re-enables it."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000117,
        slug="detail-blogger-c",
        price=500,
        chat_id=-1004444111117,
        channel_title="Канал C",
    )
    subscriber_telegram_id = 810000333
    subscription_id = await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)

    off_response = await client.patch(
        "/api/subscriber/subscription/detail-blogger-c/auto-renew",
        headers={"X-Telegram-Init-Data": init_data},
        json={"auto_renew": False},
    )
    assert off_response.status_code == 200
    off_body = off_response.json()
    assert off_body["auto_renew"] is False
    assert off_body["state"] == "cancelled"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        subscription = result.scalar_one()
        assert subscription.auto_renew is False

    on_response = await client.patch(
        "/api/subscriber/subscription/detail-blogger-c/auto-renew",
        headers={"X-Telegram-Init-Data": init_data},
        json={"auto_renew": True},
    )
    assert on_response.status_code == 200
    on_body = on_response.json()
    assert on_body["auto_renew"] is True
    assert on_body["state"] == "active"


@pytest.mark.asyncio
async def test_post_cancel_turns_off_auto_renew_leaves_access(client, valid_init_data):
    """Test D (CAB-03): POST .../cancel sets auto_renew False, leaves
    status/access unchanged (access to period end), and returns expires_at."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000118,
        slug="detail-blogger-d",
        price=500,
        chat_id=-1004444111118,
        channel_title="Канал D",
    )
    subscriber_telegram_id = 810000444
    expires_at = datetime.now(timezone.utc) + timedelta(days=10)
    subscription_id = await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=expires_at,
    )

    init_data = valid_init_data(user_id=subscriber_telegram_id)
    response = await client.post(
        "/api/subscriber/subscription/detail-blogger-d/cancel",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["auto_renew"] is False
    assert body["expires_at"] is not None

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        subscription = result.scalar_one()
        assert subscription.auto_renew is False
        assert subscription.status == "active"  # access continues, unchanged


@pytest.mark.asyncio
async def test_idor_non_owned_subscription_404s_and_mutates_nothing(client, valid_init_data):
    """Test E (IDOR): subscriber Y calling GET/PATCH/POST for a blogger_slug
    Y has no subscription under gets 404 on all three and mutates nothing --
    subscriber X's own row is unchanged afterward."""
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=810000119,
        slug="detail-blogger-e",
        price=500,
        chat_id=-1004444111119,
        channel_title="Канал E",
    )
    subscriber_x_telegram_id = 810000555
    subscriber_y_telegram_id = 810000666
    subscription_x_id = await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_telegram_id=subscriber_x_telegram_id,
        price=500,
        status="active",
        auto_renew=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=10),
    )
    async with async_session_maker() as session:
        await subscriber_service.get_or_create_subscriber(session, subscriber_y_telegram_id)

    y_init_data = valid_init_data(user_id=subscriber_y_telegram_id)

    get_response = await client.get(
        "/api/subscriber/subscription/detail-blogger-e",
        headers={"X-Telegram-Init-Data": y_init_data},
    )
    assert get_response.status_code == 404

    patch_response = await client.patch(
        "/api/subscriber/subscription/detail-blogger-e/auto-renew",
        headers={"X-Telegram-Init-Data": y_init_data},
        json={"auto_renew": False},
    )
    assert patch_response.status_code == 404

    post_response = await client.post(
        "/api/subscriber/subscription/detail-blogger-e/cancel",
        headers={"X-Telegram-Init-Data": y_init_data},
    )
    assert post_response.status_code == 404

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_x_id)
        )
        subscription_x = result.scalar_one()
        assert subscription_x.auto_renew is True
        assert subscription_x.status == "active"
