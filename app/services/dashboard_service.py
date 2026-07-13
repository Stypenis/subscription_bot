"""Blogger operations dashboard aggregation (DASH-01..03, D-01) -- Phase 4
Plan 01.

get_dashboard() is pure: it takes the already-resolved Blogger and the
period bounds, and never resolves ownership itself (mirrors
blogger_service.get_settings' route/service split, DASH-04's IDOR boundary
lives entirely in the route -- see app/api/blogger.py::_resolve_owned_blogger).

Revenue = SUM(Payment.price_snapshot) over the caller's own confirmed
Payments in the period; confirmed_count = COUNT of those payments -- the
DASH-01 "actual confirmed payments, not count x price" guarantee lives in
this query, never in a subscriber_count * blogger.price shortcut.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, Payment, Subscription

# DASH-03's "ближайшие 3 дня" window -- independent of
# subscription_service.EXPIRING_WINDOW (which gates RENEW-01's 3-day
# reminder/cabinet "Истекает" display) so the dashboard's window stays
# separately tunable per the pattern map, even though both currently
# happen to be 3 days.
DASHBOARD_EXPIRING_WINDOW = timedelta(days=3)


@dataclass(frozen=True)
class DashboardListItem:
    """One row of the dashboard's joined/left/expiring_soon sections.

    name is a stable "Подписчик #{subscriber_id}" label -- this MVP's data
    model has no stored subscriber display name (Subscriber holds only
    telegram_user_id); capturing a human-readable name/username is a
    documented follow-up, out of scope here. date is joined_at for a
    "joined" row, ended_at for a "left" row, expires_at for an
    "expiring_soon" row. reason is only ever set on a "left" row --
    "cancelled" (auto_renew was False, a voluntary cancel-then-lapse) or
    "revoked" (auto_renew was True, a grace/resubmission revoke) -- so the
    frontend can pick the neutral vs destructive badge.
    """

    subscriber_id: int
    name: str
    date: datetime | None
    reason: str | None = None


@dataclass(frozen=True)
class DashboardSummary:
    """GET /api/blogger/dashboard's service-level result shape (DASH-01..03,
    D-01), scoped ENTIRELY to the blogger passed in -- never a client-
    supplied id."""

    revenue: int
    confirmed_count: int
    period_start: datetime
    period_end: datetime
    joined: list[DashboardListItem]
    left: list[DashboardListItem]
    expiring_soon: list[DashboardListItem]


def _resolve_period(
    period_start: datetime | None, period_end: datetime | None, now: datetime
) -> tuple[datetime, datetime]:
    """Default to the current calendar month [first-of-month 00:00,
    next-month-first 00:00) when both bounds are omitted; otherwise use the
    supplied bounds verbatim (D-01's custom date-range mode)."""
    if period_start is not None and period_end is not None:
        return period_start, period_end

    month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    if now.month == 12:
        month_end = datetime(now.year + 1, 1, 1, tzinfo=timezone.utc)
    else:
        month_end = datetime(now.year, now.month + 1, 1, tzinfo=timezone.utc)
    return month_start, month_end


def _subscriber_label(subscriber_id: int) -> str:
    return f"Подписчик #{subscriber_id}"


async def get_dashboard(
    session: AsyncSession,
    blogger: Blogger,
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    *,
    now: datetime | None = None,
) -> DashboardSummary:
    """Assemble the dashboard payload for `blogger` (DASH-01..03, D-01).

    ALL queries are scoped to `blogger.id` -- the caller (the route) MUST
    have already resolved `blogger` from validated initData via
    _resolve_owned_blogger; this function never accepts or trusts a
    client-supplied blogger id (DASH-04, IDOR-safe by construction, mirrors
    subscription_service.get_cabinet_subscriptions' precedent)."""
    now = now or datetime.now(timezone.utc)
    resolved_start, resolved_end = _resolve_period(period_start, period_end, now)

    revenue_result = await session.execute(
        select(
            func.coalesce(func.sum(Payment.price_snapshot), 0),
            func.count(Payment.id),
        ).where(
            Payment.blogger_id == blogger.id,
            Payment.status == "confirmed",
            Payment.platform_invoice_id.is_(None),
            Payment.created_at >= resolved_start,
            Payment.created_at < resolved_end,
        )
    )
    revenue, confirmed_count = revenue_result.one()

    joined_result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.joined_at.isnot(None),
            Subscription.joined_at >= resolved_start,
            Subscription.joined_at < resolved_end,
        )
    )
    joined = [
        DashboardListItem(
            subscriber_id=subscription.subscriber_id,
            name=_subscriber_label(subscription.subscriber_id),
            date=subscription.joined_at,
        )
        for subscription in joined_result.scalars().all()
        if subscription.subscriber_id is not None
    ]

    left_result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.ended_at.isnot(None),
            Subscription.ended_at >= resolved_start,
            Subscription.ended_at < resolved_end,
        )
    )
    left = [
        DashboardListItem(
            subscriber_id=subscription.subscriber_id,
            name=_subscriber_label(subscription.subscriber_id),
            date=subscription.ended_at,
            reason="cancelled" if not subscription.auto_renew else "revoked",
        )
        for subscription in left_result.scalars().all()
        if subscription.subscriber_id is not None
    ]

    expiring_result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.status.in_(("active", "grace")),
            Subscription.expires_at.isnot(None),
            Subscription.expires_at >= now,
            Subscription.expires_at <= now + DASHBOARD_EXPIRING_WINDOW,
        )
    )
    expiring_soon = [
        DashboardListItem(
            subscriber_id=subscription.subscriber_id,
            name=_subscriber_label(subscription.subscriber_id),
            date=subscription.expires_at,
        )
        for subscription in expiring_result.scalars().all()
        if subscription.subscriber_id is not None
    ]

    return DashboardSummary(
        revenue=int(revenue),
        confirmed_count=int(confirmed_count),
        period_start=resolved_start,
        period_end=resolved_end,
        joined=joined,
        left=left,
        expiring_soon=expiring_soon,
    )
