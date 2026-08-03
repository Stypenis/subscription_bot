---
phase: quick-260803-q9p
plan: 01
subsystem: ui
tags: [frontend, mini-app, static-html, regression-test]

requires: []
provides:
  - "Screen-neutral static header markup in frontend/index.html (no hardcoded own-bot wizard title/step-counter)"
  - "Static regression test locking header boot state, back-button hidden state, SCREEN_META integrity, and build-id consistency"
affects: [frontend-header, mini-app-boot, onboarding]

tech-stack:
  added: []
  patterns:
    - "showScreen() in app.js is the single writer of #header-title/#header-subtitle text and #back-button hidden state -- static markup must never carry a default that competes with it"

key-files:
  created:
    - tests/test_frontend_header_boot.py
  modified:
    - frontend/index.html

key-decisions:
  - "Chose candidate (b) from the quick task's constraints: empty static markup, not a boot-class removed by JS or an inline blocking script -- the correct title is unknowable before initApp()'s API round trip, and a boot class introduces a stuck-invisible-header failure mode that empty markup does not have"
  - "Back button and document <title> included in the same defect-class fix (both were hardcoded own-bot-wizard-flavored defaults painted before routing resolves), even though only the header title/subtitle and step-counter were named directly in the bug report"

requirements-completed: [QUICK-260803-q9p]

coverage:
  - id: D1
    description: "Header title/subtitle start empty in static markup; showScreen() (untouched) is the only writer, so no wrong screen title/step-counter can ever paint before initApp()'s network round trip resolves"
    requirement: QUICK-260803-q9p
    verification:
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_header_title_starts_empty"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_header_subtitle_starts_empty"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_index_html_has_no_step_counter_text"
        status: pass
    human_judgment: false
  - id: D2
    description: "Back chevron starts hidden in static markup; showScreen() unconditionally toggles it on every screen change, so it never flashes ahead of the router's back-destination decision"
    requirement: QUICK-260803-q9p
    verification:
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_back_button_starts_hidden"
        status: pass
    human_judgment: false
  - id: D3
    description: "Genuine wizard steps 1-7 and the Settings own-bot re-entry blanking guard are untouched (SCREEN_META integrity, botSetupEntry !== \"onboarding\" guard)"
    requirement: QUICK-260803-q9p
    verification:
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_screen_meta_bot_setup_and_step_subtitles_intact"
        status: pass
    human_judgment: false
  - id: D4
    description: "Build id bumped and internally consistent across all four locations (app-build meta, styles.css ?v=, app.js ?v=, #build-marker text) so the self-heal script forces stale Telegram WebViews to refetch"
    requirement: QUICK-260803-q9p
    verification:
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_build_id_consistent_across_all_four_references"
        status: pass
    human_judgment: false
  - id: D5
    description: "Fix is verified live on a real deployed Telegram WebView (platform bot and blogger's white-label bot), including a cold open, confirming the flash is actually gone on device and the correct build marker is showing"
    human_judgment: true
    rationale: "No JS test harness exists in this project to render the Mini App in an actual Telegram WebView; only a human opening the deployed build in Telegram can confirm the flash is visually gone and that onboarding/Settings re-entry/back-chevron behavior is unaffected on a real device."

duration: 5min
completed: 2026-08-03
status: complete
---

# Quick Task 260803-q9p: Fix Flash of Hardcoded Own-Bot Wizard Header Summary

**Removed the hardcoded own-bot wizard title/step-counter and back chevron from `frontend/index.html`'s static markup so the Mini App header can no longer flash the wrong screen on load, and bumped the build id to force stale Telegram WebViews to refetch.**

## Performance

- **Duration:** 5 min
- **Started:** 2026-08-03T19:02:46+04:00
- **Completed:** 2026-08-03T19:07:00+04:00
- **Tasks:** 2 completed
- **Files modified:** 2 (1 created, 1 modified)

## Accomplishments

