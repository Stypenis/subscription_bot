---
phase: quick-260716-rgz
plan: 01
subsystem: api
tags: [aiogram, telegram-exceptions, fastapi, fail-safe]

# Dependency graph
requires:
  - phase: quick-260715-lgf
    provides: "_live_bot_is_admin fail-safe wrapper and #channel-admin-banner on the Settings screen"
provides:
  - "Exception-type-based branching in _live_bot_is_admin distinguishing definitive Telegram-reported bot removal from transient/ambiguous errors"
affects: [blogger-settings, channel-admin-banner]

# Tech tracking
tech-stack:
  added: []
  patterns: ["Match aiogram exception TYPE (not message substring) to decide definitive-vs-transient outcomes; keep the broad except Exception fail-safe as the last, transient-only branch"]

key-files:
  created: []
  modified:
    - app/api/blogger.py
    - tests/test_settings_and_gate.py

key-decisions:
  - "Match on exception TYPE (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest), not message text -- the exact Telegram HTTP status/message for a fully-removed channel bot is not verifiable offline, but the type set covers all of HTTP 400/403/404 per aiogram's own status->exception mapping"
  - "Specific except clause for the definitive set is inserted BEFORE the existing generic except Exception: return True, so ordering is load-bearing and documented in a code comment"
  - "channel_service.is_still_admin left completely untouched (signature and behavior) -- the distinction lives entirely in the _live_bot_is_admin wrapper, its sole caller"

patterns-established: []

requirements-completed: [QUICK-260716-rgz]

coverage:
  - id: D1
    description: "_live_bot_is_admin returns False when is_still_admin raises TelegramForbiddenError, TelegramNotFound, or TelegramBadRequest (definitive bot removal -- banner fires)"
    requirement: "QUICK-260716-rgz"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_bot_admin_false_on_forbidden_error"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_bot_admin_false_on_bad_request_error"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_bot_admin_false_on_not_found_error"
        status: pass
    human_judgment: false
  - id: D2
    description: "_live_bot_is_admin still returns True (fail-safe) for asyncio.TimeoutError and the existing generic-Exception transient case, never 500s"
    requirement: "QUICK-260716-rgz"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_bot_admin_failsafe_true_on_timeout"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_bot_admin_failsafe_true_on_api_error"
        status: pass
    human_judgment: false
  - id: D3
    description: "Live confirmation: removing the bot entirely from a real test channel now shows #channel-admin-banner on Settings reload after a uvicorn restart"
    verification: []
    human_judgment: true
    rationale: "Requires a live Telegram channel + bot removal + uvicorn restart + visual confirmation of the banner in the Mini App -- cannot be exercised by the automated test suite. This is the same outstanding live checkpoint already tracked against quick-260715-lgf in STATE.md; this plan only fixes the logic bug that was blocking it from ever firing."

# Metrics
duration: 3min
completed: 2026-07-16
status: complete
---

# Quick Task 260716-rgz: Distinguish definitive bot-removal from transient errors in _live_bot_is_admin Summary

**Type-based aiogram exception branching in `_live_bot_is_admin` (`app/api/blogger.py`) so `TelegramForbiddenError`/`TelegramNotFound`/`TelegramBadRequest` now return `channel_bot_is_admin=false` while `asyncio.TimeoutError` and other transient errors keep failing safe to `true`.**

## Performance

- **Duration:** 3 min (commit-to-commit)
- **Started:** 2026-07-16T16:52:12Z
- **Completed:** 2026-07-16T16:52:48Z
- **Tasks:** 1
- **Files modified:** 2

## Accomplishments
- `_live_bot_is_admin` no longer swallows a definitive "bot removed from channel" signal from Telegram under the old blanket `except Exception: return True`
- Added a specific `except (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest): return False` clause, ordered before the pre-existing generic fail-safe clause
- Five new backend tests cover all three definitive-removal exception types (False) plus a transient `asyncio.TimeoutError` (True), alongside the pre-existing generic-Exception fail-safe test (True)
- `channel_service.is_still_admin`'s signature/behavior is completely unchanged -- the distinction lives entirely in its sole caller

## Task Commits

TDD cycle for the single task:

1. **RED** - `5689d5d` (test): added 5 new tests; 3 failed against the pre-fix blanket fail-safe (confirmed the bug), 1 (timeout) already passed, 1 (generic exception) was pre-existing and already passing
2. **GREEN** - `bb45845` (feat): added the specific exception-type except clause; all tests pass

**Plan metadata commit:** pending (created by orchestrator, not this executor per constraints)

_Note: no REFACTOR commit needed -- the GREEN implementation was already clean (one small, well-commented except clause + import extension)._

## Files Created/Modified
- `app/api/blogger.py` - Extended the `aiogram.exceptions` import (`TelegramBadRequest`, `TelegramForbiddenError`, `TelegramNotFound`), added the definitive-removal except clause to `_live_bot_is_admin`, updated its docstring to document the two-bucket (definitive/transient) behavior
- `tests/test_settings_and_gate.py` - Added `test_settings_bot_admin_false_on_forbidden_error`, `test_settings_bot_admin_false_on_bad_request_error`, `test_settings_bot_admin_false_on_not_found_error`, `test_settings_bot_admin_failsafe_true_on_timeout` (all reuse the existing `_seed_channel_chat_id` + `AsyncMock(side_effect=...)` seam from `test_settings_bot_admin_failsafe_true_on_api_error`)

## Decisions Made
- Matched on exception TYPE, not message substring, per the plan's `<verified_findings>` -- the exact Telegram HTTP status/message for a fully-removed channel bot isn't verifiable offline, and the three-type set deterministically covers HTTP 400/403/404 for `is_still_admin`'s single well-formed `get_chat_member` call
- Kept the specific except clause strictly before the generic `except Exception: return True` (Python except-clause ordering requirement) and documented why in an inline comment, since the plan flagged this ordering as load-bearing

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Backend logic fix is complete and unit-tested (107/107 full suite green); the outstanding live verification (remove bot from a real test channel, restart uvicorn, confirm `#channel-admin-banner` now appears) is the same checkpoint already tracked in `STATE.md` against `quick-260715-lgf` -- this plan removes the code bug that was blocking it, but does not itself perform the live check (no uvicorn instance was running in this execution context)
- No frontend files were touched; the existing `loadSettings()` banner-toggle logic needs no changes

---
*Quick Task: 260716-rgz*
*Completed: 2026-07-16*

## Self-Check: PASSED

- FOUND: app/api/blogger.py
- FOUND: tests/test_settings_and_gate.py
- FOUND: .planning/quick/260716-rgz-live-bot-is-admin-in-app-api-blogger-py-/260716-rgz-SUMMARY.md
- FOUND commit: 5689d5d (test)
- FOUND commit: bb45845 (feat)
