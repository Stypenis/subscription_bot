"""Tests for the new blogger-facing "Подписчики" screen (NJ1-SUBSCRIBERS-SCREEN,
Quick Task 260719-nj1) -- a screen deliberately separate from the operations
Dashboard's own joined/left/expiring_soon lists.

Covers:
- Test (a): a Mini App call carrying initData with first_name+last_name+
  username persists all three onto the caller's Subscriber row.
- Test (b): a later name-less get_or_create_subscriber call does NOT wipe a
  previously captured name (the never-clobber-with-null guard, T-nj1-03).
- Test (c): GET /api/blogger/subscribers as the owning blogger returns their
  currently-active (status == "active") subscribers with name parts +
  joined_at, ordered newest-first, and excludes provisional/revoked/grace
  subscriptions.
- Test (d): IDOR -- a request authenticated as a different Telegram user
  carrying the owner's slug in start_param gets the same 403/404 the
  settings/dashboard routes return for a non-owner (T-nj1-01, mirrors
  tests/test_dashboard.py Test F).
"""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db.models import Blogger, ChannelLink, Subscriber, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, chat_id: int, channel_title: str
) -> int:
    """Mirrors tests/test_dashboard.py's helper of the same name."""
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


async def _seed_subscriber(
    telegram_user_id: int,
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    username: str | None = None,
) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session,
            telegram_user_id,
            first_name=first_name,
            last_name=last_name,
            username=username,
        )
        return subscriber.id


async def _seed_subscription(
    *,
    blogger_id: int,
    subscriber_id: int,
    price: int,
    status: str = "active",
    joined_at: datetime | None = None,
) -> int:
    async with async_session_maker() as session:
        subscription = Subscription(
            blogger_id=blogger_id,
            subscriber_id=subscriber_id,
            price_paid=price,
            status=status,
            joined_at=joined_at,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription.id


async def _get_subscriber(subscriber_id: int) -> Subscriber:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscriber).where(Subscriber.id == subscriber_id)
        )
        return result.scalar_one()


@pytest.mark.asyncio
async def test_mini_app_touch_persists_name_and_username(client, valid_init_data):
    """Test (a): a Mini App call carrying initData with
    first_name+last_name+username persists all three onto the Subscriber
    row. Uses POST /api/subscriber/accept-offer -- it depends on
    get_current_blogger (identity-agnostic, T-02-01-01) and calls
    get_or_create_subscriber with no blogger_slug required."""
    telegram_user_id = 950000101
    init_data = valid_init_data(
        user_id=telegram_user_id,
        first_name="Иван",
        last_name="Иванов",
        username="ivan_ivanov",
    )

    response = await client.post(
        "/api/subscriber/accept-offer", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscriber).where(Subscriber.telegram_user_id == telegram_user_id)
        )
        subscriber = result.scalar_one()

    assert subscriber.first_name == "Иван"
    assert subscriber.last_name == "Иванов"
    assert subscriber.username == "ivan_ivanov"


@pytest.mark.asyncio
async def test_name_less_touch_never_wipes_captured_name():
    """Test (b, T-nj1-03): a later name-less get_or_create_subscriber call
    (e.g. receipt_service's internal second call, or a bot DM with no
    username) must NEVER overwrite a previously captured real name -- the
    COALESCE-style guard."""
    telegram_user_id = 950000102
    async with async_session_maker() as session:
        first = await subscriber_service.get_or_create_subscriber(
            session,
            telegram_user_id,
            first_name="Мария",
            last_name="Петрова",
            username="maria_p",
        )
        assert first.first_name == "Мария"
        assert first.last_name == "Петрова"
        assert first.username == "maria_p"

    async with async_session_maker() as session:
        second = await subscriber_service.get_or_create_subscriber(
            session, telegram_user_id
        )

    assert second.first_name == "Мария"
    assert second.last_name == "Петрова"
    assert second.username == "maria_p"


