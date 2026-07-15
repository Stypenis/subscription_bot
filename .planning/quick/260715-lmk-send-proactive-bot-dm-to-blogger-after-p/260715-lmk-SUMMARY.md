---
phase: quick-260715-lmk
plan: 01
subsystem: backend
tags: [python, telegram-bot, fastapi, proactive-notification]

requires: []
provides:
  - "Blogger gets a proactive bot DM right after publish if payments compliance is still incomplete"
affects: [backend]

tech-stack:
  added: []
  patterns:
    - "Best-effort side-channel notification: wrap the Telegram send in try/except TelegramAPIError so a notification failure never turns an already-committed DB operation into an HTTP error"

key-files:
  created: []
  modified:
    - app/api/blogger.py
    - tests/test_publish.py

key-decisions:
  - "DM sent every publish call where can_accept_payments is still False -- no 'already warned' tracking, since republishing while still non-compliant is rare and the blogger clearly hasn't fixed it yet"
  - "DM send wrapped in try/except TelegramAPIError -- publish already succeeded in the DB by this point, notification is best-effort, never blocks or fails the publish response"

patterns-established: []
requirements-completed: []

coverage:
  - id: D1
    description: "POST /publish sends a compliance-warning DM to the blogger when can_accept_payments(blogger) is False after publish; no DM when True; a send failure is swallowed and never breaks the publish response"
    verification:
      - kind: unit
        ref: "tests/test_publish.py (DM sent / not sent / send-failure-swallowed) -- pytest -q: 100 passed"
        status: pass
    human_judgment: true
    rationale: "Actual DM delivery and copy legibility in a real Telegram chat can only be confirmed by a human against the live Telegram Bot API."

duration: 25min
completed: 2026-07-15
status: incomplete
---

# Quick Task 260715-lmk: Send proactive bot DM to blogger after publish Summary

**POST /publish now sends the blogger a bot DM right after publishing whenever payments compliance (ИНН + self-employment attestation) is still incomplete -- closing the gap where a blogger could publish a live subscription page that subscribers literally cannot pay into, with zero signal unless they happened to reopen Settings.**

## Performance
- **Duration:** ~25 min
- **Tasks:** 2 of 3 complete (Task 3 is a blocking human-verify checkpoint against the live Telegram API, not yet resolved)
- **Files modified:** 2

## Accomplishments
- `app/api/blogger.py`'s `POST /publish` handler now checks `blogger_service.can_accept_payments(blogger)` on the post-commit-refreshed blogger object right after `blogger_service.publish(...)` succeeds. If False, sends a bot DM via the already-imported `bot` singleton, wrapped in `try/except TelegramAPIError` so a send failure can never break the already-committed publish response.
- 3 new backend tests cover: DM sent when non-compliant, DM not sent when compliant, and a DM send failure is silently swallowed without affecting the publish response.
- Full suite: 100 passed (97 prior + 3 new, confirmed after merge to main).

## Task Commits
1. **Send proactive compliance-warning DM after publish** - `649b905`
2. **Backend tests for the conditional publish DM** - `c42fb63`

Task 3 (live-Telegram checkpoint) has NOT been executed — awaiting human verification against the real Telegram Bot API.

## Files Created/Modified
- `app/api/blogger.py` - conditional DM send in the publish route
- `tests/test_publish.py` - 3 new tests

## Deviations from Plan
None.

## Issues Encountered
None on the code side. The executor flagged that its literal-path `pytest` run resolved to the main checkout (pre-merge) rather than its own worktree — a false negative in its own report, not a real issue; re-confirmed 100 passed after the actual merge to main.

## User Setup Required
**Backend Python change — requires a uvicorn restart** (does not run with `--reload`) before this takes effect; already restarted once this session for the companion quick-260715-lgf change, and that same restart covers this change too since both merged before the restart... actually this task merged AFTER the last restart, so **uvicorn needs restarting again** for this DM logic to be live.

## Next Phase Readiness
- Task 3 checkpoint outstanding: a human must, against the real Telegram Bot API:
  1. Publish a fresh test channel via the real Mini App WITHOUT filling ИНН/attestation.
  2. Confirm the compliance-warning DM arrives in the bot chat, is legible and non-alarmist.
  3. (Optional) Complete compliance in Настройки, republish, confirm no duplicate/second warning DM.
- `status: incomplete` reflects that this checkpoint has not yet been approved.

---
*Phase: quick-260715-lmk*
*Completed: 2026-07-15 (pending checkpoint approval)*
