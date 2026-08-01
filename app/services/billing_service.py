"""Platform commission billing (BILL-01, BILL-02, D-02, D-03) -- Phase 4
Plan 03.

sweep_monthly_commission() mirrors app/jobs/sweep_renewals.py's sweep-
function shape (controllable `now`, returns the list of affected ids) --
tallies each blogger's CONFIRMED Payment rows for the PRIOR calendar month
and issues one PlatformInvoice + DM per blogger, computing
commission_amount = confirmed_count * settings.platform_commission (BILL-01:
read from config, never a literal). Idempotent via a DB-level
UniqueConstraint on (blogger_id, period_start) -- a re-run for an
already-invoiced period is a no-op (BILL-02).

submit_commission_receipt() reuses receipt_verification.check_pdf/
check_screenshot verbatim (D-02) -- the exact same auto-check a subscriber's
receipt gets -- then routes the review-queue DM to
settings.platform_admin_telegram_id via the existing _send_review_dm/
build_review_keyboard machinery in app/bot/handlers.py (imported lazily
inside the function body to avoid a handlers<->billing_service circular
import -- handlers.py imports this module at load time to register the
commission-receipt intake router). No channel_access.grant call here -- a
commission payment has no channel to grant, unlike a subscriber's receipt.

decide_commission_payment() is the confirm/reject mutation for a commission
Payment, called from app/bot/handlers.py::_handle_review_action's commission
branch -- there is no Subscription/channel access to touch for a commission
payment, only Payment.status and the linked PlatformInvoice.status. No
post-rejection penalty/suspension mechanism exists (04-UI-SPEC.md Open Item
#2, explicitly out of scope for this MVP).
"""
from dataclasses import dataclass
from datetime import datetime, timezone

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Blogger, Payment, PlatformInvoice
from app.services import receipt_service, receipt_verification, subscriber_service
from app.services.subscription_service import _send_with_retry_once

# Mirrors frontend/app.js's MONTH_NAMES_RU verbatim (dashboard's
# month-switcher label) so bot-chat and Mini App month naming never diverge.
_MONTH_NAMES_RU = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
]

_KIND_LABELS = {"pdf": "PDF из «Мой налог»", "screenshot": "скриншот"}


class _PlatformSellerStub:
    """Stands in for a real Blogger row when calling
    receipt_verification.check_pdf/check_screenshot for a COMMISSION
    receipt (D-02) -- this MVP's schema has no ИНН/self-employment column
    anywhere except on Blogger, and a commission receipt's real recipient is
    the platform (Artem), not the paying blogger. `.inn = None` makes
    receipt_verification._seller_matches degrade to "not disprovable"
    (returns True), exactly as it already does for a blogger with no ИНН on
    file -- the platform admin's mandatory manual review is the real
    verification here, same accepted residual as a subscriber's screenshot
    (T-04-03-02, threat register).

    260721-md0: `.recipient_full_name = None` mirrors `.inn = None` above
    -- check_pdf's OR-gate now also reads this attribute, so it must exist
    here too (degrades to "not disprovable" the same way)."""

    inn = None
    recipient_full_name = None


_PLATFORM_SELLER_STUB = _PlatformSellerStub()

# 04-UI-SPEC.md Bot Message Components -- exact copy, do not paraphrase.
INVOICE_TEMPLATE = (
    "Комиссия платформы за {month_name} {year}: {confirmed_count} "
    "подтверждённых подписчиков × {commission_rate} = {commission_amount} ₽.\n\n"
    "Оплатите по ссылке: {platform_payment_link}\n\n"
    "Пришлите чек в этот чат — как обычно (PDF из «Мой налог» или скриншот)."
)

COMMISSION_CONFIRMED_MESSAGE = "Комиссия за {month_year} подтверждена ✅ Спасибо!"
COMMISSION_REJECTED_MESSAGE = (
    "Не удалось подтвердить оплату комиссии за {month_year}. Пришлите "
    "корректный чек в этот чат в течение 24 часов."
)