@pytest.mark.asyncio
async def test_get_subscribers_returns_only_active_ordered_newest_first(
    client, valid_init_data
):
    """Test (c): GET /api/blogger/subscribers as the owning blogger returns
    their currently-active (status == "active") subscribers with name parts
    + joined_at, ordered newest-first, and excludes provisional/revoked/
    grace subscriptions."""
    owner_id = 950000201
    owner_init_data = valid_init_data(user_id=owner_id)
    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=owner_id,
        slug="nj1-owner-slug",
        price=500,
        chat_id=-1009500002010,
        channel_title="NJ1 Test Channel",
    )

    now = datetime.now(timezone.utc)

    older_subscriber_id = await _seed_subscriber(
        950000202, first_name="Пётр", last_name="Сидоров", username="petr_s"
    )
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=older_subscriber_id,
        price=500,
        status="active",
        joined_at=now - timedelta(days=10),
    )

    newer_subscriber_id = await _seed_subscriber(950000203, first_name="Анна")
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=newer_subscriber_id,
        price=500,
        status="active",
        joined_at=now - timedelta(days=1),
    )

    # Excluded: provisional, revoked, grace.
    provisional_subscriber_id = await _seed_subscriber(950000204)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=provisional_subscriber_id,
        price=500,
        status="provisional",
        joined_at=now,
    )
    revoked_subscriber_id = await _seed_subscriber(950000205)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=revoked_subscriber_id,
        price=500,
        status="revoked",
        joined_at=now,
    )
    grace_subscriber_id = await _seed_subscriber(950000206)
    await _seed_subscription(
        blogger_id=blogger_id,
        subscriber_id=grace_subscriber_id,
        price=500,
        status="grace",
        joined_at=now,
    )

    response = await client.get(
        "/api/blogger/subscribers", headers={"X-Telegram-Init-Data": owner_init_data}
    )
    assert response.status_code == 200
    body = response.json()

    assert len(body["subscribers"]) == 2
    returned_ids = [row["subscriber_id"] for row in body["subscribers"]]
    assert returned_ids == [newer_subscriber_id, older_subscriber_id]

    newer_row = body["subscribers"][0]
    assert newer_row["first_name"] == "Анна"
    assert newer_row["last_name"] is None
    assert newer_row["username"] is None

    older_row = body["subscribers"][1]
    assert older_row["first_name"] == "Пётр"
    assert older_row["last_name"] == "Сидоров"
    assert older_row["username"] == "petr_s"


@pytest.mark.asyncio
async def test_get_subscribers_route_refuses_non_owner_like_dashboard_does(
    client, valid_init_data
):
    """Test (d, T-nj1-01): GET /api/blogger/subscribers as the owning blogger
    returns their own roster; a request authenticated as a different
    Telegram user carrying the owner's slug in start_param -- exactly as a
    shared subscription-page link would -- gets the same 403/404 the
    dashboard/settings routes return for a non-owner (mirrors
    tests/test_dashboard.py Test F)."""
    owner_id = 950000301
    owner_init_data = valid_init_data(user_id=owner_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1009500003010},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    async with async_session_maker() as session:
        owner = (
            await session.execute(select(Blogger).where(Blogger.telegram_user_id == owner_id))
        ).scalar_one()
        owner_blogger_id = owner.id

    subscriber_id = await _seed_subscriber(950000302, first_name="Олег")
    await _seed_subscription(
        blogger_id=owner_blogger_id,
        subscriber_id=subscriber_id,
        price=500,
        status="active",
        joined_at=datetime.now(timezone.utc),
    )

    owner_response = await client.get(
        "/api/blogger/subscribers", headers={"X-Telegram-Init-Data": owner_init_data}
    )
    assert owner_response.status_code == 200
    assert len(owner_response.json()["subscribers"]) == 1

    intruder_id = 950000303
    intruder_init_data = valid_init_data(user_id=intruder_id, start_param=slug)
    intruder_response = await client.get(
        "/api/blogger/subscribers", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert intruder_response.status_code in (403, 404)
