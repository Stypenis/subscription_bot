---
quick_id: 260720-rdt
description: Extract the receipt's own date/time from PDF chek text as an informational (non-blocking) signal shown to the blogger alongside the existing message-date, to help catch reused/backdated receipts
date: 2026-07-20
---

# Quick Task 260720-rdt: Receipt-date extraction (informational, non-blocking)

## Context

User asked to investigate whether the bot can automatically check the receipt's own date (per 422-ФЗ Article 14, "дата и время расчёта" is a legally required field on every "Мой Налог" чек) and use it to help catch duplicates/reuse, and asked whether duplicate protection should be DB-level.

**Research findings (this session, via WebSearch/WebFetch/GitHub source inspection — real Мой Налог PDF samples could NOT be obtained: `lknpd.nalog.ru` is unreachable from this environment, likely geo-restricted, and no public source posts full receipt text for privacy reasons):**

1. **Duplicate protection is ALREADY DB-level, not just app-layer** — confirmed via `app/db/models.py` `Payment.__table_args__`: `UniqueConstraint("blogger_id", "chek_number")` and `UniqueConstraint("blogger_id", "file_hash")`. Postgres allows multiple NULLs so a screenshot's null `chek_number` and a PDF's null `file_hash` never false-collide, and a concurrent-race duplicate is caught at insert time, not just via an app-layer pre-check. **Nothing to fix here** — already correct.

2. **"Итого" (the amount field label) is independently confirmed accurate** — found a direct quote from a tax-advice article: "Сумму для расчёта налогооблагаемого дохода смотрите в строке «Итого» в чеке." The existing `AMOUNT_PATTERN` in `receipt_verification.py` targeting "Итого"/"Сумма" is very likely correct.

3. **The receipt number is a UUID-like alphanumeric string in the real API** (`approvedReceiptUuid`, e.g. `"204cpexfvx"`), confirmed via the open-source `shoman4eg/moy-nalog` API client's DTO source. The existing `CHEK_NUMBER_PATTERN`'s capture group (`[\w-]+`) already handles this shape fine — but whether the PDF actually prints a "Чек №"-style label before this UUID, or prints it completely unlabeled, could NOT be confirmed.

4. **Date/time has NO extraction logic at all currently** — `receipt_verification.py` has zero regex or extraction targeting the receipt's own date, despite it being a legally mandatory field. This is the concrete, actionable gap this quick task closes.

