"""Pure receipt-verification checks (PAY-03, RESEARCH.md Pattern 4).

No Telegram/HTTP/DB writes happen here -- each check_* function returns an
explicit VerificationResult outcome, never raises for a normal fraud-check
failure (a mismatch/duplicate is an expected business outcome, not an
exception; only a genuinely unreadable file returns "unreadable").

PDF field structure: the "Мой налог" candidates below were originally a
D-03 best-guess against public ФНС documentation (never a real sample).
260721-md0 adds real bank-issued PDF candidates (T-Bank, Sberbank,
Alfa-Bank), transcribed verbatim from actual receipts -- Мой Налог remains
one supported format among several now, tried alongside the bank-specific
candidates (ordered lists below), not replaced. A bank/format not covered
by any candidate degrades to "unreadable" (see check_pdf's positive-
evidence gate), never a silent wrong "ok".
"""
import hashlib
import io
import itertools
import re
from dataclasses import dataclass

# 260721-md0: itertools.permutations (imported above) powers the
# masked-name matcher's free-word-order role assignment -- see
# _recipient_name_matches.

import pdfplumber
from PIL import Image, UnidentifiedImageError

from app.db.models import Blogger

# D-03: best-guess extraction pattern for Мой Налог, deliberately a named
# module constant so it's easy to find and revise. Kept as the LAST
# candidate tried in AMOUNT_CANDIDATES below -- its {0,10} gap is
# deliberately tight and MUST NOT be widened (would risk grabbing the
# wrong number out of unrelated Мой Налог text); real bank labels with a
# wider gap get their own anchored candidates instead (260721-md0).
AMOUNT_PATTERN = re.compile(
    r"(?:Итого|Сумма)[^\d]{0,10}(\d[\d\s]*)(?:[,.]\d{1,2})?\s*(?:₽|руб)?",
    re.IGNORECASE,
)
# 260721-md0: real bank receipts use multi-word amount labels with a gap
# far wider than the tight pattern above tolerates (e.g. "Сумма в валюте
# операции\n" is ~19 non-digit chars). Tried BEFORE the generic pattern,
# first match wins -- see _extract_amount.
AMOUNT_CANDIDATES: list[re.Pattern[str]] = [
    re.compile(r"Сумма\s+перевода\s*(\d[\d\s]*)(?:[,.]\d{1,2})?", re.IGNORECASE),
    re.compile(
        r"Сумма\s+в\s+валюте\s+операции\s*(\d[\d\s]*)(?:[,.]\d{1,2})?", re.IGNORECASE
    ),
    re.compile(
        r"Сумма\s+в\s+валюте\s+счета\s*(\d[\d\s]*)(?:[,.]\d{1,2})?", re.IGNORECASE
    ),
    AMOUNT_PATTERN,
]
CHEK_NUMBER_PATTERN = re.compile(
    r"(?:Чек\s*№|№\s*чека|Номер\s*чека)[^\w-]{0,5}([\w-]+)",
    re.IGNORECASE,
)
# 260721-md0: real bank reference/dedup numbers, tried in priority order
# (most-universal first, first match wins) ALONGSIDE the existing Мой
# Налог pattern above -- see _extract_reference_number.
#
# SBP identifier: the label may wrap ("Идентификатор\nоперации СБП" /
# "Идентификатор операции\nСБП" / "Идентификатор операции в СБП" -- all 3
# real shapes) AND the value itself may wrap across up to two lines. The
# captured value is normalized (all whitespace stripped) so the SAME
# receipt always yields the SAME stable dedup key regardless of how
# pdfplumber wrapped it. Value chars are restricted to [A-Za-z0-9] so a
# Cyrillic continuation line (e.g. "Договор получателя ...") is never
# mistaken for a second wrapped value line.
SBP_IDENTIFIER_PATTERN = re.compile(
    r"Идентификатор\s+операции(?:\s+в)?\s+СБП\s*"
    r"([A-Za-z0-9]+(?:\s*\n\s*[A-Za-z0-9]+)?)",
    re.IGNORECASE,
)
KVITANTSIYA_PATTERN = re.compile(r"Квитанция\s*№[^\w-]{0,5}([\w-]+)", re.IGNORECASE)
OPERATION_NUMBER_PATTERN = re.compile(
    r"Номер\s+операции[^\w-]{0,5}([\w-]+)", re.IGNORECASE
)
# Weakest candidate (6 digits, no network-wide uniqueness) -- last resort,
# only reached when nothing else matched (Fixture C / Sberbank has no SBP
# id and no чек/квитанция number at all).
AUTH_CODE_PATTERN = re.compile(r"Код\s+авторизации[^\w-]{0,5}([\w-]+)", re.IGNORECASE)

