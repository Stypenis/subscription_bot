"""Subscriber-facing Mini App API — offer gate + payment-info (OFFER-01,
OFFER-02, PAY-01, Plan 01).

Every route depends on get_current_blogger (T-02-01-01: identity-agnostic,
reused as-is for subscriber initData auth -- never a parallel HMAC check)
and resolves the target Blogger by slug server-side. The offer-acceptance
and payment-eligibility gates are enforced here, not merely reflected in the
UI (T-02-01-02): payment-info re-checks offer_accepted_at itself, and never
trusts a client-side "accepted" flag.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (
    CabinetOut,
    CabinetSubscriptionOut,
    InviteLinkOut,
    OfferStatusOut,
    PaymentInfoOut,
    SubscriberStateOut,
)
from app.bot.bot import bot
from app.db.models import Blogger
from app.db.session import get_session
from app.services import blogger_service, subscriber_service, subscription_service

subscriber_router = APIRouter(prefix="/api/subscriber", tags=["subscriber"])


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
        session, auth.telegram_user_id
    )
    state = await subscriber_service.get_subscriber_state(session, subscriber, blogger)
    return SubscriberStateOut(
        screen=state.screen, status=state.status, invite_link=state.invite_link
    )


@subscriber_router.post("/accept-offer", response_model=OfferStatusOut)
async def accept_offer(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> OfferStatusOut:
    """OFFER-01/02: record acceptance once. Idempotent -- calling this again
    after acceptance is a no-op and never re-prompts the subscriber."""
    subscriber = await subscriber_service.get_or_create_subscriber(
        session, auth.telegram_user_id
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
        session, auth.telegram_user_id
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
        session, auth.telegram_user_id
    )
    try:
        result = await subscriber_service.mint_invite_link(session, bot, subscriber, blogger)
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
        session, auth.telegram_user_id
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