# Claude's discretion (04-UI-SPEC.md gives no explicit blogger-facing ack
# copy for the commission receipt intake itself, only the review-item/
# confirmed/rejected messages) -- mirrors the subscriber-side
# _PROVISIONAL_GRANT_TEMPLATE's acknowledging tone, minus any invite-link
# language since a commission payment grants no channel access.
COMMISSION_RECEIPT_ACK_MESSAGE = (
    "Чек получен ✅ Проверку проведёт администратор платформы в течение 24 часов."
)

# 04-UI-SPEC.md Bot Message Components -- "Commission review-queue item"
# copy, minus the "@{blogger_username}" segment: this MVP's Blogger model
# stores no Telegram username anywhere (only bloggers.channel_title),
# mirroring 04-01/04-02-SUMMARY.md's identical "no stored display name"
# precedent for subscribers.
COMMISSION_REVIEW_TEXT_TEMPLATE = (
    "Новый чек на проверку (комиссия платформы)\n"
    "Блогер: {channel_name}\n"
    "Период: {month_year}\n"
    "Подписчиков: {confirmed_count}\n"
    "Сумма: {commission_amount} ₽\n"
    "Способ: {kind_label}\n\n"
    "Сверьте с банком и подтвердите."
)


class NoBloggerError(Exception):
    """Raised when blogger_telegram_id doesn't resolve to any Blogger row."""


class NoOpenInvoiceError(Exception):
    """Raised when the resolved blogger has no unpaid PlatformInvoice -- the
    bot handler turns this into a "no open invoice" reply."""


@dataclass(frozen=True)
class SubmitCommissionOutcome:
    """Result of a single submit_commission_receipt() call.

    outcome: "ok" | "recipient_mismatch" | "amount_mismatch" | "duplicate" | "unreadable"
    -- same vocabulary as receipt_service.SubmitOutcome (D-02, verbatim
    reuse). Unlike a subscriber's SubmitOutcome, there is no invite_link:
    a commission payment never grants channel access.
    """

    outcome: str
    payment_id: int


def _blogger_display_name(blogger: Blogger | None) -> str:
    """Mirrors app/bot/handlers.py::_blogger_display_name /
    subscription_service._cabinet_blogger_display_name verbatim -- kept as a
    small local copy (not an import) for the same reason those two already
    are: avoiding an awkward cross-module import purely for a one-line
    fallback."""
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


def _format_rate(rate: float) -> str:
    """"10" for a whole-number rate, "12.5" otherwise -- avoids an
    ugly "10.0" in the invoice DM for the common configured-integer case."""
    return str(int(rate)) if rate == int(rate) else str(rate)


def format_month_year(period_start: datetime) -> str:
    """"{Month} {Year}" nominative, e.g. "Июль 2026" -- used by the
    commission review-item and confirmed/rejected copy so bot-chat month
    naming matches the Dashboard's month-switcher label exactly."""
    return f"{_MONTH_NAMES_RU[period_start.month - 1]} {period_start.year}"


def _resolve_prior_period(now: datetime) -> tuple[datetime, datetime]:
    """The PREVIOUS calendar month's [start, end) relative to `now` -- a
    monthly sweep bills the period that just closed, never the
    still-in-progress current month. Mirrors
    dashboard_service._resolve_period's month-bounds arithmetic."""
    if now.month == 1:
        period_start = datetime(now.year - 1, 12, 1, tzinfo=timezone.utc)
    else:
        period_start = datetime(now.year, now.month - 1, 1, tzinfo=timezone.utc)
    period_end = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
    return period_start, period_end


