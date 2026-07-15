---
phase: quick-260715-lgf
plan: 01
subsystem: backend+ui
tags: [python, javascript, telegram-mini-app, fastapi, live-check]

requires: []
provides:
  - "Settings warns the blogger live when the bot has lost admin rights on their published channel"
affects: [backend, frontend]

tech-stack:
  added: []
  patterns:
    - "Fail-safe live external check: on Telegram API error/timeout, default to the non-alarming state (still admin = true) rather than surfacing a false warning"

key-files:
  created: []
  modified:
    - app/api/schemas.py
    - app/api/blogger.py
    - tests/test_settings_and_gate.py
    - frontend/index.html
    - frontend/app.js

key-decisions:
  - "Live is_still_admin() check runs only in GET /api/blogger/settings, not Dashboard (per locked CONTEXT.md decision)"
  - "On API error/timeout (asyncio.wait_for 3.0s + blanket except), fail-safe to channel_bot_is_admin=true -- never show a false warning from a transient hiccup"
  - "New #channel-admin-banner is visually/semantically distinct from the existing #compliance-banner and can coexist with it (stacked, no collision)"
  - "Banner toggle in loadSettings() runs unconditionally on every load (NOT gated by the lastSettings caching guard from quick task 260713-u11), since this must always reflect the live check"

patterns-established: []
requirements-completed: []

coverage:
  - id: D1
    description: "GET /api/blogger/settings exposes channel_bot_is_admin, computed live via channel_service.is_still_admin(), fail-safe true on error/timeout/no-channel"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py (still-admin=true, not-admin=false, exception=fail-safe-true, no-channel=skips call) -- pytest -q: 97 passed"
        status: pass
    human_judgment: false
  - id: D2
    description: "Settings screen shows a distinct warning banner when channel_bot_is_admin is false, disappearing once the bot regains admin rights"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js"
        status: pass
    human_judgment: true
    rationale: "Live Telegram admin-status transitions (remove/re-add bot as channel admin) and visual banner coexistence can only be confirmed by a human against the real Telegram Bot API and Mini App."

duration: 20min
completed: 2026-07-15
status: incomplete
---

# Quick Task 260715-lgf: Add a live bot-admin-status warning banner to Settings Summary

**Settings now live-checks (fail-safe, 3s timeout) whether the bot is still admin on the blogger's published channel, and shows a distinct warning banner if not -- closing the gap where a demoted/removed bot silently broke channel access with no signal to the blogger.**

## Performance
- **Duration:** ~20 min
- **Tasks:** 4 of 5 complete (Task 5 is a blocking human-verify checkpoint, not yet resolved)
- **Files modified:** 5

## Accomplishments
- `SettingsOut.channel_bot_is_admin: bool = True` added; `GET /api/blogger/settings` computes it live via `channel_service.is_still_admin(bot, blogger.channel_chat_id)` wrapped in `asyncio.wait_for(timeout=3.0)` + a blanket `except Exception: return True` fail-safe, only when a channel is linked.
- New `#channel-admin-banner` in `frontend/index.html`'s Settings section, distinct from `#compliance-banner`, toggled unconditionally on every `loadSettings()` resolution (not gated by the u11 caching guard, since this must always reflect the live check).
- 4 new backend tests cover: still-admin→field true, not-admin→field false, exception→fail-safe true (200 response, not 500), no-linked-channel→skips the Telegram call entirely.
- Full suite: 97 passed (94 prior + this task's tests, confirmed again after merge to main).

## Task Commits
1. **Add channel_bot_is_admin to SettingsOut + fail-safe live check** - `d35e54d`
2. **Backend tests for channel_bot_is_admin** - `75ad953`
3. **Add distinct #channel-admin-banner to Settings** - `d14e2eb`

Task 5 (`checkpoint:human-verify`, gate="blocking") has NOT been executed — awaiting live verification against the real Telegram Bot API.

## Files Created/Modified
- `app/api/schemas.py` - `SettingsOut.channel_bot_is_admin`
- `app/api/blogger.py` - live fail-safe check wired into GET /settings
- `tests/test_settings_and_gate.py` - 4 new tests
- `frontend/index.html` - `#channel-admin-banner`
- `frontend/app.js` - unconditional toggle in `loadSettings()`

## Deviations from Plan
None.

## Issues Encountered
None. `node --check frontend/app.js` passed; `python -m pytest -q` → 97 passed, 0 failed (re-confirmed after merge to main, includes the two other quick tasks' tests from this session).

## User Setup Required
**Backend Python change — requires a uvicorn restart** (does not run with `--reload`) before the live check takes effect. Frontend files are served live (no restart needed for those).

## Next Phase Readiness
- Task 5 checkpoint outstanding: a human must, against the real Telegram Bot API:
  1. Remove the bot as admin from the connected test channel, reopen Settings → banner "Бот больше не администратор канала" must appear.
  2. Re-add the bot as admin, reopen Settings → banner must disappear.
  3. With both the compliance banner and this new banner conditions true simultaneously → both must show stacked without visual collision.
- `status: incomplete` reflects that this checkpoint has not yet been approved.

---
*Phase: quick-260715-lgf*
*Completed: 2026-07-15 (pending checkpoint approval)*
