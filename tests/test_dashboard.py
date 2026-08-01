"""Tests for the blogger operations dashboard (DASH-01..04, D-01) -- Plan 04-01.

Covers:
- Test A (DASH-01 revenue): dashboard_service.get_dashboard sums ONLY
  confirmed Payment.price_snapshot rows in the selected period --
  never subscriber_count * price. Pending/rejected payments and payments
  outside the period are excluded.
- Test B (DASH-02 joined/left, period-scoped): joined/left lists are scoped
  to Subscription.joined_at/ended_at falling inside the selected period; a
  "left" row's `reason` distinguishes a voluntary cancel-then-lapse
  (auto_renew False -> "cancelled") from a grace/resubmission revoke
  (auto_renew True -> "revoked").
- Test C (ended_at stamping): sweep_renewal_grace and
  sweep_expired_resubmissions each stamp Subscription.ended_at at the
  moment they revoke; a still-in-window subscription is left with
  ended_at NULL.
- Test D (DASH-03 expiring-soon): forward-looking from `now` (not
  re-scoped to the selected period) -- subscriptions (active or grace)
  expiring within the next 3 days appear; further-out ones don't.
- Test E (D-01 custom range): an explicit period_start/period_end scopes
  revenue + joined + left to an arbitrary range, not a calendar month.
- Test F (DASH-04 IDOR): GET /api/blogger/dashboard as the owning blogger
  returns that blogger's own numbers; a request authenticated as a
  different Telegram user carrying the owner's slug in (validated)
  start_param -- exactly as a shared subscription-page link would --
  gets the same 403/404 the settings route returns for a non-owner
  (mirrors tests/test_settings_and_gate.py Test C). No blogger id is ever
  accepted as a query/body param.

This is the RED step (TDD Task 1): dashboard_service, the
GET /api/blogger/dashboard route, DashboardOut/DashboardListItemOut, and
Subscription.ended_at do not exist yet -- this file is expected to fail
collection with a ModuleNotFoundError (dashboard_service import below), not
a test-internal error. Task 2 makes these tests pass.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.db.models import Blogger, ChannelLink, Payment, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, dashboard_service, subscriber_service, subscription_service


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


def _mock_ban_chat_member(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "ban_chat_member", mock)
    return mock


def _mock_get_blogger_bot(monkeypatch) -> AsyncMock:
    """Phase 5 Plan 04 (D-10): sweep_renewal_grace/sweep_expired_resubmissions
    no longer take a shared `bot` argument -- each resolves its own
    per-blogger bot internally. Monkeypatched here to resolve to the
    already-mocked platform `_bot()` instance so this file's existing
    send/ban mocks stay valid (per-blogger resolution itself is covered
    end-to-end by tests/test_blogger_bot.py)."""

    async def _default(session, blogger_id):
        return _bot()

    mock = AsyncMock(side_effect=_default)
    monkeypatch.setattr(subscription_service.blogger_bot_service, "get_blogger_bot", mock)
    return mock


def _month_bounds(now: datetime) -> tuple[datetime, datetime]:
    """First-of-month 00:00 -> next-month-first 00:00 for `now`, mirrors the
    default month _resolve_period is expected to compute."""
    period_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    if now.month == 12:
        period_end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        period_end = datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)
    return period_start, period_end


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, chat_id: int, channel_title: str
) -> int:
    """Mirrors tests/test_renewals.py's helper of the same name."""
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


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)
        return subscriber.id


