---
phase: 02-subscriber-payment-access
plan: 07
subsystem: payments
tags: [receipt-verification, pdf, fraud-prevention, uat-gap-closure]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: receipt_verification.check_pdf() / check_screenshot() (Plan 02), receipt_service.submit_receipt() orchestration (Plan 02)
provides:
  - "check_pdf() positive-evidence acceptance gate: outcome=ok requires both чек number AND amount extracted, plus amount matching expected_amount"
  - "Regression test proving a field-less PDF (ИНН present, no чек number, no amount) is rejected as unreadable"
affects: [02-08, phase-2-uat, security-review]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Fail-closed verification: automatic acceptance requires positive evidence extracted from untrusted input, not merely the absence of a detected violation"

key-files:
  created: []
  modified:
    - app/services/receipt_verification.py
    - tests/test_receipt_flow.py

key-decisions:
  - "Inserted the positive-evidence gate (chek_number is None or amount is None -> unreadable) after the recipient_mismatch check and before amount_mismatch, so duplicate/recipient_mismatch precedence is unchanged and amount_mismatch is only ever reached when both fields exist"
  - "check_screenshot left byte-for-byte untouched per D-02 (screenshots have no content verification by design, hash-dedup only) — explicitly out of scope for this gap-closure plan"

patterns-established: []

requirements-completed: [PAY-03]

coverage:
  - id: D1
    description: "check_pdf() requires positive evidence (чек number AND amount extracted, amount matching expected_amount) before returning outcome=ok; a field-less PDF now returns unreadable and grants no access"
    requirement: "PAY-03"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_pdf_with_no_extractable_fields_is_rejected_as_unreadable"
        status: pass
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_pdf_amount_mismatch_and_recipient_mismatch_never_grant"
        status: pass
    human_judgment: false

duration: 5min
completed: 2026-07-12
status: complete
---

# Phase 2 Plan 07: PDF Receipt Fail-Open Fix Summary

**Inverted check_pdf()'s acceptance logic so a PDF must yield positive evidence (both a чек number AND an amount, matching the price) before outcome=ok — closing the fraud gap where a field-less PDF unlocked provisional channel access.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-07-12T13:48Z (previous plan's docs commit)
- **Completed:** 2026-07-12T13:52:34+03:00
- **Tasks:** 1
- **Files modified:** 2

## Accomplishments
- `check_pdf()` now returns `outcome="ok"` only when a чек number was extracted, an amount was extracted, and that amount matches `expected_amount` — a PDF that extracts non-empty text but neither field (e.g. only the seller's ИНН) now returns `unreadable` and grants no channel access.
- Existing violation outcomes (`duplicate`, `recipient_mismatch`, `amount_mismatch`) and the genuine happy path are unchanged; ordering (unreadable-on-empty-text → duplicate → recipient_mismatch → new positive-evidence gate → amount_mismatch → ok) preserves all prior precedence.
- Wired the previously-unused `_NOT_AN_IMAGE_OR_PDF` fixture into a new regression test proving the fix.
- `check_screenshot()` is byte-for-byte unchanged (verified via diff) — the screenshot dedup-only fraud model (D-02) remains untouched, as scoped.

## Task Commits

TDD task — RED then GREEN, no refactor needed (change was minimal and clean on first pass):

1. **Task 1 RED: add failing test for field-less PDF rejection** - `8178862` (test)
2. **Task 1 GREEN: require positive evidence before check_pdf() returns ok** - `864c680` (feat)

**Plan metadata:** _(pending — final docs commit)_

## Files Created/Modified
- `app/services/receipt_verification.py` - `check_pdf()`: added a positive-evidence gate (`if chek_number is None or amount is None: return unreadable`) between the recipient_mismatch check and the amount_mismatch/ok decision; updated the docstring's order-of-checks description. No other function touched.
- `tests/test_receipt_flow.py` - Added `test_pdf_with_no_extractable_fields_is_rejected_as_unreadable`, monkeypatching `_extract_text_from_pdf` to return text containing the seeded blogger's ИНН but no "Чек №" token and no "Итого"/"Сумма" line, submitted via `receipt_service.submit_receipt` with `file_bytes=_NOT_AN_IMAGE_OR_PDF`; asserts `outcome="unreadable"` and `invite_link is None`.

## Decisions Made
- Positive-evidence gate placed after `recipient_mismatch`/before `amount_mismatch` so a чек-number-and-amount-less PDF from a mismatched seller is still reported as `recipient_mismatch` (existing precedence unchanged), and `amount_mismatch` is only ever reachable once both fields are confirmed present.
- No change to `_extract_amount`, `_extract_chek_number`, `_seller_matches`, the regex constants, or `check_screenshot` — scope held exactly to the PDF acceptance-logic inversion the plan specified.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The receipt fraud-surface gap from 02-UAT.md test 2 (severity blocker) is closed for the PDF path; automatic PDF verification is now fail-closed on missing evidence.
- Screenshot path remains intentionally content-unverified (D-02) — not a regression, a documented MVP fraud-model boundary, unchanged by this plan.
- Ready for 02-08 (remaining gap-closure plan) and the next full 02-UAT pass to confirm test 2 now passes.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-12*

## Self-Check: PASSED

- FOUND: app/services/receipt_verification.py
- FOUND: tests/test_receipt_flow.py
- FOUND: .planning/phases/02-subscriber-payment-access/02-07-SUMMARY.md
- FOUND commit: 8178862 (test)
- FOUND commit: 864c680 (feat)
