"""Blogger manual-review queue orchestration (PAY-05/PAY-06, RESEARCH.md
Patterns 6/7) -- Plan 03. Phase 3 Plan 01 (CAB-01, D-04) adds the
cross-blogger subscriber cabinet query alongside it.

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

get_cabinet_subscriptions() (03-CONTEXT.md D-04) queries Subscription by
subscriber_id ALONE -- never joined/filtered by blogger_id -- so the cabinet
is genuinely cross-blogger, and IDOR-safe by construction since the caller
identity is always resolved from validated initData (mirrors the Phase 2
mint_invite_link precedent, never a client-supplied id).

Phase 5 Plan 04 (D-10, white-label per-blogger bots): the five sweep
functions below (sweep_expired_resubmissions, sweep_three_day_reminders,
sweep_renewal_requests, sweep_expiry_to_grace, sweep_renewal_grace) no
longer take a single shared `bot: Bot` parameter for the whole run --
each resolves `blogger_bot_service.get_blogger_bot(session, blogger.id)`
per iteration (never rebuilding, per the process-lifetime cache) so every
subscriber-facing send/revoke goes through THAT subscriber's own blogger's
bot, never the platform bot. A blogger whose bot cannot be resolved
(BloggerBotNotConfiguredError / CorruptTokenError) is skipped gracefully
this run -- logged, never a crash, never an abort of the whole sweep.
sweep_billing.py (platform-to-blogger commission DM, D-11) is untouched
and stays on the platform bot.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import asyncio
import logging

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import Message
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import blogger_bot as blogger_bot_service
from app.services import channel_access

logger = logging.getLogger(__name__)

RESUBMISSION_WINDOW = timedelta(hours=24)

# MVP monthly simplification (03-CONTEXT.md, the product's "мес" period) --
# the single source of truth for the period boundary stamped on a new
# Subscription at provisional-grant time (app/services/receipt_service.py)
# and used everywhere else this phase needs "one subscription period".
SUBSCRIPTION_PERIOD = timedelta(days=30)

# RENEW-01's 3-day reminder window -- also the cabinet's "Истекает" display
# threshold (03-UI-SPEC.md Screen B state table): a subscription within this
# many days of expires_at is shown as "expiring" regardless of auto_renew.
# Plan 03 (confirm_payment renewal-extension) also reuses this exact window
# as "close enough to expiry/already past that a confirmed receipt counts
# as a renewal, not an initial grant".
EXPIRING_WINDOW = timedelta(days=3)

# RENEW-02's "day before expiry" window for the auto-renew-ON payment
# request -- a distinct, narrower constant than EXPIRING_WINDOW (which
# gates the 3-day reminder/"Истекает" display) since the two sweeps fire on
# different days.
RENEWAL_REQUEST_WINDOW = timedelta(days=1)

# D-02: fixed 24h grace window after expires_at with no completed renewal.
# Same duration as RESUBMISSION_WINDOW but a distinct named constant since
# it gates Subscription.grace_deadline, not Payment.resubmission_deadline.
RENEWAL_GRACE_WINDOW = timedelta(hours=24)

# UI-SPEC.md Bot Message Components -- "Resubmission deadline lapsed (ACCESS
# revoke)" row, exact copy, do not paraphrase.
_RESUBMISSION_LAPSED_MESSAGE = (
    "Доступ к каналу «{blogger_name}» закрыт: чек не был подтверждён "
    "вовремя. Чтобы оформить подписку заново, откройте бота ещё раз."
)

# 03-UI-SPEC.md Bot Message Components -- exact copy, do not paraphrase.
# {price} is unused by the OFF variant's template but always passed --
# str.format() ignores unreferenced keyword arguments. Both variants are
# manual-renewal prompts: nothing renews on its own, and neither wording
# claims otherwise -- mirrors the phrasing quick-260803-667 already shipped
# in frontend/app.js.
_REMINDER_3D_AUTORENEW_ON_MESSAGE = (
    "Через 3 дня заканчивается подписка на канал «{blogger_name}» — {price} ₽. "
    "За день до окончания пришлём ссылку на оплату — продлить нужно вручную. "
    "Отключить это можно в «Мои подписки»."
)
_REMINDER_3D_AUTORENEW_OFF_MESSAGE = (
    "Через 3 дня заканчивается подписка на канал «{blogger_name}». Ссылку на "
    "оплату мы не пришлём — чтобы сохранить доступ, продлите вручную в "
    "«Мои подписки»."
)
_RENEWAL_REQUEST_MESSAGE = (
    "Пора продлить подписку на канал «{blogger_name}» — {price} ₽. "
    "Оплатите по ссылке: {payment_link}\n"
    "Сохраните чек — PDF из «Мой налог» или скриншот перевода — и пришлите "
    "чек в этот чат, как обычно."
)
_GRACE_START_MESSAGE = (
    "Не удалось продлить подписку на канал «{blogger_name}» вовремя. "
    "Доступ сохранён ещё 24 часа — пришлите чек, чтобы не потерять канал."
)
_GRACE_LAPSED_MESSAGE = (
    "Доступ к каналу «{blogger_name}» закрыт: подписка не была продлена "
    "вовремя. Оформить заново можно по ссылке блогера."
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
    only flips the review outcome.

    Plan 03 (RENEW-01/02/03) extension: if this confirmation is a RENEWAL --
    the linked Subscription is currently "grace", or its expires_at is
    already within EXPIRING_WINDOW (<=3 days out or already past) -- extend
    expires_at by one SUBSCRIPTION_PERIOD from max(expires_at, now), clear
    grace_deadline, and reset the reminder/request idempotency guards so
    the next cycle's sweeps can fire again. An initial confirm (a brand-new
    Subscription whose expires_at was just stamped ~SUBSCRIPTION_PERIOD out
    by receipt_service) never satisfies this condition, so it keeps the
    unchanged pre-Plan-03 behavior -- no extension, single-commit shape
    preserved.

    REVIEW.md WR-02: the renewal-extension branch is skipped entirely (the
    Subscription row is left untouched, still "revoked") when the linked
    Subscription's CURRENT status is already "revoked" -- e.g. a Payment
    that sat in pending_review past the grace deadline and was only
    reviewed days after the sweep already called channel_access.revoke.
    confirm_payment has no `bot` parameter and cannot itself call
    channel_access.grant/mint a fresh invite link, so flipping status back
    to "active" here would report a healthy subscription while the
    subscriber is still banned from the channel with no valid invite link
    -- a DB/reality divergence with no automated repair path. The payment
    itself still becomes "confirmed" (the blogger's review outcome is
    recorded either way), but real access can only be restored through the
    normal receipt-intake path (app/services/receipt_service.submit_receipt),
    which does call channel_access.grant."""
    payment.status = "confirmed"
    session.add(payment)

    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == payment.blogger_id,
            Subscription.subscriber_id == payment.subscriber_id,
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is not None and subscription.status != "revoked":
        now = datetime.now(timezone.utc)
        is_renewal = subscription.status == "grace" or (
            subscription.expires_at is not None
            and subscription.expires_at - now <= EXPIRING_WINDOW
        )
        if is_renewal:
            base = subscription.expires_at
            if base is None or base < now:
                base = now
            subscription.expires_at = base + SUBSCRIPTION_PERIOD
            subscription.grace_deadline = None
            subscription.reminder_sent_at = None
            subscription.renewal_requested_at = None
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