async def _subscriber_id_for(telegram_user_id: int) -> int:
    """Idempotent lookup -- safe to call after the subscriber row already
    exists from a prior seed step."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)
        return subscriber.id


async def _seed_payment(
    *,
    blogger_id: int,
    subscriber_id: int,
    price: int,
    status: str = "confirmed",
    created_at: datetime | None = None,
    resubmission_deadline: datetime | None = None,
) -> int:
    async with async_session_maker() as session:
        payment = Payment(
            subscriber_id=subscriber_id,
            blogger_id=blogger_id,
            price_snapshot=price,
            kind="screenshot",
            file_bytes=b"\x00",
            file_content_type="image/jpeg",
            status=status,
            message_date=created_at or datetime.now(timezone.utc),
            resubmission_deadline=resubmission_deadline,
        )
        if created_at is not None:
            payment.created_at = created_at
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment.id


async def _seed_subscription(
    *,
    blogger_id: int,
    subscriber_telegram_id: int,
    price: int,
    status: str = "active",
    auto_renew: bool = True,
    joined_at: datetime | None = None,
    expires_at: datetime | None = None,
    ended_at: datetime | None = None,
    grace_deadline: datetime | None = None,
) -> int:
    """Mirrors tests/test_renewals.py's helper of the same name, extended
    with joined_at/ended_at (this plan's new column)."""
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
            joined_at=joined_at,
            expires_at=expires_at,
            ended_at=ended_at,
            grace_deadline=grace_deadline,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription.id


async def _get_subscription(subscription_id: int) -> Subscription:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        return result.scalar_one()


@pytest.mark.asyncio
async def test_revenue_sums_only_confirmed_payments_in_period():
    """Test A (DASH-01): revenue == SUM(confirmed price_snapshot) in the
    period, NOT subscriber_count * price -- the blogger's current price
    (999) deliberately differs from the seeded payment price (500) so a
    count*price implementation would fail this assertion."""
    now = datetime.now(timezone.utc)
    period_start, period_end = _month_bounds(now)
    in_period = period_start + timedelta(days=1)

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=840000001, slug="dash-revenue", price=999,
        chat_id=-1006666000001, channel_title="Канал Dash Revenue",
    )
    subscriber_id = await _seed_subscriber(840000002)

    for _ in range(3):
        await _seed_payment(
            blogger_id=blogger_id, subscriber_id=subscriber_id, price=500,
            status="confirmed", created_at=in_period,
        )
    # Not confirmed -- excluded regardless of period.
    await _seed_payment(
        blogger_id=blogger_id, subscriber_id=subscriber_id, price=500,
        status="pending_review", created_at=in_period,
    )
    await _seed_payment(
        blogger_id=blogger_id, subscriber_id=subscriber_id, price=500,
        status="rejected", created_at=in_period,
    )
    # Confirmed, but outside the period (previous month).
    await _seed_payment(
        blogger_id=blogger_id, subscriber_id=subscriber_id, price=999,
        status="confirmed", created_at=period_start - timedelta(days=5),
    )

    async with async_session_maker() as session:
        blogger = (
            await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        ).scalar_one()
        summary = await dashboard_service.get_dashboard(
            session, blogger, period_start, period_end, now=now
        )

    assert summary.revenue == 1500
    assert summary.confirmed_count == 3


@pytest.mark.asyncio
async def test_joined_and_left_lists_are_period_scoped_with_reason():
    """Test B (DASH-02): joined/left lists are scoped to joined_at/ended_at
    falling inside the selected period; a left row's `reason` distinguishes
    a voluntary cancel (auto_renew False -> "cancelled") from a
    grace/resubmission revoke (auto_renew True -> "revoked")."""
    now = datetime.now(timezone.utc)
    period_start, period_end = _month_bounds(now)

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=840000101, slug="dash-joined-left", price=500,
        chat_id=-1006666000101, channel_title="Канал Dash JL",
    )

    joined_in_tid = 840000201
    joined_in_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=joined_in_tid, price=500,
        status="active", joined_at=period_start + timedelta(days=2),
    )
    joined_out_tid = 840000202
    joined_out_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=joined_out_tid, price=500,
        status="active", joined_at=period_start - timedelta(days=5),
    )
    left_cancel_tid = 840000203
    left_cancel_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=left_cancel_tid, price=500,
        status="revoked", auto_renew=False, ended_at=period_start + timedelta(days=10),
    )
    left_revoke_tid = 840000204
    left_revoke_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=left_revoke_tid, price=500,
        status="revoked", auto_renew=True, ended_at=period_start + timedelta(days=12),
    )
    left_out_tid = 840000205
    left_out_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=left_out_tid, price=500,
        status="revoked", auto_renew=True, ended_at=period_start - timedelta(days=3),
    )

    joined_in_subscriber_id = (await _get_subscription(joined_in_id)).subscriber_id
    joined_out_subscriber_id = (await _get_subscription(joined_out_id)).subscriber_id
    left_cancel_subscriber_id = (await _get_subscription(left_cancel_id)).subscriber_id
    left_revoke_subscriber_id = (await _get_subscription(left_revoke_id)).subscriber_id
    left_out_subscriber_id = (await _get_subscription(left_out_id)).subscriber_id

    async with async_session_maker() as session:
        blogger = (
            await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        ).scalar_one()
        summary = await dashboard_service.get_dashboard(
            session, blogger, period_start, period_end, now=now
        )

    joined_ids = {item.subscriber_id for item in summary.joined}
    assert joined_in_subscriber_id in joined_ids
    assert joined_out_subscriber_id not in joined_ids

    left_by_subscriber = {item.subscriber_id: item for item in summary.left}
    assert left_cancel_subscriber_id in left_by_subscriber
    assert left_revoke_subscriber_id in left_by_subscriber
    assert left_out_subscriber_id not in left_by_subscriber
    assert left_by_subscriber[left_cancel_subscriber_id].reason == "cancelled"
    assert left_by_subscriber[left_revoke_subscriber_id].reason == "revoked"


