"""Blogger onboarding-details persistence + channel name/photo caching.

fetch_and_cache_channel implements RESEARCH.md's "Fetching channel name +
photo bytes" example and Pitfall 3: the bot fetches bytes itself and stores
them (bytea, per CLAUDE.md's receipt-storage precedent) — this module never
constructs or returns a raw Telegram file-download URL (which embeds the bot
token) to any caller.

publish() (Plan 03) implements RESEARCH.md Pattern 3 (slug/deep-link
generation) and Pitfall 2 (DB-level channel-claim uniqueness).
"""
import base64
import logging
import secrets

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Blogger, ChannelLink
from app.services import acquisition_service
from app.services import blogger_bot as blogger_bot_service

logger = logging.getLogger(__name__)

INN_VALID_LENGTHS = (10, 12)

# Quick task 260722-6z0: page-background upload bound. Tighter than
# receipt_service.MAX_FILE_SIZE_BYTES's 20MB Bot API cap -- a page background
# is served straight into a CSS url() on every offer-page load, never needs
# to be that large, and a tighter cap keeps the DoS/storage-bloat surface of
# an unauthenticated-adjacent (blogger-authenticated, but a page-decoration
# asset) upload endpoint small.
MAX_BACKGROUND_IMAGE_BYTES = 5 * 1024 * 1024
_ALLOWED_BACKGROUND_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}


class ChannelAlreadyClaimedError(Exception):
    """Raised when chat_id is already linked to a *different* blogger
    (01-RESEARCH.md Pitfall 2). The API layer turns this into a 409 with the
    UI-SPEC's "already claimed" copy."""

    def __init__(self, chat_id: int):
        self.chat_id = chat_id
        super().__init__(f"chat_id {chat_id} is already linked to another blogger")


class NoSuchBloggerError(Exception):
    """Raised when a request's start_param (slug) doesn't resolve to any
    published blogger. The API layer turns this into a 404."""

    def __init__(self, slug: str):
        self.slug = slug
        super().__init__(f"no blogger published with slug {slug!r}")


class NotBloggerOwnerError(Exception):
    """Raised when the authenticated Telegram user is not the owner of the
    blogger row identified by their initData start_param (Pitfall 4): a
    valid HMAC signature only proves this session's initData wasn't
    tampered with -- it never proves the caller is entitled to act on the
    blogger identified by a slug/start_param that is, by design, public
    (anyone can share/open the same subscription-page link). The API layer
    turns this into a 403."""

    def __init__(self, slug: str):
        self.slug = slug
        super().__init__(f"authenticated user does not own blogger with slug {slug!r}")


class InvalidBackgroundImageError(Exception):
    """Raised for a background-image upload that fails the size/mimetype
    sanity bound before ever being persisted (quick task 260722-6z0, mirrors
    receipt_service.InvalidReceiptFileError's role for receipt uploads)."""


def validate_inn(inn: str | None) -> bool:
    """Format-only ИНН check (D-01): 10 or 12 digits, no external registry
    call. An empty/None value is considered valid here (nothing to flag —
    the field is optional). This is a soft inline warning only; it MUST
    never be used to block publish (D-02/D-09)."""
    if not inn:
        return True
    return inn.isdigit() and len(inn) in INN_VALID_LENGTHS


def normalize_payment_link(link: str | None) -> str | None:
    """Save-time scheme normalization for payment_link (02-06 gap closure,
    02-UAT.md Gaps §1). A blogger-typed link missing an http(s):// scheme
    resolves, in Telegram's in-app browser, as a path relative to the Mini
    App's own origin instead of an external URL -- hitting the app's own
    404 instead of the blogger's real payment page.

    Mirrors validate_inn's soft, never-blocking treatment: this NORMALIZES
    rather than rejects, so D-02/D-09 (publishing must never be blocked by
    this field) is preserved. Returns None for a None/empty/whitespace-only
    value, OR a value that is only a bare http(s):// scheme with nothing
    after it (confirmed live: a blogger could type exactly "https://" and
    it would be accepted verbatim as a "valid" payment_link, flipping
    payments_ready to true with a link that resolves nowhere -- treated
    identically to an empty value, not as a new blocking rule); otherwise
    strips surrounding whitespace and prepends "https://" only when no
    case-insensitive http(s):// scheme is already present -- an
    already-schemed link with real content after the scheme is returned
    trimmed but otherwise unchanged (T-02-06-01: never alter an existing
    scheme)."""
    if link is None:
        return None
    trimmed = link.strip()
    if not trimmed:
        return None
    lowered = trimmed.lower()
    if lowered.startswith("https://"):
        rest = trimmed[len("https://"):]
    elif lowered.startswith("http://"):
        rest = trimmed[len("http://"):]
    else:
        rest = trimmed
    if not rest.strip():
        return None
    if lowered.startswith(("http://", "https://")):
        return trimmed
    return f"https://{trimmed}"