async def sweep_monthly_commission(
    session: AsyncSession, bot: Bot, *, now: datetime | None = None
) -> list[int]:
    """BILL-01/BILL-02: for the prior calendar month, tally each blogger's
    CONFIRMED Payment rows (excluding commission Payments themselves, via
    the `platform_invoice_id IS NULL` filter -- a commission receipt must
    never be counted as a confirmed SUBSCRIBER payment), and for every
    blogger with count > 0 who has no existing PlatformInvoice for that
    (blogger, period_start) pair, insert one + DM the invoice copy. Returns
    the list of newly created PlatformInvoice ids -- a re-run for the same
    period returns an empty list for every already-invoiced blogger
    (BILL-02 idempotency)."""
    now = now or datetime.now(timezone.utc)
    period_start, period_end = _resolve_prior_period(now)

    counts_result = await session.execute(
        select(Payment.blogger_id, func.count(Payment.id))
        .where(
            Payment.status == "confirmed",
            Payment.platform_invoice_id.is_(None),
            Payment.created_at >= period_start,
            Payment.created_at < period_end,
        )
        .group_by(Payment.blogger_id)
    )

    invoice_ids: list[int] = []
    for blogger_id, confirmed_count in counts_result.all():
        if confirmed_count <= 0:
            continue

        existing_result = await session.execute(
            select(PlatformInvoice.id).where(
                PlatformInvoice.blogger_id == blogger_id,
                PlatformInvoice.period_start == period_start,
            )
        )
        if existing_result.scalar_one_or_none() is not None:
            continue  # BILL-02: already invoiced for this period

        commission_amount = int(confirmed_count * settings.platform_commission)
        invoice = PlatformInvoice(
            blogger_id=blogger_id,
            period_start=period_start,
            period_end=period_end,
            confirmed_count=confirmed_count,
            commission_amount=commission_amount,
            status="unpaid",
        )
        session.add(invoice)
        try:
            await session.commit()
        except IntegrityError:
            # Race backstop (RESEARCH.md Pattern 4/8): a concurrent sweep
            # run already invoiced this exact (blogger_id, period_start)
            # between our pre-check and this insert. Never double-invoice,
            # never crash.
            await session.rollback()
            continue
        await session.refresh(invoice)

        blogger_result = await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        blogger = blogger_result.scalar_one_or_none()
        if blogger is not None:
            text = INVOICE_TEMPLATE.format(
                month_name=_MONTH_NAMES_RU[period_start.month - 1].lower(),
                year=period_start.year,
                confirmed_count=confirmed_count,
                commission_rate=_format_rate(settings.platform_commission),
                commission_amount=commission_amount,
                platform_payment_link=settings.platform_payment_link or "",
            )
            await _send_with_retry_once(bot, blogger.telegram_user_id, text)

        invoice_ids.append(invoice.id)

    return invoice_ids


async def _resolve_blogger_by_telegram_id(
    session: AsyncSession, telegram_user_id: int
) -> Blogger | None:
    result = await session.execute(
        select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
    )
    return result.scalar_one_or_none()