@pytest.mark.asyncio
async def test_ended_at_is_stamped_on_both_revoke_transitions(monkeypatch):
    """Test C: sweep_renewal_grace and sweep_expired_resubmissions each
    stamp Subscription.ended_at at the moment they revoke; a still-in-window
    subscription is left with ended_at NULL."""
    _mock_send_message(monkeypatch)
    _mock_ban_chat_member(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)
    now = datetime.now(timezone.utc)

    blogger_grace_id = await _seed_blogger_with_channel(
        telegram_user_id=840000601, slug="dash-ended-grace", price=500,
        chat_id=-1006666000601, channel_title="Канал Ended Grace",
    )
    grace_tid = 840000701
    grace_sub_id = await _seed_subscription(
        blogger_id=blogger_grace_id, subscriber_telegram_id=grace_tid, price=500,
        status="grace", auto_renew=True,
        expires_at=now - timedelta(hours=25), grace_deadline=now - timedelta(hours=1),
    )

    blogger_resub_id = await _seed_blogger_with_channel(
        telegram_user_id=840000602, slug="dash-ended-resub", price=500,
        chat_id=-1006666000602, channel_title="Канал Ended Resub",
    )
    resub_tid = 840000702
    resub_sub_id = await _seed_subscription(
        blogger_id=blogger_resub_id, subscriber_telegram_id=resub_tid, price=500,
        status="provisional", auto_renew=True,
    )
    resub_subscriber_id = await _subscriber_id_for(resub_tid)
    await _seed_payment(
        blogger_id=blogger_resub_id, subscriber_id=resub_subscriber_id, price=500,
        status="rejected", created_at=now - timedelta(hours=30),
        resubmission_deadline=now - timedelta(hours=6),
    )

    blogger_window_id = await _seed_blogger_with_channel(
        telegram_user_id=840000603, slug="dash-ended-window", price=500,
        chat_id=-1006666000603, channel_title="Канал Ended Window",
    )
    window_tid = 840000703
    window_sub_id = await _seed_subscription(
        blogger_id=blogger_window_id, subscriber_telegram_id=window_tid, price=500,
        status="grace", auto_renew=True,
        expires_at=now - timedelta(hours=1), grace_deadline=now + timedelta(hours=23),
    )

    async with async_session_maker() as session:
        await subscription_service.sweep_renewal_grace(session, now=now)
    async with async_session_maker() as session:
        await subscription_service.sweep_expired_resubmissions(session, now=now)

    grace_sub = await _get_subscription(grace_sub_id)
    assert grace_sub.status == "revoked"
    assert grace_sub.ended_at is not None
    assert abs((grace_sub.ended_at - now).total_seconds()) < 5

    resub_sub = await _get_subscription(resub_sub_id)
    assert resub_sub.status == "revoked"
    assert resub_sub.ended_at is not None
    assert abs((resub_sub.ended_at - now).total_seconds()) < 5

    window_sub = await _get_subscription(window_sub_id)
    assert window_sub.status == "grace"
    assert window_sub.ended_at is None


