"""Receipt-intake orchestration (PAY-02/03/04, RESEARCH.md Pattern 5).

submit_receipt() is the single entry point called from the bot's receipt
router (app/bot/handlers.py): verify -> unconditionally persist the Payment
row -> grant access immediately when the check is clean (Pattern 5 -- the
core trust model this phase must not regress on: access is never made to
wait for the blogger). Mirrors blogger_service.publish()'s orchestration +
typed-exception shape.

File-size/mimetype validation (ASVS V5, T-02-02-01): the Bot API's own
20MB getFile cap is the natural upper bound; a document must declare a
PDF-like mimetype before ever reaching pdfplumber.
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import channel_access, receipt_verification, subscriber_service, subscription_service

# Bot API's getFile cap (RESEARCH.md Security Domain V5) -- reject before
# ever handing bytes to pdfplumber/Pillow.
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024
_ALLOWED_PDF_CONTENT_TYPES = {"application/pdf"}


class NoTargetBloggerError(Exception):
    """Raised when the caller supplies no resolvable blogger_slug_or_id, or
    it doesn't resolve to a published blogger. The bot handler (Task 3)
    turns this into the "open the subscription page first" reply."""


class NoLinkedChannelError(Exception):
    """Raised when the resolved blogger has no linked channel yet (should
    not normally happen for a published blogger, but publish() never
    guarantees a channel stays linked forever -- defensive)."""

    def __init__(self, blogger_id: int):
        self.blogger_id = blogger_id
        super().__init__(f"blogger {blogger_id} has no linked channel")


class InvalidReceiptFileError(Exception):
    """Raised for a file that fails the size/mimetype sanity bound before
    ever reaching pdfplumber/Pillow (T-02-02-01, DoS mitigation)."""


class SubscriptionAlreadyActiveError(Exception):
    """Raised when the sender's existing Subscription to the target blogger
    is already "active" and its expires_at is further out than
    subscription_service.RENEWAL_REQUEST_WINDOW -- no payment is currently
    expected from this subscriber, so the message is not treated as a
    receipt at all. The bot handler (Task 2) turns this into the "no
    payment currently needed" subscriber reply. Carries no attributes."""


class TooManyRejectionsError(Exception):
    """FRAUD-RESUB-01 Rule 3: raised when a (subscriber_id, blogger_id) pair
    has reached 3 rejected Payments. The bot handler turns this into the
    permanently-blocked subscriber reply. No Payment row is created for the
    refused attempt. Carries no attributes."""


@dataclass(frozen=True)
class SubmitOutcome:
    """Result of a single submit_receipt() call.

    outcome: "ok" | "recipient_mismatch" | "amount_mismatch" | "duplicate" | "unreadable"
    invite_link is only ever non-None when outcome == "ok" AND the Bot API
    grant actually succeeded (ACCESS-02/03 both leave it None).
    """

    outcome: str
    payment_id: int
    invite_link: str | None
    price: int
    # 260720-rdt: purely informational best-effort receipt-own date/time
    # (see receipt_verification._extract_receipt_date), sourced from the
    # persisted Payment row so it reflects what actually got stored even
    # across the IntegrityError race-backstop retry below (which discards
    # `result` but leaves payment.receipt_date_extracted untouched).
    receipt_date: str | None = None


async def _resolve_blogger(
    session: AsyncSession, blogger_slug_or_id: str | int | None
) -> Blogger | None:
    """Accepts either a slug (Mini App context) or a raw blogger id (bot
    chat-message context, resolved via Subscriber.active_blogger_id by the
    Task 3 handler) -- see app/db/models.py::Subscriber.active_blogger_id
    docstring for why a raw chat message needs this at all."""
    if blogger_slug_or_id is None:
        return None
    if isinstance(blogger_slug_or_id, int):
        result = await session.execute(select(Blogger).where(Blogger.id == blogger_slug_or_id))
    else:
        result = await session.execute(select(Blogger).where(Blogger.slug == blogger_slug_or_id))
    return result.scalar_one_or_none()


async def _resolve_channel_link(session: AsyncSession, blogger_id: int) -> ChannelLink | None:
    # blogger_id is indexed but NOT unique -- a blogger can accumulate more
    # than one ChannelLink row (repeated publish() across sessions), so pick
    # the newest defensively (created_at desc, id tie-break) rather than
    # asserting exactly one row exists.
    result = await session.execute(
        select(ChannelLink)
        .where(ChannelLink.blogger_id == blogger_id)
        .order_by(ChannelLink.created_at.desc(), ChannelLink.id.desc())
    )
    return result.scalars().first()


