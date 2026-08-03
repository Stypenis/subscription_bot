---
phase: quick-260803-9ex
plan: 01
subsystem: ui
tags: [frontend, vanilla-js, telegram-mini-app, routing]

# Dependency graph
requires:
  - phase: quick-260803-48l
    provides: previewEntry provenance-flag pattern (per-blogger bot subscriber-facing routing fix), which this task mirrors for the platform bot's default entry
provides:
  - Platform bot ("Portal") Menu Button entry always routes non-published-bloggers to the author-onboarding "Подключение канала" screen, whether they have zero or several bot-admin channels
  - «Мои подписки» footnote link on both sub-states of that screen, reachable into the subscriber cabinet
  - cabinetEntry provenance flag giving that specific cabinet path a working back button, without affecting any other cabinet-reaching path
affects: [phase-05-white-label-per-blogger-bots, future frontend routing work touching resolveNonBloggerEntry/showScreen/goBack]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Provenance flag pattern (cabinetEntry, mirroring previewEntry from 260803-48l): a nullable module-level string recording HOW the current screen was entered, read by both showScreen() (back-button visibility) and goBack() (navigation target), reset at every real (non-link) entry point to that screen"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/app.js

key-decisions:
  - "resolveNonBloggerEntry() drops its length check entirely -- renderChannels() already handles the empty-array case correctly (renders #empty-state-section), so a separate cabinet fallback branch was redundant scope from before Phase 5's per-blogger-bot split"
  - "cabinetEntry is a new flag rather than reusing previewEntry -- the two are orthogonal (previewEntry marks a blogger PREVIEWING the subscriber view; cabinetEntry marks how a REAL cabinet screen was entered), conflating them would have coupled two independent navigation concerns"
  - "goBack()'s new branch sits immediately before the terminal tg.close() fallback, after the untouched 'subscription' branch, so it never intercepts any existing navigation case"

requirements-completed: [QUICK-260803-9ex]

coverage:
  - id: D1
    description: "Non-published-blogger opening the platform bot via Menu Button always reaches the author-onboarding screen (channel list or empty-state instructions), never the subscriber cabinet"
    requirement: "QUICK-260803-9ex"
    verification:
      - kind: manual_procedural
        ref: "human-check steps 1, 5, 6 (see below)"
        status: unknown
    human_judgment: true
    rationale: "Routing behavior is client-side JS with no JS test suite in this repo (node --check only proves the bundle parses); must be confirmed live in the real Telegram bots"
  - id: D2
    description: "Both sub-states of the onboarding screen show a working «Мои подписки» footnote link into the subscriber cabinet, with a functioning back button back to the onboarding screen"
    requirement: "QUICK-260803-9ex"
    verification:
      - kind: manual_procedural
        ref: "human-check steps 2, 3, 4 (see below)"
        status: unknown
    human_judgment: true
    rationale: "Back-button visibility and goBack() routing are client-side JS with no JS test suite; must be confirmed live"
  - id: D3
    description: "Per-blogger bot Menu Button entry is unchanged: still routes to the subscriber-facing preview/cabinet, never to channel onboarding, and its cabinet still shows no back button"
    requirement: "QUICK-260803-9ex"
    verification:
      - kind: manual_procedural
        ref: "human-check step 7 (see below)"
        status: unknown
    human_judgment: true
    rationale: "Regression check for the 260803-48l fix (T-9ex-05, high severity) -- automated gates pin the code shape (previewEntry = \"bloggerBot\" still present, routing logic byte-for-byte unchanged) but the actual live behavior needs human confirmation in Telegram"
  - id: D4
    description: "Backend fully untouched: pytest suite passes at the pre-existing baseline, only the two frontend files changed, platform bot's /start greeting unmodified"
    requirement: "QUICK-260803-9ex"
    verification:
      - kind: unit
        ref: "pytest -q (full suite)"
        status: pass
      - kind: other
        ref: "git diff --name-only b982e12 -- app tests alembic frontend"
        status: pass
    human_judgment: false

patterns-established:
  - "cabinetEntry provenance flag: nullable string set only by the specific link/button that should grant back-navigation, read by both showScreen() and goBack(), reset defensively at every real (non-link) entry point to the screen it governs -- same shape as previewEntry, applicable to any future 'one screen, multiple entry provenances' need"

# Metrics
duration: ~20min
completed: 2026-08-03
status: complete
---

# Phase quick-260803-9ex: Fix Portal Platform Bot Default Entry Routing Summary

**Platform bot Menu Button now always routes non-bloggers to channel onboarding (not the subscriber cabinet), with a new «Мои подписки» footnote link and back-button provenance flag reaching the cabinet as a secondary destination**

## Performance

- **Duration:** ~20 min
- **Completed:** 2026-08-03T02:56:56Z
- **Tasks:** 3
- **Files modified:** 2 (frontend/index.html, frontend/app.js) + 1 created (this SUMMARY.md)

