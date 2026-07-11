"""Blogger manual-review queue orchestration (PAY-05/PAY-06, RESEARCH.md
Patterns 6/7) -- Plan 03.

get_payment() eager-loads Payment.blogger (SQLAlchemy relationship,
lazy="selectin") so the review callback's mandatory ownership re-check
(T-02-03-01) never needs a second hand-rolled query. confirm_payment()/
reject_payment() each own and commit their own transaction, mirroring every
other service module's convention in this codebase.

reject_payment() deliberately never calls channel_access.revoke -- Pattern 7
("reject opens a resubmission window, it does not immediately pull access").
The timed sweep that acts on a lapsed resubmission_deadline is Plan 04's
concern (Architectural Responsibility Map). Per RESEARCH.md Pattern 7's own
open question, this plan makes the explicit MVP simplification that "a fresh
pending_review resubmission received before the deadline" is sufficient --
no separate `under_review` pause sub-state is added.
"""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Payment, Subscription

RESUBMISSION_WINDOW = timedelta(hours=24)


async def get_payment(session: AsyncSession, payment_id: int) -> Payment | None:
    """Resolves a Payment row with its owning Blogger already eager-loaded
    (Payment.blogger, lazy="selectin") -- callers can safely read
    `payment.blogger.telegram_user_id` for the ownership check without an
    extra query or an async lazy-load error."""
    result = await session.execute(select(Payment).where(Payment.id == payment_id))
    return result.scalar_one_or_none()


async def confirm_payment(session: AsyncSession, payment: Payment) -> None:
    """PAY-05 ("Подтверждаю"): mark the payment confirmed and activate the
    linked Subscription. Access was already granted provisionally at
    receipt-intake time (Plan 02, Pattern 5) -- this never grants again, it
    only flips the review outcome."""
    payment.status = "confirmed"
    session.add(payment)

    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == payment.blogger_id,
            Subscription.subscriber_id == payment.subscriber_id,
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is not None:
        subscription.status = "active"
        session.add(subscription)

    await session.commit()


async def reject_payment(session: AsyncSession, payment: Payment) -> None:
    """PAY-06 ("Не вижу оплаты"): open a 24h resubmission window. MUST NOT
    call channel_access.revoke -- the timed revoke-on-lapse sweep is Plan
    04's concern (Pattern 7); rejecting here never pulls access immediately."""
    payment.status = "rejected"
    payment.resubmission_deadline = datetime.now(timezone.utc) + RESUBMISSION_WINDOW
    session.add(payment)
    await session.commit()