async def existing_chek_numbers(
    session: AsyncSession, blogger_id: int, *, commission: bool = False
) -> set[str]:
    """WR-02: scoped by payment context (commission vs subscriber-facing) so
    the two dedup namespaces for the same blogger_id never collide --
    commission=False (default) is the subscriber-receipt dedup key
    (platform_invoice_id IS NULL); commission=True is this blogger's own
    platform-commission dedup key (platform_invoice_id IS NOT NULL)."""
    invoice_filter = (
        Payment.platform_invoice_id.isnot(None)
        if commission
        else Payment.platform_invoice_id.is_(None)
    )
    result = await session.execute(
        select(Payment.chek_number).where(
            Payment.blogger_id == blogger_id,
            Payment.chek_number.isnot(None),
            invoice_filter,
        )
    )
    return {row[0] for row in result.all()}


async def existing_file_hashes(
    session: AsyncSession, blogger_id: int, *, commission: bool = False
) -> set[str]:
    """WR-02: see existing_chek_numbers -- same commission-vs-subscriber
    dedup-namespace scoping."""
    invoice_filter = (
        Payment.platform_invoice_id.isnot(None)
        if commission
        else Payment.platform_invoice_id.is_(None)
    )
    result = await session.execute(
        select(Payment.file_hash).where(
            Payment.blogger_id == blogger_id,
            Payment.file_hash.isnot(None),
            invoice_filter,
        )
    )
    return {row[0] for row in result.all()}


def validate_file(file_bytes: bytes, content_type: str, kind: str) -> None:
    if len(file_bytes) > MAX_FILE_SIZE_BYTES:
        raise InvalidReceiptFileError("file exceeds the Bot API 20MB cap")
    if kind == "pdf" and content_type not in _ALLOWED_PDF_CONTENT_TYPES:
        raise InvalidReceiptFileError(f"unexpected document mimetype {content_type!r}")


async def _upsert_provisional_subscription(
    session: AsyncSession,
    *,
    blogger: Blogger,
    subscriber: Subscriber,
    price: int,
    invite_link: str,
) -> None:
    """Record the provisional grant (PAY-04) on a Subscription row. One
    subscriber can only ever be mid-flight on one blogger's subscription at
    a time in this MVP flow, so this updates-in-place rather than always
    inserting a new row for a resubmission after a violation.

    Phase 3 Plan 01 (CAB-01): expires_at is stamped ONLY on a brand-new row
    -- now + subscription_service.SUBSCRIPTION_PERIOD (single source of
    truth for the period length). A resubmission that updates an existing
    row in place never resets expires_at; auto_renew is left to its
    server_default ON (D-01)."""
    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.subscriber_id == subscriber.id,
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is None:
        subscription = Subscription(
            blogger_id=blogger.id,
            subscriber_id=subscriber.id,
            price_paid=price,
            expires_at=datetime.now(timezone.utc) + subscription_service.SUBSCRIPTION_PERIOD,
        )
    subscription.status = "provisional"
    subscription.invite_link = invite_link
    session.add(subscription)
    await session.commit()


