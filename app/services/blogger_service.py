"""Blogger onboarding-details persistence + channel name/photo caching.

fetch_and_cache_channel implements RESEARCH.md's "Fetching channel name +
photo bytes" example and Pitfall 3: the bot fetches bytes itself and stores
them (bytea, per CLAUDE.md's receipt-storage precedent) — this module never
constructs or returns a raw Telegram file-download URL (which embeds the bot
token) to any caller.
"""
from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger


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
