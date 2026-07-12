"""Channel access grant/revoke (ACCESS-01/02/03, RESEARCH.md Pattern 8).

Single wrapper for every Bot-API channel-membership call this project makes
-- mirrors channel_service's narrow-function + invariant-docstring style.
Any Bot API failure is caught here and surfaced via a DM to the blogger
(ACCESS-03) -- never a bare `except: pass`. Called identically from
receipt_service (initial grant) and, later, the review-queue confirm
handler/scheduler (Plans 03/04) -- never duplicated (ARCHITECTURE.md
Anti-Pattern 4).
"""
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

# Second line of defense against Pitfall 1 (a never-revoked invite link
# staying re-shareable): even if the join-detection revoke-on-join handler
# is ever missed, the link itself stops working after this window.
INVITE_LINK_TTL = timedelta(hours=48)

ACCESS_FAILURE_TEMPLATE = (
    "⚠️ Не удалось добавить подписчика (id {subscriber_user_id}) в канал "
    "(chat_id {chat_id}) — {error_summary}. Проверьте, что бот всё ещё "
    "администратор канала, и добавьте подписчика вручную при необходимости."
)

REVOKE_FAILURE_TEMPLATE = (
    "⚠️ Не удалось закрыть доступ подписчику (id {subscriber_user_id}) в "
    "канале (chat_id {chat_id}) — {error_summary}. Проверьте, что бот всё "
    "ещё администратор канала, и отзовите доступ вручную при необходимости."
)

_ACTIVE_STATUSES = ("member", "administrator", "creator")
# Telegram's "banned" state. A "kicked" user cannot join via ANY invite link
# (Telegram surfaces this to them as "Срок действия ссылки истёк" -- link
# expired -- even for a brand-new, valid link), so grant() must lift the ban
# before minting, mirroring re_grant()'s reinstatement.
_BANNED_STATUS = "kicked"
_NOT_A_MEMBER_MARKERS = ("user not found", "member not found", "user_not_participant")


async def _membership_status(bot: Bot, chat_id: int, user_id: int) -> str | None:
    """Raw membership status string for this user in this chat, or None if
    Telegram reports the user is genuinely not known in the chat (the same
    "user not found" case is_member() treats as False). Any other Telegram
    error propagates -- never silently swallowed (Pitfall 5)."""
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
    except TelegramAPIError as exc:
        if any(marker in str(exc).lower() for marker in _NOT_A_MEMBER_MARKERS):
            return None
        raise
    return member.status


async def is_member(bot: Bot, chat_id: int, user_id: int) -> bool:
    """Defensive membership check (ACCESS-02 pre-check, Pitfall 5): True for
    an active member/administrator/creator. A genuine "user not found in
    this chat" response is treated as False; any other Telegram error
    propagates -- never silently swallowed as "not a member" (that could
    mask the bot losing admin rights, a bad chat_id, or a real outage)."""
    status = await _membership_status(bot, chat_id, user_id)
    return status in _ACTIVE_STATUSES


async def _notify_blogger(
    bot: Bot, blogger_telegram_id: int, template: str, *, chat_id: int, subscriber_user_id: int, exc: Exception
) -> None:
    """ACCESS-03: best-effort DM to the blogger describing the failure.
    Failure to send this DM itself is not re-raised -- there is nothing
    further this module can do if even the notification fails; the caller
    still returns/propagates a "not granted"/"not revoked" outcome."""
    try:
        await bot.send_message(
            blogger_telegram_id,
            template.format(
                subscriber_user_id=subscriber_user_id,
                chat_id=chat_id,
                error_summary=str(exc),
            ),
        )
    except TelegramAPIError:
        pass


