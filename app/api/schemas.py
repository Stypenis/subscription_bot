"""Pydantic v2 request/response DTOs for the onboarding-details step (Plan 02).

Server-side validation is the source of truth (ASVS V5, T-02-02) — client-side
limits in frontend/app.js are UX only and must mirror these bounds, not
replace them.
"""
from datetime import datetime

from pydantic import BaseModel, Field


class OnboardingDetailsIn(BaseModel):
    """POST /api/blogger/onboarding-details body.

    Both fields are optional so Screen 2 (about) and Screen 3 (price) can each
    submit independently; the service layer applies the 500 default only when
    price has never been set (see blogger_service.save_onboarding_details).
    """

    about: str | None = Field(default=None, max_length=300)
    price: float | None = Field(default=None, gt=0)


class OnboardingDetailsOut(BaseModel):
    about: str | None
    price: int


class ChannelPreviewOut(BaseModel):
    """GET /api/blogger/channel-preview response — token-safe (Pitfall 3):
    photo_url is always an app-controlled /media path, never a raw Telegram
    file-download URL. photo_data_uri embeds the photo bytes directly
    (base64 data: URI) so the frontend can paint it without a second
    round-trip to photo_url -- that extra fetch was the visible gap between
    the row appearing and the photo showing (confirmed live/frustrating to
    the user across many sessions). photo_url is kept for any caller that
    still wants the separate endpoint; frontend now prefers photo_data_uri."""

    title: str
    photo_url: str | None
    photo_data_uri: str | None = None


class PublishIn(BaseModel):
    """POST /api/blogger/publish body (Plan 03).

    inn/attested/payment_link are all optional and deliberately unconstrained
    at the schema level (no length/format validators) — D-02/D-09 requires
    that publishing is NEVER blocked, including by a malformed ИНН or payment
    link. The format-only ИНН check (D-01) is a soft warning applied in
    blogger_service.validate_inn, not a request-validation gate.
    """

    chat_id: int
    inn: str | None = Field(default=None)
    attested: bool = False
    payment_link: str | None = Field(default=None)
    # 260721-md0: same deliberately unconstrained shape as inn/payment_link
    # above -- publishing is NEVER blocked, including by an empty/free-text
    # recipient_full_name.
    recipient_full_name: str | None = Field(default=None)


class PublishOut(BaseModel):
    page_url: str
    slug: str


class PriceChangeIn(BaseModel):
    """PATCH /api/blogger/price body (Plan 04, PRICE-01).

    A positive number is the only server-side constraint (ASVS V5, T-04-04);
    changing price touches ONLY Blogger.price -- PRICE-02 (no effect on
    already-paid periods) is guaranteed by the snapshot data model, not by
    this schema.
    """

    price: float = Field(gt=0)


class ComplianceUpdateIn(BaseModel):
    """PATCH /api/blogger/compliance body (Plan 04).

    Mirrors PublishIn's deliberately unconstrained inn/attested/payment_link
    shape -- these fields never block anything (D-02/D-09); the payment gate
    is decided separately by blogger_service.can_accept_payments.
    """

    inn: str | None = Field(default=None)
    attested: bool = False
    payment_link: str | None = Field(default=None)
    # 260721-md0: mirrors PublishIn's shape -- never blocking.
    recipient_full_name: str | None = Field(default=None)


class SettingsOut(BaseModel):
    """GET/PATCH /api/blogger/{settings,price,compliance} response (Plan 04).

    payments_ready is derived from blogger_service.can_accept_payments --
    the single server-side source of truth for COMP-01/D-03. The client
    receives only this boolean, never the raw compliance fields as an
    authority it could compute its own answer from.

    channel_bot_is_admin is a Settings-only live re-check (Quick Task
    260715-lgf) of whether the bot is still admin of the linked channel --
    it defaults to True so PATCH /price and PATCH /compliance, which build
    this response from blogger_service.get_settings()'s dict (which does NOT
    include this key), keep working unchanged. GET /settings overrides it
    with a live, fail-safe-to-true check when a channel is linked.

    published is a server-computed routing signal (Quick Task 260717-0sr)
    derived from whether the blogger has ever published (blogger.slug is
    not None -- the slug is minted only at publish() time, the same
    slug-presence fact page_url already reflects). The client uses it only
    to decide Mini App entry routing (no-start_param Menu Button open) and
    can never set it itself -- it is always supplied by
    blogger_service.get_settings()'s dict, no default that could mask
    omission.

    background_image_data_uri (quick task 260722-6z0) is the blogger's
    current custom page-background image (if any), embedded as a base64
    data: URI so the Settings edit screen can show it without a second
    round-trip -- mirrors channel_photo_data_uri. Defaults to None so
    PATCH /price and PATCH /compliance, which build this response from
    get_settings()'s dict (which DOES include this key), keep working
    unchanged.

    platform_bot_username (quick task 260803-9td) is the PLATFORM bot's
    own @username (app/config.py's settings.bot_username) -- global static
    config, identical in every response, not per-blogger data. It is
    injected at the route layer (GET /settings only) so the Mini App's
    add-admin instructions can name the exact bot the user must grant
    channel-admin rights to, instead of a vague "этого бота". Defaults to
    None so PATCH /price and PATCH /compliance, which build this response
    from blogger_service.get_settings()'s dict (which does NOT include this
    key), keep working unchanged. This is a wholly different concept from
    BotSetupStatusOut.bot_username above, which is the per-blogger
    CONNECTED white-label bot (Phase 5) -- that field and endpoint are
    untouched by this change.
    """

    about: str | None
    price: int | None
    payment_link: str | None
    inn: str | None
    # 260721-md0: pre-fills the Settings compliance screen's "ФИО
    # получателя" field, same shape as inn above.
    recipient_full_name: str | None = None
    attested: bool
    page_url: str | None
    payments_ready: bool
    channel_title: str | None
    channel_chat_id: int | None
    channel_bot_is_admin: bool = True
    channel_photo_data_uri: str | None = None
    background_image_data_uri: str | None = None
    platform_bot_username: str | None = None
    published: bool


