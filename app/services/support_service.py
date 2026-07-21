"""Subscriber<->blogger support relay orchestration (SUPP-01, SUPP-02, D-04,
D-05) -- Phase 4 Plan 02.

submit_support_message() mirrors receipt_service.submit_receipt()'s
resolve -> validate (here: rate-limit, BEFORE any persist/forward) ->
persist -> notify shape. The reply-relay side (matching a blogger's native
reply back to the exact subscriber) is looked up via
get_by_forwarded_message_id() and actually relayed by
app/bot/handlers.py::on_support_reply, mirroring the review-queue's
_handle_review_action mandatory-ownership-recheck convention.
"""
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Blogger, BloggerSupportMessage, SupportMessage
from app.services import subscriber_service, subscription_service

# D-05: at most one NEW subscriber-initiated support message per (subscriber,
# blogger) pair every 10 minutes. This NEVER applies to the blogger's own
# replies -- those relay through a completely separate code path
# (app/bot/handlers.py::on_support_reply), which never calls this function.
SUPPORT_RATE_LIMIT_WINDOW = timedelta(minutes=10)

# 04-UI-SPEC.md Bot Message Components -- exact copy, do not paraphrase.
# {subscriber_id} identifies the sender without ever revealing their raw
# Telegram contact (D-04) -- this MVP's data model has no stored subscriber
# display name (mirrors 04-01-SUMMARY.md's "Подписчик #{subscriber_id}"
# decision for the dashboard's joined/left lists).
FORWARDED_MESSAGE_TEMPLATE = (
    "Сообщение от подписчика №{subscriber_id}:\n\n{message_text}\n\n"
    "Ответьте на это сообщение (свайп или долгое нажатие → «Ответить»), и "
    "ответ дойдёт до подписчика."
)
REPLY_RELAY_TEMPLATE = "Ответ от блогера {blogger_name}: {reply_text}"
RATE_LIMIT_MESSAGE_TEMPLATE = (
    "Подождите {minutes} минут, прежде чем отправить новое сообщение в "
    "поддержку."
)

# Quick task 260721-kxc: blogger -> platform-admin support DM. Mirrors
# billing_service.COMMISSION_REVIEW_TEXT_TEMPLATE's precedent of
# identifying the blogger by channel_title (this MVP's Blogger model stores
# no Telegram username on the row itself) PLUS the raw telegram_user_id,
# since channel_title can be null/generic and the admin needs a concrete
# way to reach the blogger back. Quick task 260721-lsr adds an ONE-SHOT
# reply-relay (see get_blogger_support_message_by_forwarded_id /
# app/bot/handlers.py::on_blogger_support_reply) and threads the blogger's
# Telegram @username (from Mini App initData, when present) into the
# {identifier} segment -- see _blogger_support_identifier below for the
# None-safe composition (never emits the literal "@None").
BLOGGER_SUPPORT_DM_TEMPLATE = (
    "Сообщение в поддержку от блогера {channel_name} "
    "({identifier}):\n\n{message_text}"
)
BLOGGER_SUPPORT_REPLY_TEMPLATE = "Ответ от поддержки: {reply_text}"


class SupportRateLimitedError(Exception):
    """Raised when the subscriber's most recent SupportMessage to this
    blogger is still inside SUPPORT_RATE_LIMIT_WINDOW (D-05, SUPP-02).
    Carries the whole minutes remaining (rounded up) for the "подождите N
    минут" copy. Enforced entirely server-side inside
    submit_support_message -- a direct API call hits the same check."""

    def __init__(self, minutes_remaining: int):
        self.minutes_remaining = minutes_remaining
        super().__init__(f"support rate limited, {minutes_remaining} minute(s) remaining")


class NoTargetBloggerError(Exception):
    """Raised when blogger_slug doesn't resolve to any Blogger row -- mirrors
    receipt_service.NoTargetBloggerError's shape for the same failure mode."""


async def _resolve_blogger_by_slug(session: AsyncSession, blogger_slug: str) -> Blogger:
    result = await session.execute(select(Blogger).where(Blogger.slug == blogger_slug))
    blogger = result.scalar_one_or_none()
    if blogger is None:
        raise NoTargetBloggerError()
    return blogger