async def rejected_payment_count(
    session: AsyncSession, subscriber_id: int, blogger_id: int
) -> int:
    """FRAUD-RESUB-01: the resubmission-fraud gate's count source -- how
    many Payment rows for this (subscriber_id, blogger_id) pair currently
    sit at status "rejected". Pure read, never commits (commit-ownership
    convention: only mutation functions commit)."""
    result = await session.execute(
        select(func.count(Payment.id)).where(
            Payment.subscriber_id == subscriber_id,
            Payment.blogger_id == blogger_id,
            Payment.status == "rejected",
        )
    )
    return result.scalar_one()


def _blogger_display_name(blogger: Blogger | None) -> str:
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


async def sweep_expired_resubmissions(
    session: AsyncSession, *, now: datetime | None = None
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
            select(ChannelLink)
            .where(ChannelLink.blogger_id == payment.blogger_id)
            .order_by(ChannelLink.created_at.desc(), ChannelLink.id.desc())
        )
        channel_link = channel_link_result.scalars().first()
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == payment.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == payment.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()

        blogger_bot = None
        if blogger is not None:
            try:
                blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
            except (
                blogger_bot_service.BloggerBotNotConfiguredError,
                blogger_bot_service.CorruptTokenError,
            ) as exc:
                # D-10/T-05-04-02: this blogger's bot is unresolvable this
                # run -- skip the revoke+notify for this subscription, never
                # abort the whole sweep for every other blogger.
                logger.warning(
                    "sweep_expired_resubmissions: skipping blogger %s, bot not resolvable (%s)",
                    blogger.id, exc,
                )

        if channel_link is not None and blogger_bot is not None and subscriber is not None:
            await channel_access.revoke(
                blogger_bot, channel_link.chat_id, subscriber.telegram_user_id, blogger.telegram_user_id
            )
            try:
                await blogger_bot.send_message(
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
                    await blogger_bot.send_message(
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
        # Phase 4 Plan 01 (DASH-02): stamp the instant access actually ended
        # so the dashboard's "left" list can scope correctly to a period.
        subscription.ended_at = now
        session.add(subscription)
        revoked_subscription_ids.append(subscription.id)

    await session.commit()
    return revoked_subscription_ids


async def _send_with_retry_once(bot: Bot, telegram_user_id: int, text: str) -> Message | None:
    """The TelegramRetryAfter-retry-once-then-swallow block, reused verbatim
    (byte-for-byte behavior) from sweep_expired_resubmissions across every
    Plan 03 sweep notification -- a single failed notify never crashes the
    sweep or blocks the next subscriber.

    Phase 4 Plan 02 (D-04) deviation (Rule 2): returns the sent Message (or
    None if the send was ultimately swallowed after the retry) so
    support_service.submit_support_message can capture the forward DM's
    message_id into SupportMessage.forwarded_message_id -- without it, the
    blogger's native reply could never be matched back to the right
    subscriber. Every pre-existing caller (the Plan 03 sweeps) already
    ignores the return value, so this is backward compatible."""
    try:
        return await bot.send_message(telegram_user_id, text)
    except TelegramRetryAfter as exc:
        await asyncio.sleep(exc.retry_after)
        try:
            return await bot.send_message(telegram_user_id, text)
        except TelegramAPIError:
            return None
    except TelegramAPIError:
        return None


async def sweep_three_day_reminders(
    session: AsyncSession, *, now: datetime | None = None
) -> list[int]:
    """RENEW-01: for every "active" subscription within EXPIRING_WINDOW of
    expires_at (and not yet expired) whose reminder_sent_at is still NULL,
    send the auto-renew-ON or -OFF copy (per Subscription.auto_renew) and
    stamp reminder_sent_at -- send-only, no access change. The IS-NULL guard
    makes a twice-daily cron run never double-notify (T-03-03-04)."""
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Subscription).where(
            Subscription.status == "active",
            Subscription.reminder_sent_at.is_(None),
            Subscription.expires_at.isnot(None),
            Subscription.expires_at > now,
            Subscription.expires_at <= now + EXPIRING_WINDOW,
        )
    )
    subscriptions = result.scalars().all()

    reminded_subscription_ids: list[int] = []
    for subscription in subscriptions:
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == subscription.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == subscription.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()
        if subscriber is None:
            continue

        blogger_bot = None
        if blogger is not None:
            try:
                blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
            except (
                blogger_bot_service.BloggerBotNotConfiguredError,
                blogger_bot_service.CorruptTokenError,
            ) as exc:
                logger.warning(
                    "sweep_three_day_reminders: skipping blogger %s, bot not resolvable (%s)",
                    blogger.id, exc,
                )

        if blogger_bot is not None:
            message = (
                _REMINDER_3D_AUTORENEW_ON_MESSAGE
                if subscription.auto_renew
                else _REMINDER_3D_AUTORENEW_OFF_MESSAGE
            )
            text = message.format(
                blogger_name=_cabinet_blogger_display_name(blogger),
                price=subscription.price_paid,
            )
            await _send_with_retry_once(blogger_bot, subscriber.telegram_user_id, text)

        subscription.reminder_sent_at = now
        session.add(subscription)
        reminded_subscription_ids.append(subscription.id)

    await session.commit()
    return reminded_subscription_ids


