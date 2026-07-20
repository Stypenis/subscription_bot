---
phase: quick-260720-pln
plan: 260720-pln
subsystem: payments
tags: [python, fastapi, sqlalchemy, payment-link, validation]

requires: []
provides:
  - normalize_payment_link now returns None for a bare http(s):// scheme with nothing after it (e.g. "https://"), instead of accepting it verbatim as a "valid" link
affects: []

tech-stack:
  added: []
  patterns:
    - "normalize_payment_link strips a detected scheme before checking whether anything meaningful remains, closing the gap where a bare scheme alone passed the old startswith-only check"

key-files:
  created: []
  modified:
    - app/services/blogger_service.py
    - tests/test_publish.py

key-decisions:
  - "Kept this a pure normalization fix (D-02/D-09 preserved) -- a bare-scheme input now normalizes to None, treated identically to empty/whitespace input, not a new blocking rule on publish/save"

patterns-established:
  - "Any future scheme-detection logic in this function should check for meaningful content AFTER the scheme, not just presence of the scheme prefix, per this bug's root cause"

requirements-completed: []

coverage:
  - id: D1
    description: "normalize_payment_link('https://') and normalize_payment_link('http://') (and case-insensitive/whitespace variants) return None instead of the bare scheme string"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_normalize_payment_link_unit_cases"
        status: pass
    human_judgment: false
  - id: D2
    description: "can_accept_payments() stays False when payment_link was saved via a bare-scheme input that normalized to None, even with inn + attestation complete"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_can_accept_payments_stays_false_when_payment_link_was_bare_scheme"
        status: pass
    human_judgment: false
  - id: D3
    description: "Full backend test suite still passes with no regressions"
    verification:
      - kind: unit
        ref: "PYTHONPATH=. .venv/bin/pytest -q"
        status: pass
    human_judgment: false

duration: 10min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-pln: Reject bare-scheme payment links Summary

**Fixed `normalize_payment_link()` to return `None` for a payment-link input that is only a bare `http://`/`https://` scheme with nothing after it, closing a gap where typing exactly `https://` was accepted verbatim as a "valid" link and flipped `payments_ready` to true even though the link resolves nowhere.**

## Performance

- **Duration:** ~10 min
- **Completed:** 2026-07-20
- **Tasks:** 2/2
- **Files modified:** 2 (`app/services/blogger_service.py`, `tests/test_publish.py`)

## Accomplishments
- `normalize_payment_link()` now strips a detected `http://`/`https://` scheme (case-insensitive) and checks whether anything meaningful remains after it; if not, returns `None` -- exactly as it already does for `None`/empty/whitespace-only input
- An already-schemed link with real content after the scheme is still returned trimmed and unchanged (T-02-06-01 preserved)
- Added 5 new assertions to `test_normalize_payment_link_unit_cases` covering bare-scheme, case-insensitive (`HTTPS://`), and trailing-whitespace-after-scheme (`https:// `) inputs
- Added `test_can_accept_payments_stays_false_when_payment_link_was_bare_scheme`, confirming the `can_accept_payments()` gate stays `False` when `payment_link` ended up `None` from a bare-scheme save, even with `inn` + `self_employed_attested` both complete -- mirrors `test_settings_and_gate.py`'s direct-construction unit-test pattern

## Task Commits

Each task was committed atomically:

1. **Task 1: Fix `normalize_payment_link` to reject bare-scheme input** - `98cb190` (fix)
2. **Task 2: Add test coverage** - `bf4de01` (test)

_No TDD tasks -- plan specified the exact implementation and test assertions up front (target implementation was already decided, not re-derived)._

## Files Created/Modified
- `app/services/blogger_service.py` - `normalize_payment_link()` now detects and strips a leading http(s):// scheme, then returns `None` if nothing meaningful remains after it
- `tests/test_publish.py` - Extended `test_normalize_payment_link_unit_cases` with 5 bare-scheme assertions; added `test_can_accept_payments_stays_false_when_payment_link_was_bare_scheme`

## Decisions Made
- Followed the plan's already-decided implementation verbatim (scheme-strip-then-check-remainder logic, exact test assertions) -- no re-derivation needed
- For the new `can_accept_payments` test, constructed a `Blogger` directly (no DB/HTTP round-trip) mirroring `test_settings_and_gate.py`'s `test_payment_gate_is_false_until_self_attestation_complete_then_true` pattern, since that is the existing precedent for unit-testing this function

## Deviations from Plan

None - both tasks executed exactly as the plan's "Target implementation" specified (function body, docstring, and test assertions were all pre-decided in the plan text).

---

**Total deviations:** 0
**Impact on plan:** None -- both tasks completed exactly as specified.

## Issues Encountered
The project's `.venv` lives only in the main repo checkout, not in this worktree, and the worktree also lacks a `.env` file (env vars are normally loaded from it). Ran verification/tests using the main repo's `.venv/bin/python`/`.venv/bin/pytest` with `PYTHONPATH=.` from inside the worktree directory (so the worktree's code is what actually executes and gets tested) -- `tests/conftest.py` already sets the required `BOT_TOKEN`/`DATABASE_URL`/etc. env vars via `os.environ.setdefault(...)` before any `app.*` import, so `pytest` needed no extra env setup; the standalone Task 1 verification script (run outside pytest, no conftest) needed the same env vars passed inline on the command line to avoid `pydantic_settings` validation errors. No code or behavior impact -- purely a local verification-environment workaround.

## User Setup Required

None - no external service configuration required. Backend-only change; per the plan's own note, the `web` service's `uvicorn` process does not run with `--reload`, so a Railway redeploy (`railway up --service web`) is needed to take effect in production -- not run by this executor per orchestrator instruction (deploy is a separate step the orchestrator handles after reviewing).

## Next Phase Readiness
- Full backend test suite passes 135/135 (134 existing + 1 new test function, plus 5 new assertions folded into the existing unit-cases test) -- 0 failures
- `can_accept_payments()` behavior for the already-complete/already-broken cases is unchanged; only the "bare scheme" edge case's classification changed (was incorrectly `payments_ready`-eligible, now correctly is not)
- Ready for the orchestrator's merge + deploy step

---
*Plan: 260720-pln*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: app/services/blogger_service.py
- FOUND: tests/test_publish.py
- FOUND: .planning/quick/260720-pln-reject-bare-scheme-payment-link/260720-pln-SUMMARY.md
- FOUND commit: 98cb190
- FOUND commit: bf4de01