**Given the exact printed date label/format is unconfirmed (same LOW-confidence situation the module's own docstring already flags for amount/чек-number), this must be a PURELY INFORMATIONAL addition — extracted best-effort and shown to the blogger for their own manual comparison, NEVER used to auto-reject a receipt.** Auto-rejecting on an unverified regex guess risks a false positive blocking a real paying subscriber, which is strictly worse than the current status quo of not checking date at all — this mirrors the project's own established philosophy throughout `receipt_verification.py`/`blogger_service.py` (e.g. `normalize_payment_link`'s docstring: "NORMALIZES rather than rejects", `validate_inn`'s docstring: "MUST never be used to block").

**What this adds:** the blogger already sees the Telegram *message's* send date in the review-queue DM (`_review_queue_text` in `app/bot/handlers.py`, "Дата: DD.MM.YYYY HH:MM", added by quick-260717-0ud). This task adds a SECOND line showing the receipt's OWN printed date (when extractable), so the blogger can eyeball whether they roughly match — e.g. a receipt dated weeks before an unusually-timed resubmission is a manual red flag for the human reviewer, who already makes the final call on every receipt regardless of automatic checks.

<files_to_read>
- .planning/STATE.md (read the quick-260717-0ud row for the existing message-date-in-review-queue precedent this extends)
- ./.claude/CLAUDE.md (project payment-model constraints — MUST stay non-blocking per the philosophy above)
- app/services/receipt_verification.py (full file — read the existing `AMOUNT_PATTERN`/`CHEK_NUMBER_PATTERN`/`_extract_amount`/`_extract_chek_number`/`VerificationResult`/`check_pdf` to mirror the exact same best-effort, non-raising pattern for the new date field)
- app/services/receipt_service.py (read `submit_receipt`, ~line 187-270, where `check_pdf` is called and `Payment` rows are constructed — `message_date` is already an available parameter here)
- app/db/models.py (read the `Payment` class in full, ~line 238-321, to add the new nullable column in the same style as `chek_number`/`amount_extracted`)
- app/bot/handlers.py (read `_review_queue_text`, ~line 568, and its 2 call sites at ~347/475, to add the new informational line)
- alembic/versions/5aec6a53332d_add_subscriber_name_username.py (read as a template for writing a new additive, nullable-column migration in this project's exact style)
- tests/test_publish.py or wherever `receipt_verification`/`check_pdf` tests currently live (grep for `check_pdf` across tests/ to find the right test file and existing test patterns to extend)
</files_to_read>

## Target implementation (design already decided, do not re-derive)

**1. `app/services/receipt_verification.py`:**
- Add `RECEIPT_DATE_PATTERN` — a best-effort regex for a Russian date, optionally with time: `r"(\d{2}\.\d{2}\.\d{4})(?:[,\s]+(\d{2}:\d{2}))?"` (matches `DD.MM.YYYY` optionally followed by `HH:MM`). Do not require a specific label prefix (no known label text to anchor on) — just the first date-shaped token in the extracted text. Document in a comment that this is unlabeled/unanchored specifically because the real label text could not be confirmed (link back to this quick task's research).
- Add `_extract_receipt_date(text: str) -> str | None` — returns the matched date (and time, if present) as a plain string exactly as found (e.g. `"09.07.2026 21:18"` or `"09.07.2026"`), not a parsed `datetime` (parsing/timezone assumptions would be another unverified guess layered on top — keep it a raw display string only, the blogger does the comparison visually). Returns `None` on no match, same pattern as the other `_extract_*` helpers.
- Add `receipt_date: str | None = None` field to `VerificationResult`.
- In `check_pdf()`, call `_extract_receipt_date(text)` and include it in every returned `VerificationResult` (all branches — duplicate/recipient_mismatch/unreadable/amount_mismatch/ok), same as `chek_number`/`amount` already are. **Do NOT add any new branch/condition based on this field — it must never affect which outcome is returned.**

**2. `app/db/models.py`, `Payment` class:**
- Add one new nullable column, placed next to `amount_extracted` for consistency:
```python
receipt_date_extracted: Mapped[str | None] = mapped_column(String, nullable=True)
```

**3. New Alembic migration** (additive, nullable column — same low-risk shape as `5aec6a53332d_add_subscriber_name_username.py`):
- `alembic revision --autogenerate -m "add receipt_date_extracted to payments"`, review the generated migration, confirm it only adds this one nullable column.

**4. `app/services/receipt_service.py`, `submit_receipt`:**
- Thread `result.receipt_date` through to the `Payment(...)` construction as `receipt_date_extracted=result.receipt_date`.

**5. `app/bot/handlers.py`, `_review_queue_text`:**
- Add a new optional parameter `receipt_date_extracted: str | None = None`.
- When not `None`, add a line to the returned text (right after the existing "Дата: ..." message-date line) — something like:
  ```
  Дата на чеке: {receipt_date_extracted} (сверьте вручную — автоматическое распознавание даты не гарантировано)
  ```
- Update both call sites (~347, ~475) to pass `payment.receipt_date_extracted` (or the freshly-computed `result.receipt_date` if that's more directly in scope at each call site — check which value is actually available at each location before deciding).

## Tasks

### Task 1: Add date extraction to receipt_verification.py

**Files:** `app/services/receipt_verification.py`

**Action:** Add `RECEIPT_DATE_PATTERN`, `_extract_receipt_date()`, the `receipt_date` field on `VerificationResult`, and wire it into every `check_pdf()` return branch — per "Target implementation" §1 above.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/python -c "
from app.services.receipt_verification import _extract_receipt_date
assert _extract_receipt_date('Чек №123 от 09.07.2026 21:18 Итого 500 руб') == '09.07.2026 21:18'
assert _extract_receipt_date('дата 09.07.2026') == '09.07.2026'
assert _extract_receipt_date('нет даты тут') is None
print('OK')
"
```

**Done when:** the script prints `OK`.

### Task 2: Add the DB column and migration

**Files:** `app/db/models.py`, new file in `alembic/versions/`

**Action:** Add `receipt_date_extracted` column per "Target implementation" §2, generate and review the migration per §3.

**Verify:**
```bash
alembic upgrade head && alembic current
```
Run against a local/test DB — confirm it applies cleanly with no errors, and `alembic downgrade -1 && alembic upgrade head` round-trips cleanly too (standard reversibility check for an additive nullable column).

**Done when:** migration applies and reverses cleanly, `Payment.receipt_date_extracted` is queryable.

### Task 3: Thread the field through submit_receipt and the review-queue DM

**Files:** `app/services/receipt_service.py`, `app/bot/handlers.py`

**Action:** Per "Target implementation" §4/§5 — persist the extracted date on the `Payment` row, and show it (only when non-`None`) as an extra informational line in the review-queue DM, clearly labeled as needing manual verification.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/pytest -q
```

**Done when:** full suite passes (expect the existing count + any new tests added for this task, 0 failures).

## Notes

- This is entirely additive/optional — no existing pass/fail behavior of `check_pdf()` changes. If `_extract_receipt_date` never matches anything on a real receipt (because the real format turns out to differ), the worst case is simply that the new review-queue line never appears — never a false rejection.
- Once a real receipt sample is eventually available (via `scripts/check_receipt_pdf.py --show-text`, created earlier this session), revisit `RECEIPT_DATE_PATTERN` for accuracy — same "Revisit once a real sample is available" caveat the module's docstring already carries for amount/чек-number.
- Do not deploy this to Railway without running the migration on Railway's production DB first (`alembic upgrade head` runs automatically on every deploy per this project's `railway.json` start command — confirm that by reading it — so a normal `railway up` should apply it, but double-check the deploy logs show the migration ran before considering this live).
