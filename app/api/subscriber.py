"""Subscriber-facing Mini App API — offer gate + payment-info (OFFER-01,
OFFER-02, PAY-01, Plan 01).

Every route depends on get_current_blogger (T-02-01-01: identity-agnostic,
reused as-is for subscriber initData auth -- never a parallel HMAC check)
and resolves the target Blogger by slug server-side. The offer-acceptance
and payment-eligibility gates are enforced here, not merely reflected in the
UI (T-02-01-02): payment-info re-checks offer_accepted_at itself, and never
trusts a client-side "accepted" flag.
"""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (
    AutoRenewIn,
    CabinetOut,
    CabinetSubscriptionOut,
    InviteLinkOut,
    OfferStatusOut,
    PaymentInfoOut,
    SubscriberStateOut,
    SubscriptionDetailOut,
    SupportMessageIn,
    SupportMessageOut,
)
from app.bot.bot import bot
from app.db.models import Blogger
from app.db.session import get_session
from app.services import blogger_service, subscriber_service, subscription_service, support_service
from app.services import blogger_bot as blogger_bot_service
from app.services.blogger_service import _photo_data_uri

subscriber_router = APIRouter(prefix="/api/subscriber", tags=["subscriber"])
logger = logging.getLogger(__name__)


async def _resolve_blogger_by_slug(session: AsyncSession, blogger_slug: str) -> Blogger:
    """Resolve the target Blogger for a subscriber-facing route (T-02-01-04).

    Unlike blogger.py's _resolve_owned_blogger, a subscriber is never the
    owner -- there is no ownership check here, only slug -> row resolution.
    Unknown slug -> 404; no owner data is ever mutated by a subscriber route.
    """
    result = await session.execute(select(Blogger).where(Blogger.slug == blogger_slug))
    blogger = result.scalar_one_or_none()
    if blogger is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blogger not found")
    return blogger


