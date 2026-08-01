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
import logging
import secrets

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.bot import bot as platform_bot
from app.config import settings
from app.db.models import Blogger, BloggerBot
from app.db.session import async_session_maker

logger = logging.getLogger(__name__)

_fernet = Fernet(settings.blogger_bot_token_encryption_key.encode())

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


class CorruptTokenError(Exception):
    """Raised when decrypt_token is given bytes that don't decrypt with the
    configured Fernet key -- a wrong/rotated key or a corrupted row. Never
    silently falls back to treating the row as "no bot configured"."""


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


async def get_row(session: AsyncSession, blogger_id: int) -> BloggerBot | None:
    """Looks up a blogger's BloggerBot row (used by Plan 03's status
    endpoint)."""
    result = await session.execute(
        select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
    )
    return result.scalar_one_or_none()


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
