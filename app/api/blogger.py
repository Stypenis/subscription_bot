"""Blogger-facing Mini App API — channel discovery (ONBD-01, D-04/D-05),
onboarding-details + channel preview (ONBD-02/03/05, Plan 02), publish
(ONBD-04, COMP-01 capture, Plan 03), and the operations dashboard
(DASH-01..04, D-01, Phase 4 Plan 01)."""
import asyncio
from datetime import datetime, timezone

from aiogram.exceptions import (
    TelegramAPIError,
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNotFound,
)
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (
    BloggerSupportMessageIn,
    BotSetupArmOut,
    BotSetupStatusOut,
    ChannelPreviewOut,
    ComplianceUpdateIn,
    DashboardListItemOut,
    DashboardOut,
    OnboardingDetailsIn,
    OnboardingDetailsOut,
    PriceChangeIn,
    PublishIn,
    PublishOut,
    SettingsOut,
    SubscriberRowOut,
    SubscribersOut,
    SupportMessageOut,
)
from app.bot.bot import bot
from app.config import settings
from app.db.models import Blogger, BotChannelMembership
from app.db.session import get_session
from app.services import (
    blogger_service,
    channel_service,
    dashboard_service,
    subscribers_service,
    support_service,
)
from app.services import blogger_bot as blogger_bot_service

blogger_router = APIRouter(prefix="/api/blogger", tags=["blogger"])
media_router = APIRouter(tags=["media"])

_BOT_SETUP_WAITING_MESSAGE = (
    "Откройте чат с этим ботом и отправьте туда токен из BotFather. "
    "Мы продолжим автоматически, как только получим его."
)

_COMPLIANCE_INCOMPLETE_DM_MESSAGE = (
    "Ваша страница опубликована ✅ Но подписчики пока не смогут оплатить "
    "подписку: не заполнены данные самозанятости (ИНН и подтверждение) "
    "и/или не указана ссылка на оплату. "
    "Откройте Настройки в приложении и завершите этот шаг — после этого "
    "приём оплат включится автоматически."
)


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
    # Quick task 260803-ng7 (T-ng7-01): resolved AFTER the membership
    # ownership check above, never before -- that check is the
    # authorization boundary, not this bot resolution. Under the reordered
    # onboarding, Portal is never a member of the channel at all, so this
    # must be the blogger's OWN bot (D-01: no fallback-to-platform-bot
    # branch -- an active BloggerBot row is assumed to exist by now).
    blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
    title, photo_url = await blogger_service.fetch_and_cache_channel(
        session, blogger_bot_instance, blogger, chat_id
    )
    return ChannelPreviewOut(
        title=title,
        photo_url=photo_url,
        photo_data_uri=blogger_service._photo_data_uri(blogger),
    )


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
            recipient_full_name=payload.recipient_full_name,
        )
    except blogger_service.ChannelAlreadyClaimedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Этот канал уже подключён другим блогером. Если это ошибка, напишите в поддержку.",
        ) from exc

    if not blogger_service.can_accept_payments(blogger):
        # Non-blocking proactive DM (T-lmk-01): the publish is already
        # committed, so a Telegram-side send failure must never turn this
        # into an HTTP error for the caller.
        # Quick task 260803-ng7: deliberately left on the PLATFORM bot --
        # this is a control-panel-bot DM to the blogger, not a channel
        # operation. Do not repoint this to the blogger's own bot.
        try:
            await bot.send_message(
                auth.telegram_user_id, _COMPLIANCE_INCOMPLETE_DM_MESSAGE
            )
        except TelegramAPIError:
            pass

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


