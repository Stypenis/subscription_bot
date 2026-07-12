---
quick_id: 260712-q9x
slug: fix-settings-back-channel-list
subsystem: ui
tags: [frontend, mini-app, routing, settings]

provides:
  - goBack()'s settings/published branch calls showScreen("channels") then loadChannels()
affects: [01-onboarding, 01-uat]

key-files:
  modified: [frontend/app.js, .planning/phases/01-blogger-onboarding-subscription-page/01-UAT.md]

key-decisions:
  - "Kept showScreen(\"channels\") and added loadChannels() after it, rather than replacing it as the originally-logged 01-UAT.md diagnosis suggested -- loadChannels() alone never calls showScreen(), so a straight replacement would have left the Settings/Published section visible underneath the channel list instead of properly switching screens"

requirements-completed: []

coverage:
  - id: T7
    description: "Backing out of Settings/Published to the channel picker shows the real, current channel list instead of a stale empty state, without leaving the previous screen visible underneath"
    verification:
      - kind: automated
        ref: "grep -A2 '\"settings\" || currentScreen === \"published\"' frontend/app.js shows both showScreen(\"channels\") and loadChannels()"
        status: pass
      - kind: manual_procedural
        ref: "Open Mini App as an already-published blogger who is still channel admin, go to Settings, tap Назад, confirm the real channel(s) show (not 'Каналов пока нет')"
        status: unknown
    human_judgment: true
    rationale: "No browser/Telegram Mini App automation harness in this repo -- this is a client-side navigation flow. Automated checks (grep + node --check + full pytest suite) confirm the code path exists, is syntactically valid, and introduces no backend regression. Actual on-device behavior needs a live retest, same convention as UAT tests 5 and 6."

duration: 10min
completed: 2026-07-12
status: complete
---

# Quick Task 260712-q9x: Fix goBack channel-list stale-empty-state bug Summary

**goBack()'s settings/published branch now calls showScreen("channels") followed by loadChannels() -- fixes the stale/empty channel list found in 01-UAT.md test 7, and corrects that entry's previously-wrong diagnosis.**

## Performance

- **Duration:** ~10 min
- **Tasks:** 3
- **Files modified:** 2

## Accomplishments
- `goBack()`'s `else if (currentScreen === "settings" || currentScreen === "published")` branch (frontend/app.js ~line 272-274) now calls `showScreen("channels")` immediately followed by `loadChannels()`, instead of `showScreen("channels")` alone
- `showScreen("channels")` still does the immediate, correct screen switch (hides Settings/Published, updates `currentScreen`/header/BackButton) using cached `lastChannels`; `loadChannels()` then fetches `/api/blogger/channels` fresh and re-renders via `renderChannels()` once it resolves
- Corrected 01-UAT.md test 7's `diagnosis` field: the originally-logged fix ("replace `showScreen("channels")` with `loadChannels()`") was wrong -- `loadChannels()` never calls `showScreen()` itself, so that swap would have left the Settings/Published markup visible underneath the channel list (no `hideAllSections()`, no `currentScreen`/header/BackButton update)
- Full backend suite (50/50) and `node --check frontend/app.js` both green after the change

## Task Commits

1. **Task 1: Fix goBack() to refresh the channel list when returning from Settings/Published** - `da94067` (fix)
2. **Task 2: Correct 01-UAT.md test 7's diagnosis to match the actual fix** - `c066154` (docs)
3. **Task 3: Run the existing test suite to confirm no regressions** - verification only, no separate commit

## Files Created/Modified
- `frontend/app.js` - `goBack()`'s settings/published branch: added `loadChannels()` after the existing `showScreen("channels")` call
- `.planning/phases/01-blogger-onboarding-subscription-page/01-UAT.md` - test 7's `diagnosis` field rewritten to record the corrected fix and flag the prior diagnosis as wrong; `result`/`severity` left unchanged (not yet live-verified)

## Decisions Made
- Kept `showScreen("channels")` rather than removing it, per the plan's explicit reasoning: `loadChannels()` alone has no screen-switching side effects, so removing `showScreen("channels")` would silently break screen state on every return from Settings/Published, not just the empty-list symptom originally reported.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered
- Task 3's `python3 -m pytest tests/ -q` needed the main repo's venv (`.venv/bin/python3`) since the worktree's default `python3` had no pytest installed — same pre-existing environment quirk as prior quick tasks, worked around the same way. All 50 backend tests passed.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness
- Fix is committed; real-device manual retest of 01-UAT.md test 7 is the remaining step (tracked as `human_judgment: true` in the coverage block above, same convention as tests 5 and 6).
- Isolated to `frontend/app.js` navigation logic and `01-UAT.md` docs — no overlap with in-flight Phase 2/3 work.

---
*Quick task: 260712-q9x-fix-settings-back-channel-list*
*Completed: 2026-07-12*

## Self-Check: PASSED
- FOUND: frontend/app.js
- FOUND: .planning/quick/260712-q9x-fix-settings-back-channel-list/260712-q9x-SUMMARY.md
- FOUND: commit da94067
- FOUND: commit c066154
