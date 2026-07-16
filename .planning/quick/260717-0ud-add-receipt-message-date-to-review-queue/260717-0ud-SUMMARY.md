---
phase: quick-260717-0ud
plan: 01
subsystem: bot
tags: [aiogram, zoneinfo, telegram, review-queue]

requires: []
provides:
  - "_review_queue_text renders a Дата line (Moscow local time) from message_date"
affects: [blogger-operations-platform-billing]

tech-stack:
  added: []
  patterns:
    - "UTC-stored datetimes are converted to Europe/Moscow display time at the copy-builder boundary via stdlib zoneinfo, never stored/propagated as local time"

key-files:
  created: []
  modified:
    - app/bot/handlers.py
    - tests/test_review_queue.py

key-decisions:
  - "Locked UTC -> Europe/Moscow conversion via stdlib zoneinfo, rendered as DD.MM.YYYY HH:MM — no per-user timezone system, no raw UTC display"

patterns-established: []

requirements-completed: [PAY-05]

coverage:
  - id: D1
    description: "Blogger review-queue DM shows the receipt's Telegram message timestamp in Moscow local time (Дата: DD.MM.YYYY HH:MM), inserted after the Способ line"
    requirement: "PAY-05"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_review_queue_text_includes_moscow_local_date_line"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-07-17
status: complete
---

# Quick Task 260717-0ud: Add receipt message date to review-queue DM Summary

**Blogger's manual-review DM now shows the receipt's Telegram message timestamp as "Дата: DD.MM.YYYY HH:MM" in Moscow local time, converted from the UTC `message.date` via stdlib `zoneinfo`.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-07-16T21:30:00Z
- **Completed:** 2026-07-16T21:42:06Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- `_review_queue_text()` now accepts `message_date`, converts it from UTC to `Europe/Moscow` via `zoneinfo.ZoneInfo`, and inserts a `Дата: DD.MM.YYYY HH:MM` line immediately after the existing `Способ:` line
- The single call site (`_handle_incoming_receipt`, both photo and PDF paths) threads `message.date` through
- New targeted unit test asserts the exact Moscow-local rendering (`18:15 UTC -> 21:15 MSK`) and that prior copy lines (`Сумма:`, `Сверьте с банком`) are unchanged

## Task Commits

Each task was committed atomically:

1. **Task 1: Add Moscow-local date line to `_review_queue_text` and thread `message_date` through** - `1cff8ed` (feat)
2. **Task 2: Extend `test_review_queue.py` with a focused assertion on the date line** - `4bf3a6e` (test)

_Note: no plan-metadata commit — the orchestrator handles the docs commit separately per this task's constraints._

## Files Created/Modified
- `app/bot/handlers.py` - Added `zoneinfo` import, `_REVIEW_TZ = ZoneInfo("Europe/Moscow")` module constant, `message_date` parameter + `Дата:` line on `_review_queue_text`, and threaded `message.date` at the call site in `_handle_incoming_receipt`
- `tests/test_review_queue.py` - Added `test_review_queue_text_includes_moscow_local_date_line`, a synchronous unit test (no DB, no bot) on the copy builder

## Decisions Made
- No existing server-side date-formatting convention existed anywhere in the codebase; per the plan's locked decision, chose UTC -> `Europe/Moscow` conversion via stdlib `zoneinfo` (project targets Python 3.12) rendered as `DD.MM.YYYY HH:MM`, matching the РФ audience. Did not invent a per-user timezone system.
- Defensively coerced a naive `message_date` to UTC before conversion (`tzinfo is None` -> attach `timezone.utc`), even though aiogram's `message.date` is tz-aware UTC in the normal path — matches the plan's explicit defensive-coding instruction.

## Deviations from Plan

None — plan executed exactly as written. Both tasks matched their `<action>`/`<verify>` blocks exactly; billing_service.py was untouched as scoped.

## Issues Encountered

The plan's `<verify>` commands assumed running from the main repo root with a `.venv` colocated in the same directory as the code; this worktree checkout has code but no `.venv` of its own (the `.venv` lives at the main repo root, `/Users/tema/Desktop/subscription_bot/.venv`) and required test-only environment variables (`BOT_TOKEN`, `DATABASE_URL`, etc., normally set by `tests/conftest.py` before any `app.*` import) for the standalone `python -c` verification snippet. Resolved by invoking `/Users/tema/Desktop/subscription_bot/.venv/bin/python` directly with the required env vars for the ad-hoc Task 1 verify snippet; Task 2's `pytest` invocation picks these up automatically via `conftest.py`. No code changes resulted from this — purely an execution-environment adjustment, not a deviation rule application.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- No blockers. Full test suite (111 tests) green after this change.
- Change is additive and purely presentational (DM copy only); no schema change, no new call sites, no billing_service.py impact.

---
*Phase: quick-260717-0ud*
*Completed: 2026-07-17*

## Self-Check: PASSED

All modified files and both task commit hashes verified present:
- FOUND: app/bot/handlers.py
- FOUND: tests/test_review_queue.py
- FOUND: .planning/quick/260717-0ud-add-receipt-message-date-to-review-queue/260717-0ud-SUMMARY.md
- FOUND: 1cff8ed
- FOUND: 4bf3a6e
