"""Blogger-facing Mini App API — channel discovery (ONBD-01, D-04/D-05),
onboarding-details + channel preview (ONBD-02/03/05, Plan 02), and publish
(ONBD-04, COMP-01 capture, Plan 03)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (
    ChannelPreviewOut,
    ComplianceUpdateIn,
    OnboardingDetailsIn,
    OnboardingDetailsOut,
    PriceChangeIn,
    PublishIn,
    PublishOut,
    SettingsOut,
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
    contains a raw Telegram file-download URL (Pitfall 3, T-02-01).

    chat_id must be a channel this authenticated user is a tracked admin of
    (BotChannelMembership) — without this check any authenticated user could
    preview and cache an arbitrary channel's name/photo, including channels
    they have no relationship to (T-02-03 fix: the ownership boundary is the
    membership table, not merely a valid initData signature)."""
    membership_result = await session.execute(
        select(BotChannelMembership).where(
            BotChannelMembership.chat_id == chat_id,
            BotChannelMembership.added_by_user_id == auth.telegram_user_id,
            BotChannelMembership.status == "administrator",
        )
    )
    if membership_result.scalar_one_or_none() is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to preview this channel",
        )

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


async def _resolve_owned_blogger(
    session: AsyncSession, auth: AuthenticatedBlogger
) -> Blogger:
    """Shared ownership resolution for settings/price/compliance routes
    (Security Domain V4, Pitfall 4) -- turns blogger_service's resolution
    errors into the HTTP-layer 403/404."""
    try:
        return await blogger_service.resolve_own_blogger(
            session, auth.telegram_user_id, auth.start_param
        )
    except blogger_service.NoSuchBloggerError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Blogger not found"
        ) from exc
    except blogger_service.NotBloggerOwnerError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to act on this blogger",
        ) from exc


@blogger_router.get("/settings", response_model=SettingsOut)
async def get_settings(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Settings screen (Screen 5) payload: current price/about, compliance
    state, page URL, and the server-computed payments_ready gate (D-03)."""
    blogger = await _resolve_owned_blogger(session, auth)
    return SettingsOut(**blogger_service.get_settings(blogger))


@blogger_router.patch("/price", response_model=SettingsOut)
async def change_price(
    payload: PriceChangeIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Price-edit sub-screen (Screen 5a, PRICE-01). Updates ONLY
    Blogger.price -- PRICE-02 (no effect on already-paid periods) is
    guaranteed by the snapshot data model, not by this route."""
    blogger = await _resolve_owned_blogger(session, auth)
    blogger = await blogger_service.change_price(session, blogger, payload.price)
    return SettingsOut(**blogger_service.get_settings(blogger))


@blogger_router.patch("/compliance", response_model=SettingsOut)
async def update_compliance(
    payload: ComplianceUpdateIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Settings-screen compliance banner target: lets the blogger complete
    ИНН/attestation/payment-link after publish, so can_accept_payments
    (D-03) can flip to True."""
    blogger = await _resolve_owned_blogger(session, auth)
    blogger = await blogger_service.update_compliance(
        session,
        blogger,
        inn=payload.inn,
        attested=payload.attested,
        payment_link=payload.payment_link,
    )
    return SettingsOut(**blogger_service.get_settings(blogger))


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