async def sweep_renewal_requests(
    session: AsyncSession, *, now: datetime | None = None
) -> list[int]:
    """RENEW-02: for every "active", auto_renew=True subscription within
    RENEWAL_REQUEST_WINDOW (day-before) of expires_at whose
    renewal_requested_at is still NULL, send the renewal-payment-request
    copy resolving the blogger's CURRENT payment_link + price (PRICE-02:
    renewal at current price, never the original price_paid snapshot) and
    stamp renewal_requested_at. auto_renew=False subscribers are never
    auto-requested here (D-01: they renew manually from the cabinet) -- this
    never charges anything, it is only a prompt."""
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Subscription).where(
            Subscription.status == "active",
            Subscription.auto_renew.is_(True),
            Subscription.renewal_requested_at.is_(None),
            Subscription.expires_at.isnot(None),
            Subscription.expires_at > now,
            Subscription.expires_at <= now + RENEWAL_REQUEST_WINDOW,
        )
    )
    subscriptions = result.scalars().all()

    requested_subscription_ids: list[int] = []
    for subscription in subscriptions:
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == subscription.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == subscription.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()
        if subscriber is None or blogger is None:
            continue

        try:
            blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
        except (
            blogger_bot_service.BloggerBotNotConfiguredError,
            blogger_bot_service.CorruptTokenError,
        ) as exc:
            logger.warning(
                "sweep_renewal_requests: skipping blogger %s, bot not resolvable (%s)",
                blogger.id, exc,
            )
            continue

        price = blogger.price if blogger.price is not None else subscription.price_paid
        text = _RENEWAL_REQUEST_MESSAGE.format(
            blogger_name=_cabinet_blogger_display_name(blogger),
            price=price,
            payment_link=blogger.payment_link or "",
        )
        await _send_with_retry_once(blogger_bot, subscriber.telegram_user_id, text)

        subscription.renewal_requested_at = now
        session.add(subscription)
        requested_subscription_ids.append(subscription.id)

    await session.commit()
    return requested_subscription_ids