async def get_or_create_blogger(session: AsyncSession, telegram_user_id: int) -> Blogger:
    """Idempotently ensure a Blogger row exists for this authenticated user.

    Quick task 260810-mmy (D-mmy-05/D-mmy-06): first-ever creation also
    claims any parked acquisition touch (app/services/acquisition_service.py)
    for this Telegram user into the new row's `acquisition_source`. This is
    creation-only, so an already-existing blogger's source is immutable --
    it is never retro-attributed or overwritten by a later touch. The
    parked touch row is deleted the instant it is transferred.
    """
    # `.returning(Blogger.id)` chained onto the existing conflict-tolerant
    # insert: under Postgres, on_conflict_do_nothing returns no row when the
    # row already existed, so a non-None `created_id` is a precise,
    # race-free "this call is what created the row" signal -- a timestamp
    # comparison or a pre-read select would be both racy (a concurrent
    # request could create the row between the read and the insert) and an
    # extra round trip.
    result = await session.execute(
        insert(Blogger)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_bloggers_telegram_user_id")
        .returning(Blogger.id)
    )
    created_id = result.scalar_one_or_none()
    await session.commit()

    result = await session.execute(
        select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
    )
    blogger = result.scalar_one()

    if created_id is not None:
        source = await acquisition_service.consume_touch(session, telegram_user_id)
        if source is not None:
            blogger.acquisition_source = source
            session.add(blogger)
            await session.commit()
            await session.refresh(blogger)
            logger.info(
                "get_or_create_blogger: attributed acquisition_source=%s to blogger_id=%s",
                source,
                blogger.id,
            )

    return blogger


async def resolve_own_blogger(
    session: AsyncSession, telegram_user_id: int, start_param: str | None
) -> Blogger:
    """Resolve the blogger row a settings/price/compliance request should
    act on (Security Domain V4, Pitfall 4).

    If the request carries a start_param -- the blogger revisiting their own
    published t.me/<bot>?startapp=<slug> link -- that slug's owner MUST
    match the authenticated Telegram user id; start_param presence alone is
    never sufficient authorization, since the same public link can be
    opened by anyone. Falls back to the caller's own blogger row
    (self-scoped, e.g. opened via the bot's Menu Button with no
    start_param) otherwise.
    """
    if start_param:
        result = await session.execute(select(Blogger).where(Blogger.slug == start_param))
        blogger = result.scalar_one_or_none()
        if blogger is None:
            raise NoSuchBloggerError(start_param)
        if blogger.telegram_user_id != telegram_user_id:
            raise NotBloggerOwnerError(start_param)
        return blogger

    return await get_or_create_blogger(session, telegram_user_id)


async def change_price(session: AsyncSession, blogger: Blogger, new_price: float) -> Blogger:
    """PRICE-01/PRICE-02: update ONLY Blogger.price. Never touches any
    subscription/payment row -- PRICE-02 (no effect on already-paid
    periods) is guaranteed by the price-snapshot data model (Pattern 4:
    every subscription row copies price into its own price_paid at creation
    time), not by this function reaching into other tables."""
    blogger.price = int(new_price)
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return blogger


async def update_compliance(
    session: AsyncSession,
    blogger: Blogger,
    *,
    inn: str | None,
    attested: bool,
    payment_link: str | None,
    recipient_full_name: str | None,
) -> Blogger:
    """Update the compliance/payment fields from the settings screen (same
    verbatim-storage, non-blocking shape as publish() -- D-01/D-06/D-07).

    260721-md0: recipient_full_name follows the SAME shape as inn -- set
    (or cleared) verbatim, never validated/blocked at this layer."""
    blogger.inn = inn or None
    blogger.self_employed_attested = bool(attested)
    blogger.payment_link = normalize_payment_link(payment_link)
    blogger.recipient_full_name = recipient_full_name or None
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return blogger


