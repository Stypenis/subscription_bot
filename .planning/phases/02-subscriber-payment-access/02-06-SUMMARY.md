---
phase: 02-subscriber-payment-access
plan: 06
subsystem: payments
tags: [url-normalization, defensive-frontend, telegram-mini-app]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: publish()/update_compliance() payment_link write paths (Plans 03/04), openPaymentLink() (Plan 05 UI)
provides:
  - normalize_payment_link() helper in app/services/blogger_service.py, invoked at both payment_link write paths
  - URL-parse defense-in-depth guard in frontend/app.js openPaymentLink()
affects: [02-subscriber-payment-access, payments, ui]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Soft normalization (never rejection) for optional blogger-typed fields — normalize_payment_link mirrors validate_inn's non-blocking treatment (D-02/D-09)."
    - "Server-side normalization paired with a client-side defense-in-depth guard (belt-and-suspenders for a UAT-reported navigation defect)."

key-files:
  created: []
  modified:
    - app/services/blogger_service.py
    - frontend/app.js
    - tests/test_publish.py

key-decisions:
  - "normalize_payment_link() prepends https:// only when no case-insensitive http(s):// scheme is present; never alters an existing scheme (T-02-06-01)."
  - "Updated the pre-existing 'stored verbatim' test (Test D) rather than leaving it to fail — its schemeless fixture input now legitimately gets a scheme prepended under the new correct behavior."

patterns-established:
  - "New URL-format normalization on optional fields belongs in the service layer (save time), not in Pydantic schemas that are deliberately unconstrained at the request layer."

requirements-completed: [PAY-01]

coverage:
  - id: D1
    description: "A payment_link saved without an http(s):// scheme is stored with https:// prepended (both publish() and update_compliance() write paths), so tapping it opens the blogger's external link, never the app's own 404."
    requirement: "PAY-01"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_normalize_payment_link_unit_cases"
        status: pass
      - kind: integration
        ref: "tests/test_publish.py#test_payment_link_scheme_normalized_at_save_time"
        status: pass
    human_judgment: false
  - id: D2
    description: "publish() and update_compliance() never reject or block on payment_link (D-02/D-09 non-blocking design preserved) after normalization was added."
    requirement: "PAY-01"
    verification:
      - kind: integration
        ref: "tests/test_publish.py#test_publish_with_empty_compliance_fields_succeeds_and_returns_deep_link"
        status: pass
      - kind: integration
        ref: "tests/test_publish.py#test_payment_link_stored_verbatim_and_inn_format_checked_without_external_call"
        status: pass
    human_judgment: false
  - id: D3
    description: "openPaymentLink() refuses to navigate when the stored value fails URL parsing, showing a graceful alert instead (defense-in-depth for legacy/malformed links)."
    verification:
      - kind: other
        ref: "grep -c 'new URL(' frontend/app.js (1 occurrence, in openPaymentLink) + node --check frontend/app.js syntax check"
        status: pass
    human_judgment: true
    rationale: "No frontend test harness exists in this project for app.js (vanilla JS, no build step/test runner per CLAUDE.md's stack choice) — actual browser/Telegram in-app-browser navigation behavior needs a human tap-through to confirm the alert path and the valid-link path both work as intended."

# Metrics
duration: 25min
completed: 2026-07-12
status: complete
---

# Phase 2 Plan 06: Payment Link 404 Gap Closure Summary