async def _live_bot_is_admin(session: AsyncSession, blogger: Blogger) -> bool:
    """Fail-safe live re-check of bot-admin status for the Settings screen
    (Quick Task 260715-lgf, T-lgf-01/T-lgf-03; refined 260716-rgz; repointed
    at the blogger's OWN bot 260803-ng7 -- under the reordered onboarding
    Portal is never a member of the channel, so the platform bot singleton
    can no longer answer this). Two buckets:

    - Definitive: TelegramForbiddenError / TelegramNotFound /
      TelegramBadRequest from is_still_admin's single well-formed
      get_chat_member(chat_id, bot.id) call mean Telegram is authoritatively
      reporting it cannot resolve the bot's own membership in this chat
      (kicked/removed/not a member) -- not a false alarm, so return False
      and let the #channel-admin-banner show.
    - Transient/ambiguous: asyncio.wait_for's own TimeoutError,
      TelegramNetworkError, TelegramServerError (5xx), TelegramRetryAfter
      (flood), a get_blogger_bot resolution failure, and anything else
      unexpected must never stall, 500, or fabricate a false "bot removed"
      warning -- these fail safe to True. A resolution failure landing in
      this broad bucket is the correct fail-safe here: it suppresses a
      false "bot removed" banner rather than fabricating one.
    """
    try:
        blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
        return await asyncio.wait_for(
            channel_service.is_still_admin(blogger_bot_instance, blogger.channel_chat_id),
            timeout=3.0,
        )
    except (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest):
        return False
    except Exception:
        return True


async def _refresh_channel_cache(
    session: AsyncSession, blogger: Blogger, chat_id: int
) -> None:
    """Fail-safe wrapper around blogger_service.refresh_channel_cache for the
    Settings screen (Quick Task 260716-r7d, T-r7d-01). A slow/failing/timing-
    out Telegram call must never stall or 500 the settings endpoint -- on
    timeout/error we silently keep serving the existing cached title/photo
    (fall back to cache), mirroring _live_bot_is_admin's shape exactly.

    Quick Task 260803-5eg: timeout widened from 3.0 to 6.0 seconds -- the
    wrapped call may now also upload a changed photo to Telegram via
    sync_profile_photo in the same window. The wrapper is already fail-safe
    (falls back to cache on timeout), so the widened budget only affects the
    rare pass where the photo actually changed; nothing else about this
    wrapper's bare-except fall-back-to-cache behavior changes.

    Quick Task 260803-ng7: repointed at the blogger's OWN bot -- Portal is no
    longer a member of the channel under the reordered onboarding. A
    get_blogger_bot resolution failure is just another swallowed error here,
    already the documented contract (falls back to the cached title/photo)."""
    try:
        blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
        await asyncio.wait_for(
            blogger_service.refresh_channel_cache(session, blogger_bot_instance, blogger, chat_id),
            timeout=6.0,
        )
    except Exception:
        pass


async def _live_bot_is_admin_of_any_promoted_channel(
    session: AsyncSession, blogger: Blogger, telegram_user_id: int
) -> bool:
    """Onboarding-phase sibling of _live_bot_is_channel_admin (Quick Task
    260803-ng7): answers "is this blogger's own bot a live administrator of
    ANY channel this Telegram user promoted it in?" -- used only while no
    channel is linked yet (blogger.channel_chat_id is NULL), where
    _live_bot_is_channel_admin has nothing to check. This is what unblocks
    Шаг 3 during onboarding under the new bot-before-channel order.

    IMPORTANT -- error polarity here is INVERTED relative to
    _live_bot_is_admin / _live_bot_is_channel_admin: this value gates the
    Шаг 3 onboarding advance, so a spurious True would walk the blogger past
    a step they have not actually completed, whereas a spurious False only
    costs one more 2.5-second poll (the Screen C UI already polls on a
    timer). Every branch below therefore fails CLOSED (False) -- the
    opposite of those two helpers' fail-OPEN (True) discipline.

    The live is_still_admin call per candidate row -- not the mere
    existence of a BotChannelMembership row -- is what prevents a stale
    Portal-era membership from satisfying this gate: upsert_membership's
    uniqueness key is (chat_id, added_by_user_id), with no notion of which
    bot was promoted, so a row alone cannot prove the blogger's OWN bot is
    currently an admin of that channel.
    """
    result = await session.execute(
        select(BotChannelMembership).where(
            BotChannelMembership.added_by_user_id == telegram_user_id,
            BotChannelMembership.status == "administrator",
        )
    )
    candidates = result.scalars().all()
    if not candidates:
        # Cheap path: zero candidate rows means there is nothing to check --
        # no Bot resolution, no Telegram call at all.
        return False

    try:
        blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
    except Exception:
        return False

    for candidate in candidates:
        try:
            is_admin = await asyncio.wait_for(
                channel_service.is_still_admin(blogger_bot_instance, candidate.chat_id),
                timeout=3.0,
            )
        except Exception:
            # Swallow this candidate's failure and try the next one -- a
            # single bad/stale row must not sink the whole check.
            continue
        if is_admin:
            return True
    return False


