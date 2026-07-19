"""Blogger-facing "Подписчики" roster (NJ1-SUBSCRIBERS-SCREEN, Quick Task
260719-nj1) -- a NEW screen, deliberately separate from the operations
dashboard's joined/left/expiring-soon lists (dashboard_service.py, NOT
modified by this module).

"Currently active" is defined here as Subscription.status == "active" (the
confirmed, access-granting state, PAY-05) -- "grace"/"provisional"/"revoked"
are intentionally excluded. This screen means subscribers in good standing
right now, not at-risk (grace), pending review (provisional), or lapsed
(revoked) ones. The operations dashboard already surfaces "expiring soon"
(grace-adjacent) and "left" (revoked/cancelled) separately -- this screen is
not trying to replace that view, just answer "who is subscribed right now".

list_active_subscribers is PURE, mirroring dashboard_service.get_dashboard's
route/service split: it never resolves ownership itself and never accepts a
client-supplied blogger id -- the caller (app/api/blogger.py) MUST have
already resolved `blogger` via _resolve_owned_blogger before calling this.
"""
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, Subscriber, Subscription


@dataclass(frozen=True)
class ActiveSubscriberRow:
    """One row of GET /api/blogger/subscribers -- raw name parts and
    joined_at, never a pre-composed display string (the frontend owns the
    fallback-chain + duration formatting, consistent with
    DashboardListItemOut carrying a raw date)."""

    subscriber_id: int
    first_name: str | None
    last_name: str | None
    username: str | None
    joined_at: datetime | None


async def list_active_subscribers(
    session: AsyncSession, blogger: Blogger
) -> list[ActiveSubscriberRow]:
    """All of `blogger`'s currently-active (status == "active") subscribers,
    newest-joined first. Scoped ENTIRELY to blogger.id -- the caller MUST
    have already resolved `blogger` from validated initData via
    _resolve_owned_blogger; this function never accepts or trusts a
    client-supplied blogger id (mirrors dashboard_service.get_dashboard's
    IDOR-safe-by-construction shape, DASH-04 precedent)."""
    result = await session.execute(
        select(Subscription, Subscriber)
        .join(Subscriber, Subscription.subscriber_id == Subscriber.id)
        .where(
            Subscription.blogger_id == blogger.id,
            Subscription.status == "active",
        )
        .order_by(Subscription.joined_at.desc())
    )
    return [
        ActiveSubscriberRow(
            subscriber_id=subscriber.id,
            first_name=subscriber.first_name,
            last_name=subscriber.last_name,
            username=subscriber.username,
            joined_at=subscription.joined_at,
        )
        for subscription, subscriber in result.all()
    ]