**Save-time scheme normalization for payment_link (https:// prepended when missing) plus a client-side URL-parse guard, closing the 02-UAT.md test 1 defect where tapping "Ссылка на оплату" opened the Mini App's own backend 404 instead of the blogger's real payment link.**

## Performance

- **Duration:** 25 min
- **Started:** 2026-07-12T10:28:00Z
- **Completed:** 2026-07-12T10:53:37Z
- **Tasks:** 2 completed
- **Files modified:** 3

## Accomplishments
- Added `normalize_payment_link()` to `app/services/blogger_service.py`: strips whitespace, returns `None` for empty/blank input, prepends `https://` only when no `http(s)://` scheme is already present, leaves an already-schemed link unchanged.
- Wired the helper into both payment_link write paths — `publish()` and `update_compliance()` — so no save path is missed.
- Hardened `frontend/app.js`'s `openPaymentLink()` with a `new URL()` parse guard: on parse failure, shows a graceful `tg.showAlert` message and does not navigate, instead of handing an unparseable value to `tg.openLink()`/`window.open()`.
- Left the separate status-screen invite-link handler untouched (out of scope — it navigates a server-minted invite link, not a blogger-typed payment link).

## Task Commits

Each task was committed atomically:

1. **Task 1: Normalize payment_link scheme at save time (both write paths)** - `624aa0f` (feat)
2. **Task 2: Defense-in-depth URL-parse guard in openPaymentLink()** - `27baa41` (feat)

**Plan metadata:** (final docs commit follows this summary)

## Files Created/Modified
- `app/services/blogger_service.py` - Added `normalize_payment_link()` helper; wired into `publish()` and `update_compliance()`.
- `frontend/app.js` - `openPaymentLink()` now parses the link with `new URL()` before navigating, alerting instead of navigating on failure.
- `tests/test_publish.py` - Updated Test D's schemeless-link assertion to reflect normalization; added `test_payment_link_scheme_normalized_at_save_time` (the exact reported failure input class, `"pay.me/blogger"` → `"https://pay.me/blogger"`) and `test_normalize_payment_link_unit_cases` (direct unit coverage of the helper's edge cases).

## Decisions Made
- Normalization lives in the service layer only (not in `app/api/schemas.py`'s Pydantic models), per the plan's explicit instruction — `PublishIn`/`ComplianceUpdateIn` stay deliberately unconstrained at the request layer, matching the existing `validate_inn` pattern of soft, non-blocking treatment.
- Chose to fix (not skip) the pre-existing `test_payment_link_stored_verbatim_and_inn_format_checked_without_external_call` test whose fixture (`"не совсем ссылка, просто текст про оплату"`, no scheme) now legitimately gets `https://` prepended — its old "stored verbatim" assertion was testing exactly the buggy behavior this plan fixes, so updating it was necessary rather than a scope violation.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Updated pre-existing test assertion that encoded the reported bug's behavior**
- **Found during:** Task 1 (writing the normalization test)
- **Issue:** `tests/test_publish.py`'s existing Test D asserted `blogger.payment_link == raw_link` verbatim for a schemeless, non-URL string. Once `normalize_payment_link()` was wired in, this schemeless value now correctly gets `https://` prepended, so the old assertion would fail — the old test was effectively pinning the exact bug this plan closes.
- **Fix:** Updated the assertion to `blogger.payment_link == f"https://{raw_link}"` and adjusted the docstring/comment to describe the new normalized-but-otherwise-verbatim behavior.
- **Files modified:** `tests/test_publish.py`
- **Verification:** `python -m pytest tests/test_publish.py -x -q` — all 7 tests pass; full suite (`pytest tests/`) — all 44 tests pass, no regressions.
- **Committed in:** `624aa0f` (Task 1 commit)

---

**Total deviations:** 1 auto-fixed (1 bug fix to an existing test that encoded the pre-fix buggy behavior)
**Impact on plan:** Necessary for the plan's own `<verify>` step (`pytest tests/test_publish.py -x -q` must pass) to succeed against the corrected behavior. No scope creep — no other test files or endpoints touched.

## Issues Encountered
- No project virtualenv exists inside this git worktree (`.venv` is gitignored, present only in the main repo checkout at `/Users/tema/Desktop/subscription_bot/.venv`). Ran tests via that shared venv's Python interpreter (`/Users/tema/Desktop/subscription_bot/.venv/bin/python -m pytest`) against this worktree's code — no code or dependency changes were needed, purely an interpreter-path issue for this execution session.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- The reported PAY-01 defect (payment link opening the app's own 404) is closed at both the save-time (server) and navigation-time (client) layers.
- Recommended manual UAT re-check per the plan's `human_judgment: true` coverage item (D3): open the Mini App's payment screen for a blogger whose payment_link was saved without a scheme before this fix (a legacy row, if any exist in the test bot's data) to confirm the graceful alert path fires as expected, and re-run the original UAT test 1 steps (paste a schemeless link, publish, tap "Ссылка на оплату" as a subscriber) to confirm it now opens the external link correctly.
- No blockers for remaining Phase 2 gap-closure plans (02-07, 02-08).

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-12*

## Self-Check: PASSED

- FOUND: app/services/blogger_service.py
- FOUND: frontend/app.js
- FOUND: tests/test_publish.py
- FOUND: .planning/phases/02-subscriber-payment-access/02-06-SUMMARY.md
- FOUND commit: 624aa0f
- FOUND commit: 27baa41