@subscriber_router.get("/state", response_model=SubscriberStateOut)
async def get_state(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscriberStateOut:
    """Server-driven screen routing (OFFER-01/02): resolves the target
    blogger, ensures the caller's own Subscriber row exists, and returns
    which screen the Mini App must show. The client never decides this
    itself."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    state = await subscriber_service.get_subscriber_state(session, subscriber, blogger)
    return SubscriberStateOut(
        screen=state.screen,
        status=state.status,
        invite_link=state.invite_link,
        channel_title=blogger.channel_title,
        channel_photo_data_uri=_photo_data_uri(blogger),
        about=blogger.about,
        # Quick task 260722-6z0: URL only (never base64) -- the browser
        # fetches the bytes itself via a CSS background-image url().
        background_url=(
            f"/media/background/{blogger.slug}"
            if blogger.background_image and blogger.slug
            else None
        ),
    )


@subscriber_router.post("/accept-offer", response_model=OfferStatusOut)
async def accept_offer(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> OfferStatusOut:
    """OFFER-01/02: record acceptance once. Idempotent -- calling this again
    after acceptance is a no-op and never re-prompts the subscriber."""
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    await subscriber_service.accept_offer(session, subscriber)
    return OfferStatusOut(accepted=True)


@subscriber_router.get("/payment-info", response_model=PaymentInfoOut)
async def payment_info(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> PaymentInfoOut:
    """PAY-01: payment link + price, gated server-side on offer acceptance
    (403 if unset -- OFFER-01 enforced here, not just in the UI) and on
    blogger_service.can_accept_payments -- the SAME compliance gate Phase 1
    built (T-02-01-03: payment_link is None whenever eligible is False, so a
    non-compliant blogger's real payment link is never leaked)."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    if subscriber.offer_accepted_at is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Offer not yet accepted"
        )

    # Plan 02 deviation (Rule 2): remember which blogger this subscriber is
    # about to pay -- the receipt-intake bot handler needs this to resolve a
    # bare chat-message receipt (see Subscriber.active_blogger_id docstring).
    await subscriber_service.set_active_blogger(session, subscriber, blogger.id)

    eligible = blogger_service.can_accept_payments(blogger)
    return PaymentInfoOut(
        price=blogger.price or 0,
        payment_link=blogger.payment_link if eligible else None,
        eligible=eligible,
    )


@subscriber_router.post("/invite-link", response_model=InviteLinkOut)
async def get_invite_link(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> InviteLinkOut:
    """Mints a fresh single-use invite link on demand for the CALLER'S OWN
    active subscription only -- IDOR-safe by construction, since the
    subscriber is resolved solely from the authenticated initData
    (auth.telegram_user_id), never from a request body/query param. Closes
    the 02-UAT.md gap: "A confirmed subscriber tapping 'Перейти в канал' on
    the Mini App status screen can actually get into the channel"."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    # D-02/D-10: this mint must run on the blogger's OWN bot -- the account
    # Telegram actually recognises as channel admin under white-label
    # (D-03) -- never the platform bot. Unlike subscription_service's sweep
    # skip-and-continue pattern, there is no "next blogger" to fall through
    # to on a single subscriber's request, and unlike
    # _live_bot_is_channel_admin (a status poll that can safely return a
    # bool fallback), this route has no correct value to return -- so an
    # unresolvable bot fails loudly with 503, never a silent platform-bot
    # fallback (which would reintroduce this exact bug) and never a 500.
    try:
        blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
    except (
        blogger_bot_service.BloggerBotNotConfiguredError,
        blogger_bot_service.CorruptTokenError,
    ) as exc:
        logger.warning(
            "get_invite_link: blogger %s bot not resolvable (%s)", blogger.id, exc
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Blogger bot unavailable",
        ) from exc
    try:
        result = await subscriber_service.mint_invite_link(session, blogger_bot, subscriber, blogger)
    except (
        subscriber_service.NoActiveSubscriptionError,
        subscriber_service.NoLinkedChannelError,
    ) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No active subscription"
        ) from exc
    return InviteLinkOut(invite_link=result.invite_link, already_member=result.already_member)


@subscriber_router.get("/cabinet", response_model=CabinetOut)
async def get_cabinet(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> CabinetOut:
    """CAB-01 cross-blogger "Мои подписки" cabinet (D-04). Deliberately takes
    NO blogger_slug and NO subscriber/subscription id -- the caller's own
    Subscriber row is resolved solely from auth.telegram_user_id (validated
    initData), then subscription_service.get_cabinet_subscriptions() is
    queried by subscriber_id ALONE. Enumeration of another subscriber's
    subscriptions is structurally impossible (T-03-01-01), mirroring the
    Phase 2 mint_invite_link IDOR fix. An empty list is CAB-05's normal
    shape, not an error."""
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    rows = await subscription_service.get_cabinet_subscriptions(session, subscriber)
    return CabinetOut(
        subscriptions=[
            CabinetSubscriptionOut(
                blogger_slug=row.blogger_slug,
                blogger_name=row.blogger_name,
                state=row.state,
                expires_at=row.expires_at,
                auto_renew=row.auto_renew,
            )
            for row in rows
        ]
    )


def _subscription_detail_out(
    detail: subscription_service.SubscriptionDetail,
) -> SubscriptionDetailOut:
    return SubscriptionDetailOut(
        blogger_slug=detail.blogger_slug,
        blogger_name=detail.blogger_name,
        state=detail.state,
        expires_at=detail.expires_at,
        auto_renew=detail.auto_renew,
        price=detail.price,
        hours_left=detail.hours_left,
    )


@subscriber_router.get("/subscription/{blogger_slug}", response_model=SubscriptionDetailOut)
async def get_subscription(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscriptionDetailOut:
    """CAB-01 detail (Screen B): resolves the caller's own Subscription for
    this (subscriber, blogger) pair -- never a client-supplied subscription
    id (T-03-02-02). A blogger slug the caller has no subscription under is
    a 404, indistinguishable from a non-owned one."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    try:
        detail = await subscription_service.get_subscription_detail(
            session, subscriber, blogger
        )
    except subscription_service.NoSubscriptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No subscription"
        ) from exc
    return _subscription_detail_out(detail)


@subscriber_router.patch(
    "/subscription/{blogger_slug}/auto-renew", response_model=SubscriptionDetailOut
)
async def patch_auto_renew(
    blogger_slug: str,
    body: AutoRenewIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscriptionDetailOut:
    """CAB-04: flips auto_renew on the CALLER'S OWN subscription only --
    ownership is resolved and VERIFIED via get_owned_subscription before any
    mutation is attempted (T-03-02-01, IDOR-safe)."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    try:
        subscription = await subscription_service.get_owned_subscription(
            session, subscriber, blogger
        )
    except subscription_service.NoSubscriptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No subscription"
        ) from exc
    await subscription_service.set_auto_renew(session, subscription, body.auto_renew)
    detail = await subscription_service.get_subscription_detail(session, subscriber, blogger)
    return _subscription_detail_out(detail)


@subscriber_router.post("/subscription/{blogger_slug}/cancel", response_model=SubscriptionDetailOut)
async def post_cancel_subscription(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscriptionDetailOut:
    """CAB-03: turns auto_renew off on the CALLER'S OWN subscription only --
    access continues to period end, nothing else changes (T-03-02-01,
    IDOR-safe -- same ownership gate as patch_auto_renew)."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(
        session,
        auth.telegram_user_id,
        first_name=auth.first_name,
        last_name=auth.last_name,
        username=auth.username,
    )
    try:
        subscription = await subscription_service.get_owned_subscription(
            session, subscriber, blogger
        )
    except subscription_service.NoSubscriptionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No subscription"
        ) from exc
    await subscription_service.cancel_subscription(session, subscription)
    detail = await subscription_service.get_subscription_detail(session, subscriber, blogger)
    return _subscription_detail_out(detail)


@subscriber_router.post("/support", response_model=SupportMessageOut)
async def post_support_message(
    blogger_slug: str,
    body: SupportMessageIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SupportMessageOut:
    """SUPP-01/SUPP-02 (D-04/D-05): forwards one subscriber support message
    to the blogger's own bot chat, rate-limited to one new message per 10
    minutes -- both the 500-char cap (SupportMessageIn) and the rate limit
    are enforced server-side (support_service.submit_support_message), so a
    direct API call cannot bypass either.

    Forwards via the blogger's OWN bot once they've provisioned an active
    white-label bot, falling back to the platform bot otherwise -- mirrors
    resolve_page_bot_username's D-02 fallback rule (blogger_service.py),
    not get_invite_link's hard 503 above. A text forward has no channel-
    admin requirement to enforce, unlike minting an invite link, so a
    blogger who hasn't adopted white-label yet must still be reachable."""
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    try:
        target_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)
    except (
        blogger_bot_service.BloggerBotNotConfiguredError,
        blogger_bot_service.CorruptTokenError,
    ):
        target_bot = bot
    try:
        await support_service.submit_support_message(
            session,
            target_bot,
            telegram_user_id=auth.telegram_user_id,
            blogger_slug=blogger_slug,
            message_text=body.message_text,
        )
    except support_service.NoTargetBloggerError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Blogger not found"
        ) from exc
    except support_service.SupportRateLimitedError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=support_service.RATE_LIMIT_MESSAGE_TEMPLATE.format(
                minutes=exc.minutes_remaining
            ),
        ) from exc
    return SupportMessageOut(sent=True)