async def _resolve_blogger_by_telegram_id(
    session: AsyncSession, telegram_user_id: int
) -> Blogger | None:
    """Mirrors billing_service._resolve_blogger_by_telegram_id verbatim --
    kept as a small local copy (not an import) for the same
    avoid-a-cross-module-import-for-one-query reason billing_service's own
    docstring gives for _blogger_display_name."""
    result = await session.execute(
        select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
    )
    return result.scalar_one_or_none()


def _blogger_display_name(blogger: Blogger | None) -> str:
    """Mirrors billing_service._blogger_display_name verbatim."""
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


def _blogger_support_identifier(blogger_telegram_id: int, username: str | None) -> str:
    """None-safe composition of the BLOGGER_SUPPORT_DM_TEMPLATE identifier
    segment (260721-lsr). Never emits the literal "@None" -- when username
    is absent, falls back to the original telegram_user_id-only wording
    unchanged."""
    if username:
        return f"@{username}, telegram_user_id={blogger_telegram_id}"
    return f"telegram_user_id={blogger_telegram_id}"


async def _most_recent_support_message(
    session: AsyncSession, *, subscriber_id: int, blogger_id: int
) -> SupportMessage | None:
    result = await session.execute(
        select(SupportMessage)
        .where(
            SupportMessage.subscriber_id == subscriber_id,
            SupportMessage.blogger_id == blogger_id,
        )
        .order_by(SupportMessage.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


def _minutes_remaining(elapsed: timedelta) -> int:
    """Whole minutes remaining in the window, rounded UP (ceil) so "подождите
    1 минуту" never underclaims how long is actually left."""
    remaining_seconds = (SUPPORT_RATE_LIMIT_WINDOW - elapsed).total_seconds()
    return max(1, -(-int(remaining_seconds) // 60))


async def submit_support_message(
    session: AsyncSession,
    bot: Bot,
    *,
    telegram_user_id: int,
    blogger_slug: str,
    message_text: str,
    now: datetime | None = None,
) -> SupportMessage:
    """SUPP-01/SUPP-02: resolve the target blogger, rate-limit check BEFORE
    any persist/forward (D-05 -- server-side, so a direct API call can't
    bypass it), persist the SupportMessage row, then forward a DM to the
    blogger identifying the sender but never their raw contact (D-04).
    Stores the forward DM's message_id as forwarded_message_id so
    app/bot/handlers.py::on_support_reply can match a native reply back to
    this exact row."""
    now = now or datetime.now(timezone.utc)
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)

    last_message = await _most_recent_support_message(
        session, subscriber_id=subscriber.id, blogger_id=blogger.id
    )
    if last_message is not None:
        last_created_at = last_message.created_at
        if last_created_at.tzinfo is None:
            last_created_at = last_created_at.replace(tzinfo=timezone.utc)
        elapsed = now - last_created_at
        if elapsed < SUPPORT_RATE_LIMIT_WINDOW:
            raise SupportRateLimitedError(_minutes_remaining(elapsed))

    support_msg = SupportMessage(
        subscriber_id=subscriber.id,
        blogger_id=blogger.id,
        message_text=message_text,
    )
    session.add(support_msg)
    await session.commit()
    await session.refresh(support_msg)

    text = FORWARDED_MESSAGE_TEMPLATE.format(
        subscriber_id=subscriber.id, message_text=message_text
    )
    sent = await subscription_service._send_with_retry_once(bot, blogger.telegram_user_id, text)
    if sent is not None:
        support_msg.forwarded_message_id = sent.message_id
        session.add(support_msg)
        await session.commit()
        await session.refresh(support_msg)

    return support_msg


async def get_by_forwarded_message_id(
    session: AsyncSession, forwarded_message_id: int, blogger_telegram_id: int
) -> SupportMessage | None:
    """Resolves a SupportMessage row with its owning Blogger/Subscriber
    already eager-loaded (relationship, lazy="selectin") -- so the reply
    handler's mandatory ownership re-check (mirrors T-02-03-01) never needs
    a second hand-rolled query.

    Telegram's message_id is only unique per-chat, not globally, so the
    lookup is scoped to the replying blogger's own telegram_user_id
    (CR-01) -- otherwise two different bloggers' forwarded support DMs can
    share the same forwarded_message_id and either crash on
    MultipleResultsFound or resolve to the wrong blogger's row."""
    result = await session.execute(
        select(SupportMessage)
        .join(Blogger, Blogger.id == SupportMessage.blogger_id)
        .where(
            SupportMessage.forwarded_message_id == forwarded_message_id,
            Blogger.telegram_user_id == blogger_telegram_id,
        )
        .order_by(SupportMessage.created_at.desc())
    )
    return result.scalars().first()


async def submit_blogger_support_message(
    session: AsyncSession,
    bot: Bot,
    *,
    blogger_telegram_id: int,
    message_text: str,
    username: str | None = None,
) -> BloggerSupportMessage:
    """Quick task 260721-kxc: blogger -> platform-admin support message. NO
    rate limit (admin-directed, far lower volume than the
    subscriber->blogger spam risk SUPPORT_RATE_LIMIT_WINDOW guards against
    -- do not add one here).

    Persist-then-notify (mirrors submit_support_message /
    billing_service.submit_commission_receipt): the BloggerSupportMessage
    row is committed FIRST, then the best-effort DM to
    settings.platform_admin_telegram_id is attempted -- so a Telegram send
    failure, or platform_admin_telegram_id simply not being configured,
    never loses the message.

    260721-lsr: captures the forward DM's message_id as
    forwarded_message_id (mirrors submit_support_message's own capture at
    lines above) so app/bot/handlers.py::on_blogger_support_reply can match
    the admin's native reply back to this exact row -- a one-shot relay,
    not a continuous thread. Also threads the blogger's Telegram @username
    (when known, from Mini App initData) into the forwarded text via
    _blogger_support_identifier, None-safe."""
    blogger = await _resolve_blogger_by_telegram_id(session, blogger_telegram_id)
    if blogger is None:
        raise NoTargetBloggerError()

    support_msg = BloggerSupportMessage(
        blogger_id=blogger.id,
        message_text=message_text,
    )
    session.add(support_msg)
    await session.commit()
    await session.refresh(support_msg)

    if settings.platform_admin_telegram_id is not None:
        text = BLOGGER_SUPPORT_DM_TEMPLATE.format(
            channel_name=_blogger_display_name(blogger),
            identifier=_blogger_support_identifier(blogger.telegram_user_id, username),
            message_text=message_text,
        )
        sent = await subscription_service._send_with_retry_once(
            bot, settings.platform_admin_telegram_id, text
        )
        if sent is not None:
            support_msg.forwarded_message_id = sent.message_id
            session.add(support_msg)
            await session.commit()
            await session.refresh(support_msg)

    return support_msg


async def get_blogger_support_message_by_forwarded_id(
    session: AsyncSession, forwarded_message_id: int
) -> BloggerSupportMessage | None:
    """260721-lsr: resolves a BloggerSupportMessage row (with its owning
    Blogger already eager-loaded via the `blogger` relationship,
    lazy="selectin") by the forward DM's message_id, so
    app/bot/handlers.py::on_blogger_support_reply can relay the platform
    admin's native reply back to that exact blogger's chat.

    Unlike get_by_forwarded_message_id above, this deliberately does NOT
    JOIN/scope by a replying blogger's telegram_user_id -- there is no
    "replying blogger" here, only a single platform admin. The caller
    enforces the equivalent ownership check by comparing
    message.from_user.id == settings.platform_admin_telegram_id before
    ever calling this function, which is a strictly stronger gate (a
    single config-controlled identity) than the subscriber path's
    per-blogger JOIN scoping, so the simpler unscoped lookup here is
    intentional, not an oversight."""
    result = await session.execute(
        select(BloggerSupportMessage)
        .where(BloggerSupportMessage.forwarded_message_id == forwarded_message_id)
        .order_by(BloggerSupportMessage.created_at.desc())
    )
    return result.scalars().first()
