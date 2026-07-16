---
phase: quick-260716-r7d
plan: 01
subsystem: api
tags: [fastapi, aiogram, telegram-bot-api, settings, channel-cache]

requires:
  - phase: quick-260715-lgf
    provides: "asyncio.wait_for(timeout) + blanket try/except fail-safe shape for a live Telegram re-check inside GET /settings (_live_bot_is_admin)"
provides:
  - "blogger_service.refresh_channel_cache() — force-refresh sibling of fetch_and_cache_channel, no cache-once short-circuit"
  - "app/api/blogger.py: _refresh_channel_cache fail-safe wrapper wired into GET /settings before the payload is built"
affects: [blogger-settings, channel-onboarding]

tech-stack:
  added: []
  patterns:
    - "Fail-safe live Telegram re-check pattern (asyncio.wait_for(3.0) + blanket try/except: pass, fall back to cached DB value) reused a second time (quick-260715-lgf -> quick-260716-r7d)"

key-files:
  created: []
  modified:
    - app/services/blogger_service.py
    - app/api/blogger.py
    - tests/test_settings_and_gate.py

key-decisions:
  - "refresh_channel_cache is a new function, not a refactor of fetch_and_cache_channel — the two functions have opposite cache semantics (cache-once vs always-fetch) and must not share a code path per the plan's explicit instruction"
  - "All network I/O (get_chat/get_file/download_file) completes into locals before any DB write, so a mid-fetch failure/timeout leaves the cached title/photo bytes untouched (T-r7d-02)"
  - "No-op commit avoided: refresh_channel_cache only writes to the DB when title/photo/content_type actually changed"

patterns-established:
  - "Settings-load live refresh: duplicate (not extract) the raw Telegram fetch from the onboarding cache-once function when semantics diverge, rather than parameterizing a shared function with a force-refresh flag"

requirements-completed: [QUICK-260716-r7d]

coverage:
  - id: D1
    description: "GET /api/blogger/settings re-fetches the linked channel's title from Telegram on every load and returns the updated channel_title when it changed on Telegram since first connect"
    requirement: QUICK-260716-r7d
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_refreshes_channel_title_on_load"
        status: pass
    human_judgment: false
  - id: D2
    description: "A changed channel photo is persisted to blogger.channel_photo/channel_photo_content_type so /media/channel/{chat_id} serves the new image on the next Settings load"
    requirement: QUICK-260716-r7d
    verification: []
    human_judgment: true
    rationale: "Photo persistence logic is exercised only via unit-level code path (photo bytes flow through the same changed-check as title in refresh_channel_cache); no automated test exercises get_file/download_file end-to-end through GET /settings — plan's own Task 3 explicitly defers the real photo-refresh confirmation to a live Telegram check."
  - id: D3
    description: "A slow/failing/timing-out Telegram call during the refresh never 500s the settings endpoint and falls back to serving the existing cached title/photo unchanged"
    requirement: QUICK-260716-r7d
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_refresh_failsafe_serves_cached_on_error"
        status: pass
    human_judgment: false
  - id: D4
    description: "When no channel is linked (channel_chat_id is None) no live refresh call is made"
    requirement: QUICK-260716-r7d
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_no_channel_skips_refresh"
        status: pass
    human_judgment: false
  - id: D5
    description: "The onboarding Screen 3 fetch_and_cache_channel cache-once behavior is unchanged (still fetches once per chat_id for first-connect)"
    requirement: QUICK-260716-r7d
    verification:
      - kind: unit
        ref: "Task 1 automated verify gate: asserts 'channel_title is not None' cache-once guard string is still present in fetch_and_cache_channel's source"
        status: pass
    human_judgment: false
  - id: D6
    description: "Live end-to-end confirmation: changing the connected channel's real photo/title on Telegram makes the new photo/title appear in the Mini App Settings screen; a second reopen with no change stays correct with no error/stall; onboarding Screen 3 first-connect preview is unaffected"
    verification: []
    human_judgment: true
    rationale: "Task 3 is a blocking human-verify checkpoint requiring a real Telegram channel, uvicorn restart, and live cloudflared tunnel — cannot be executed by the agent. Left pending for the user."

duration: 20min
completed: 2026-07-16
status: complete
---

# Quick Task 260716-r7d: Live channel title/photo refresh on Settings load Summary

**Added `blogger_service.refresh_channel_cache()` (a no-cache-once force-refresh sibling of `fetch_and_cache_channel`) and wired a fail-safe `_refresh_channel_cache` wrapper into `GET /api/blogger/settings` so the cached channel title/photo now re-syncs from Telegram on every Settings load instead of staying frozen at first-connect.**

## Performance

- **Duration:** ~20 min
- **Tasks:** 2/3 completed (Task 3 is a blocking human-verify checkpoint, left pending)
- **Files modified:** 3

