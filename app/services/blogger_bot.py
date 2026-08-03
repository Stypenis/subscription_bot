"""Per-blogger bot credentials + resolution (D-05/D-06/D-08/D-09, RESEARCH.md
Pattern 5, Phase 5 Plan 02).

Single wrapper for every per-blogger bot concern this project needs --
mirrors channel_access.py's narrow-function + invariant-docstring style.
Every Bot API failure is caught here and surfaced (never a bare
`except: pass`); a revoked/invalid token is detected centrally via a
client-session request middleware attached once per cached `Bot` instance
(Pattern 5), not scattered try/except across call sites. Bot instances are
cached process-lifetime, keyed by blogger_id, and closed only on app
shutdown -- never rebuilt per webhook request.
"""
import functools
import logging
import secrets

from aiogram import Bot
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.types import (
    BufferedInputFile,
    InputProfilePhotoStatic,
    MenuButtonWebApp,
    WebAppInfo,
)
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.bot import bot as platform_bot
from app.config import settings
from app.db.models import Blogger, BloggerBot
from app.db.session import async_session_maker

logger = logging.getLogger(__name__)

_fernet = Fernet(settings.blogger_bot_token_encryption_key.encode())

# Mirrors app/main.py's ALLOWED_UPDATES verbatim (RESEARCH.md Pattern 3) --
# a blogger's own bot needs chat_member too, since the join-detection
# revoke-on-join handler fires on ITS channel-admin events now.
ALLOWED_UPDATES = ["message", "my_chat_member", "chat_member", "callback_query"]

# D-08: DMed to the blogger via the PLATFORM bot the moment their
# subscriber-facing bot's token is detected revoked/invalid. Never
# interpolates the token/webhook_secret -- only descriptive copy.
TOKEN_REVOKED_MESSAGE = (
    "⚠️ Ваш бот для подписчиков перестал работать — похоже, токен бота был "
    "отозван или изменён в BotFather. Подписчики временно не смогут "
    "оплачивать и продлевать подписку через него. Зайдите в Настройки и "
    "подключите бота заново."
)

# Process-lifetime cache of resolved Bot instances, keyed by blogger_id.
# Never rebuilt per webhook request (RESEARCH.md Anti-Patterns to Avoid).
_bot_cache: dict[int, Bot] = {}

# Quick Task 260803-48l: query param appended to the per-blogger bot's Mini
# App menu button URL so the frontend can tell a per-blogger-bot session
# apart from a platform-bot session (initApp() has no other signal -- both
# bots otherwise open the identical settings.public_base_url).
MINI_APP_SOURCE_PARAM = "src=blogger_bot"


def blogger_bot_mini_app_url() -> str:
    """Returns settings.public_base_url with MINI_APP_SOURCE_PARAM appended,
    picking `?` or `&` depending on whether the configured base URL already
    has a query string. Used only for the per-blogger bot's menu button --
    the platform bot's on_start button keeps passing the bare base URL."""
    base_url = settings.public_base_url
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}{MINI_APP_SOURCE_PARAM}"


class CorruptTokenError(Exception):
    """Raised when decrypt_token is given bytes that don't decrypt with the
    configured Fernet key -- a wrong/rotated key or a corrupted row. Never
    silently falls back to treating the row as "no bot configured"."""


class BloggerBotNotConfiguredError(Exception):
    """Raised by get_blogger_bot when the blogger has no usable BloggerBot
    row (never configured, or in a non-usable state) -- a clear error
    rather than a silently-broken Bot instance."""

    def __init__(self, blogger_id: int):
        self.blogger_id = blogger_id
        super().__init__(f"blogger {blogger_id} has no configured bot")


def encrypt_token(token: str) -> bytes:
    """Fernet-encrypt a raw bot token string for storage in
    BloggerBot.encrypted_token. Never logged."""
    return _fernet.encrypt(token.encode())


def decrypt_token(encrypted: bytes) -> str:
    """Decrypt a Fernet-encrypted token back to the raw string. Raises
    CorruptTokenError (not InvalidToken) on a wrong key or tampered/corrupt
    bytes -- callers must treat this as a hard failure, never a silent
    fallback."""
    try:
        return _fernet.decrypt(encrypted).decode()
    except InvalidToken as exc:
        raise CorruptTokenError() from exc


def _evict(blogger_id: int) -> None:
    """Drop any cached Bot instance for this blogger so a stale token/Bot is
    never reused after a token replace or revocation."""
    _bot_cache.pop(blogger_id, None)


