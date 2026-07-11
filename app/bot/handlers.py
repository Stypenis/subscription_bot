"""my_chat_member event handlers — channel discovery (D-04/D-05).

Registered unconditionally at app startup (not scoped to any onboarding
state machine): this event stream is the *only* source of truth for "which
channels is this bot admin in" (01-RESEARCH.md Pattern 1). Gaps in listening
create permanent, unrecoverable-without-a-manual-recheck gaps in D-04's list
(Pitfall 1) — so this router must be live from the very first deploy.
"""
from aiogram import Router
from aiogram.filters.chat_member_updated import (
    ADMINISTRATOR,
    IS_NOT_MEMBER,
    KICKED,
    LEFT,
    MEMBER,
    ChatMemberUpdatedFilter,
)
from aiogram.types import ChatMemberUpdated

from app.db.session import async_session_maker
from app.services import channel_service

router = Router(name="channel_membership")


@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> ADMINISTRATOR)
)
async def bot_promoted(event: ChatMemberUpdated) -> None:
    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=event.chat.id,
            title=event.chat.title,
            added_by_user_id=event.from_user.id,
            status="administrator",
        )


@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=ADMINISTRATOR >> (LEFT | KICKED | MEMBER))
)
async def bot_demoted_or_removed(event: ChatMemberUpdated) -> None:
    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=event.chat.id,
            title=event.chat.title,
            added_by_user_id=event.from_user.id,
            status="left",
        )