## Accomplishments

- `blogger_service.refresh_channel_cache()` always re-fetches `get_chat` (+ `get_file`/`download_file` when a photo exists) from Telegram and persists title/photo/content_type only when something actually changed — no no-op DB writes.
- `fetch_and_cache_channel`'s existing cache-once guard (`blogger.channel_chat_id == chat_id and blogger.channel_title is not None`) is byte-for-byte unchanged — the onboarding Screen 3 first-connect path is untouched.
- `GET /api/blogger/settings` now calls the new fail-safe `_refresh_channel_cache` (mirrors `_live_bot_is_admin`'s exact `asyncio.wait_for(3.0)` + blanket `try/except: pass` shape) before building the response payload, only when a channel is linked — a hung/erroring Telegram call falls back to the existing cached title/photo and never 500s.
- Three new backend tests cover: title-refresh-persists, fail-safe-serves-cached-on-error (200, not 500), and no-channel-skips-the-Telegram-call. Full suite: 103/103 passing (100 baseline + 3 new), no regressions.

## Task Commits

1. **Task 1: Add refresh_channel_cache service fn + fail-safe wiring in GET /settings** - `ad50191` (feat)
2. **Task 2: Backend tests for the live channel refresh + fail-safe, then full regression** - `c0b9b76` (test)

**Task 3 (checkpoint:human-verify, gate="blocking"): Live verify channel photo/title refresh against real Telegram — NOT executed.** This requires restarting the local uvicorn (backend Python change), a live cloudflared tunnel, and a real Telegram channel change, all of which must be performed by the user. See the plan's Task 3 `<how-to-verify>` for the exact steps.

_Plan metadata commit made separately by the orchestrator (docs artifacts are not committed by this executor per task instructions)._

## Files Created/Modified

- `app/services/blogger_service.py` - Added `refresh_channel_cache()` directly after `fetch_and_cache_channel()`; the latter is unmodified.
- `app/api/blogger.py` - Added `_refresh_channel_cache()` helper next to `_live_bot_is_admin()`; wired it into `GET /settings` before `payload = blogger_service.get_settings(blogger)`.
- `tests/test_settings_and_gate.py` - Added `_seed_channel_cache()` helper and three new tests for the refresh/fail-safe/no-channel-skip behaviors.

## Decisions Made

- Duplicated (rather than extracted/shared) the raw Telegram fetch logic between `fetch_and_cache_channel` and `refresh_channel_cache`, per the plan's explicit instruction — the two functions have genuinely opposite cache semantics (cache-once vs always-fetch), so a shared helper with a force-refresh flag would blur that distinction.
- `refresh_channel_cache` completes all network I/O into locals before any DB mutation, so a wait_for timeout/cancellation mid-fetch can never leave a partial write (T-r7d-02, already required by the plan's threat model — implemented as specified, not a deviation).

## Deviations from Plan

None - plan executed exactly as written for Tasks 1 and 2.

## Issues Encountered

None. The only environment-specific note: the plan's own automated `<verify>` commands for Task 1 required the same test env vars (`BOT_TOKEN`, `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`, etc.) that `tests/conftest.py` sets for pytest, since running the verify snippet standalone (outside pytest) hits `app.config.Settings()` at import time. Exported them inline for the ad-hoc verification command; no code change was needed — pytest itself picks these up automatically via `conftest.py`.

## User Setup Required

None - no new external service configuration. Task 3's live verification does require the standing operational step already documented in STATE.md: restart the local uvicorn (no `--reload`, Python change) and confirm/re-register the cloudflared tunnel + webhook before testing live in Telegram.

## Next Phase Readiness

Tasks 1 and 2 are code-complete, tested, and committed. **Task 3 (blocking human-verify) is pending** — the user must restart uvicorn, open the Mini App, change the connected test channel's photo/title on Telegram, and confirm the new value appears in Settings (plus confirm a second reopen stays stable and onboarding Screen 3 is unaffected). This quick task's status should not be considered fully closed until Task 3 is confirmed live, matching the pattern of several other outstanding checkpoints noted in STATE.md (quick-260713-tr4, quick-260713-u11, quick-260713-u9x, quick-260715-lgf, quick-260715-lmk).

---
*Quick Task: 260716-r7d*
*Completed: 2026-07-16*

## Self-Check: PASSED

- FOUND: app/services/blogger_service.py
- FOUND: app/api/blogger.py
- FOUND: tests/test_settings_and_gate.py
- FOUND: .planning/quick/260716-r7d-currently-blogger-service-fetch-and-cach/260716-r7d-SUMMARY.md
- FOUND commit: ad50191 (Task 1)
- FOUND commit: c0b9b76 (Task 2)