async def create_or_replace_blogger_bot(
    session: AsyncSession, blogger_id: int, token: str, bot_username: str | None
) -> BloggerBot:
    """D-09: a resubmission is always treated as a fresh setup -- deletes any
    existing BloggerBot row for this blogger and inserts a brand-new one
    with a freshly generated webhook_secret, rather than patching the
    existing row in place. Evicts any cached Bot for this blogger so a
    stale instance built from the old token is never reused."""
    existing = await session.execute(
        select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
    )
    for row in existing.scalars().all():
        await session.delete(row)
    await session.flush()

    new_row = BloggerBot(
        blogger_id=blogger_id,
        encrypted_token=encrypt_token(token),
        webhook_secret=secrets.token_urlsafe(32),
        bot_username=bot_username,
        status="pending",
    )
    session.add(new_row)
    await session.flush()
    _evict(blogger_id)
    return new_row


async def get_by_webhook_secret(
    session: AsyncSession, webhook_secret: str
) -> BloggerBot | None:
    """Looks up a BloggerBot row by its per-blogger webhook path secret
    (Plan 03's webhook route lookup)."""
    result = await session.execute(
        select(BloggerBot).where(BloggerBot.webhook_secret == webhook_secret)
    )
    return result.scalar_one_or_none()


async def get_active_bot_credentials(session: AsyncSession) -> list[tuple[int, str]]:
    """Returns (blogger_bot_id, decrypted_token) for every BloggerBot row
    whose status == "active" -- and ONLY "active" (Plan 05-07 gap closure:
    app/api/deps.get_current_blogger's fallback path for a Mini App request
    signed by a blogger's own bot token, not the platform token). A
    "pending" or "revoked" row is never returned, so a revoked/not-yet-live
    bot can never re-authenticate a session (T-05-07-05).

    A row whose token fails to decrypt (CorruptTokenError -- wrong/rotated
    Fernet key or corrupt bytes) is logged by blogger_bot_id only (never the
    token bytes) and skipped, never raised out -- one corrupt row must not
    break authentication for every request (T-05-07-06).

    MVP scaling note: this is an O(n)-over-active-bots lookup executed on
    the auth fallback path -- acceptable at this project's current scale (a
    handful of active bloggers per PROJECT.md). This is the deliberate place
    a future index/cache keyed by a bot identifier parsed from the request
    would go; do NOT build that cache now (T-05-07-03, constraint: do not
    over-engineer).
    """
    result = await session.execute(select(BloggerBot).where(BloggerBot.status == "active"))
    credentials: list[tuple[int, str]] = []
    for row in result.scalars().all():
        try:
            credentials.append((row.id, decrypt_token(row.encrypted_token)))
        except CorruptTokenError:
            logger.warning(
                "Skipping blogger_bot %s in active-credentials lookup: token failed to "
                "decrypt (wrong/rotated key or corrupt bytes)",
                row.id,
            )
    return credentials


async def get_row(session: AsyncSession, blogger_id: int) -> BloggerBot | None:
    """Looks up a blogger's BloggerBot row (used by Plan 03's status
    endpoint)."""
    result = await session.execute(
        select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
    )
    return result.scalar_one_or_none()


async def get_active_row(session: AsyncSession, blogger_id: int) -> BloggerBot | None:
    """Plan 05-08 gap closure (D-02): this blogger's BloggerBot row, gated on
    status == "active" -- a pending/revoked bot's row is never returned, so
    it can never be treated as live (mirrors get_active_bot_credentials'
    active-only discipline). Reuses get_row rather than duplicating the
    query."""
    row = await get_row(session, blogger_id)
    if row is not None and row.status == "active":
        return row
    return None


async def mark_token_revoked(blogger_id: int) -> None:
    """D-08: flips the blogger's BloggerBot.status to "revoked", evicts any
    cached Bot instance, and DMs the owning blogger via the PLATFORM bot
    (D-08's notification always goes through the platform bot, mirroring
    D-11's blogger-facing rule). A failure to send the DM is caught and
    never re-raised -- there is nothing further this function can do if
    even the notification fails."""
    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        row = result.scalar_one_or_none()
        if row is None:
            return
        row.status = "revoked"
        await session.commit()

        blogger_result = await session.execute(
            select(Blogger).where(Blogger.id == blogger_id)
        )
        blogger = blogger_result.scalar_one_or_none()

    _evict(blogger_id)

    if blogger is None:
        return
    try:
        await platform_bot.send_message(blogger.telegram_user_id, TOKEN_REVOKED_MESSAGE)
    except TelegramAPIError:
        logger.exception(
            "Failed to notify blogger %s of revoked subscriber-facing bot token",
            blogger_id,
        )


async def _revocation_detecting_middleware(make_request, bot_instance, method, *, blogger_id):
    """RESEARCH.md Pattern 5: attached once per blogger Bot instance at
    construction time, wraps every outbound Bot API call made through that
    instance. TelegramUnauthorizedError is aiogram's precise signal for
    Telegram's HTTP 401 (invalid/revoked bot token) -- the correct signal
    for D-08, distinct from the broader TelegramAPIError/TelegramForbiddenError
    set used elsewhere in this codebase for different problems."""
    try:
        return await make_request(bot_instance, method)
    except TelegramUnauthorizedError:
        await mark_token_revoked(blogger_id)
        raise


