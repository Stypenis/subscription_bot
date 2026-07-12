---
quick_id: 260712-jjp
slug: fix-returning-blogger-entry-routing-init
subsystem: ui
tags: [frontend, mini-app, routing, onboarding, settings]

provides:
  - initApp() no-start_param branch checks GET /api/blogger/settings before deciding entry screen
affects: [01-onboarding, 01-uat]

key-files:
  modified: [frontend/app.js]

key-decisions:
  - "Reused the exact existing showScreen(\"settings\") path (same one the openSettingsButton \"Настройки\" handler already uses) instead of inventing a new settings-loading path, per plan instruction to mirror existing behavior identically"

requirements-completed: []

coverage:
  - id: D1
    description: "Returning blogger (already published) opening the Mini App via Menu Button lands on Settings instead of the Step-1-of-4 channel picker"
    verification:
      - kind: manual_procedural
        ref: "Reopen Mini App via bot Menu Button as a blogger who already published; expect Settings screen, not channel picker"
        status: unknown
    human_judgment: true
    rationale: "No browser/Telegram Mini App automation harness in this repo -- this is a client-side navigation flow gated on Telegram initData and real bot Menu Button entry, not exercisable via the Python backend test suite. Automated verification (grep + node --check) confirmed the code path exists and is syntactically valid; the actual routing behavior requires human_judgment via real-device retest, exactly as UAT test 5 originally found the bug."

duration: 15min
completed: 2026-07-12
status: complete
---

# Quick Task 260712-jjp: Fix returning-blogger entry routing Summary

**initApp()'s no-start_param branch now checks GET /api/blogger/settings before routing -- a blogger who already published lands on Settings, not the channel picker.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 1
- **Files modified:** 1

## Accomplishments
- `initApp()` no-start_param branch (Menu Button entry) now calls `apiFetch("/api/blogger/settings")` first
- `response.ok` (blogger already published) routes to `showScreen("settings")` -- the exact same navigation call the existing "Настройки" link handler (`openSettingsButton`) already uses, which itself triggers `loadSettings()` to populate the screen
- Non-ok response (never published) and network/fetch failure both fall back to `loadChannels()` -- today's unchanged behavior
- Closes 01-UAT.md test 5 (severity major, discovered on real-device retest 2026-07-12)

## Task Commits

1. **Task 1: Route returning bloggers to Settings instead of the channel picker** - `0221345` (fix)

**Plan metadata:** pending (this commit, see below)

## Files Created/Modified
- `frontend/app.js` - `initApp()`'s no-start_param branch: added a `GET /api/blogger/settings` ownership check before deciding between `showScreen("settings")` (already published) and `loadChannels()` (never published / failure fallback)

## Decisions Made
- Reused `showScreen("settings")` verbatim (the same call the existing "Настройки" link handler uses at line ~579) rather than duplicating `loadSettings()`'s fetch/populate logic inline -- this means the ownership-check fetch and the settings-populate fetch to `/api/blogger/settings` both fire when a returning blogger opens the app (one extra network round-trip), but guarantees the routed screen is byte-identical in behavior to manually navigating to Settings, which is what the plan explicitly required ("mirror whatever the existing 'Настройки' link handler already does elsewhere in app.js so behavior is identical to navigating there manually"). No backend change was needed or made -- this endpoint was already used by the adjacent `start_param` branch for the same ownership-resolution purpose.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- `python3 -m pytest tests/ -q` (part of plan's stated verification) could not run: pytest is not installed in this environment (`No module named pytest`, confirmed both `python3` and `python3.12`, and no venv found in the repo). This is a pre-existing environment gap unrelated to this change -- no backend files were modified by this task, so the backend suite has no reason to regress. The two verification steps that could run (`grep -q "blogger/settings" frontend/app.js` and `node --check frontend/app.js`) both passed.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Fix is committed; real-device manual retest of 01-UAT.md test 5 is the remaining step to fully close the gap (tracked as `human_judgment: true` in the coverage block above, consistent with how test 5 was originally caught).
- No blockers for other in-flight Phase 2 work -- this change is isolated to `frontend/app.js`'s Mini App entry routing and does not touch any Phase 2 payment/access files.

---
*Quick task: 260712-jjp-fix-returning-blogger-entry-routing-init*
*Completed: 2026-07-12*

## Self-Check: PASSED
- FOUND: frontend/app.js
- FOUND: .planning/quick/260712-jjp-fix-returning-blogger-entry-routing-init/SUMMARY.md
- FOUND: commit 0221345
