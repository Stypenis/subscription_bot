"""Blogger-facing Mini App API — channel discovery (ONBD-01, D-04/D-05)."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.db.models import Blogger, BotChannelMembership
from app.db.session import get_session

blogger_router = APIRouter(prefix="/api/blogger", tags=["blogger"])


@blogger_router.get("/channels")
async def list_channels(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Channels this Mini App user has added the bot as admin to.

    Upserts the Blogger row for this Telegram user on first sight — the
    skeleton's real DB write on the authenticated API path.
    """
    await session.execute(
        insert(Blogger)
        .values(telegram_user_id=auth.telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_bloggers_telegram_user_id")
    )
    await session.commit()

    result = await session.execute(
        select(BotChannelMembership).where(
            BotChannelMembership.added_by_user_id == auth.telegram_user_id,
            BotChannelMembership.status == "administrator",
        )
    )
    memberships = result.scalars().all()

    return [
        {"chat_id": m.chat_id, "title": m.title, "status": m.status}
        for m in memberships
    ]