def can_accept_payments(blogger: Blogger) -> bool:
    """COMP-01/D-03 server-side payment gate -- the single source of truth
    Phase 2 must consult before activating the "Оплатить" flow for
    subscribers. True only once the self-employment attestation is complete
    (ИНН present AND the checkbox confirmed) AND a payment link has been
    provided. Exposed to the client only as a boolean
    (SettingsOut.payments_ready) -- never as the authority itself (T-04-02);
    the client cannot flip this by hiding/showing a button."""
    return (
        bool(blogger.inn)
        and bool(blogger.self_employed_attested)
        and bool(blogger.payment_link)
    )


def validate_background_image(file_bytes: bytes, content_type: str | None) -> None:
    """Quick task 260722-6z0 (T-6z0-01, DoS mitigation): reject an empty,
    oversized, or non-image upload BEFORE it is ever persisted -- mirrors
    receipt_service.validate_file()'s shape. content_type is normalized
    (parameters like `; charset=` stripped, lowercased) before the allowlist
    check, since a raw request Content-Type header can carry either."""
    if not file_bytes:
        raise InvalidBackgroundImageError("empty upload")
    if len(file_bytes) > MAX_BACKGROUND_IMAGE_BYTES:
        raise InvalidBackgroundImageError(
            f"file exceeds the {MAX_BACKGROUND_IMAGE_BYTES} byte background-image cap"
        )
    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    if normalized not in _ALLOWED_BACKGROUND_CONTENT_TYPES:
        raise InvalidBackgroundImageError(f"unexpected background-image mimetype {content_type!r}")


async def set_background(
    session: AsyncSession, blogger: Blogger, *, file_bytes: bytes, content_type: str | None
) -> Blogger:
    """Quick task 260722-6z0: validate + persist a new page background.
    Owns and commits its own transaction (repo convention, mirrors
    change_price/update_compliance)."""
    validate_background_image(file_bytes, content_type)
    normalized = (content_type or "").split(";", 1)[0].strip().lower()
    blogger.background_image = file_bytes
    blogger.background_image_content_type = normalized
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return blogger


async def clear_background(session: AsyncSession, blogger: Blogger) -> Blogger:
    """Quick task 260722-6z0: remove the page background, reverting the
    public offer page to the default background."""
    blogger.background_image = None
    blogger.background_image_content_type = None
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return blogger


def _background_data_uri(blogger: Blogger) -> str | None:
    """Quick task 260722-6z0: mirrors _photo_data_uri exactly -- embeds the
    stored background image as a base64 data: URI so the Settings edit
    screen can show the current image without a second round-trip."""
    if not blogger.background_image:
        return None
    encoded = base64.b64encode(blogger.background_image).decode("ascii")
    content_type = blogger.background_image_content_type or "image/jpeg"
    return f"data:{content_type};base64,{encoded}"


def _photo_data_uri(blogger: Blogger) -> str | None:
    """Embeds the cached channel photo as a base64 data: URI so the
    frontend can paint it from the SAME response that carries the title,
    with no second round-trip to /media/channel/{chat_id} -- that extra
    fetch was the visible gap between a row appearing and its photo
    showing (confirmed live/frustrating to the user across many sessions)."""
    if not blogger.channel_photo:
        return None
    encoded = base64.b64encode(blogger.channel_photo).decode("ascii")
    content_type = blogger.channel_photo_content_type or "image/jpeg"
    return f"data:{content_type};base64,{encoded}"


async def resolve_page_bot_username(session: AsyncSession, blogger: Blogger) -> str:
    """Plan 05-08 gap closure (D-02): the SINGLE source both page_url
    construction sites (get_settings + publish) must call, so they can never
    diverge. Returns the blogger's own bot_username once they've provisioned
    an ACTIVE white-label bot (D-02: subscriber pays through a bot branded to
    their blogger); falls back to the platform bot_username for a blogger who
    hasn't adopted white-label yet, whose only BloggerBot row is
    pending/revoked, or whose active row has no bot_username on record
    (cannot build a valid t.me link without one)."""
    active_row = await blogger_bot_service.get_active_row(session, blogger.id)
    if active_row is not None and active_row.bot_username:
        return active_row.bot_username
    return settings.bot_username