@blogger_router.post("/bot-setup/arm", response_model=BotSetupArmOut)
async def arm_bot_setup(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> BotSetupArmOut:
    """Screen A CTA ("Готово, я скопировал токен", Phase 5 Plan 03, D-04):
    arms the short-TTL awaiting-token flag that gates
    app/bot/handlers.py::_blogger_awaiting_bot_token. Resolves ownership
    FIRST (Security V4) -- never a client-supplied blogger id."""
    blogger = await _resolve_owned_blogger(session, auth)
    blogger.bot_setup_started_at = datetime.now(timezone.utc)
    session.add(blogger)
    await session.commit()

    # Quick task 260804-psh: proactive DM telling the blogger where to paste
    # the BotFather token, deliberately on the PLATFORM bot (this is a
    # control-panel DM to the blogger, mirroring the existing 260803-ng7
    # note on the publish() DM above) -- at this point in onboarding the
    # blogger has no bot of their own yet, so no other bot could deliver it.
    # The arm is already committed, so a Telegram-side send failure must
    # never turn this into an HTTP error for the caller.
    try:
        sent = await bot.send_message(auth.telegram_user_id, _BOT_SETUP_WAITING_MESSAGE)
    except TelegramAPIError:
        sent = None

    if sent is not None:
        blogger.bot_setup_wait_message_id = sent.message_id
        session.add(blogger)
        await session.commit()

    return BotSetupArmOut(armed=True)


async def _live_bot_is_channel_admin(session: AsyncSession, blogger: Blogger) -> bool:
    """Fail-safe live re-check for the bot-setup-status poll (Screens C/D),
    mirroring _live_bot_is_admin's exact bucket shape but pointed at the
    blogger's OWN resolved Bot (get_blogger_bot) rather than the platform
    bot. Only called once status == "active" and a channel is linked --
    otherwise there is no usable bot/channel pair to check yet."""
    try:
        blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
        return await asyncio.wait_for(
            channel_service.is_still_admin(blogger_bot_instance, blogger.channel_chat_id),
            timeout=3.0,
        )
    except (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest):
        return False
    except Exception:
        return True


@blogger_router.get("/bot-setup-status", response_model=BotSetupStatusOut)
async def get_bot_setup_status(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> BotSetupStatusOut:
    """Mini App Screens B/C/D poll target (Phase 5 Plan 03). Resolves
    ownership FIRST (Security V4) -- never a client-supplied blogger id.
    Does not make a live Telegram call unless status is already "active" --
    no usable bot to check otherwise. Quick task 260803-ng7: once "active",
    branches on whether a channel is linked yet -- the existing
    channel-linked check when it is, the new no-channel-linked
    any-promoted-channel check when it isn't (this is what unblocks Шаг 3
    under the reordered bot-before-channel onboarding)."""
    blogger = await _resolve_owned_blogger(session, auth)
    row = await blogger_bot_service.get_row(session, blogger.id)
    status_value = row.status if row is not None else "none"
    bot_username = row.bot_username if row is not None else None

    bot_is_channel_admin = False
    if status_value == "active":
        if blogger.channel_chat_id is not None:
            bot_is_channel_admin = await _live_bot_is_channel_admin(session, blogger)
        else:
            bot_is_channel_admin = await _live_bot_is_admin_of_any_promoted_channel(
                session, blogger, auth.telegram_user_id
            )

    # Quick task 260804-psh: mirrors the get_settings route-layer injection
    # of the platform's own username (Quick task 260803-9td) -- unconditional
    # since there is no blogger state under which the platform's own
    # username is unknown.
    return BotSetupStatusOut(
        status=status_value,
        bot_username=bot_username,
        bot_is_channel_admin=bot_is_channel_admin,
        platform_bot_username=settings.bot_username,
    )


@blogger_router.get("/settings", response_model=SettingsOut)
async def get_settings(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Settings screen (Screen 5) payload: current price/about, compliance
    state, page URL, the server-computed payments_ready gate (D-03), a live
    fail-safe refresh of the cached channel title/photo (Quick Task
    260716-r7d) when a channel is linked, and a live, fail-safe bot-admin-
    status re-check (Quick Task 260715-lgf) run only here (not on Dashboard)
    when a channel is linked."""
    blogger = await _resolve_owned_blogger(session, auth)
    if blogger.channel_chat_id is not None:
        await _refresh_channel_cache(session, blogger, blogger.channel_chat_id)
    payload = await blogger_service.get_settings(session, blogger)
    if blogger.channel_chat_id is not None:
        payload["channel_bot_is_admin"] = await _live_bot_is_admin(session, blogger)
    # Quick task 260803-9td: inject the PLATFORM bot's own username (global
    # static config, not per-blogger data) here at the route layer rather
    # than in blogger_service.get_settings(), whose dict feeds four other
    # endpoints (PATCH /price, PATCH /compliance, etc.) that must not gain
    # this key. Unconditional -- there is no blogger state under which the
    # platform's own username is unknown.
    payload["platform_bot_username"] = settings.bot_username
    return SettingsOut(**payload)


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
    return SettingsOut(**await blogger_service.get_settings(session, blogger))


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
        recipient_full_name=payload.recipient_full_name,
    )
    return SettingsOut(**await blogger_service.get_settings(session, blogger))


@blogger_router.post("/background", response_model=SettingsOut)
async def upload_background(
    request: Request,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Quick task 260722-6z0: upload/replace the public offer page's custom
    background image. Ownership resolved FIRST via _resolve_owned_blogger
    (T-6z0-02, IDOR-safe -- mirrors change_price/update_compliance). Reads
    the raw request body -- deliberately NOT python-multipart/UploadFile
    (not a dependency of this project) -- mirroring media_channel_photo's
    raw-bytes handling on the serve side."""
    blogger = await _resolve_owned_blogger(session, auth)
    file_bytes = await request.body()
    content_type = request.headers.get("content-type")
    try:
        blogger = await blogger_service.set_background(
            session, blogger, file_bytes=file_bytes, content_type=content_type
        )
    except blogger_service.InvalidBackgroundImageError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    return SettingsOut(**await blogger_service.get_settings(session, blogger))


@blogger_router.delete("/background", response_model=SettingsOut)
async def remove_background(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    """Quick task 260722-6z0: remove the custom background, reverting the
    offer page to the default background."""
    blogger = await _resolve_owned_blogger(session, auth)
    blogger = await blogger_service.clear_background(session, blogger)
    return SettingsOut(**await blogger_service.get_settings(session, blogger))


@blogger_router.get("/dashboard", response_model=DashboardOut)
async def get_dashboard(
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> DashboardOut:
    """Blogger operations dashboard (DASH-01..04, D-01, Phase 4 Plan 01):
    revenue from confirmed payments, period-scoped joined/left lists, and a
    forward-looking expiring-soon list. Resolves ownership via
    _resolve_owned_blogger FIRST (DASH-04) -- this is the ONLY place
    ownership is checked; dashboard_service never sees a client-supplied
    blogger id, only the optional period_start/period_end query params
    (D-01's month-switcher/custom-range selection).

    WR-03: period_start/period_end must be both-or-neither -- a partial
    pair is rejected with 422 rather than silently falling back to the
    current calendar month, which would otherwise look like "the requested
    range had no data" to the caller."""
    if (period_start is None) != (period_end is None):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="period_start and period_end must both be provided, or both omitted",
        )
    blogger = await _resolve_owned_blogger(session, auth)
    summary = await dashboard_service.get_dashboard(
        session, blogger, period_start, period_end
    )
    return DashboardOut(
        revenue=summary.revenue,
        confirmed_count=summary.confirmed_count,
        period_start=summary.period_start,
        period_end=summary.period_end,
        joined=[
            DashboardListItemOut(name=item.name, date=item.date, reason=item.reason)
            for item in summary.joined
        ],
        left=[
            DashboardListItemOut(name=item.name, date=item.date, reason=item.reason)
            for item in summary.left
        ],
        expiring_soon=[
            DashboardListItemOut(name=item.name, date=item.date, reason=item.reason)
            for item in summary.expiring_soon
        ],
    )


@blogger_router.get("/subscribers", response_model=SubscribersOut)
async def get_subscribers(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscribersOut:
    """"Подписчики" screen (NJ1-SUBSCRIBERS-SCREEN, Quick Task 260719-nj1) --
    a NEW screen separate from the operations Dashboard. Resolves ownership
    via _resolve_owned_blogger FIRST (T-nj1-01, mirrors get_dashboard's
    IDOR-safe shape), then returns only the resolved blogger's own
    currently-active subscribers. An empty list is the normal shape for a
    blogger with no active subscribers, not an error."""
    blogger = await _resolve_owned_blogger(session, auth)
    rows = await subscribers_service.list_active_subscribers(session, blogger)
    return SubscribersOut(
        subscribers=[
            SubscriberRowOut(
                subscriber_id=row.subscriber_id,
                first_name=row.first_name,
                last_name=row.last_name,
                username=row.username,
                joined_at=row.joined_at,
            )
            for row in rows
        ]
    )


@blogger_router.post("/support", response_model=SupportMessageOut)
async def post_blogger_support_message(
    payload: BloggerSupportMessageIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SupportMessageOut:
    """Quick task 260721-kxc: one-way blogger -> platform-admin support
    message from the Settings screen's new "Написать в поддержку" row.
    Unlike the subscriber /support endpoint this takes no blogger_slug
    (the caller IS the blogger, resolved via auth.telegram_user_id inside
    support_service.submit_blogger_support_message) and has no rate limit
    (admin-directed, low volume).

    Quick task 260803-ng7: deliberately left on the PLATFORM bot -- this is
    a blogger-to-platform-admin control-panel message, not a channel
    operation. Do not repoint this to the blogger's own bot."""
    try:
        await support_service.submit_blogger_support_message(
            session,
            bot,
            blogger_telegram_id=auth.telegram_user_id,
            message_text=payload.message_text,
            username=auth.username,
        )
    except support_service.NoTargetBloggerError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Blogger not found"
        ) from exc
    return SupportMessageOut(sent=True)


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


@media_router.get("/media/background/{slug}")
async def media_background(
    slug: str,
    session: AsyncSession = Depends(get_session),
) -> Response:
    """Quick task 260722-6z0: serve the stored page-background bytes,
    PUBLICLY -- the offer page is already public-by-slug and a background
    image is non-sensitive page decoration; a CSS url() fetch cannot carry
    the X-Telegram-Init-Data header, so this endpoint MUST be unauthenticated
    (T-6z0-03, accepted disposition). 404 when the slug doesn't resolve or
    the blogger has no background set."""
    result = await session.execute(select(Blogger).where(Blogger.slug == slug))
    blogger = result.scalar_one_or_none()
    if blogger is None or blogger.background_image is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Background not found")

    return Response(
        content=blogger.background_image,
        media_type=blogger.background_image_content_type or "application/octet-stream",
    )