@pytest.mark.asyncio
async def test_expiring_soon_is_forward_looking_from_now_not_period():
    """Test D (DASH-03): subscriptions (active or grace) expiring within the
    next 3 days from `now` appear in expiring_soon; further-out ones don't.
    This is forward-looking regardless of the selected period."""
    now = datetime.now(timezone.utc)
    period_start, period_end = _month_bounds(now)

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=840000301, slug="dash-expiring", price=500,
        chat_id=-1006666000301, channel_title="Канал Dash Expiring",
    )

    soon_tid = 840000401
    soon_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=soon_tid, price=500,
        status="active", expires_at=now + timedelta(days=2),
    )
    grace_soon_tid = 840000402
    grace_soon_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=grace_soon_tid, price=500,
        status="grace", expires_at=now + timedelta(hours=12),
    )
    far_tid = 840000403
    far_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=far_tid, price=500,
        status="active", expires_at=now + timedelta(days=10),
    )

    soon_subscriber_id = (await _get_subscription(soon_id)).subscriber_id
    grace_soon_subscriber_id = (await _get_subscription(grace_soon_id)).subscriber_id
    far_subscriber_id = (await _get_subscription(far_id)).subscriber_id

    async with async_session_maker() as session:
        blogger = (
            await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        ).scalar_one()
        summary = await dashboard_service.get_dashboard(
            session, blogger, period_start, period_end, now=now
        )

    expiring_ids = {item.subscriber_id for item in summary.expiring_soon}
    assert soon_subscriber_id in expiring_ids
    assert grace_soon_subscriber_id in expiring_ids
    assert far_subscriber_id not in expiring_ids


@pytest.mark.asyncio
async def test_custom_date_range_scopes_revenue_to_arbitrary_bounds():
    """Test E (D-01): an explicit period_start/period_end scopes revenue to
    an arbitrary range, not a calendar month."""
    now = datetime.now(timezone.utc)
    range_start = now - timedelta(days=40)
    range_end = now - timedelta(days=30)

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=840000501, slug="dash-range", price=500,
        chat_id=-1006666000501, channel_title="Канал Dash Range",
    )
    subscriber_id = await _seed_subscriber(840000502)

    await _seed_payment(
        blogger_id=blogger_id, subscriber_id=subscriber_id, price=500,
        status="confirmed", created_at=range_start + timedelta(days=2),
    )
    # Confirmed but outside the custom range (falls within the current month).
    await _seed_payment(
        blogger_id=blogger_id, subscriber_id=subscriber_id, price=500,
        status="confirmed", created_at=now - timedelta(days=1),
    )

    async with async_session_maker() as session:
        blogger = (
            await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        ).scalar_one()
        summary = await dashboard_service.get_dashboard(
            session, blogger, range_start, range_end, now=now
        )

    assert summary.revenue == 500
    assert summary.confirmed_count == 1
    assert summary.period_start == range_start
    assert summary.period_end == range_end


@pytest.mark.asyncio
async def test_dashboard_route_refuses_non_owner_like_settings_does(client, valid_init_data):
    """Test F (DASH-04): GET /api/blogger/dashboard as the owning blogger
    returns that blogger's own numbers; a request authenticated as a
    different Telegram user carrying the owner's slug in start_param --
    exactly as a shared subscription-page link would (mirrors
    tests/test_settings_and_gate.py Test C) -- gets the same 403/404 the
    settings route returns for a non-owner. No blogger id is ever accepted
    as a query/body param."""
    owner_id = 840000801
    owner_init_data = valid_init_data(user_id=owner_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1006666000801},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    subscriber_id = await _seed_subscriber(840000802)
    async with async_session_maker() as session:
        owner = (
            await session.execute(select(Blogger).where(Blogger.telegram_user_id == owner_id))
        ).scalar_one()
        owner_blogger_id = owner.id
    await _seed_payment(
        blogger_id=owner_blogger_id, subscriber_id=subscriber_id, price=500,
        status="confirmed", created_at=datetime.now(timezone.utc),
    )

    owner_response = await client.get(
        "/api/blogger/dashboard", headers={"X-Telegram-Init-Data": owner_init_data}
    )
    assert owner_response.status_code == 200
    body = owner_response.json()
    assert body["revenue"] == 500
    assert body["confirmed_count"] == 1

    intruder_id = 840000803
    intruder_init_data = valid_init_data(user_id=intruder_id, start_param=slug)
    intruder_response = await client.get(
        "/api/blogger/dashboard", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert intruder_response.status_code in (403, 404)