async def _most_recent_unpaid_invoice(
    session: AsyncSession, blogger_id: int
) -> PlatformInvoice | None:
    result = await session.execute(
        select(PlatformInvoice)
        .where(PlatformInvoice.blogger_id == blogger_id, PlatformInvoice.status == "unpaid")
        .order_by(PlatformInvoice.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()


async def submit_commission_receipt(
    session: AsyncSession,
    bot: Bot,
    *,
    blogger_telegram_id: int,
    file_bytes: bytes,
    content_type: str,
    kind: str,
    message_date: datetime,
) -> SubmitCommissionOutcome:
    """D-02: resolve the blogger + their most recent unpaid PlatformInvoice,
    run the receipt through the exact Phase 2 check_pdf/check_screenshot
    verification, persist a Payment with platform_invoice_id set, and route
    the review-queue DM to settings.platform_admin_telegram_id via the
    reused _send_review_dm/build_review_keyboard. No channel_access.grant
    call -- a commission payment has no channel to grant."""
    blogger = await _resolve_blogger_by_telegram_id(session, blogger_telegram_id)
    if blogger is None:
        raise NoBloggerError()

    invoice = await _most_recent_unpaid_invoice(session, blogger.id)
    if invoice is None:
        raise NoOpenInvoiceError()

    receipt_service.validate_file(file_bytes, content_type, kind)

    # Payment.subscriber_id is a mandatory FK -- a commission receipt is
    # submitted BY the blogger, not a subscriber, so reuse
    # subscriber_service.get_or_create_subscriber for the blogger's OWN
    # telegram id purely to satisfy that FK / the (blogger_id, chek_number)/
    # (blogger_id, file_hash) dedup constraint shape. This Subscriber row is
    # never subscriber-facing -- it exists only so this Payment row can
    # reuse the exact same dedup/verification code path unchanged (D-02).
    subscriber = await subscriber_service.get_or_create_subscriber(session, blogger_telegram_id)

    if kind == "pdf":
        existing_chek_numbers = await receipt_service.existing_chek_numbers(
            session, blogger.id, commission=True
        )
        result = receipt_verification.check_pdf(
            file_bytes, _PLATFORM_SELLER_STUB, invoice.commission_amount, existing_chek_numbers
        )
    else:
        existing_hashes = await receipt_service.existing_file_hashes(
            session, blogger.id, commission=True
        )
        result = receipt_verification.check_screenshot(
            file_bytes, _PLATFORM_SELLER_STUB, existing_hashes
        )

    is_duplicate = result.outcome == "duplicate"
    payment = Payment(
        subscriber_id=subscriber.id,
        blogger_id=blogger.id,
        platform_invoice_id=invoice.id,
        price_snapshot=invoice.commission_amount,
        kind=kind,
        file_bytes=file_bytes,
        file_content_type=content_type,
        chek_number=None if is_duplicate else result.chek_number,
        file_hash=None if is_duplicate else result.file_hash,
        amount_extracted=result.amount,
        status="pending_review",
        message_date=message_date,
    )
    session.add(payment)
    try:
        await session.commit()
    except IntegrityError:
        # Race backstop, mirrors receipt_service.submit_receipt verbatim.
        await session.rollback()
        payment.chek_number = None
        payment.file_hash = None
        session.add(payment)
        await session.commit()
        result = receipt_verification.VerificationResult(outcome="duplicate")
    await session.refresh(payment)

    # D-02: reused verbatim, retargeted recipient (platform admin instead of
    # a blogger) -- lazy import to avoid a handlers<->billing_service
    # circular import (handlers.py imports this module at load time to
    # register the commission-receipt intake router).
    from app.bot.handlers import _send_review_dm, build_review_keyboard

    if settings.platform_admin_telegram_id is not None:
        caption = COMMISSION_REVIEW_TEXT_TEMPLATE.format(
            channel_name=_blogger_display_name(blogger),
            month_year=format_month_year(invoice.period_start),
            confirmed_count=invoice.confirmed_count,
            commission_amount=invoice.commission_amount,
            kind_label=_KIND_LABELS.get(kind, kind),
        )
        # 05-05-PLAN.md Task 1: _send_review_dm no longer takes a `bot`/
        # pre-built media -- it always sends via the platform bot singleton
        # and builds its own BufferedInputFile from the raw bytes (D-11
        # unchanged: commission review DM stays on the platform bot).
        await _send_review_dm(
            settings.platform_admin_telegram_id,
            file_bytes,
            content_type,
            kind,
            caption,
            build_review_keyboard(payment.id),
        )

    return SubmitCommissionOutcome(outcome=result.outcome, payment_id=payment.id)


async def decide_commission_payment(
    session: AsyncSession, payment: Payment, *, action: str
) -> None:
    """Mirrors subscription_service.confirm_payment/reject_payment's shape
    for a COMMISSION Payment (payment.platform_invoice_id is not None) --
    there is no Subscription/channel access to mutate here, only
    Payment.status and the linked PlatformInvoice.status. Called from
    app/bot/handlers.py::_handle_review_action's commission branch, AFTER
    the ownership re-check and the pending_review idempotency guard already
    ran (mirrors confirm_payment/reject_payment's own calling convention)."""
    invoice = payment.platform_invoice
    if action == "confirm":
        payment.status = "confirmed"
        if invoice is not None:
            invoice.status = "paid"
            session.add(invoice)
    else:
        payment.status = "rejected"
        if invoice is not None:
            invoice.status = "rejected"
            session.add(invoice)
    session.add(payment)
    await session.commit()
