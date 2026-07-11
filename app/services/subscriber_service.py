"""Subscriber identity + offer-acceptance persistence (OFFER-01/02, Plan 01).

Mirrors blogger_service's get-or-create + idempotent-set conventions:
get_or_create_subscriber copies get_or_create_blogger's
insert(...).on_conflict_do_nothing(...) then select(...).scalar_one() shape;
accept_offer copies save_onboarding_details' never-overwrite-once-set
idempotency guard. Each function owns and commits its own transaction --
routes in app/api/subscriber.py never call session.commit() themselves.
"""
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, Subscriber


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


async def get_subscriber_state(
    session: AsyncSession, subscriber: Subscriber, blogger: Blogger
) -> str:
    """Server-driven screen-routing decision (UI-SPEC routing rule) -- the
    client never decides the gated screen itself.

    "offer" while offer_accepted_at is unset, else "payment". Takes
    session/blogger (currently unused) to keep the signature stable for
    Plan 02, which extends this to also return "status" once at least one
    payment/receipt has been submitted for this (subscriber, blogger) pair --
    this plan only distinguishes offer vs payment.
    """
    if subscriber.offer_accepted_at is None:
        return "offer"
    return "payment"