async def get_settings(session: AsyncSession, blogger: Blogger) -> dict:
    """Assemble the settings-screen payload (Screen 5): current price/about,
    compliance/payment-link state (for pre-filling the compliance edit
    fields), the live page_url, the server-computed payments_ready gate, and
    the connected channel's title/chat_id so Settings can render the same
    photo+title preview card as onboarding Screen 3 (Closes 01-UAT.md test 6).

    Plan 05-08 gap closure: page_url now resolves the blogger's own bot
    username via resolve_page_bot_username (D-02) instead of hardcoding the
    platform bot_username -- this is why get_settings became async/gained a
    session parameter."""
    bot_username = await resolve_page_bot_username(session, blogger)
    page_url = (
        f"https://t.me/{bot_username}?startapp={blogger.slug}"
        if blogger.slug
        else None
    )
    return {
        "about": blogger.about,
        "price": blogger.price,
        "payment_link": blogger.payment_link,
        "inn": blogger.inn,
        "recipient_full_name": blogger.recipient_full_name,
        "attested": bool(blogger.self_employed_attested),
        "page_url": page_url,
        "payments_ready": can_accept_payments(blogger),
        "channel_title": blogger.channel_title,
        "channel_chat_id": blogger.channel_chat_id,
        "channel_photo_data_uri": _photo_data_uri(blogger),
        # Quick task 260722-6z0: current page-background image (if any) so
        # the Settings edit screen can render/replace/remove it.
        "background_image_data_uri": _background_data_uri(blogger),
        # Quick Task 260717-0sr: explicit, self-documenting boolean form of
        # the same slug-presence fact page_url already derives -- the
        # frontend's Menu-Button entry routing signal.
        "published": blogger.slug is not None,
    }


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

    # Quick Task 260721-kl9 (COMP-01/D-06): a genuine channel switch (there
    # WAS a previously-linked, DIFFERENT channel) must not let the old
    # channel's compliance/payment data silently carry over to the new one.
    # Re-configuring the SAME channel keeps old data (early-return above
    # short-circuits before this runs); first-time-ever onboarding
    # (channel_chat_id is None) has nothing to reset.
    # 260721-md0: recipient_full_name is the 4th compliance field added
    # after 260721-kl9 landed -- MUST be reset here too, or it leaks
    # across a channel switch exactly like the other 3 used to before
    # that fix.
    if blogger.channel_chat_id is not None and blogger.channel_chat_id != chat_id:
        blogger.inn = None
        blogger.self_employed_attested = False
        blogger.payment_link = None
        blogger.recipient_full_name = None

    chat = await bot.get_chat(chat_id)
    title = chat.title or f"Канал {chat_id}"

    photo_bytes: bytes | None = None
    content_type: str | None = None
    if chat.photo:
        file = await bot.get_file(chat.photo.big_file_id)
        file_bytes_io = await bot.download_file(file.file_path)
        photo_bytes = file_bytes_io.read()
        content_type = "image/jpeg"

    # Quick Task 260803-5eg: this path covers a blogger switching their
    # linked channel after their bot is already connected. Fail-safe by
    # construction (sync_profile_photo never raises); guarded on having
    # actually downloaded fresh bytes.
    if photo_bytes:
        await blogger_bot_service.sync_profile_photo(session, blogger, photo_bytes)

    blogger.channel_chat_id = chat_id
    blogger.channel_title = title
    blogger.channel_photo = photo_bytes
    blogger.channel_photo_content_type = content_type
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)

    photo_url = f"/media/channel/{chat_id}" if photo_bytes else None
    return title, photo_url


