"""Blogger onboarding-details persistence + channel name/photo caching.

fetch_and_cache_channel implements RESEARCH.md's "Fetching channel name +
photo bytes" example and Pitfall 3: the bot fetches bytes itself and stores
them (bytea, per CLAUDE.md's receipt-storage precedent) — this module never
constructs or returns a raw Telegram file-download URL (which embeds the bot
token) to any caller.

publish() (Plan 03) implements RESEARCH.md Pattern 3 (slug/deep-link
generation) and Pitfall 2 (DB-level channel-claim uniqueness).
"""
import secrets

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Blogger, ChannelLink

INN_VALID_LENGTHS = (10, 12)


class ChannelAlreadyClaimedError(Exception):
    """Raised when chat_id is already linked to a *different* blogger
    (01-RESEARCH.md Pitfall 2). The API layer turns this into a 409 with the
    UI-SPEC's "already claimed" copy."""

    def __init__(self, chat_id: int):
        self.chat_id = chat_id
        super().__init__(f"chat_id {chat_id} is already linked to another blogger")


def validate_inn(inn: str | None) -> bool:
    """Format-only ИНН check (D-01): 10 or 12 digits, no external registry
    call. An empty/None value is considered valid here (nothing to flag —
    the field is optional). This is a soft inline warning only; it MUST
    never be used to block publish (D-02/D-09)."""
    if not inn:
        return True
    return inn.isdigit() and len(inn) in INN_VALID_LENGTHS


async def get_or_create_blogger(session: AsyncSession, telegram_user_id: int) -> Blogger:
    """Idempotently ensure a Blogger row exists for this authenticated user."""
    await session.execute(
        insert(Blogger)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_bloggers_telegram_user_id")
    )
    await session.commit()

    result = await session.execute(
        select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
    )
    return result.scalar_one()


async def save_onboarding_details(
    session: AsyncSession, blogger: Blogger, *, about: str | None, price: float | None
) -> Blogger:
    """Persist about/price (ONBD-02/03). Applies the 500 default only the
    first time price is ever set for this blogger — never overwrites an
    already-chosen price with the default on a later about-only save."""
    if about is not None:
        blogger.about = about
    if price is not None:
        blogger.price = int(price)
    elif blogger.price is None:
        blogger.price = 500

    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return blogger


async def fetch_and_cache_channel(
    session: AsyncSession, bot: Bot, blogger: Blogger, chat_id: int
) -> tuple[str, str | None]:
    """Return (title, photo_url) for chat_id, fetching from Telegram only
    once per chat_id (cache-once, Test D) and never exposing the raw
    Telegram file-download URL (Pitfall 3)."""
    if blogger.channel_chat_id == chat_id and blogger.channel_title is not None:
        photo_url = f"/media/channel/{chat_id}" if blogger.channel_photo else None
        return blogger.channel_title, photo_url

    chat = await bot.get_chat(chat_id)
    title = chat.title or f"Канал {chat_id}"

    photo_bytes: bytes | None = None
    content_type: str | None = None
    if chat.photo:
        file = await bot.get_file(chat.photo.big_file_id)
        file_bytes_io = await bot.download_file(file.file_path)
        photo_bytes = file_bytes_io.read()
        content_type = "image/jpeg"

    blogger.channel_chat_id = chat_id
    blogger.channel_title = title
    blogger.channel_photo = photo_bytes
    blogger.channel_photo_content_type = content_type
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)

    photo_url = f"/media/channel/{chat_id}" if photo_bytes else None
    return title, photo_url


async def _link_channel(session: AsyncSession, blogger: Blogger, chat_id: int) -> None:
    """Atomically claim chat_id for this blogger, or confirm it's already
    theirs (idempotent republish). The UNIQUE constraint on
    channel_links.chat_id (not the raw BotChannelMembership table) is what
    actually prevents a double-claim race (Pitfall 2) — on_conflict_do_nothing
    plus the re-read below is atomic under Postgres, so a concurrent second
    claim from a different blogger can never both "win"."""
    await session.execute(
        insert(ChannelLink)
        .values(chat_id=chat_id, blogger_id=blogger.id)
        .on_conflict_do_nothing(index_elements=["chat_id"])
    )
    await session.commit()

    result = await session.execute(select(ChannelLink).where(ChannelLink.chat_id == chat_id))
    link = result.scalar_one()
    if link.blogger_id != blogger.id:
        raise ChannelAlreadyClaimedError(chat_id)


async def publish(
    session: AsyncSession,
    blogger: Blogger,
    *,
    chat_id: int,
    inn: str | None,
    attested: bool,
    payment_link: str | None,
) -> tuple[str, str]:
    """Publish the blogger's subscription page (ONBD-04): link the channel
    (unique, Pitfall 2), generate/reuse the slug (Pattern 3), and store
    compliance/payment fields verbatim (D-06/D-07). MUST succeed even when
    inn/attested/payment_link are all empty (D-02/D-09) — the only failure
    mode is ChannelAlreadyClaimedError. Returns (page_url, slug)."""
    await _link_channel(session, blogger, chat_id)

    blogger.inn = inn or None
    blogger.self_employed_attested = bool(attested)
    blogger.payment_link = payment_link or None

    if blogger.slug is None:
        # Generated once, reused on every subsequent publish for this blogger
        # (Test B) — republishing must never mint a conflicting new link.
        blogger.slug = secrets.token_urlsafe(9)

    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)

    page_url = f"https://t.me/{settings.bot_username}?startapp={blogger.slug}"
    return page_url, blogger.slug
