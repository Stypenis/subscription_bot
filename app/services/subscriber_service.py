"""Subscriber identity + offer-acceptance persistence (OFFER-01/02, Plan 01;
extended Plan 02 for active-blogger tracking + status routing).

Mirrors blogger_service's get-or-create + idempotent-set conventions:
get_or_create_subscriber copies get_or_create_blogger's
insert(...).on_conflict_do_nothing(...) then select(...).scalar_one() shape;
accept_offer copies save_onboarding_details' never-overwrite-once-set
idempotency guard. Each function owns and commits its own transaction --
routes in app/api/subscriber.py never call session.commit() themselves.
"""
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, Payment, Subscriber, Subscription


async def get_or_create_subscriber(session: AsyncSession, telegram_user_id: int) -> Subscriber:
    """Idempotently ensure a Subscriber row exists for this authenticated
    Telegram user (identical shape to blogger_service.get_or_create_blogger)."""
    await session.execute(
        insert(Subscriber)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_subscribers_telegram_user_id")
    )
    await session.commit()

    result = await session.execute(
        select(Subscriber).where(Subscriber.telegram_user_id == telegram_user_id)
    )
    return result.scalar_one()


async def accept_offer(session: AsyncSession, subscriber: Subscriber) -> Subscriber:
    """OFFER-02: set offer_accepted_at only if currently unset. Calling this
    again once already accepted is a documented no-op -- the subscriber is
    never re-prompted and the original acceptance timestamp is preserved
    (mirrors save_onboarding_details' never-overwrite-once-set guard)."""
    if subscriber.offer_accepted_at is None:
        subscriber.offer_accepted_at = func.now()
        session.add(subscriber)
        await session.commit()
        await session.refresh(subscriber)
    return subscriber


@dataclass(frozen=True)
class SubscriberState:
    """screen is the sole routing authority (UI-SPEC routing rule); status/
    invite_link are only populated when screen == "status"."""

    screen: str
    status: str | None = None
    invite_link: str | None = None


async def set_active_blogger(
    session: AsyncSession, subscriber: Subscriber, blogger_id: int
) -> Subscriber:
    """Plan 02 deviation (Rule 2, app/db/models.py::Subscriber.active_blogger_id
    docstring): record which blogger this subscriber most recently loaded
    payment-info for -- the receipt-intake bot handler (Task 3) has no other
    way to resolve which blogger a bare chat-message receipt belongs to,
    since Telegram messages carry no query params (Hard Problem 1)."""
    if subscriber.active_blogger_id != blogger_id:
        subscriber.active_blogger_id = blogger_id
        session.add(subscriber)
        await session.commit()
        await session.refresh(subscriber)
    return subscriber


async def get_subscriber_state(
    session: AsyncSession, subscriber: Subscriber, blogger: Blogger
) -> SubscriberState:
    """Server-driven screen-routing decision (UI-SPEC routing rule) -- the
    client never decides the gated screen itself.

    "offer" while offer_accepted_at is unset; otherwise "status" (Screen 3)
    once at least one payment/receipt exists for this (subscriber, blogger)
    pair, in one of three states (Plan 03 extends Plan 02's provisional-only
    routing):

    - "confirmed" -- the linked Subscription is active (blogger tapped
      "Подтверждаю", PAY-05).
    - "provisional" -- the linked Subscription is provisional and the
      latest Payment has not been rejected (PAY-04, Plan 02's original
      state).
    - "rejected" -- either the blogger tapped "Не вижу оплаты" on the
      latest payment tied to a still-provisional Subscription (PAY-06), OR
      no Subscription row exists at all yet and the latest Payment is
      "pending_review" -- the latter case means the receipt hit an
      auto-check violation and channel_access.grant() was never attempted
      (recipient/amount/duplicate mismatch never creates a Subscription
      row), so it is routed through the same Rejected/resubmission UI per
      02-UI-SPEC.md's Open Item #2 default. This intentionally also covers
      the rare ACCESS-02/03 edge case where an "ok" outcome left no new
      Subscription row (already a member, or the grant itself failed) --
      a documented MVP simplification, not a silent gap.

    Otherwise "payment" (accepted, no receipt ever submitted).
    """
    if subscriber.offer_accepted_at is None:
        return SubscriberState(screen="offer")

    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.subscriber_id == subscriber.id,
        )
    )
    subscription = result.scalar_one_or_none()

    payment_result = await session.execute(
        select(Payment)
        .where(Payment.blogger_id == blogger.id, Payment.subscriber_id == subscriber.id)
        .order_by(Payment.created_at.desc())
        .limit(1)
    )
    latest_payment = payment_result.scalar_one_or_none()

    if subscription is not None and subscription.status == "active":
        return SubscriberState(
            screen="status", status="confirmed", invite_link=subscription.invite_link
        )

    if subscription is not None and subscription.status == "provisional":
        if latest_payment is not None and latest_payment.status == "rejected":
            return SubscriberState(
                screen="status", status="rejected", invite_link=subscription.invite_link
            )
        return SubscriberState(
            screen="status", status="provisional", invite_link=subscription.invite_link
        )

    if latest_payment is not None:
        return SubscriberState(screen="status", status="rejected", invite_link=None)

    return SubscriberState(screen="payment")
