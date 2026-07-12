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
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import asyncio

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import channel_access

RESUBMISSION_WINDOW = timedelta(hours=24)

# MVP monthly simplification (03-CONTEXT.md, the product's "мес" period) --
# the single source of truth for the period boundary stamped on a new
# Subscription at provisional-grant time (app/services/receipt_service.py)
# and used everywhere else this phase needs "one subscription period".
SUBSCRIPTION_PERIOD = timedelta(days=30)

# RENEW-01's 3-day reminder window -- also the cabinet's "Истекает" display
# threshold (03-UI-SPEC.md Screen B state table): a subscription within this
# many days of expires_at is shown as "expiring" regardless of auto_renew.
EXPIRING_WINDOW = timedelta(days=3)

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