async def sweep_expiry_to_grace(
    session: AsyncSession, *, now: datetime | None = None
) -> list[int]:
    """RENEW-03 start: for every "active" subscription whose expires_at has
    already lapsed, transition it to "grace" with
    grace_deadline = expires_at + RENEWAL_GRACE_WINDOW and send the
    grace-start copy -- NEVER revokes access here (D-03: access continues
    uninterrupted through the full grace window). Applies uniformly
    regardless of auto_renew -- auto_renew only affects reminder wording
    (RENEW-01) and whether a day-before request was sent (RENEW-02).

    grace_deadline is anchored to the subscription's actual expires_at, not
    to "now" (the moment this sweep run executes), so the 24h grace policy
    is a hard cap from the real expiry instant regardless of how late a
    missed-cron gap makes this run: a subscription that expired several
    days ago gets a grace_deadline that is already in the past the instant
    it is set, so the immediately-following sweep_renewal_grace call in the
    same run_sweep() pass (app/jobs/sweep_renewals.py) revokes it right
    away instead of granting a fresh full 24h window starting from
    whenever the delayed cron finally ran."""
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Subscription).where(
            Subscription.status == "active",
            Subscription.expires_at.isnot(None),
            Subscription.expires_at < now,
        )
    )
    subscriptions = result.scalars().all()

    started_subscription_ids: list[int] = []
    for subscription in subscriptions:
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == subscription.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == subscription.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()

        subscription.status = "grace"
        subscription.grace_deadline = subscription.expires_at + RENEWAL_GRACE_WINDOW
        session.add(subscription)
        started_subscription_ids.append(subscription.id)

        blogger_bot = None
        if blogger is not None:
            try:
                blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
            except (
                blogger_bot_service.BloggerBotNotConfiguredError,
                blogger_bot_service.CorruptTokenError,
            ) as exc:
                logger.warning(
                    "sweep_expiry_to_grace: skipping blogger %s, bot not resolvable (%s)",
                    blogger.id, exc,
                )

        if subscriber is not None and blogger_bot is not None:
            text = _GRACE_START_MESSAGE.format(
                blogger_name=_cabinet_blogger_display_name(blogger)
            )
            await _send_with_retry_once(blogger_bot, subscriber.telegram_user_id, text)

    await session.commit()
    return started_subscription_ids


