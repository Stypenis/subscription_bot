"""Channel membership tracking (RESEARCH.md Pattern 1) + defensive re-check (Pattern 2)."""
from aiogram import Bot
from aiogram.types import ChatMemberAdministrator, ChatMemberOwner
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import BotChannelMembership


async def upsert_membership(
    session: AsyncSession,
    *,
    chat_id: int,
    title: str | None,
    added_by_user_id: int,
    status: str,
) -> BotChannelMembership:
    """Idempotently record the bot's current membership status in one chat.

    Raw Telegram-state tracking only — no uniqueness assumption about which
    blogger "owns" this channel (that's enforced at the link step, Plan 03,
    per 01-RESEARCH.md Pitfall 2). Keyed on (chat_id, added_by_user_id) so
    repeated events for the same admin/chat pair update in place.
    """
    stmt = (
        insert(BotChannelMembership)
        .values(
            chat_id=chat_id,
            title=title,
            added_by_user_id=added_by_user_id,
            status=status,
        )
        .on_conflict_do_update(
            constraint="uq_bot_channel_memberships_chat_added_by",
            set_={"title": title, "status": status, "updated_at": func.now()},
        )
        .returning(BotChannelMembership)
    )
    result = await session.execute(stmt)
    await session.commit()
    return result.scalar_one()


async def is_still_admin(bot: Bot, chat_id: int) -> bool:
    """Defensive re-check (RESEARCH.md Pattern 2) — never trust a stored row blindly."""
    member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return isinstance(member, (ChatMemberAdministrator, ChatMemberOwner))