async def refresh_channel_cache(
    session: AsyncSession, bot: Bot, blogger: Blogger, chat_id: int
) -> None:
    """Settings-load refresh path (Quick Task 260716-r7d): the force-refresh
    sibling of fetch_and_cache_channel. Unlike fetch_and_cache_channel's
    cache-once first-connect behavior (which stays unchanged), this
    deliberately does NOT short-circuit on title -- it always re-fetches
    get_chat so a blogger's title change after first connect is picked up
    on every Settings load.

    Quick Task 260716-rtl: the photo bytes themselves are gated on
    Telegram's stable ChatPhoto.big_file_unique_id (persisted in
    blogger.channel_photo_file_unique_id). get_file/download_file are only
    called when the unique id differs from the stored one -- i.e. the photo
    actually changed (including has-photo <-> no-photo transitions) -- so
    an unchanged photo is never re-downloaded on every Settings load
    (removes the r7d latency regression).

    All network I/O (get_chat, and get_file/download_file when the photo
    changed) completes into locals BEFORE any DB write, so a mid-fetch
    failure or cancellation (e.g. the caller's asyncio.wait_for timing out)
    leaves the cached title/photo/uid intact rather than persisting a
    partial/corrupt state (T-r7d-02).

    Quick Task 260803-5eg: blogger_bot_service.sync_profile_photo is called
    in this same pre-DB-write phase, immediately after a changed photo is
    downloaded -- see the inline comment at that call site for why placement
    before the DB write (not after) is deliberate."""
    chat = await bot.get_chat(chat_id)
    title = chat.title or f"Канал {chat_id}"

    new_uid = chat.photo.big_file_unique_id if chat.photo else None
    photo_changed = new_uid != blogger.channel_photo_file_unique_id

    photo_bytes: bytes | None = None
    content_type: str | None = None
    if photo_changed and chat.photo:
        file = await bot.get_file(chat.photo.big_file_id)
        file_bytes_io = await bot.download_file(file.file_path)
        photo_bytes = file_bytes_io.read()
        content_type = "image/jpeg"

        # Quick Task 260803-5eg: MUST run before the early-return/DB writes
        # below, mirroring this function's own network-before-writes
        # invariant. If the caller's asyncio.wait_for cancels right here,
        # channel_photo_file_unique_id is never persisted, so the next
        # Settings load re-detects the change and retries the sync -- doing
        # this after the commit would let one cancelled upload strand the
        # bot on its old photo forever, since the uid would already say
        # "up to date".
        await blogger_bot_service.sync_profile_photo(session, blogger, photo_bytes)

    title_changed = blogger.channel_title != title
    if not title_changed and not photo_changed:
        return

    blogger.channel_title = title
    if photo_changed:
        blogger.channel_photo = photo_bytes
        blogger.channel_photo_content_type = content_type
        blogger.channel_photo_file_unique_id = new_uid
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)


async def _link_channel(session: AsyncSession, blogger: Blogger, chat_id: int) -> None:
    """Atomically claim chat_id for this blogger, or confirm it's already
    theirs (idempotent republish). The UNIQUE constraint on
    channel_links.chat_id (not the raw BotChannelMembership table) is what
    actually prevents a double-claim race (Pitfall 2) — on_conflict_do_nothing
    plus the re-read below is atomic under Postgres, so a concurrent second
    claim from a different blogger can never both "win"."""
    await session.execute(
        insert(ChannelLink)
        .values(chat_id=chat_id, blogger_id=blogger.id)
        .on_conflict_do_nothing(index_elements=["chat_id"])
    )
    await session.commit()

    result = await session.execute(select(ChannelLink).where(ChannelLink.chat_id == chat_id))
    link = result.scalar_one()
    if link.blogger_id != blogger.id:
        raise ChannelAlreadyClaimedError(chat_id)


async def publish(
    session: AsyncSession,
    blogger: Blogger,
    *,
    chat_id: int,
    inn: str | None,
    attested: bool,
    payment_link: str | None,
    recipient_full_name: str | None = None,
) -> tuple[str, str]:
    """Publish the blogger's subscription page (ONBD-04): link the channel
    (unique, Pitfall 2), generate/reuse the slug (Pattern 3), and store
    compliance/payment fields verbatim (D-06/D-07). MUST succeed even when
    inn/attested/payment_link are all empty (D-02/D-09) — the only failure
    mode is ChannelAlreadyClaimedError. Returns (page_url, slug).

    Only overwrites a compliance/payment field when the incoming value is
    non-empty (Plan 04 deviation, Rule 1): once Screen 5's settings screen
    lets a blogger complete these fields independently of onboarding, a
    republish() call with blank fields (e.g. a blogger re-running onboarding
    for any reason) must never silently erase compliance data already saved
    via the settings screen. attested is likewise only ever raised to True
    here, never forced back to False by a blank resubmission.

    260721-md0: recipient_full_name follows the SAME non-empty-overwrite
    guard as inn/payment_link -- protects a Settings-completed value from
    a blank re-onboarding submission."""
    await _link_channel(session, blogger, chat_id)

    if inn:
        blogger.inn = inn
    if attested:
        blogger.self_employed_attested = True
    if payment_link:
        blogger.payment_link = normalize_payment_link(payment_link)
    if recipient_full_name:
        blogger.recipient_full_name = recipient_full_name

    if blogger.slug is None:
        # Generated once, reused on every subsequent publish for this blogger
        # (Test B) — republishing must never mint a conflicting new link.
        blogger.slug = secrets.token_urlsafe(9)

    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)

    # Plan 05-08 gap closure (D-02): resolves the blogger's own active bot
    # username via the SAME helper get_settings uses, so the two page_url
    # sites can never diverge.
    bot_username = await resolve_page_bot_username(session, blogger)
    page_url = f"https://t.me/{bot_username}?startapp={blogger.slug}"
    return page_url, blogger.slug
