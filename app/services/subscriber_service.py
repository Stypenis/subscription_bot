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

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import channel_access


async def get_or_create_subscriber(
    session: AsyncSession,
    telegram_user_id: int,
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    username: str | None = None,
) -> Subscriber:
    """Idempotently ensure a Subscriber row exists for this authenticated
    Telegram user (identical shape to blogger_service.get_or_create_blogger),
    then refresh cached name/username on every touch (Quick Task 260719-nj1,
    NJ1-SUBSCRIBERS-SCREEN) -- mirrors Blogger.channel_title/channel_photo's
    refresh-on-read cache pattern.

    CRITICAL never-clobber-with-null guard (same principle as the channel-
    photo file_unique_id gate, Quick 260716-rtl): a caller with no initData
    user in scope (e.g. receipt_service's internal second call, or
    billing_service resolving the blogger's own row) passes all three kwargs
    as None, which must NEVER overwrite a previously captured real name --
    only a genuinely non-None, changed value is ever written.
    """
    await session.execute(
        insert(Subscriber)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_subscribers_telegram_user_id")
    )
    await session.commit()

    result = await session.execute(
        select(Subscriber).where(Subscriber.telegram_user_id == telegram_user_id)
    )
    subscriber = result.scalar_one()

    updates = {}
    if first_name is not None and first_name != subscriber.first_name:
        updates["first_name"] = first_name
    if last_name is not None and last_name != subscriber.last_name:
        updates["last_name"] = last_name
    if username is not None and username != subscriber.username:
        updates["username"] = username

    if updates:
        for field, value in updates.items():
            setattr(subscriber, field, value)
        session.add(subscriber)
        await session.commit()
        await session.refresh(subscriber)

    return subscriber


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


class NoActiveSubscriptionError(Exception):
    """Raised by mint_invite_link when the caller has no Subscription row
    with status == "active" for this blogger -- POST /api/subscriber/invite-
    link is confirmed-status-only."""


class NoLinkedChannelError(Exception):
    """Raised when the resolved blogger has no linked channel yet (mirrors
    receipt_service.NoLinkedChannelError verbatim -- defensive, should not
    normally happen for a blogger with an active subscription)."""

    def __init__(self, blogger_id: int):
        self.blogger_id = blogger_id
        super().__init__(f"blogger {blogger_id} has no linked channel")


@dataclass(frozen=True)
class FreshInviteLink:
    """Result of mint_invite_link()."""

    invite_link: str | None
    already_member: bool


async def mint_invite_link(
    session: AsyncSession, bot: Bot, subscriber: Subscriber, blogger: Blogger
) -> FreshInviteLink:
    """Closes the gap logged in 02-UAT.md ("A confirmed subscriber tapping
    'Перейти в канал' on the Mini App status screen can actually get into
    the channel"): get_subscriber_state's confirmed-status branch returns
    the ORIGINAL single-use Subscription.invite_link, which is already
    revoked the instant the subscriber's first join fires
    channel_access.revoke_invite_link -- every subsequent tap opened a dead
    link. This mints a fresh one on demand instead.

    Reuses channel_access.grant() verbatim rather than a parallel invite-
    link-creation path (ARCHITECTURE.md Anti-Pattern 4: never duplicate the
    channel-access Bot API wrapper) -- grant() already checks is_member()
    first and only mints a new single-use link if the subscriber is not
    currently a member.
    """
    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.subscriber_id == subscriber.id,
            Subscription.status == "active",
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        raise NoActiveSubscriptionError()

    channel_result = await session.execute(
        select(ChannelLink)
        .where(ChannelLink.blogger_id == blogger.id)
        .order_by(ChannelLink.created_at.desc(), ChannelLink.id.desc())
    )
    channel_link = channel_result.scalars().first()
    if channel_link is None:
        raise NoLinkedChannelError(blogger.id)

    link = await channel_access.grant(
        bot, channel_link.chat_id, subscriber.telegram_user_id, blogger.telegram_user_id
    )

    if link is not None:
        subscription.invite_link = link
        session.add(subscription)
        await session.commit()
        return FreshInviteLink(invite_link=link, already_member=False)

    # grant() returned None either because the subscriber is currently a
    # member (ACCESS-02) or because the Bot API call itself failed (in
    # which case grant() already DMed the blogger per ACCESS-03 -- do not
    # duplicate that notification here). Disambiguate for the response only.
    already_member = await channel_access.is_member(
        bot, channel_link.chat_id, subscriber.telegram_user_id
    )
    return FreshInviteLink(invite_link=None, already_member=already_member)
