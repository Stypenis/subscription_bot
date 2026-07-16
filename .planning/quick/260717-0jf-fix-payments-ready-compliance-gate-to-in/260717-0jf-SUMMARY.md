---
phase: quick-260717-0jf
plan: 01
subsystem: payments
tags: [compliance-gate, payments_ready, fastapi, sqlalchemy]

# Dependency graph
requires:
  - phase: Phase 2 (compliance/payments)
    provides: can_accept_payments() gate, self-employment attestation fields
provides:
  - can_accept_payments() now requires payment_link in addition to inn + self_employed_attested
  - Compliance-incomplete DM copy names the missing payment link
affects: [phase-04-billing, subscriber-payment-flow]

# Tech tracking
tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified:
    - app/services/blogger_service.py
    - app/api/blogger.py
    - tests/test_settings_and_gate.py
    - tests/test_publish.py

key-decisions:
  - "can_accept_payments() is a strict three-field AND (inn, self_employed_attested, payment_link) — no partial-credit states"
  - "Fixed test_publish_with_complete_compliance_sends_no_dm (Rule 1): it encoded the pre-fix two-field definition of 'complete compliance', which is exactly the bug this plan closes"

patterns-established: []

requirements-completed: [COMP-01, D-03]

coverage:
  - id: D1
    description: "can_accept_payments() returns False when inn + self_employed_attested are set but payment_link is empty/None, True once all three are present"
    requirement: "COMP-01"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_payment_gate_is_false_until_self_attestation_complete_then_true"
        status: pass
    human_judgment: false
  - id: D2
    description: "GET /api/blogger/settings payments_ready reflects the gate end-to-end via the compliance PATCH endpoint"
    requirement: "D-03"
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_payments_ready_reflects_compliance_gate"
        status: pass
    human_judgment: false
  - id: D3
    description: "Publish-time DM fires when compliance is incomplete due to a missing payment link (previously silently treated as 'complete')"
    requirement: "COMP-01"
    verification:
      - kind: integration
        ref: "tests/test_publish.py#test_publish_with_missing_payment_link_sends_warning_dm"
        status: pass
      - kind: integration
        ref: "tests/test_publish.py#test_publish_with_complete_compliance_sends_no_dm"
        status: pass
    human_judgment: false
  - id: D4
    description: "Compliance-incomplete DM copy names the missing payment link"
    requirement: "COMP-01"
    verification:
      - kind: unit
        ref: "grep 'ссылк' app/api/blogger.py (per plan's automated verify step)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Frontend compliance banner already mentions the missing payment link; no code edit required"
    verification: []
    human_judgment: true
    rationale: "Confirmed by direct source read (frontend/index.html line 128, frontend/app.js lines 833/864) rather than an automated test — no behavior changed, so nothing to assert against, but worth a human eyeballing the banner text is still accurate."

duration: 12min
completed: 2026-07-17
status: complete
---

# Quick Task 260717-0jf: Fix payments_ready compliance gate to include payment_link Summary

**can_accept_payments() now requires a non-empty payment_link alongside ИНН + self-employment attestation, closing a gap where payments_ready could flip true with no way to actually pay the blogger.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-07-17T00:26:00Z
- **Completed:** 2026-07-17T00:38:00Z
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- `can_accept_payments()` in `app/services/blogger_service.py` is now a strict three-part gate (inn AND self_employed_attested AND payment_link), consumed unchanged by `get_settings()`'s `payments_ready`, subscriber `payment_info` eligibility, and the publish-time compliance DM
- `_COMPLIANCE_INCOMPLETE_DM_MESSAGE` in `app/api/blogger.py` now names the missing payment link alongside the self-employment data
- Confirmed (no edit needed) that `frontend/index.html`'s compliance banner already says "Заполните данные о самозанятости и ссылку на оплату…" and `frontend/app.js` only toggles banner visibility on `payments_ready` — no independently-composed copy to update
- Extended Test D in `tests/test_settings_and_gate.py` to cover the new payment-link-missing False case
- Fixed a test in `tests/test_publish.py` that encoded the old (buggy) two-field definition of "complete compliance", and added a new test asserting the publish-time DM fires when only the payment link is missing