async def sweep_renewal_grace(
    session: AsyncSession, *, now: datetime | None = None
) -> list[int]:
    """RENEW-03 terminal: mirrors sweep_expired_resubmissions exactly (query
    lapsed -> re-check no later valid activity -> revoke + notify -> commit).
    For every "grace" subscription whose grace_deadline has lapsed with no
    PENDING-REVIEW or CONFIRMED renewal Payment created after grace started
    (grace_deadline - RENEWAL_GRACE_WINDOW), revoke channel access
    (channel_access.revoke) and notify the subscriber with the grace-lapsed
    copy, then mark the Subscription "revoked". A grace subscription still
    within its window is left untouched (T-03-03-02). Accepting
    "pending_review" (not just "confirmed") mirrors
    sweep_expired_resubmissions's own established pattern: a timely
    resubmission protects the subscriber from an automatic revoke while the
    blogger's manual review is still in flight -- otherwise the sweep could
    revoke access from a subscriber who did exactly what the grace-start
    message asked (send a receipt in time), purely because the blogger
    hadn't clicked "Подтверждаю" yet."""
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Subscription).where(
            Subscription.status == "grace",
            Subscription.grace_deadline.isnot(None),
            Subscription.grace_deadline < now,
        )
    )
    lapsed_subscriptions = result.scalars().all()

    revoked_subscription_ids: list[int] = []
    for subscription in lapsed_subscriptions:
        grace_started_at = subscription.grace_deadline - RENEWAL_GRACE_WINDOW
        later_result = await session.execute(
            select(Payment.id).where(
                Payment.subscriber_id == subscription.subscriber_id,
                Payment.blogger_id == subscription.blogger_id,
                Payment.created_at > grace_started_at,
                Payment.status.in_(("pending_review", "confirmed")),
            )
        )
        if later_result.first() is not None:
            continue  # a resubmitted or confirmed renewal landed after grace started

        channel_link_result = await session.execute(
            select(ChannelLink)
            .where(ChannelLink.blogger_id == subscription.blogger_id)
            .order_by(ChannelLink.created_at.desc(), ChannelLink.id.desc())
        )
        channel_link = channel_link_result.scalars().first()
        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == subscription.blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()
        subscriber_result = await session.execute(
            select(Subscriber).where(Subscriber.id == subscription.subscriber_id)
        )
        subscriber = subscriber_result.scalar_one_or_none()

        blogger_bot = None
        if blogger is not None:
            try:
                blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
            except (
                blogger_bot_service.BloggerBotNotConfiguredError,
                blogger_bot_service.CorruptTokenError,
            ) as exc:
                logger.warning(
                    "sweep_renewal_grace: skipping blogger %s, bot not resolvable (%s)",
                    blogger.id, exc,
                )

        if channel_link is not None and blogger_bot is not None and subscriber is not None:
            await channel_access.revoke(
                blogger_bot, channel_link.chat_id, subscriber.telegram_user_id, blogger.telegram_user_id
            )
            text = _GRACE_LAPSED_MESSAGE.format(
                blogger_name=_cabinet_blogger_display_name(blogger)
            )
            await _send_with_retry_once(blogger_bot, subscriber.telegram_user_id, text)

        subscription.status = "revoked"
        # Phase 4 Plan 01 (DASH-02): stamp the instant access actually ended
        # so the dashboard's "left" list can scope correctly to a period.
        subscription.ended_at = now
        session.add(subscription)
        revoked_subscription_ids.append(subscription.id)

    await session.commit()
    return revoked_subscription_ids