async def grant(
    bot: Bot, chat_id: int, subscriber_user_id: int, blogger_telegram_id: int
) -> str | None:
    """ACCESS-01/02: mint a single-use invite link (member_limit=1), unless
    the subscriber is already an active member (ACCESS-02 -- no second
    link, returns None). Any Bot API failure along the way is caught and
    DMed to the blogger (ACCESS-03); the caller must treat a None return as
    "not granted", never assume success silently."""
    try:
        status = await _membership_status(bot, chat_id, subscriber_user_id)
        if status in _ACTIVE_STATUSES:
            return None
        # A subscriber whose access was previously revoked is BANNED
        # ("kicked") -- and a banned user cannot join via ANY invite link
        # (Telegram shows them "Срок действия ссылки истёк" even for a fresh
        # link). grant() is only ever called once the caller has established
        # this subscriber is entitled to access, so lift the ban before
        # minting -- same reinstatement move as re_grant(). only_if_banned
        # makes this a no-op for the normal "left"/never-joined path.
        if status == _BANNED_STATUS:
            await bot.unban_chat_member(
                chat_id=chat_id, user_id=subscriber_user_id, only_if_banned=True
            )
        expire_date = datetime.now(timezone.utc) + INVITE_LINK_TTL
        link = await bot.create_chat_invite_link(
            chat_id=chat_id, member_limit=1, expire_date=expire_date
        )
        return link.invite_link
    except TelegramAPIError as exc:
        await _notify_blogger(
            bot,
            blogger_telegram_id,
            ACCESS_FAILURE_TEMPLATE,
            chat_id=chat_id,
            subscriber_user_id=subscriber_user_id,
            exc=exc,
        )
        return None


async def revoke(
    bot: Bot, chat_id: int, subscriber_user_id: int, blogger_telegram_id: int
) -> None:
    """ban_chat_member is the only Bot API call that actually removes a
    member (Pitfall 2) -- reserved for Plans 03/04's resubmission-deadline
    sweep. Same ACCESS-03 failure-notify wrapping as grant()."""
    try:
        await bot.ban_chat_member(chat_id=chat_id, user_id=subscriber_user_id)
    except TelegramAPIError as exc:
        await _notify_blogger(
            bot,
            blogger_telegram_id,
            REVOKE_FAILURE_TEMPLATE,
            chat_id=chat_id,
            subscriber_user_id=subscriber_user_id,
            exc=exc,
        )


async def revoke_invite_link(
    bot: Bot, chat_id: int, invite_link: str, subscriber_user_id: int, blogger_telegram_id: int
) -> None:
    """Pitfall 1's actual fix: called by the chat_member join-detection
    handler (app/bot/handlers.py::on_subscriber_joined) the instant a
    subscriber joins via their single-use link, so it can never be
    re-shared -- closes the reshare window immediately rather than relying
    solely on the 48h INVITE_LINK_TTL backstop above. Only ever fires once
    the webhook's allowed_updates includes chat_member (T-02-04-02,
    app/main.py::ALLOWED_UPDATES). Same ACCESS-03 failure-notify wrapping as
    grant()/revoke() -- a Bot API failure DMs the blogger, never silent."""
    try:
        await bot.revoke_chat_invite_link(chat_id=chat_id, invite_link=invite_link)
    except TelegramAPIError as exc:
        await _notify_blogger(
            bot,
            blogger_telegram_id,
            REVOKE_FAILURE_TEMPLATE,
            chat_id=chat_id,
            subscriber_user_id=subscriber_user_id,
            exc=exc,
        )


async def re_grant(
    bot: Bot, chat_id: int, subscriber_user_id: int, blogger_telegram_id: int
) -> str | None:
    """Reserved for Phase 3 renewal/reinstatement. unban_chat_member alone
    never restores membership (Pitfall 2) -- every re-grant issues a
    brand-new single-use invite link in the same call, never unban alone."""
    try:
        await bot.unban_chat_member(
            chat_id=chat_id, user_id=subscriber_user_id, only_if_banned=True
        )
        expire_date = datetime.now(timezone.utc) + INVITE_LINK_TTL
        link = await bot.create_chat_invite_link(
            chat_id=chat_id, member_limit=1, expire_date=expire_date
        )
        return link.invite_link
    except TelegramAPIError as exc:
        await _notify_blogger(
            bot,
            blogger_telegram_id,
            ACCESS_FAILURE_TEMPLATE,
            chat_id=chat_id,
            subscriber_user_id=subscriber_user_id,
            exc=exc,
        )
        return None
