"""SQLAlchemy models for the Walking Skeleton (Plan 01).

Blogger and BotChannelMembership are the only tables this plan needs.
BotChannelMembership.chat_id is intentionally NOT unique here — it is a raw
Telegram-state tracking table populated straight from my_chat_member events.
Uniqueness (one channel -> one blogger) is enforced at the *link* step in
Plan 03, per 01-RESEARCH.md Pitfall 2.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Blogger(Base):
    __tablename__ = "bloggers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Onboarding details (ONBD-02/03, Plan 02). price is the *current* asking
    # price only (Pattern 4) — Phase 2's payment/subscription rows snapshot it
    # at creation time, never reference this column live.
    about: Mapped[str | None] = mapped_column(String(300), nullable=True)
    price: Mapped[int | None] = mapped_column(nullable=True)

    # Channel selected during onboarding + its cached name/photo (ONBD-05).
    # No unique constraint on channel_chat_id here — that lands in Plan 03 at
    # the publish/link step (01-RESEARCH.md Pitfall 2); this column just
    # remembers which channel this blogger is currently onboarding/previewing.
    channel_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    channel_title: Mapped[str | None] = mapped_column(String, nullable=True)
    channel_photo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    channel_photo_content_type: Mapped[str | None] = mapped_column(String, nullable=True)
    # Last-seen Telegram ChatPhoto.big_file_unique_id (stable, changes only
    # when the actual photo changes). refresh_channel_cache compares this
    # before calling get_file/download_file, so unchanged photos are never
    # re-downloaded on every Settings load (Quick Task 260716-rtl).
    channel_photo_file_unique_id: Mapped[str | None] = mapped_column(String, nullable=True)

    # Compliance self-attestation (COMP-01, D-01), payment link (D-06), and
    # publish slug (ONBD-04) — captured at publish() time (Plan 03). All
    # optional; publishing never blocks on them (D-02/D-09). The Plan 04 gate
    # is what actually enforces compliance before payments are accepted.
    inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    self_employed_attested: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    payment_link: Mapped[str | None] = mapped_column(String, nullable=True)
    # 260721-md0: free text exactly as the blogger typed it (any word order,
    # e.g. "Иван Иванов" or "Иванов Иван Иванович") -- NOT a fixed ФИО
    # ordering. The masked-name matcher (receipt_verification._recipient_name_
    # matches) is token-set based, so storage order never matters. Optional,
    # never blocks payments (mirrors inn/payment_link).
    recipient_full_name: Mapped[str | None] = mapped_column(String, nullable=True)
    slug: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)

    # Quick task 260722-6z0: bytea-in-Postgres custom page background for the
    # public offer/subscribe page -- mirrors channel_photo/
    # channel_photo_content_type (and Payment.file_bytes/file_content_type)'s
    # bytea + content-type pair, the codebase's established MVP storage
    # precedent (no S3/R2, CLAUDE.md).
    background_image: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    background_image_content_type: Mapped[str | None] = mapped_column(String, nullable=True)

    # Phase 5 (D-04/D-09): armed by the Mini App's "Готово, я скопировал
    # токен" CTA to a short-TTL timestamp that gates the token-intake filter
    # (app/bot/handlers.py) -- only a message from this blogger, arriving
    # while this timestamp is recent, is treated as a bot-token submission.
    # Nullable: unset until the blogger starts the bot-setup flow.
    bot_setup_started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Quick task 260804-psh: the message_id of the proactive "waiting for
    # your token" message the platform bot sends when the bot-setup flow is
    # armed, so on_bot_token can resolve that exact message in place on
    # success rather than appending a second message. Nullable -- unset
    # until the flow is armed, and cleared alongside bot_setup_started_at
    # once consumed.
    bot_setup_wait_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # Quick task 260810-mmy: the raw Portal /start deep-link payload
    # (t.me/<PortalBot>?start=<label>) that first brought this Telegram user
    # to the bot, recorded once at row-creation time via
    # acquisition_service.consume_touch and never updated afterwards.
    # Nullable because every blogger created before this feature shipped has
    # no such value -- absent means unknown, not "direct" -- and because a
    # blogger created with no deep-link payload (e.g. opened via Menu
    # Button) legitimately has none. Width 64 mirrors Telegram's own
    # deep-link payload bound (see acquisition_service._SOURCE_RE), so this
    # column can never hold a value the validator would reject.
    acquisition_source: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (UniqueConstraint("telegram_user_id", name="uq_bloggers_telegram_user_id"),)


class BotChannelMembership(Base):
    __tablename__ = "bot_channel_memberships"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    added_by_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "chat_id", "added_by_user_id", name="uq_bot_channel_memberships_chat_added_by"
        ),
    )


class BloggerBot(Base):
    """Phase 5 (D-05/D-07/D-08/D-09): one row per blogger's own
    subscriber-facing bot -- the token is stored Fernet-encrypted
    (`encrypted_token`), never in plaintext, using
    `settings.blogger_bot_token_encryption_key` (app/services/blogger_bot.py,
    Plan 02). `webhook_secret` is the sole per-blogger webhook authenticator
    (Plan 03 route lookup) -- a distinct value from the token itself, never
    the token, so a leaked webhook path can never be replayed to control the
    bot. `status` is a string state machine ("pending"|"active"|"revoked"),
    mirroring Payment.status/Subscription.status/PlatformInvoice.status --
    no Enum type anywhere else in this codebase.
    """

    __tablename__ = "blogger_bots"

    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(ForeignKey("bloggers.id"), nullable=False)
    encrypted_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    webhook_secret: Mapped[str] = mapped_column(String, nullable=False)
    bot_username: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, server_default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("blogger_id", name="uq_blogger_bots_blogger_id"),
        UniqueConstraint("webhook_secret", name="uq_blogger_bots_webhook_secret"),
    )


class Subscription(Base):
    """Extended in Phase 2 Plan 02 (ACCESS-01/02/03) with subscriber
    identity, access status, and the specific invite link issued for this
    subscription -- price_paid stays copied from Blogger.price at
    row-creation time and never re-read from the live column afterward
    (Pattern 4, PRICE-02, carried forward verbatim from Plan 01).

    Phase 3 Plan 01 (CAB-01/RENEW-01..03) adds the subscription-lifecycle
    columns below. status's enumeration grows to "active" (was "confirmed"
    conceptually, PAY-05) | "provisional" (PAY-04) | "revoked" (terminal,
    PAY-06/RENEW-03) | "grace" (Plan 03's grace-period transition, added by
    the daily sweep once a renewal doesn't complete before expires_at).
    "expiring" and "cancelled" (the CAB-01 display states shown in the
    cabinet list/detail) are DERIVED at read time from
    (status, auto_renew, expires_at, grace_deadline, now) -- they are never
    stored values on this row.
    """

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    # Nullable for back-compat with any row reserved before a subscriber
    # identity existed (Plan 01 predates Subscriber) -- every row created by
    # this phase's flow always sets it.
    subscriber_id: Mapped[int | None] = mapped_column(
        ForeignKey("subscribers.id"), nullable=True, index=True
    )
    price_paid: Mapped[int] = mapped_column(nullable=False)
    # "provisional" (PAY-04 grant, review pending) | "active" (PAY-05
    # confirmed) | "revoked" (PAY-06 terminal). Plan 03/04 add the
    # confirmed/rejected states' full transitions; this plan only ever
    # writes "provisional".
    status: Mapped[str] = mapped_column(String, nullable=False, default="provisional")
    invite_link: Mapped[str | None] = mapped_column(String, nullable=True)
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Real period boundary this phase reads (CAB-01 cabinet list/detail,
    # RENEW-01/02/03 sweeps) -- stamped once at NEW-row creation time by
    # receipt_service's provisional-grant path (app/services/receipt_service.py),
    # never reset on a resubmission that updates an existing row in place.
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # D-01: "auto-renew ON" is the default state -- the system proactively
    # prompts for a new receipt near expiry; it never means silent charging
    # (no stored payment method exists in this MVP's payment model).
    auto_renew: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    # RENEW-03: set by Plan 03's sweep when a renewal doesn't complete by
    # expires_at -- the 24h grace window's own deadline (D-02). Declared here
    # so the whole phase shares one schema; unused by this plan's own logic.
    grace_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Idempotency guards for Plan 03's daily reminder/renewal-request sweeps
    # (RENEW-01/02) -- prevents a sweep run from re-sending the same
    # notification twice for the same subscription. Declared here, unused
    # this plan.
    reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    renewal_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Phase 4 Plan 01 (DASH-02): the instant channel access actually ended,
    # stamped by the revoke sweeps (sweep_renewal_grace,
    # sweep_expired_resubmissions) at the exact point they set status
    # "revoked" -- lets the dashboard's "left" list scope correctly to any
    # past or current period. NULL for a subscription that has never been
    # revoked.
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Subscriber(Base):
    """Subscriber identity row (OFFER-01/02, Phase 2 Plan 01). Mirrors
    Blogger's identity-row shape verbatim -- a subscriber is just a distinct
    Telegram user, resolved/created the same get-or-create way as a blogger.

    offer_accepted_at is the server-side timestamp proving OFFER-01/02: set
    exactly once (subscriber_service.accept_offer is idempotent), never a
    client-supplied flag, and never re-prompted once set.
    """

    __tablename__ = "subscribers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    # Best-effort cached Telegram identity (Quick Task 260719-nj1,
    # NJ1-SUBSCRIBERS-SCREEN) -- refreshed on every authenticated touch
    # (Mini App initData or a bot DM), mirroring Blogger.channel_title/
    # channel_photo's refresh-on-read cache pattern. NULL for a subscriber
    # who has only ever DM'd the bot before a name was ever captured, or for
    # username specifically, any Telegram user with no @username set.
    first_name: Mapped[str | None] = mapped_column(String, nullable=True)
    last_name: Mapped[str | None] = mapped_column(String, nullable=True)
    username: Mapped[str | None] = mapped_column(String, nullable=True)
    offer_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Set whenever this subscriber successfully loads a blogger's
    # payment-info screen (app/api/subscriber.py::payment_info) -- Plan 02
    # deviation (Rule 2): a receipt arrives as a bare Telegram chat message
    # with no query params (02-RESEARCH.md Hard Problem 1), so the
    # receipt-intake bot handler has no other way to know which blogger a
    # given receipt is for. This is a best-effort "last blogger this
    # subscriber was about to pay" signal, not a full multi-blogger
    # in-flight-payment tracker -- acceptable for MVP's linear
    # Offer -> Payment -> receipt flow.
    active_blogger_id: Mapped[int | None] = mapped_column(
        ForeignKey("bloggers.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("telegram_user_id", name="uq_subscribers_telegram_user_id"),
    )


class ChannelLink(Base):
    """Enforces one-channel-to-one-blogger (01-RESEARCH.md Pitfall 2).

    Created only at publish() time (Plan 03) — NOT at the raw
    BotChannelMembership upsert stage, and NOT merely when a blogger
    selects/previews a channel during onboarding (Blogger.channel_chat_id,
    Plan 02). Only an actual publish claims a channel; the UNIQUE constraint
    on chat_id is what makes a concurrent second claim fail atomically.
    """

    __tablename__ = "channel_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Payment(Base):
    """A single submitted receipt (PAY-02/03/04) -- always inserted exactly
    once per received message, regardless of the auto-check outcome (Pattern
    5: the payment is unconditionally queued for review, even when no grant
    happened). file_bytes/file_content_type mirror
    Blogger.channel_photo/channel_photo_content_type's bytea + content-type
    pair (CLAUDE.md MVP storage decision).

    chek_number (PDF dedup) and file_hash (screenshot dedup, D-02) are the
    real DB-level dedup guard via the unique constraints below -- Postgres
    allows multiple NULLs, so a screenshot's null chek_number and a PDF's
    null file_hash never false-collide. A *duplicate* submission (the same
    chek_number/file_hash as an already-stored Payment) is still recorded as
    its own row, but with chek_number/file_hash left NULL -- the DB
    constraint only ever holds the value once, on the legitimate first
    submission; a concurrent-race duplicate that slips past the app-layer
    pre-check hits the constraint on insert and is caught and re-classified
    as "duplicate" by receipt_service (not an app-layer check-then-insert
    race, RESEARCH.md Pattern 4/8).
    """

    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(
        ForeignKey("subscribers.id"), nullable=False, index=True
    )
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    # Plan 03 deviation (Rule 2): the review-queue callback's mandatory
    # ownership re-check (T-02-03-01 -- CallbackQuery.from_user.id ==
    # payment.blogger.telegram_user_id) needs a way to load the owning
    # Blogger row without a hand-rolled second query at every call site.
    # lazy="selectin" issues that second SELECT as part of the original
    # async query (not a deferred lazy-load, which would break under
    # AsyncSession) -- no other model in this codebase declares an ORM
    # relationship() (everything else uses explicit select()), so this is a
    # narrow, purpose-built exception, not a project-wide pattern change.
    blogger: Mapped["Blogger"] = relationship("Blogger", lazy="selectin", viewonly=True)
    subscriber: Mapped["Subscriber"] = relationship("Subscriber", lazy="selectin", viewonly=True)
    # Copied from Blogger.price at creation time -- never re-read live
    # (Pattern 4, carried forward from Subscription.price_paid).
    price_snapshot: Mapped[int] = mapped_column(nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # "pdf" | "screenshot"
    file_bytes: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    file_content_type: Mapped[str] = mapped_column(String, nullable=False)
    chek_number: Mapped[str | None] = mapped_column(String, nullable=True)
    file_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    amount_extracted: Mapped[int | None] = mapped_column(nullable=True)
    # 260720-rdt: purely informational, best-effort receipt-own date/time as
    # a raw display string (see receipt_verification._extract_receipt_date)
    # -- shown to the blogger in the review-queue DM for manual comparison
    # against message_date; never gates the automatic check_pdf() outcome.
    receipt_date_extracted: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending_review")
    # PAY-06: set when a blogger rejects or an auto-check finds a violation
    # -- the resubmission-window state machine itself (the sweep that acts
    # on a lapsed deadline) is Plan 03/04 scope; this plan only stores the
    # column.
    resubmission_deadline: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # The Telegram message's own `date` field (RESEARCH.md Pattern 3) -- the
    # timestamp used for screenshot receipts, never EXIF/file metadata.
    message_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Phase 4 Plan 03 (BILL-01/BILL-02, D-02): non-NULL marks this Payment as
    # a blogger's COMMISSION receipt to the platform rather than a
    # subscriber's receipt to a blogger -- the review-queue callback
    # (app/bot/handlers.py::_handle_review_action) branches on this exact
    # column to retarget both the reviewer authorization check and the
    # confirm/reject copy. lazy="selectin" mirrors Payment.blogger's own
    # relationship style so the callback never needs a second hand-rolled
    # query to reach `payment.platform_invoice.period_start`/`.status`.
    platform_invoice_id: Mapped[int | None] = mapped_column(
        ForeignKey("platform_invoices.id"), nullable=True
    )
    platform_invoice: Mapped["PlatformInvoice | None"] = relationship(
        "PlatformInvoice", lazy="selectin", viewonly=True
    )

    __table_args__ = (
        UniqueConstraint("blogger_id", "chek_number", name="uq_payments_blogger_chek"),
        UniqueConstraint("blogger_id", "file_hash", name="uq_payments_blogger_filehash"),
    )


class PlatformInvoice(Base):
    """One monthly commission invoice for one blogger (BILL-01, BILL-02) --
    Phase 4 Plan 03. Created by app/services/billing_service.py's
    sweep_monthly_commission() for the PRIOR calendar month, once per
    (blogger, period_start) -- the UniqueConstraint below is BILL-02's
    idempotency guard at the DB level: a re-run of the sweep for a period a
    blogger was already invoiced for can never insert a second row, even
    under a concurrent-race sweep run (mirrors Payment's own
    dedup-constraint-as-race-backstop pattern, RESEARCH.md Pattern 4/8).

    status: "unpaid" (just invoiced, no commission receipt yet) | "paid"
    (the platform admin confirmed a linked commission Payment) | "rejected"
    (the platform admin rejected the linked commission Payment -- no
    automated penalty/suspension mechanism exists, per 04-UI-SPEC.md Open
    Item #2, explicitly out of scope for this MVP).
    """

    __tablename__ = "platform_invoices"

    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    confirmed_count: Mapped[int] = mapped_column(nullable=False)
    commission_amount: Mapped[int] = mapped_column(nullable=False)
    status: Mapped[str] = mapped_column(String, nullable=False, default="unpaid")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "blogger_id", "period_start", name="uq_platform_invoices_blogger_period_start"
        ),
    )


class SupportMessage(Base):
    """Subscriber<->blogger support relay mapping (SUPP-01, SUPP-02, D-04,
    D-05) -- Phase 4 Plan 02. Mirrors Payment's subscriber/blogger FK +
    lazy="selectin" relationship style verbatim so the reply-relay handler's
    mandatory ownership re-check (mirrors T-02-03-01) can read
    `support_msg.blogger.telegram_user_id` /
    `support_msg.subscriber.telegram_user_id` without a second hand-rolled
    query.

    forwarded_message_id is the Telegram message_id of the DM sent to the
    blogger (app/services/support_service.py::submit_support_message) --
    the blogger's native reply-to-message on that DM carries this same id
    back as `message.reply_to_message.message_id`, which is how
    app/bot/handlers.py::on_support_reply looks this row back up. NULL only
    in the rare case the forward DM itself never went out (e.g. the blogger
    has blocked the bot) -- such a row can never be replied to, by design.

    replied_at is stamped the instant a matched, ownership-verified reply is
    relayed (D-04) -- this is a one-way relay, not an inbox: nothing else
    ever reads this column back for display.
    """

    __tablename__ = "support_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(
        ForeignKey("subscribers.id"), nullable=False, index=True
    )
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    blogger: Mapped["Blogger"] = relationship("Blogger", lazy="selectin", viewonly=True)
    subscriber: Mapped["Subscriber"] = relationship("Subscriber", lazy="selectin", viewonly=True)
    message_text: Mapped[str] = mapped_column(String, nullable=False)
    forwarded_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class BloggerSupportMessage(Base):
    """Blogger -> platform-admin support message (quick task 260721-kxc),
    now part of a one-shot reply-relay one level up the chain from
    SupportMessage above (quick task 260721-lsr): the platform admin's
    Telegram-native reply to the forwarded DM is matched back via
    forwarded_message_id and relayed to the blogger's own chat with the
    bot, then replied_at is stamped (see
    app/bot/handlers.py::on_blogger_support_reply). Still NOT a reuse of
    SupportMessage's shape -- there is still no subscriber_id, because the
    recipient of the original forward is the platform admin
    (settings.platform_admin_telegram_id), identified by config rather than
    a Blogger row. The row is persisted BEFORE the best-effort DM to the
    admin is attempted
    (app/services/support_service.py::submit_blogger_support_message), so a
    Telegram send failure never loses the message. This is a one-shot
    relay, not a continuous thread -- a blogger's follow-up is a new Mini
    App submission, not a reply chained onto this row.
    """

    __tablename__ = "blogger_support_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    blogger: Mapped["Blogger"] = relationship("Blogger", lazy="selectin", viewonly=True)
    message_text: Mapped[str] = mapped_column(String, nullable=False)
    forwarded_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AcquisitionTouch(Base):
    """Quick task 260810-mmy: a short-lived staging row for a Telegram user
    who has tapped a tagged Portal deep link (t.me/<PortalBot>?start=<label>)
    but has no Blogger row yet at that moment (app/bot/handlers.py::on_start,
    platform-bot branch only -- never written for white-label-bot traffic).

    Consumed and deleted the instant that same Telegram user's Blogger row is
    actually created (app/services/blogger_service.py::get_or_create_blogger,
    via acquisition_service.consume_touch) -- its value is transferred
    verbatim into Blogger.acquisition_source at that point and this row is
    gone. Rows for a user who never becomes a blogger are simply left in
    place (no TTL/cleanup job is in scope for this quick task).

    The UniqueConstraint on telegram_user_id is what implements
    first-touch-wins (D-mmy-03): a repeat /start with a different payload
    hits on_conflict_do_nothing and the original recorded source survives.

    This is a Postgres table, not process memory (D-mmy-02): the window
    between a deep-link tap and the user's first Mini App open is unbounded
    (they may return days later), and the Railway web process restarts on
    every deploy -- an in-process dict would silently lose exactly the
    attribution this feature exists to capture.
    """

    __tablename__ = "acquisition_touches"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "telegram_user_id", name="uq_acquisition_touches_telegram_user_id"
        ),
    )
