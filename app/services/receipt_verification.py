"""Pure receipt-verification checks (PAY-03, RESEARCH.md Pattern 4).

No Telegram/HTTP/DB writes happen here -- each check_* function returns an
explicit VerificationResult outcome, never raises for a normal fraud-check
failure (a mismatch/duplicate is an expected business outcome, not an
exception; only a genuinely unreadable file returns "unreadable").

PDF field structure (D-03, LOW confidence -- best-guess against public ФНС
documentation, not a real "Мой налог" sample): the regex constants below
target an amount near "Итого"/"Сумма", a "Чек №"-style token, and the
seller's ИНН as free text. Revisit once a real sample is available.
"""
import hashlib
import io
import re
from dataclasses import dataclass

import pdfplumber
from PIL import Image, UnidentifiedImageError

from app.db.models import Blogger

# D-03: best-guess extraction patterns, deliberately named module constants
# so they're easy to find and revise once a real receipt sample exists.
AMOUNT_PATTERN = re.compile(
    r"(?:Итого|Сумма)[^\d]{0,10}(\d[\d\s]*)(?:[,.]\d{1,2})?\s*(?:₽|руб)?",
    re.IGNORECASE,
)
CHEK_NUMBER_PATTERN = re.compile(
    r"(?:Чек\s*№|№\s*чека|Номер\s*чека)[^\w-]{0,5}([\w-]+)",
    re.IGNORECASE,
)
# 260720-rdt: unlabeled/unanchored on purpose -- 422-ФЗ Art. 14 requires
# every "Мой налог" чек to print "дата и время расчёта", but which literal
# label text precedes it could NOT be confirmed (real receipt samples are
# unreachable from this environment, see 260720-rdt-PLAN.md Context). This
# just grabs the first DD.MM.YYYY[ HH:MM]-shaped token in the extracted
# text rather than anchoring on a guessed label -- purely informational,
# never used to gate check_pdf()'s outcome (see _extract_receipt_date).
RECEIPT_DATE_PATTERN = re.compile(
    r"(\d{2}\.\d{2}\.\d{4})(?:[,\s]+(\d{2}:\d{2}))?"
)


@dataclass(frozen=True)
class VerificationResult:
    """Explicit outcome of a single receipt's automatic check.

    outcome: "ok" | "recipient_mismatch" | "amount_mismatch" | "duplicate" | "unreadable"
    """

    outcome: str
    chek_number: str | None = None
    amount: int | None = None
    file_hash: str | None = None
    # 260720-rdt: purely informational, best-effort receipt date/time as a
    # raw display string (not a parsed datetime -- see
    # _extract_receipt_date). Never affects `outcome`.
    receipt_date: str | None = None


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    """Isolated so tests can monkeypatch just this step and feed a fixture
    string through the real regex below (D-03) without needing a real PDF
    file. Returns "" (never raises) on any parse failure -- the caller
    treats empty text as unreadable."""
    try:
        with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
            if not pdf.pages:
                return ""
            return pdf.pages[0].extract_text() or ""
    except Exception:
        return ""


def _extract_amount(text: str) -> int | None:
    match = AMOUNT_PATTERN.search(text)
    if not match:
        return None
    digits = re.sub(r"\s", "", match.group(1))
    return int(digits) if digits.isdigit() else None


def _extract_chek_number(text: str) -> str | None:
    match = CHEK_NUMBER_PATTERN.search(text)
    return match.group(1) if match else None


def _extract_receipt_date(text: str) -> str | None:
    """Best-effort, purely informational (260720-rdt) -- returns the matched
    date (and time, if present) as a raw display string exactly as found
    (e.g. "09.07.2026 21:18" or "09.07.2026"), never a parsed datetime
    (parsing/timezone assumptions would be another unverified guess layered
    on top; the blogger does the visual comparison). Returns None on no
    match, same pattern as the other _extract_* helpers."""
    match = RECEIPT_DATE_PATTERN.search(text)
    if not match:
        return None
    date_part, time_part = match.group(1), match.group(2)
    return f"{date_part} {time_part}" if time_part else date_part


def _seller_matches(text: str, blogger: Blogger) -> bool:
    """Best-guess seller-identity match against the blogger's attested ИНН
    (D-03). If the blogger has no ИНН on file there is nothing to disprove
    against, so this degrades to "not disprovable" (True) rather than a
    false mismatch -- recipient/amount confidence for an incomplete blogger
    profile ultimately rests on manual review anyway."""
    if not blogger.inn:
        return True
    return blogger.inn in text.replace(" ", "")


def check_pdf(
    file_bytes: bytes,
    blogger: Blogger,
    expected_amount: int,
    existing_chek_numbers: set[str],
) -> VerificationResult:
    """PAY-03 PDF branch: pdfplumber text extraction + regex, per Pattern 4.

    Checked in this order: unreadable (empty text) -> duplicate (чек number
    already used) -> recipient_mismatch -> unreadable (no positive evidence:
    missing чек number and/or amount) -> amount_mismatch -> ok. Duplicate is
    checked before recipient/amount so a resubmitted already-used receipt is
    always reported as "duplicate", not re-litigated on content. ok now
    additionally requires BOTH a чек number AND an amount to have been
    extracted -- positive evidence is required, not merely the absence of a
    detected violation (T-02-07-01/02, 02-UAT.md Gaps #2).
    """
    text = _extract_text_from_pdf(file_bytes)
    if not text.strip():
        return VerificationResult(outcome="unreadable")

    chek_number = _extract_chek_number(text)
    amount = _extract_amount(text)
    # 260720-rdt: informational only -- included in every branch below but
    # never read by any condition here, so it can never change `outcome`.
    receipt_date = _extract_receipt_date(text)

    if chek_number and chek_number in existing_chek_numbers:
        return VerificationResult(
            outcome="duplicate", chek_number=chek_number, amount=amount, receipt_date=receipt_date
        )

    if not _seller_matches(text, blogger):
        return VerificationResult(
            outcome="recipient_mismatch",
            chek_number=chek_number,
            amount=amount,
            receipt_date=receipt_date,
        )

    if chek_number is None or amount is None:
        return VerificationResult(
            outcome="unreadable", chek_number=chek_number, amount=amount, receipt_date=receipt_date
        )

    if amount != expected_amount:
        return VerificationResult(
            outcome="amount_mismatch",
            chek_number=chek_number,
            amount=amount,
            receipt_date=receipt_date,
        )

    return VerificationResult(
        outcome="ok", chek_number=chek_number, amount=amount, receipt_date=receipt_date
    )


def check_screenshot(
    file_bytes: bytes, blogger: Blogger, existing_hashes: set[str]
) -> VerificationResult:
    """PAY-03 screenshot branch: Pillow validates it's a genuine image, then
    exact sha256 dedup (D-02) -- recipient/amount are NOT auto-verifiable
    for screenshots (no OCR, out of MVP scope); this degrades to dedup-only
    automatic checking, with recipient/amount confidence resting entirely on
    the blogger's manual review (Anti-Pattern, RESEARCH.md)."""
    try:
        Image.open(io.BytesIO(file_bytes)).verify()
    except (UnidentifiedImageError, OSError, ValueError):
        return VerificationResult(outcome="unreadable")

    file_hash = hashlib.sha256(file_bytes).hexdigest()
    if file_hash in existing_hashes:
        return VerificationResult(outcome="duplicate", file_hash=file_hash)

    return VerificationResult(outcome="ok", file_hash=file_hash)