async def submit_receipt(
    session: AsyncSession,
    bot: Bot,
    *,
    telegram_user_id: int,
    blogger_slug_or_id: str | int | None,
    file_bytes: bytes,
    content_type: str,
    kind: str,
    message_date: datetime,
) -> SubmitOutcome:
    """Verify -> unconditionally persist Payment -> grant if clean (Pattern
    5). Raises NoTargetBloggerError/NoLinkedChannelError/InvalidReceiptFileError
    for conditions the bot handler must turn into a subscriber-facing
    message rather than a crash (Task 3).

    FRAUD-RESUB-01: also raises TooManyRejectionsError (Rule 3) when the
    (subscriber, blogger) pair has 3+ prior rejected Payments -- no Payment
    row is created for that refused attempt. Short of that hard block, a
    pair with 1-2 prior rejections (Rule 2) still has its Payment queued for
    manual review as always, but is never auto-granted regardless of check
    outcome. Rule 1 is unchanged: a first-ever submission (0 prior
    rejections) grants exactly as before."""
    blogger = await _resolve_blogger(session, blogger_slug_or_id)
    if blogger is None:
        raise NoTargetBloggerError()

    channel_link = await _resolve_channel_link(session, blogger.id)
    if channel_link is None:
        raise NoLinkedChannelError(blogger.id)

    validate_file(file_bytes, content_type, kind)

    subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)

    # Gate: only treat this message as a genuine receipt when a payment is
    # legitimately expected (no existing row; provisional/grace/revoked; or
    # active but within RENEWAL_REQUEST_WINDOW of expires_at -- the same
    # constant sweep_renewal_requests() uses to prompt for one). An active
    # subscription far from expiry gets no Payment, no Subscription
    # mutation, and no grant -- see the "Confirmed gate condition" note in
    # the plan context for the derivation.
    existing_subscription_result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == blogger.id,
            Subscription.subscriber_id == subscriber.id,
        )
    )
    existing_subscription = existing_subscription_result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if (
        existing_subscription is not None
        and existing_subscription.status == "active"
        and existing_subscription.expires_at is not None
        and (existing_subscription.expires_at - now) > subscription_service.RENEWAL_REQUEST_WINDOW
    ):
        raise SubscriptionAlreadyActiveError()

    price = blogger.price or 0

    # FRAUD-RESUB-01 Rule 3: a pair that has already accumulated 3 rejected
    # Payments is refused outright, before any check runs and before any
    # Payment row is created for this attempt.
    rejected_count = await subscription_service.rejected_payment_count(
        session, subscriber.id, blogger.id
    )
    if rejected_count >= 3:
        raise TooManyRejectionsError()

    if kind == "pdf":
        chek_numbers = await existing_chek_numbers(session, blogger.id)
        result = receipt_verification.check_pdf(
            file_bytes, blogger, price, chek_numbers
        )
    else:
        existing_hashes = await existing_file_hashes(session, blogger.id)
        result = receipt_verification.check_screenshot(file_bytes, blogger, existing_hashes)

    is_duplicate = result.outcome == "duplicate"
    payment = Payment(
        subscriber_id=subscriber.id,
        blogger_id=blogger.id,
        price_snapshot=price,
        kind=kind,
        file_bytes=file_bytes,
        file_content_type=content_type,
        # A duplicate never stores the same dedup key again -- the DB
        # constraint only ever holds it once, on the legitimate first
        # submission (app/db/models.py::Payment docstring).
        chek_number=None if is_duplicate else result.chek_number,
        file_hash=None if is_duplicate else result.file_hash,
        amount_extracted=result.amount,
        receipt_date_extracted=result.receipt_date,
        status="pending_review",
        message_date=message_date,
    )
    session.add(payment)
    try:
        await session.commit()
    except IntegrityError:
        # Race backstop (RESEARCH.md Pattern 4/8): a concurrent submission
        # claimed this exact chek_number/file_hash between our pre-check and
        # this insert. Re-insert without the dedup key and report it the
        # same way a pre-checked duplicate is reported -- never crash.
        await session.rollback()
        payment.chek_number = None
        payment.file_hash = None
        session.add(payment)
        await session.commit()
        result = receipt_verification.VerificationResult(outcome="duplicate")
    await session.refresh(payment)

    invite_link: str | None = None
    # FRAUD-RESUB-01 Rule 2: a pair with >=1 prior rejected Payment still
    # gets its Payment persisted as pending_review above, but the auto-grant
    # side effect (channel_access.grant + _upsert_provisional_subscription)
    # is skipped regardless of check outcome -- it is queued for manual
    # review only. Rule 1 (unchanged): a first-ever submission has
    # rejected_count == 0, so it grants exactly as before.
    if result.outcome == "ok" and rejected_count == 0:
        invite_link = await channel_access.grant(
            bot, channel_link.chat_id, telegram_user_id, blogger.telegram_user_id
        )
        if invite_link:
            await _upsert_provisional_subscription(
                session,
                blogger=blogger,
                subscriber=subscriber,
                price=price,
                invite_link=invite_link,
            )

    return SubmitOutcome(
        outcome=result.outcome,
        payment_id=payment.id,
        invite_link=invite_link,
        price=price,
        receipt_date=payment.receipt_date_extracted,
    )