# (source_label, pattern) so tests/logs can confirm WHICH label sourced a
# dedup-critical value -- worth being explicit about for
# financially-sensitive logic.
REFERENCE_NUMBER_CANDIDATES: list[tuple[str, re.Pattern[str]]] = [
    ("sbp_identifier", SBP_IDENTIFIER_PATTERN),
    ("chek_number", CHEK_NUMBER_PATTERN),
    ("kvitantsiya", KVITANTSIYA_PATTERN),
    ("operation_number", OPERATION_NUMBER_PATTERN),
    ("auth_code", AUTH_CODE_PATTERN),
]
# 260721-md0: masked recipient name shape banks print, e.g. "Получатель
# Михаил М." or "Получатель\nАртем Арслангович Б" -- Имя [Отчество]
# Фамилия-initial, trailing dot optional, whitespace between "Получатель"
# and the name varying (a single space in Fixture B, a newline in Fixture
# D). Anchored to the "Получатель" label itself -- without this anchor, a
# label-less generic pattern greedily swallows "Получатель" itself as the
# first-name token (it's a capitalized word shaped just like a first
# name); anchoring also scopes the match to the RECIPIENT specifically,
# never the sender ("Отправитель"). See _recipient_name_matches.
MASKED_NAME_PATTERN = re.compile(
    r"Получатель\s*([А-ЯЁ][а-яё]+)(?:\s+([А-ЯЁ][а-яё]+))?\s+([А-ЯЁ])\.?(?=\s|$)"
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
    """Ordered candidate patterns (260721-md0), first match wins -- see
    AMOUNT_CANDIDATES for why the new bank-label candidates are tried
    before the tight Мой Налог pattern rather than widening it."""
    for pattern in AMOUNT_CANDIDATES:
        match = pattern.search(text)
        if not match:
            continue
        digits = re.sub(r"\s", "", match.group(1))
        if digits.isdigit():
            return int(digits)
    return None


def _extract_reference_number(text: str) -> tuple[str | None, str | None]:
    """Ordered candidate extraction (260721-md0, most-universal-first,
    first match wins) so a dedup-worthy reference number is recognized
    across Мой Налог AND the real bank formats. Returns
    (normalized_value, source_label) -- the captured value is normalized
    by stripping ALL whitespace so a value that wrapped across two lines
    (SBP identifier) still yields a single stable dedup key."""
    for label, pattern in REFERENCE_NUMBER_CANDIDATES:
        match = pattern.search(text)
        if not match:
            continue
        normalized = re.sub(r"\s+", "", match.group(1))
        if normalized:
            return normalized, label
    return None, None


def _extract_chek_number(text: str) -> str | None:
    """Kept as the existing public name/return shape (used by check_pdf
    and scripts/check_receipt_pdf.py) -- now backed by the ordered
    multi-format candidate list (260721-md0) instead of only the Мой
    Налог pattern. Use _extract_reference_number directly when the
    source label is also needed."""
    return _extract_reference_number(text)[0]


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


def _recipient_name_matches(text: str, blogger: Blogger) -> bool:
    """Masked-name-tolerant recipient match (260721-md0), ALONGSIDE (not
    replacing) _seller_matches -- real bank receipts identify the
    recipient by NAME (sometimes masked), never by ИНН. If the blogger has
    no recipient_full_name on file there is nothing to disprove against,
    so this degrades to "not disprovable" (True), same precedent as
    _seller_matches's empty-ИНН case.

    Storage is free word order (Blogger.recipient_full_name column
    comment), so both match strategies below are order-tolerant:

    1. Full unmasked name (Fixture C, ALL CAPS) -- TOKEN-SET match: every
       stored token must appear as a whole word somewhere in the text,
       case-insensitive, in ANY order.
    2. Masked shape "Имя [Отчество] Фамилия-initial[.]" (Fixture B
       "Михаил М.", Fixture D "Артем Арслангович Б" -- trailing dot
       optional). Banks always print masked names in this fixed
       Имя-[Отчество]-Фамилия order, so every possible role-assignment of
       the free-order stored tokens is tried against that fixed shape:
       matches if the first-name token (and patronymic token, when the
       stored name has exactly 3 parts) match exactly, and some remaining
       stored token's FIRST LETTER equals the shown last-name initial.
    """
    stored_raw = (blogger.recipient_full_name or "").strip()
    if not stored_raw:
        return True

    stored_tokens = [tok.lower() for tok in stored_raw.split()]
    if not stored_tokens:
        return True

    text_lower = text.lower()
    text_words = set(re.findall(r"[a-zA-Zа-яёА-ЯЁ]+", text_lower))
    if all(token in text_words for token in stored_tokens):
        return True

    for match in MASKED_NAME_PATTERN.finditer(text):
        first_shown = match.group(1).lower()
        patronymic_shown = match.group(2).lower() if match.group(2) else None
        last_initial_shown = match.group(3).lower()

        for perm in itertools.permutations(stored_tokens):
            if len(perm) == 3:
                first_tok, mid_tok, last_tok = perm
                if (
                    patronymic_shown is not None
                    and first_tok == first_shown
                    and mid_tok == patronymic_shown
                    and last_tok[:1] == last_initial_shown
                ):
                    return True
            elif len(perm) == 2:
                first_tok, last_tok = perm
                if first_tok == first_shown and last_tok[:1] == last_initial_shown:
                    return True

    return False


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

    260721-md0: recipient verification passes if EITHER the ИНН
    (_seller_matches, Мой Налог) OR the recipient_full_name
    (_recipient_name_matches, masked/unmasked bank formats) is confirmed
    in the text. The two checks are gated by field PRESENCE, not a naive
    OR of the raw function calls -- each function already degrades to True
    when its OWN field is empty ("not disprovable"), so a naive OR would
    let an empty recipient_full_name (true for every blogger as of this
    migration) silently cancel out a genuinely WRONG ИНН. Only "nothing on
    file at all" degrades to not-disprovable; if exactly one field is on
    file and it doesn't match, that is still reported as
    recipient_mismatch, same as before this feature (zero regression).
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

    inn_on_file = bool(blogger.inn)
    name_on_file = bool(blogger.recipient_full_name)
    if not inn_on_file and not name_on_file:
        recipient_ok = True
    else:
        seller_positive = inn_on_file and _seller_matches(text, blogger)
        name_positive = name_on_file and _recipient_name_matches(text, blogger)
        recipient_ok = seller_positive or name_positive

    if not recipient_ok:
        return VerificationResult(
            outcome="recipient_mismatch",
            chek_number=chek_number,
            amount=amount,
            receipt_date=receipt_date,
        )

    if chek_number is None or amount is None:
        # 260721-md0: a bank/format not covered by any candidate in
        # REFERENCE_NUMBER_CANDIDATES/AMOUNT_CANDIDATES falls through to
        # HERE -- missing reference number and/or amount -- never a
        # silent wrong "ok".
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