def _build_bot(token: str, blogger_id: int) -> Bot:
    """Constructs a new Bot instance for a blogger with the same defaults as
    the platform bot (app/bot/bot.py), and attaches the 401-detection
    middleware bound to this blogger_id."""
    bot_instance = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot_instance.session.middleware(
        functools.partial(_revocation_detecting_middleware, blogger_id=blogger_id)
    )
    return bot_instance


async def get_blogger_bot(session: AsyncSession, blogger_id: int) -> Bot:
    """Returns the cached, process-lifetime Bot instance for this blogger --
    building and caching it on first use. Never constructs a fresh Bot per
    call (RESEARCH.md Anti-Patterns to Avoid: connection/session leak).
    Raises BloggerBotNotConfiguredError if the blogger has no usable row."""
    cached = _bot_cache.get(blogger_id)
    if cached is not None:
        return cached

    row = await get_row(session, blogger_id)
    if row is None:
        raise BloggerBotNotConfiguredError(blogger_id)

    token = decrypt_token(row.encrypted_token)
    bot_instance = _build_bot(token, blogger_id)
    _bot_cache[blogger_id] = bot_instance
    return bot_instance


async def register_webhook(bot_instance: Bot, webhook_secret: str) -> None:
    """D-06: sets the per-blogger webhook URL (secret-in-path, mirrors
    app/main.py's _register_webhook pattern) and the Mini App menu button on
    the blogger's own bot. Wrapped in try/except -- never raises out, mirrors
    _register_webhook's startup-safe discipline. The menu button URL carries
    MINI_APP_SOURCE_PARAM, which is what lets the Mini App tell a
    per-blogger-bot session apart from a platform-bot session."""
    url = f"{settings.public_base_url}/webhook/telegram/blogger/{webhook_secret}"
    try:
        await bot_instance.set_webhook(url=url, allowed_updates=ALLOWED_UPDATES)
        await bot_instance.set_chat_menu_button(
            menu_button=MenuButtonWebApp(
                text="Открыть", web_app=WebAppInfo(url=blogger_bot_mini_app_url())
            )
        )
    except TelegramAPIError:
        logger.exception("Failed to register webhook/menu button for blogger bot")


async def sync_profile_photo(
    session: AsyncSession, blogger: Blogger, photo_bytes: bytes | None
) -> None:
    """Fail-safe sync of a blogger's own bot's Telegram profile photo to the
    blogger's cached channel photo (Quick Task 260803-5eg). Called from both
    channel-photo write paths (blogger_service.refresh_channel_cache and
    fetch_and_cache_channel) and from token intake (handlers.on_bot_token),
    so the profile photo follows every channel-photo change, not only the
    first connect.

    Deliberately does NOT delete an existing profile photo when a channel
    loses its photo (photo_bytes falsy) -- calling Telegram's delete-profile-
    photo method for that transition is out of scope for this task (recorded
    decision, not an oversight): the channel-photo-removed transition is
    rare and the failure mode (a stale but valid photo) is purely cosmetic.

    Reuses get_active_row's established active-only discipline instead of
    inventing a second status check -- a blogger with no bot, or a
    pending/revoked one, has nothing to sync.

    Mirrors register_webhook's fail-safe shape exactly: every resolution/API
    step is wrapped in try/except, logged via logger.exception, and NEVER
    re-raised. A 401 still reaches _revocation_detecting_middleware first --
    it wraps every outbound call made through the cached Bot instance,
    attached once at construction time -- so a revoked token still flips the
    row to "revoked" and DMs the blogger BEFORE the resulting
    TelegramAPIError is swallowed here. Any other Telegram-side rejection of
    this method degrades to "profile photo unchanged" -- it must never
    surface as a broken channel-connect or Settings load.
    """
    if not photo_bytes:
        return

    row = await get_active_row(session, blogger.id)
    if row is None:
        return

    try:
        bot_instance = await get_blogger_bot(session, blogger.id)
        photo = BufferedInputFile(photo_bytes, filename="profile_photo.jpg")
        await bot_instance.set_my_profile_photo(photo=InputProfilePhotoStatic(photo=photo))
    except (TelegramAPIError, BloggerBotNotConfiguredError, CorruptTokenError):
        logger.exception(
            "Failed to sync profile photo for blogger %s's own bot", blogger.id
        )


async def close_all_blogger_bots() -> None:
    """Shutdown hook (app/main.py's lifespan): closes every cached blogger
    Bot's session and empties the cache. Each close is individually guarded
    so one failure doesn't skip the rest."""
    for blogger_id, bot_instance in list(_bot_cache.items()):
        try:
            await bot_instance.session.close()
        except Exception:
            logger.exception("Failed to close session for blogger %s bot", blogger_id)
        finally:
            _bot_cache.pop(blogger_id, None)
