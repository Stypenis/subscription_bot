---
phase: 260720-0fk-fix-receipt-intake
plan: 01
subsystem: payments
tags: [receipt-intake, subscription-gate, sqlalchemy, aiogram, pytest]

requires:
  - phase: 260719-mt8/n67
    provides: the live daily sweep_resubmissions job whose eviction risk this fix closes
provides:
  - "A legitimate-payment-expected gate on receipt intake: an active subscriber far from renewal sending an unrelated photo is no longer treated as a payment receipt"
  - "SubscriptionAlreadyActiveError exception type + friendly bot reply for the blocked case"
affects: [receipt-intake, subscription-lifecycle, sweep-jobs]

tech-stack:
  added: []
  patterns: ["Typed exception raised before any DB mutation to make a guarantee structural, not just tested"]

key-files:
  created:
    - tests/test_receipt_gate.py
  modified:
    - app/services/receipt_service.py
    - app/bot/handlers.py

key-decisions:
  - "Gate reuses subscription_service.RENEWAL_REQUEST_WINDOW (no new window constant) so the intake gate is the exact mirror of sweep_renewal_requests()'s own prompt window"
  - "Gate is scoped to (subscriber, target-blogger) pair via Subscription lookup, not a global subscriber flag, so an active sub to blogger A never blocks a genuine first payment to blogger B"

patterns-established:
  - "Raise the typed exception BEFORE any Payment insert or Subscription mutation so a 'nothing was touched' guarantee is structural, matching the existing NoTargetBloggerError/InvalidReceiptFileError shape in receipt_service.py"

requirements-completed: [FIX-RECEIPT-GATE-01]

coverage:
  - id: D1
    description: "Active subscriber far from expiry (>RENEWAL_REQUEST_WINDOW) sending an unrelated photo is blocked: SubscriptionAlreadyActiveError raised, zero Payment rows, no grant"
    requirement: FIX-RECEIPT-GATE-01
    verification:
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_active_far_from_expiry_blocks_receipt_with_no_payment_or_grant"
        status: pass
    human_judgment: false
  - id: D2
    description: "Five legitimate flows (no row, active-within-window, provisional, grace, revoked) all still return outcome=ok, exactly as before"
    requirement: FIX-RECEIPT-GATE-01
    verification:
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_active_within_renewal_window_still_accepts_receipt"
        status: pass
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_no_existing_subscription_row_still_accepts_first_payment"
        status: pass
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_provisional_subscription_still_accepts_resubmission"
        status: pass
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_grace_subscription_still_accepts_renewal_receipt"
        status: pass
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_revoked_subscription_still_accepts_resubscribe_receipt"
        status: pass
    human_judgment: false
  - id: D3
    description: "Bot handler replies with the friendly no-payment-needed message on SubscriptionAlreadyActiveError and never reaches the blogger review DM"
    requirement: FIX-RECEIPT-GATE-01
    verification:
      - kind: unit
        ref: "tests/test_receipt_gate.py#test_handler_replies_with_already_active_message_and_skips_review_dm"
        status: pass
    human_judgment: false
  - id: D4
    description: "Full regression: entire pytest suite (132 tests, including unchanged test_receipt_flow.py) passes with the gate in place"
    verification:
      - kind: unit
        ref: "python -m pytest -q (132 passed)"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-0fk: Fix receipt intake accepting any photo as a payment Summary

**Gated `submit_receipt` so a message is only treated as a genuine payment receipt when a payment is legitimately expected — closes a spurious-Payment path that could downgrade an already-active subscriber and feed the live daily eviction sweep.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-07-19T21:15:00Z
- **Completed:** 2026-07-19T21:27:00Z
- **Tasks:** 3
- **Files modified:** 3 (2 source, 1 new test file)

## Accomplishments
- Added `SubscriptionAlreadyActiveError` to `app/services/receipt_service.py`, raised BEFORE the Payment insert when an existing Subscription for the (subscriber, blogger) pair is `active` and `expires_at` is beyond `subscription_service.RENEWAL_REQUEST_WINDOW` — no Payment row, no Subscription mutation, no grant call for that case
- Wired `app/bot/handlers.py`'s `_handle_incoming_receipt` to catch the new exception, reply with a friendly no-payment-needed message, and return before `_send_review_dm` (no spurious blogger DM)
- Added `tests/test_receipt_gate.py` with 7 tests: the blocked case, all five legitimate accept flows (no row, within-window active, provisional, grace, revoked), and the handler-wiring case
- Full suite regression: 132/132 tests pass, including the unchanged `test_receipt_flow.py` (first-payment grant, duplicate, PDF mismatches, already-a-member, grant-failure)

## Task Commits

Each task was committed atomically:

1. **Task 1: Gate submit_receipt behind a legitimate-payment-expected check** - `d345f3a` (feat)
2. **Task 2: Wire the bot handler to reply and skip the review DM on the new exception** - `f896723` (feat)
3. **Task 3: Full-suite regression** - no code changes; verification-only, confirmed 132/132 passing

## Files Created/Modified
- `app/services/receipt_service.py` - Added `SubscriptionAlreadyActiveError` exception class and the gate query/condition in `submit_receipt`, inserted after subscriber resolution and before the Payment-insert block
- `app/bot/handlers.py` - Added `_ALREADY_ACTIVE_MESSAGE` constant and an `except receipt_service.SubscriptionAlreadyActiveError` clause in `_handle_incoming_receipt`
- `tests/test_receipt_gate.py` (new) - 7 tests covering the gate's blocked case, five accept cases, and handler wiring

## Decisions Made
- Reused `subscription_service.RENEWAL_REQUEST_WINDOW` exactly (no new window constant introduced) — confirmed via `grep -n "WINDOW" app/services/receipt_service.py`, only references to the existing constant
- Kept the gate scoped to the exact (subscriber, blogger) Subscription row via the same query pattern `_upsert_provisional_subscription` already uses, so an active subscription to a different blogger never blocks a genuine first payment elsewhere

## Deviations from Plan

None — plan executed exactly as written. The derived gate condition (active AND expires_at not None AND beyond RENEWAL_REQUEST_WINDOW) was implemented verbatim; no threshold was improvised.

## Issues Encountered
None. All three tasks completed on the first pass; no auto-fixes were needed.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The receipt-intake entry point now structurally cannot downgrade an active, far-from-renewal subscription via a spurious photo — closes the eviction risk flagged against the live `sweep_resubmissions` job (T-0fk-01/T-0fk-02 in the plan's threat register)
- `channel_access`, the sweep functions, and `app/scheduler.py` were untouched, per plan constraints
- No blockers for follow-up work

---
*Quick task: 260720-0fk-fix-receipt-intake-accepting-any-photo-d*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: app/services/receipt_service.py
- FOUND: app/bot/handlers.py
- FOUND: tests/test_receipt_gate.py
- FOUND: commit d345f3a
- FOUND: commit f896723
