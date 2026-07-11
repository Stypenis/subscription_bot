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

sweep_expired_resubmissions() (Plan 04, PAY-06 terminal) is that lapsed-deadline
revoke. Per RESEARCH.md Open Question 1, this plan builds the callable sweep
function and the state it acts on; the recurring timer that invokes it on a
schedule (daily, etc.) is explicitly deferred to Phase 3's scheduler
infrastructure (documented decision, not a silent gap) -- this function is
directly callable/testable on its own right now (e.g. from a one-off script
or an admin action) so PAY-06's revocation is real today, not just modeled.
"""
from datetime import datetime, timedelta, timezone

import asyncio

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import channel_access

RESUBMISSION_WINDOW = timedelta(hours=24)

# UI-SPEC.md Bot Message Components -- "Resubmission deadline lapsed (ACCESS
# revoke)" row, exact copy, do not paraphrase.
_RESUBMISSION_LAPSED_MESSAGE = (
    "Доступ к каналу «{blogger_name}» закрыт: чек не был подтверждён "
    "вовремя. Чтобы оформить подписку заново, откройте бота ещё раз."
)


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


def _blogger_display_name(blogger: Blogger | None) -> str:
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


async def sweep_expired_resubmissions(
    session: AsyncSession, bot: Bot, *, now: datetime | None = None
) -> list[int]:
    """PAY-06 terminal: for every rejected Payment whose resubmission_deadline
    has lapsed with no later valid resubmission for the same
    (subscriber, blogger) pair, revoke channel access and mark the linked
    Subscription "revoked". Notifies the subscriber (UI-SPEC's exact
    "Доступ к каналу ... закрыт" copy); channel_access.revoke already
    notifies the blogger on a Bot API failure (ACCESS-03 reuse) so this
    function adds no separate blogger-failure path.

    "No later valid resubmission" = no Payment for this
    (subscriber_id, blogger_id) pair created after the lapsed one with
    status in ("pending_review", "confirmed") -- a fresh resubmission
    already queued (or already confirmed) means the window was actually
    used in time; the sweep leaves that pair alone (Pattern 7).

    Returns the list of Subscription ids this call actually revoked -- a
    plain callable/testable entry point (RESEARCH.md Open Question 1); the
    recurring timer that invokes this on a schedule is Phase 3 scope.
    """
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Payment).where(
            Payment.status == "rejected",
            Payment.resubmission_deadline.isnot(None),
            Payment.resubmission_deadline < now,
        )
    )
    lapsed_payments = result.scalars().all()

    revoked_subscription_ids: list[int] = []
    for payment in lapsed_payments:
        later_result = await session.execute(
            select(Payment.id).where(
                Payment.subscriber_id == payment.subscriber_id,
                Payment.blogger_id == payment.blogger_id,
                Payment.created_at > payment.created_at,
                Payment.status.in_(("pending_review", "confirmed")),
            )
        )
        if later_result.first() is not None:
            continue  # a fresh resubmission is in flight or already confirmed

        sub_result = await session.execute(
            select(Subscription).where(
                Subscription.blogger_id == payment.blogger_id,
                Subscription.subscriber_id == payment.subscriber_id,
            )
        )
        subscription = sub_result.scalar_one_or_none()
        if subscription is None or subscription.status == "revoked":
            continue  # nothing to revoke, or already revoked by a prior sweep

        channel_link_result = await session.execute(
            select(ChannelLink).where(ChannelLink.blogger_id == payment.blogger_id)
        )
        channel_link = channel_link_result.scalar_one_or_none()
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == payment.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == payment.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()

        if channel_link is not None and blogger is not None and subscriber is not None:
            await channel_access.revoke(
                bot, channel_link.chat_id, subscriber.telegram_user_id, blogger.telegram_user_id
            )
            try:
                await bot.send_message(
                    subscriber.telegram_user_id,
                    _RESUBMISSION_LAPSED_MESSAGE.format(
                        blogger_name=_blogger_display_name(blogger)
                    ),
                )
            except TelegramRetryAfter as exc:
                # Telegram flood control (Bot API 7 retry_after) — the sweep can
                # touch many subscribers in one run; respect the wait once and
                # retry rather than silently dropping the notification.
                await asyncio.sleep(exc.retry_after)
                try:
                    await bot.send_message(
                        subscriber.telegram_user_id,
                        _RESUBMISSION_LAPSED_MESSAGE.format(
                            blogger_name=_blogger_display_name(blogger)
                        ),
                    )
                except TelegramAPIError:
                    pass
            except TelegramAPIError:
                pass

        subscription.status = "revoked"
        session.add(subscription)
        revoked_subscription_ids.append(subscription.id)

    await session.commit()
    return revoked_subscription_ids