class SubscriberStateOut(BaseModel):
    """GET /api/subscriber/state response (Plan 01, extended Plan 02).
    screen is the sole routing authority (UI-SPEC routing rule) -- the
    client renders whichever screen this names, it never decides on its
    own. status/invite_link are only ever populated when screen == "status"
    -- status is one of "provisional" (PAY-04), "confirmed" (PAY-05), or
    "rejected" (PAY-06 manual reject or an auto-check violation, Plan 03).
    Plan 04 adds the terminal "revoked" state. channel_title/
    channel_photo_data_uri/about (quick-260720-off) give the offer screen
    the blogger's real channel identity instead of a generic hero --
    populated from the already-resolved blogger row on every call so the
    client can paint them whenever the offer screen itself is shown.

    background_url (quick task 260722-6z0) is a URL string pointing at the
    public GET /media/background/{slug} serve endpoint, NOT base64 -- keeps
    this hot, frequently-polled state response lightweight; the browser
    fetches the image bytes itself via a CSS background-image url(). None
    when the blogger has no background image set (offer page falls back to
    the default background) or has no slug.
    """

    screen: str
    status: str | None = None
    invite_link: str | None = None
    channel_title: str | None = None
    channel_photo_data_uri: str | None = None
    about: str | None = None
    background_url: str | None = None


class OfferStatusOut(BaseModel):
    """POST /api/subscriber/accept-offer response (OFFER-01/02)."""

    accepted: bool


class PaymentInfoOut(BaseModel):
    """GET /api/subscriber/payment-info response (PAY-01, Plan 01).

    eligible is derived from blogger_service.can_accept_payments -- the same
    single server-side source of truth SettingsOut.payments_ready uses. The
    client receives only this boolean as authority; payment_link MUST be
    None whenever eligible is False so a non-compliant blogger's payment
    link is never leaked to a subscriber (T-02-01-03).
    """

    price: int
    payment_link: str | None
    eligible: bool


class InviteLinkOut(BaseModel):
    """POST /api/subscriber/invite-link response.

    invite_link is always a freshly minted single-use link, never the value
    previously stored on Subscription.invite_link. already_member is True
    only when channel_access.grant() skipped minting because the subscriber
    is currently still a channel member (ACCESS-02).
    """

    invite_link: str | None
    already_member: bool


class CabinetSubscriptionOut(BaseModel):
    """One row of GET /api/subscriber/cabinet (CAB-01, Phase 3 Plan 01).

    state is one of "active" | "expiring" | "grace" | "cancelled" |
    "revoked" -- the server-derived display state
    (subscription_service._resolve_cabinet_state); the client only maps it
    to a badge, it never computes it itself (D-04/D-05 server-driven
    routing pattern, carried forward from Phase 2's SubscriberStateOut).
    """

    blogger_slug: str | None
    blogger_name: str
    state: str
    expires_at: datetime | None
    auto_renew: bool


class CabinetOut(BaseModel):
    """GET /api/subscriber/cabinet response (CAB-01/CAB-05, D-04). An empty
    `subscriptions` list is a normal, non-error shape -- the client renders
    the CAB-05 empty state for it, not a failure state."""

    subscriptions: list[CabinetSubscriptionOut]


class SubscriptionDetailOut(BaseModel):
    """GET/PATCH/POST .../subscription/{blogger_slug}[/auto-renew|/cancel]
    response (CAB-01 detail, CAB-03/04 mutations, Phase 3 Plan 02). state is
    the same server-derived 5-value display state as CabinetSubscriptionOut
    -- the client only maps it to a badge/CTA, it never computes it itself.
    hours_left is populated only when state == "grace" (RENEW-03 window)."""

    blogger_slug: str | None
    blogger_name: str
    state: str
    expires_at: datetime | None
    auto_renew: bool
    price: int
    hours_left: int | None = None