def _cabinet_blogger_display_name(blogger: Blogger | None) -> str:
    """Mirrors receipt_service._blogger_display_name() verbatim -- kept as a
    small local copy rather than an import to avoid a subscription_service
    <-> receipt_service circular import (receipt_service imports
    SUBSCRIPTION_PERIOD from this module)."""
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


@dataclass(frozen=True)
class CabinetRow:
    """One row of GET /api/subscriber/cabinet (CAB-01). state is the
    5-value display state (active | expiring | grace | cancelled |
    revoked) -- derived here, never stored on Subscription."""

    blogger_slug: str | None
    blogger_name: str
    state: str
    expires_at: datetime | None
    auto_renew: bool


def _resolve_cabinet_state(
    *,
    status: str,
    auto_renew: bool,
    expires_at: datetime | None,
    grace_deadline: datetime | None,
    now: datetime,
) -> str:
    """Derives the cabinet's display state from
    (status, auto_renew, expires_at, grace_deadline, now) per 03-UI-SPEC.md's
    Screen A/B state table. "revoked"/"grace" mirror the stored status
    column directly (real transitions Plan 03's sweep writes); "expiring"/
    "cancelled" are NEVER stored values -- only ever computed here at read
    time."""
    if status == "revoked":
        return "revoked"
    if status == "grace":
        return "grace"
    if expires_at is not None and expires_at - now <= EXPIRING_WINDOW:
        return "expiring"
    if not auto_renew:
        return "cancelled"
    return "active"


# Sort order (03-UI-SPEC.md Screen A field spec): active/expiring/grace
# subscriptions first (soonest expiry first), cancelled next,
# revoked/closed last -- surfaces what needs attention without a filter UI.
_CABINET_STATE_SORT_BUCKET = {"active": 0, "expiring": 0, "grace": 0, "cancelled": 1, "revoked": 2}


class NoSubscriptionError(Exception):
    """Raised by get_owned_subscription (and, transitively, by
    get_subscription_detail) when the caller has no Subscription row for
    this (subscriber, blogger) pair -- the route turns this into a 404.
    A non-owned or nonexistent subscription is indistinguishable by design
    (IDOR-safe, T-03-02-01/02): no mutation is ever attempted when this is
    raised, since routes resolve ownership via get_owned_subscription
    BEFORE calling set_auto_renew()/cancel_subscription()."""


@dataclass(frozen=True)
class SubscriptionDetail:
    """GET .../subscription/{blogger_slug} (CAB-01 detail) response shape,
    also returned by the auto-renew PATCH and cancel POST mutations (CAB-03/
    04) so the client re-renders the freshly-resolved state after a change.
    state is the same 5-value display state as CabinetRow.state -- derived
    by the same _resolve_cabinet_state() helper, never duplicated.
    hours_left is populated only when state == "grace" (RENEW-03 window)."""

    blogger_slug: str | None
    blogger_name: str
    state: str
    expires_at: datetime | None
    auto_renew: bool
    price: int
    hours_left: int | None


async def get_owned_subscription(
    session: AsyncSession, subscriber: Subscriber, blogger: Blogger
) -> Subscription:
    """Resolves the CALLER'S OWN Subscription for this (subscriber, blogger)
    pair -- never a client-supplied subscription id. Raises
    NoSubscriptionError if none exists; callers (routes) turn this into a
    404 and never attempt a mutation on the caller's behalf when it raises
    (T-03-02-01/02, the ownership gate confirm_payment's shape is mirrored
    from)."""
    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.subscriber_id == subscriber.id,
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        raise NoSubscriptionError()
    return subscription


