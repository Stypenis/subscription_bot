---
phase: quick-260713-tr4
plan: 01
subsystem: ui
tags: [css, javascript, telegram-mini-app, dark-theme, skeleton-loading]

requires: []
provides:
  - "Readable input text in dark Telegram theme (transparent input backgrounds)"
  - "No skeleton flash on Settings for photo-less channels"
affects: [frontend]

tech-stack:
  added: []
  patterns:
    - "Deferred-reveal skeleton loading: schedule the loading placeholder via setTimeout and cancel it on fast resolve, instead of showing it immediately"

key-files:
  created: []
  modified:
    - frontend/styles.css
    - frontend/app.js

key-decisions:
  - "Fixed input readability via background: transparent (not by touching --color-text or theme-sync logic) so the field inherits the surrounding .card-white background in both themes"
  - "Skeleton reveal deferred ~150ms via setTimeout, cancelled in both .then and .catch of the media fetch, so the common fast/no-photo case never flashes gray"

patterns-established: []

requirements-completed: []

coverage:
  - id: D1
    description: "Text inputs (.about-textarea, .price-input, .text-input) have background: transparent so typed text is readable in dark Telegram theme"
    verification:
      - kind: unit
        ref: "grep -c 'background: transparent' frontend/styles.css (== 3)"
        status: pass
    human_judgment: true
    rationale: "Visual legibility in real Telegram dark theme can only be confirmed by a human opening the actual Mini App — grep only proves the CSS rule exists, not that it renders correctly."
  - id: D2
    description: "loadSettingsChannel defers the skeleton reveal ~150ms and cancels it on fast fetch resolve, eliminating the gray flash for photo-less channels while still showing photos for channels that have one"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js"
        status: pass
    human_judgment: true
    rationale: "Absence of a visual flash and correct photo display are runtime UI behaviors that require a human to open Settings in the real Mini App; node --check only proves syntax validity."

duration: 15min
completed: 2026-07-13
status: incomplete
---

# Quick Task 260713-tr4: Fix two UI bugs found during Phase 4 manual UAT Summary

**Transparent input backgrounds fix white-on-white text in dark Telegram theme; deferred skeleton reveal (~150ms, cancelled on fast fetch) eliminates the gray avatar flash for photo-less channels in Settings.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 2 of 3 complete (Task 3 is a blocking human-verify checkpoint, not yet resolved)
- **Files modified:** 2

## Accomplishments
- `.about-textarea`, `.price-input`, `.text-input` now declare `background: transparent`, so typed text (About, price, payment-link/INN, dashboard date-range inputs) shows over the `.card-white` background instead of the browser's UA-default white form-control background — fixing near-invisible text when Telegram's dark-theme `--color-text` is synced in.
- `loadSettingsChannel()` no longer shows the skeleton immediately. The photo stays hidden and a `setTimeout(..., 150)` schedules the skeleton reveal; both the fetch's `.then` and `.catch` clear that timer first, so a fast resolve (the common localhost / no-photo case) cancels the reveal before it's ever visible. Photo-bearing channels still load and display their photo normally.

## Task Commits

Each task was committed atomically:

1. **Task 1: Give text inputs an explicit transparent background (Bug 2)** - `ac165fc` (fix)
2. **Task 2: Defer skeleton reveal in loadSettingsChannel (Bug 1)** - `625fa91` (fix)

Task 3 (`checkpoint:human-verify`, gate="blocking") has NOT been executed — awaiting human verification in the real Telegram Mini App.

## Files Created/Modified
- `frontend/styles.css` - Added `background: transparent;` to `.about-textarea`, `.price-input`, `.text-input`
- `frontend/app.js` - `loadSettingsChannel()` reworked to defer the skeleton reveal via a cancellable `setTimeout`

## Decisions Made
- Kept the fix scoped to `background` only on the three input rules — did not touch `--color-text` or `applyTelegramTheme()`, to avoid touching theme-sync logic that works correctly already.
- Used a single shared timer variable (`skeletonTimer`) scoped to each `loadSettingsChannel()` call, cleared in both success and failure fetch branches.

## Deviations from Plan

None - plan executed exactly as written for Tasks 1 and 2.

## Issues Encountered
None. Both automated verifications passed on first attempt:
- `grep -c 'background: transparent' frontend/styles.css` → 3
- `node --check frontend/app.js` → passed
- Full backend regression suite: `python -m pytest -q` → 93 passed, 0 failed (re-confirmed after merge to main)

## User Setup Required
None - no external service configuration required. Frontend files are served live by StaticFiles (no uvicorn restart needed for this change).

## Next Phase Readiness
- Task 3 checkpoint is outstanding: a human must open the real Mini App in Telegram (ideally with dark theme forced/emulated) and confirm:
  1. Typed text is legible (not white-on-white) on About, price, payment-link/INN, and dashboard date-range inputs.
  2. Settings for a photo-less channel shows no gray skeleton flash on entry.
  3. Settings for a channel with a photo still loads and displays the photo.
- Until this checkpoint is approved, this quick task is NOT complete — `status: incomplete` above reflects that.

---
*Phase: quick-260713-tr4*
*Completed: 2026-07-13 (pending checkpoint approval)*
