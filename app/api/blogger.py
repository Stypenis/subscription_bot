"""Blogger-facing Mini App API — channel discovery (ONBD-01, D-04/D-05),
onboarding-details + channel preview (ONBD-02/03/05, Plan 02), and publish
(ONBD-04, COMP-01 capture, Plan 03)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (
    ChannelPreviewOut,
    OnboardingDetailsIn,
    OnboardingDetailsOut,
    PublishIn,
    PublishOut,
)
from app.bot.bot import bot
from app.db.models import Blogger, BotChannelMembership
from app.db.session import get_session
from app.services import blogger_service

blogger_router = APIRouter(prefix="/api/blogger", tags=["blogger"])
media_router = APIRouter(tags=["media"])


@blogger_router.get("/channels")
async def list_channels(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> list[dict]:
    """Channels this Mini App user has added the bot as admin to.

    Upserts the Blogger row for this Telegram user on first sight — the
    skeleton's real DB write on the authenticated API path.
    """
    await blogger_service.get_or_create_blogger(session, auth.telegram_user_id)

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


@blogger_router.get("/channel-preview", response_model=ChannelPreviewOut)
async def channel_preview(
    chat_id: int,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> ChannelPreviewOut:
    """Auto-populated channel name/photo for the Screen 3 preview card
    (ONBD-05). Photo is fetched+cached server-side; the response never
    contains a raw Telegram file-download URL (Pitfall 3, T-02-01)."""
    blogger = await blogger_service.get_or_create_blogger(session, auth.telegram_user_id)
    title, photo_url = await blogger_service.fetch_and_cache_channel(
        session, bot, blogger, chat_id
    )
    return ChannelPreviewOut(title=title, photo_url=photo_url)


@blogger_router.post("/onboarding-details", response_model=OnboardingDetailsOut)
async def onboarding_details(
    payload: OnboardingDetailsIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> OnboardingDetailsOut:
    """Persist about text + price (ONBD-02/03), defaulting price to 500 the
    first time it's ever set for this blogger (T-02-02: server is source of
    truth, client limits are UX only)."""
    blogger = await blogger_service.get_or_create_blogger(session, auth.telegram_user_id)
    blogger = await blogger_service.save_onboarding_details(
        session, blogger, about=payload.about, price=payload.price
    )
    return OnboardingDetailsOut(about=blogger.about, price=blogger.price)


@blogger_router.post("/publish", response_model=PublishOut)
async def publish(
    payload: PublishIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> PublishOut:
    """Publish the blogger's subscription page (ONBD-04): links the channel
    with a DB-level uniqueness guard (Pitfall 2), captures compliance/payment
    fields without ever blocking on them (D-02/D-09), and returns a t.me
    deep link (D-08). Ownership (T-03-02) is inherent — get_current_blogger
    ties this request to the caller's own blogger row; there is no separate
    blogger-id request field to spoof."""
    blogger = await blogger_service.get_or_create_blogger(session, auth.telegram_user_id)
    try:
        page_url, slug = await blogger_service.publish(
            session,
            blogger,
            chat_id=payload.chat_id,
            inn=payload.inn,
            attested=payload.attested,
            payment_link=payload.payment_link,
        )
    except blogger_service.ChannelAlreadyClaimedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Этот канал уже подключён другим блогером. Если это ошибка, напишите в поддержку.",
        ) from exc
    return PublishOut(page_url=page_url, slug=slug)


@media_router.get("/media/channel/{chat_id}")
async def media_channel_photo(
    chat_id: int,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Serve the cached channel photo bytes (T-02-01) — only for the channel
    the authenticated blogger themselves is currently previewing/onboarding
    (T-02-03: access control), never a raw Telegram URL."""
    result = await session.execute(
        select(Blogger).where(
            Blogger.telegram_user_id == auth.telegram_user_id,
            Blogger.channel_chat_id == chat_id,
        )
    )
    blogger = result.scalar_one_or_none()
    if blogger is None or blogger.channel_photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")

    return Response(
        content=blogger.channel_photo,
        media_type=blogger.channel_photo_content_type or "application/octet-stream",
    )