class AutoRenewIn(BaseModel):
    """PATCH .../auto-renew body (CAB-04). A plain boolean -- the only
    server-side constraint is the ownership check applied at the route layer
    before this value is ever written (T-03-02-01)."""

    auto_renew: bool


class DashboardListItemOut(BaseModel):
    """One row of GET /api/blogger/dashboard's joined/left/expiring_soon
    lists (DASH-02/03, Phase 4 Plan 01). name is a stable
    "Подписчик #{id}" label -- this MVP has no stored subscriber display
    name. reason is only ever populated on a "left" row -- "cancelled"
    (auto_renew was False) or "revoked" (auto_renew was True) -- so the
    client picks the neutral vs destructive badge; joined/expiring_soon
    rows always carry reason=None."""

    name: str
    date: datetime | None
    reason: str | None = None


class SubscriberRowOut(BaseModel):
    """One row of GET /api/blogger/subscribers (NJ1-SUBSCRIBERS-SCREEN, Quick
    Task 260719-nj1). Raw name parts and joined_at only -- the client
    composes the display-name fallback chain (full name -> @username ->
    "Подписчик #{id}") and the human duration, keeping the server free of
    display-formatting concerns (consistent with DashboardListItemOut
    carrying a raw date)."""

    subscriber_id: int
    first_name: str | None
    last_name: str | None
    username: str | None
    joined_at: datetime | None


class SubscribersOut(BaseModel):
    """GET /api/blogger/subscribers response. An empty `subscribers` list is
    the normal shape for a blogger with no active subscribers, not an
    error (mirrors CabinetOut's empty-is-normal precedent)."""

    subscribers: list[SubscriberRowOut]


class SupportMessageIn(BaseModel):
    """POST /api/subscriber/support body (SUPP-01, Phase 4 Plan 02).

    max_length=500 is the server-side source of truth for D-04's 500-char
    limit (ASVS V5) -- the frontend's char counter is UX only and mirrors
    this bound, it never replaces it.
    """

    message_text: str = Field(max_length=500)


class SupportMessageOut(BaseModel):
    """POST /api/subscriber/support response (SUPP-01)."""

    sent: bool


class BloggerSupportMessageIn(BaseModel):
    """POST /api/blogger/support body (quick task 260721-kxc).

    Mirrors SupportMessageIn's max_length=500 bound (same server-side
    source of truth the frontend's #support-input maxlength="500" mirrors,
    never replaces) -- this is the blogger -> platform-admin one-way
    counterpart, no blogger_slug (the caller IS the blogger, resolved via
    auth.telegram_user_id)."""

    message_text: str = Field(max_length=500)


class DashboardOut(BaseModel):
    """GET /api/blogger/dashboard response (DASH-01..04, D-01, Phase 4 Plan
    01). revenue/confirmed_count are computed from the caller's own
    confirmed Payments in [period_start, period_end) -- never
    subscriber_count * price (DASH-01). Scoped entirely to the blogger
    resolved by the route's ownership check (DASH-04) -- this schema never
    carries a blogger id the client could spoof."""

    revenue: int
    confirmed_count: int
    period_start: datetime
    period_end: datetime
    joined: list[DashboardListItemOut]
    left: list[DashboardListItemOut]
    expiring_soon: list[DashboardListItemOut]


class BotSetupArmOut(BaseModel):
    """POST /api/blogger/bot-setup/arm response (Phase 5 Plan 03, D-04):
    arms the short-TTL awaiting-token flag app/bot/handlers.py's
    _blogger_awaiting_bot_token filter gates on."""

    armed: bool


class BotSetupStatusOut(BaseModel):
    """GET /api/blogger/bot-setup-status response (Phase 5 Plan 03) --
    Mini App Screens B/C/D poll target.

    status mirrors BloggerBot.status ("pending" | "active" | "revoked"),
    or "none" when no BloggerBot row exists yet for this blogger.
    bot_username is populated once a row exists, regardless of status.
    bot_is_channel_admin is a live, fail-safe re-check of the blogger's OWN
    bot's admin status on their linked channel (mirrors _live_bot_is_admin's
    exact fail-safe bucket shape) -- always False until status == "active"
    (no usable bot to check yet), so no live Telegram round-trip is made
    before then.
    platform_bot_username (Quick task 260804-psh) is the PLATFORM bot's own
    username -- global static config from settings.bot_username, populated
    unconditionally and independent of status. Distinct from bot_username
    above, which is the blogger's OWN bot: the Mini App needs the platform
    username to link back to the chat it is running inside, at a point in
    onboarding (Screen B) where the blogger has no bot of their own yet.
    """

    status: str
    bot_username: str | None = None
    bot_is_channel_admin: bool = False
    platform_bot_username: str | None = None