## Accomplishments
- `resolveNonBloggerEntry()` now unconditionally renders and shows the channels screen for any `GET /api/blogger/channels` response, including an empty array (which `renderChannels([])` already turns into the correct add-admin empty state) -- removed the stale D-05-era branch that fell back to the subscriber cabinet on zero channels
- Added a «Мои подписки» `secondary-link` footnote button to both `#channel-list-section` and `#empty-state-section`, wired to a new `cabinetEntry` provenance flag + the existing `loadCabinet()` call
- `showScreen()`'s back-button visibility and `goBack()`'s navigation both read `cabinetEntry`, giving the link-reached cabinet a working back button (returning to `showScreen("channels")`, re-rendering from `lastChannels` with no refetch) while every other cabinet-reaching path (server-driven entry, per-blogger bot entry) remains completely unaffected
- Build marker bumped atomically to `20260803f` across all four `index.html` slots

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the «Мои подписки» footnote link to both channel-screen sub-states and bump the build marker** - `a34abc7` (feat)
2. **Task 2: Route the platform-bot entry to onboarding, wire the link, and add the cabinet back-navigation provenance flag** - `1325585` (feat)
3. **Task 3: Prove zero backend impact and record what still needs live human confirmation** - this SUMMARY.md (docs, committed by orchestrator)

**Plan metadata:** committed by orchestrator (docs: complete plan) -- per this executor's instructions, docs artifacts (SUMMARY.md, STATE.md, PLAN.md) are NOT committed by this agent.

## Files Created/Modified
- `frontend/index.html` - Two new `secondary-link` footnote buttons (`channels-cabinet-link`, `channels-empty-cabinet-link`), one in each channel-screen sub-state; build marker bumped to `20260803f` in all 4 slots
- `frontend/app.js` - `resolveNonBloggerEntry()` simplified to always route to the channels screen; new `cabinetEntry` provenance flag (declaration, two click handlers, `showScreen()` read, `goBack()` read, two defensive resets)

## Decisions Made
- `resolveNonBloggerEntry()` drops its length check entirely rather than special-casing the empty-array response -- `renderChannels([])` already produces the correct empty state, so the old fallback branch was solving a problem that no longer exists post-Phase-5
- `cabinetEntry` is a new, independent flag rather than an extension of `previewEntry` -- the two track orthogonal concerns (preview-mode vs. real-cabinet-entry-provenance) and conflating them would have coupled unrelated navigation logic
- Per the plan's explicit accepted consequence: a published blogger who navigates to this screen via Settings back-navigation will also see the «Мои подписки» link -- intentionally not special-cased (harmless, and adding conditional visibility would be unrequested scope)

## Deviations from Plan

None - plan executed exactly as written. All automated verification gates in Tasks 1-3 passed on first attempt with no fix-up needed.

## Issues Encountered
None.

## User Setup Required
None - no external service configuration required. This is a pure frontend change; the existing deploy pipeline (Railway serving `frontend/` statically) requires no new steps.

## Pending Human Verification (NOT proven by automation)

**This repo has no JavaScript test suite.** `node --check frontend/app.js` (run in Task 2) proves only that the bundle parses without syntax errors -- it does NOT prove that the routing logic or the back-button behavior actually work correctly at runtime. The `.venv/bin/python -m pytest -q` run in Task 3 (276 passed) covers the backend only, which this plan does not touch. Quick task 260803-48l's own human verification (the routing fix this task mirrors) is also still outstanding for the identical reason -- stacking a second unverified routing change without flagging this risk would hide it.

The actual behavior is unverified until someone opens the real bots in Telegram and walks through the following steps, copied verbatim from the plan's `<human-check>` block:

Deploy, then confirm the on-screen build marker reads 20260803f before testing anything else (a stale marker means the WebView is still serving the old bundle and any result below is meaningless).

1. PLATFORM bot (Portal) → Menu Button, from an account that is NOT a published blogger and has NO channels where the bot is admin: you land on «Подключение канала» showing the "Каналов пока нет" instructions — NOT on «Мои подписки».
2. Same screen: a «Мои подписки» link is visible at the bottom. Tap it → the subscriber cabinet opens (or its empty state).
3. On that cabinet, the header back button is visible. Press it → you return to «Подключение канала».
4. From that cabinet, if you have at least one subscription: open a subscription row, press back → you land on the cabinet again (fresh data), and the back button still works from there to «Подключение канала».
5. PLATFORM bot from a published blogger's account: still lands on Settings, unchanged.
6. PLATFORM bot from an account that HAS bot-admin channels but has not published: still lands on the channel list, now with the «Мои подписки» link below the «Продолжить» button.
7. YOUR OWN per-blogger bot → Menu Button: still lands on the subscriber-facing page/cabinet with no back button — it must NOT show channel onboarding, and must NOT show a back button on its cabinet.

## Next Phase Readiness
- The routing fix and its automated gates are complete and committed. The change is ready to deploy.
- Blocking item before this can be considered fully verified: the 7-step human-check list above must be walked through live in Telegram against a deployed build showing marker `20260803f`.
- No architectural follow-ups identified; this closes the routing mismatch between Portal's `/start` greeting and its Menu Button behavior.

---
*Phase: quick-260803-9ex*
*Completed: 2026-08-03*

## Self-Check: PASSED

- FOUND: frontend/index.html
- FOUND: frontend/app.js
- FOUND: .planning/quick/260803-9ex-fix-portal-platform-bot-default-entry-ro/260803-9ex-SUMMARY.md
- FOUND: commit a34abc7 (Task 1)
- FOUND: commit 1325585 (Task 2)