- `#header-title` and `#header-subtitle` now start empty in static markup instead of carrying the own-bot wizard title ("Свой бот") and its "Шаг 1 из 7" subtitle; `showScreen()` in `app.js` (byte-for-byte unchanged) remains the sole writer of that text on every screen change, including all network-failure `.catch()` paths in `initApp()`.
- `#back-button` now starts with the `hidden` class instead of being unconditionally visible in markup, closing the same defect class for the in-header back chevron -- it is now only shown once `showScreen()` decides the current screen has a back destination.
- Document `<title>` changed from the own-bot-wizard-specific string to the neutral product title "Подписки", since the old value was wrong for every subscriber-flow screen.
- Build id bumped from `20260803h` to `20260803i` in all four required locations (app-build meta, styles.css `?v=`, app.js `?v=`, `#build-marker` visible text) so the self-heal script actually forces a refetch on stale Telegram WebViews.
- New static, sync, fixture-free regression test (`tests/test_frontend_header_boot.py`, 7 tests) locks all of the above plus regression guards on section-hidden defaults, `SCREEN_META` integrity (3 bot-setup entries + 7 total step subtitles), and the `botSetupEntry !== "onboarding"` Settings re-entry guard.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the failing static regression test for boot-time header state** - `ea75abe` (test)
2. **Task 2: Make the static header markup screen-neutral and bump the build id** - `9f34dc1` (fix)

_TDD task: Task 1 was the RED commit (confirmed 4 failed / 3 passed before the fix); Task 2 is the GREEN commit (confirmed 7/7 passed after the fix, plus the full 287-test suite green)._

## Files Created/Modified

- `tests/test_frontend_header_boot.py` - New static regression test module (7 sync, fixture-free tests reading `frontend/index.html`/`frontend/app.js` as text; no `app.*` import, no database needed)
- `frontend/index.html` - Header title/subtitle text nodes emptied, back button starts `hidden`, explanatory comment added above the header bar, document `<title>` changed to "Подписки", build id bumped to `20260803i` in all four locations

## Decisions Made

- Followed the plan's chosen approach (candidate b) exactly: screen-neutral static markup rather than an inline blocking script (title unknowable pre-network-round-trip) or a boot class removed by JS (stuck-invisible-header failure mode).
- No `app.js` change made or required, per plan -- `SCREEN_META`, the step-subtitle guards, and the `botSetupEntry !== "onboarding"` blanking guard are all untouched and locked by Task 1's regression test.

## Deviations from Plan

None - plan executed exactly as written. Both the RED test (4 failed / 3 passed) and the GREEN state (7/7 passed, full suite 287/287 passed, `frontend/index.html` the only file changed by `git diff --name-only`) matched the plan's `<done>` criteria on the first attempt.

## Issues Encountered

None. One environment note (not a plan deviation): this worktree has no local `.venv/bin/python` -- the shared virtualenv from the parent repo checkout (`/Users/tema/Desktop/subscription_bot/.venv/bin/python`) was used to run pytest against the worktree's files, which is what the repo's tooling already expects (`.venv` is not per-worktree).

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for merge and deploy. The plan's automated verification is fully satisfied (7/7 new tests pass, 287/287 full suite passes, only `frontend/index.html` changed). **Not yet verified:** the plan's `<human-check>` block requires a live check on the deployed Railway build, in Telegram, on both the platform bot and a blogger's white-label bot -- confirming (1) the build marker reads `20260803i`, (2) the header shows no wizard title/step-counter flash on any open including a cold open, (3) fresh onboarding still shows the own-bot title + step-of-7 subtitle correctly, (4) Settings re-entry still shows the own-bot title with a blank subtitle and a working back chevron, (5) entry screens vs in-app screens show/hide the back chevron correctly. This live check cannot be performed from this worktree and should happen after deploy.

## Self-Check: PASSED

All created files confirmed present (`tests/test_frontend_header_boot.py`, `frontend/index.html`, this SUMMARY.md) and both task commits (`ea75abe`, `9f34dc1`) confirmed present in `git log --all`.