def _build_subscription_detail(
    subscription: Subscription, blogger: Blogger, *, now: datetime
) -> SubscriptionDetail:
    state = _resolve_cabinet_state(
        status=subscription.status,
        auto_renew=subscription.auto_renew,
        expires_at=subscription.expires_at,
        grace_deadline=subscription.grace_deadline,
        now=now,
    )
    hours_left = None
    if state == "grace" and subscription.grace_deadline is not None:
        hours_left = max(0, int((subscription.grace_deadline - now).total_seconds() // 3600))
    return SubscriptionDetail(
        blogger_slug=blogger.slug,
        blogger_name=_cabinet_blogger_display_name(blogger),
        state=state,
        expires_at=subscription.expires_at,
        auto_renew=subscription.auto_renew,
        price=subscription.price_paid,
        hours_left=hours_left,
    )


async def get_subscription_detail(
    session: AsyncSession,
    subscriber: Subscriber,
    blogger: Blogger,
    *,
    now: datetime | None = None,
) -> SubscriptionDetail:
    """CAB-01 detail read (Screen B): resolves the caller's own Subscription
    for this (subscriber, blogger) pair via get_owned_subscription (raises
    NoSubscriptionError -> 404 if none), then derives the display state via
    the same _resolve_cabinet_state() helper get_cabinet_subscriptions()
    uses -- Test B's five state-resolution cases."""
    subscription = await get_owned_subscription(session, subscriber, blogger)
    return _build_subscription_detail(subscription, blogger, now=now or datetime.now(timezone.utc))


async def set_auto_renew(session: AsyncSession, subscription: Subscription, enabled: bool) -> None:
    """CAB-04: pure field flip -- mirrors confirm_payment's resolve-row ->
    mutate -> single-commit shape. Never touches status/expiry."""
    subscription.auto_renew = enabled
    session.add(subscription)
    await session.commit()


async def cancel_subscription(session: AsyncSession, subscription: Subscription) -> None:
    """CAB-03: access continues to period end -- cancel is auto_renew-off,
    not a status change; the "Отменена" badge is derived from auto_renew by
    _resolve_cabinet_state(), not stored separately."""
    subscription.auto_renew = False
    session.add(subscription)
    await session.commit()


async def get_cabinet_subscriptions(
    session: AsyncSession, subscriber: Subscriber, *, now: datetime | None = None
) -> list[CabinetRow]:
    """CAB-01 cross-blogger cabinet list (D-04): resolves every Subscription
    for this subscriber filtered by subscriber_id ALONE -- no blogger_id
    filter -- across every blogger on the shared bot. The caller MUST have
    already resolved `subscriber` from validated initData
    (auth.telegram_user_id); this function never accepts or trusts a
    client-supplied subscriber/subscription id (IDOR-safe by construction,
    mirroring the Phase 2 mint_invite_link precedent)."""
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Subscription, Blogger)
        .join(Blogger, Blogger.id == Subscription.blogger_id)
        .where(Subscription.subscriber_id == subscriber.id)
    )

    rows = [
        CabinetRow(
            blogger_slug=blogger.slug,
            blogger_name=_cabinet_blogger_display_name(blogger),
            state=_resolve_cabinet_state(
                status=subscription.status,
                auto_renew=subscription.auto_renew,
                expires_at=subscription.expires_at,
                grace_deadline=subscription.grace_deadline,
                now=now,
            ),
            expires_at=subscription.expires_at,
            auto_renew=subscription.auto_renew,
        )
        for subscription, blogger in result.all()
    ]

    _max_expiry = datetime.max.replace(tzinfo=timezone.utc)
    rows.sort(
        key=lambda row: (
            _CABINET_STATE_SORT_BUCKET.get(row.state, 3),
            row.expires_at or _max_expiry,
        )
    )
    return rows