## Task Commits

Each task was committed atomically:

1. **Task 1: Add payment_link to the compliance gate and update the DM copy** - `58e228b` (fix)
2. **Task 2: Extend the gate tests for the payment-link requirement** - `c7fa6b2` (test)

**Plan metadata:** commit handled separately by orchestrator per this quick task's constraints (SUMMARY.md/STATE.md not committed by this agent).

## Files Created/Modified
- `app/services/blogger_service.py` - `can_accept_payments()` now also requires `bool(blogger.payment_link)`; docstring updated to describe the three-part condition
- `app/api/blogger.py` - `_COMPLIANCE_INCOMPLETE_DM_MESSAGE` now names the missing payment link
- `tests/test_settings_and_gate.py` - Test D extended with the payment-link-missing False assertion before the final True assertion
- `tests/test_publish.py` - Fixed `test_publish_with_complete_compliance_sends_no_dm` to supply a real payment_link (making it genuinely "complete"); added `test_publish_with_missing_payment_link_sends_warning_dm` covering the newly-caught gap case

## Decisions Made
- Kept the gate as a plain boolean AND of three conditions rather than introducing a richer "compliance status" enum — matches the existing pattern (`SettingsOut.payments_ready` is already a boolean) and the plan's scope (COMP-01/D-03 don't ask for a status breakdown)
- Left `tests/test_offer_and_payment_info.py` untouched per the plan's explicit instruction — its `_seed_blogger` helper already sets `payment_link` on every seeded blogger, so its compliant/non-compliant expectations were already correct under the new gate

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Fixed `test_publish_with_complete_compliance_sends_no_dm` asserting the pre-fix compliance definition**
- **Found during:** Task 2 (running the full test suite, not just the two files the plan named)
- **Issue:** This test in `tests/test_publish.py` (not listed in the plan's `files_modified`) posted `inn` + `attested: True` with an empty `payment_link` and asserted NO warning DM was sent — i.e., it encoded the exact bug this plan closes ("complete compliance" without a payment link). After Task 1's gate change, this scenario now correctly triggers the DM, so the test failed.
- **Fix:** Updated the test to supply a real `payment_link`, making it a genuinely complete-compliance case (no DM, as originally intended). Added a new test, `test_publish_with_missing_payment_link_sends_warning_dm`, asserting the DM now fires and its copy mentions the missing link when only `payment_link` is absent.
- **Files modified:** `tests/test_publish.py`
- **Verification:** Full suite (`pytest -q`) — 110 passed, 0 failed
- **Committed in:** `c7fa6b2` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 bug fix, Rule 1)
**Impact on plan:** Necessary correctness fix directly caused by Task 1's gate change; not scope creep — this test lived outside the plan's `files_modified` but tested the exact code path the plan changed, and the plan's own success criteria require the full test suite (not just the two named files) to stay green.

## Issues Encountered
- Running only the plan's named verify command (`test_settings_and_gate.py` + `test_offer_and_payment_info.py`) passed, but the broader `pytest -q` run (required by this quick task's constraints) surfaced the `test_publish.py` failure above — resolved per Rule 1.
- `python` was not on PATH in this environment (`command not found: python`); used the project's `.venv/bin/python` (found via `.venv/pyvenv.cfg`) for all test runs instead.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The compliance gate is now honest end-to-end: `payments_ready` (Settings), subscriber `payment_info` eligibility, and the publish-time DM all agree on what "complete" means.
- No blockers for Phase 04 remaining work; this closes a real gap that would have silently dead-ended subscribers for any blogger who filled in ИНН/attestation before adding a payment link.

---
*Phase: quick-260717-0jf*
*Completed: 2026-07-17*

## Self-Check: PASSED

All modified files (`app/services/blogger_service.py`, `app/api/blogger.py`, `tests/test_settings_and_gate.py`, `tests/test_publish.py`) and the SUMMARY.md itself exist on disk. Both task commits (`58e228b`, `c7fa6b2`) verified present in git log. Full test suite (`pytest -q`) confirmed green: 110 passed, 0 failed.
