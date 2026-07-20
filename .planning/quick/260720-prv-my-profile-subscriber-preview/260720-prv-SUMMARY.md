---
quick_id: 260720-prv
subsystem: ui
tags: [vanilla-js, frontend, mini-app, preview-mode]

# Dependency graph
requires: []
provides:
  - "Мой профиль" Settings row that lets a blogger preview their own subscriber-facing offer/payment flow read-only
affects: [frontend/app.js subscriber-flow entry points, frontend/index.html Settings screen, frontend/styles.css icon-tile tokens]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Preview-mode flag reusing a real server-driven flow verbatim (previewMode + subscriberSlug override) instead of building a parallel static mockup"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "Reuse the real subscriber offer/payment flow verbatim (entered with the blogger's own slug via GET /api/blogger/settings) rather than building a separate static preview screen — confirmed via codebase reading that the subscriber flow is already fully server-driven and screen-generic."
  - "Preview-only: the 'Принимаю' button never calls POST /api/subscriber/accept-offer while previewMode is true — user-confirmed decision, not left as a disabled button (guard short-circuits with haptic + alert instead)."
  - "Picked #FF2D55 (pink/magenta) for the new profile icon tile — visually distinct from the existing 5 fixed tile-color tokens (#007AFF/#34C759/#FF9500/#5856D6/#30B0C7)."
  - "Preview banner uses fixed theme-independent tokens (--color-tile-profile-bg + --color-on-dark), matching the offer-hero/icon-tile convention, not the theme-synced --color-accent used by .compliance-banner."

requirements-completed: []

# Metrics
duration: ~35min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-prv: "Мой профиль" subscriber-view preview Summary

**Added a read-only "Мой профиль" Settings row that lets a blogger preview exactly what a subscriber sees after opening their invite link, by reusing the real server-driven offer/payment flow with the Accept-offer button neutralized.**

## Performance

- **Duration:** ~35 min
- **Started:** 2026-07-20T17:03:00Z (approx, session start)
- **Completed:** 2026-07-20T17:39:02Z
- **Tasks:** 4/4 completed
- **Files modified:** 3 (`frontend/index.html`, `frontend/app.js`, `frontend/styles.css`)

## Accomplishments

- New `#settings-profile-preview-row` Settings row (filled person icon, SVG chevron) wired to `enterProfilePreview()`, which fetches the blogger's own slug via `GET /api/blogger/settings` and enters the real subscriber flow (`loadSubscriberState()`) with `previewMode = true`.
- Two `.preview-banner` notices (inside `#offer-section` and `#payment-section`, both `hidden` by default) that show/hide based on `previewMode` + the currently rendered screen, via a new `updatePreviewBanners()` helper called after every `loadSubscriberState()` resolution (success and network-failure fallback paths both covered).
- The "Принимаю" button's click handler now has a `previewMode` guard as its unconditional first statement — bails out with a haptic tick + `tg.showAlert()` before the real `POST /api/subscriber/accept-offer` call is even reachable in preview mode. Verified by re-reading the final diff: the guard's `return` makes the API call, `showScreen("payment")`, and success/error branches all unreachable while `previewMode` is true.
- `goBack()` gained a new branch (`previewMode && (currentScreen === "offer" || currentScreen === "payment")`) that resets `previewMode`/`subscriberSlug` and returns to Settings — placed before the pre-existing `offerFulltext` branch so the "Открыть полный текст →" round-trip (which always returns to `"offer"`, in both real and preview use) stays unaffected.
- `enterSubscriberFlow()` — the single real subscriber-entry funnel (called from the renewal-restart button and from `initApp()`'s `start_param` branch) — now defensively resets `previewMode = false` on every genuine subscriber session.
- Cache-busting build marker bumped from `20260720q` to `20260720r` across all 4 sync points in `frontend/index.html`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Settings row, icon-tile color, preview-banner markup** - `d232adf` (feat)
2. **Task 2: Wire preview entry point, banner visibility, Accept-button guard** - `6391811` (feat)
3. **Task 3: goBack() preview-exit branch + defensive reset** - `75ed7ed` (feat)
4. **Task 4: Cache-busting bump** - `a5d5fc6` (chore)

_No plan-metadata commit made here — orchestrator handles the docs commit separately per task instructions._

## Files Created/Modified

- `frontend/index.html` — new `#settings-profile-preview-row` list row (after the existing 5 Settings rows); `#offer-preview-banner` / `#payment-preview-banner` markup inside `#offer-section` / `#payment-section`; 4 build-marker sync points bumped to `20260720r`.
- `frontend/app.js` — `previewMode` state var; DOM refs for the new row + both banners; `enterProfilePreview()`; `updatePreviewBanners()`; click handler for the new Settings row; `previewMode` guard as the first line of the `offerAcceptButton` click handler; new `goBack()` branch; defensive `previewMode = false` reset in `enterSubscriberFlow()`.
- `frontend/styles.css` — `--color-tile-profile-bg: #FF2D55` token; `.list-row__icon--profile` rule; `.preview-banner` rule (fixed theme-independent colors, matches `.field-error`/`.offer-hero` visual weight).

## Decisions Made

- Preview banner copy/emoji: used the HTML numeric entity `&#128065;` (👁) instead of a raw Unicode emoji character in the source, matching the codebase's existing convention for all other emoji in `index.html` (e.g. `&#128142;`, `&#10003;`, `&#128237;`) — not explicitly specified in the plan but consistent with established style.
- Restructured `loadSubscriberState()`'s screen-branching slightly (introduced a local `screenName` variable) so `showScreen(...)` and the new `updatePreviewBanners(...)` call always run against the same resolved screen name in both the success and `.catch()` fallback paths, rather than duplicating the banner-toggle call three times inline as the plan's literal snippet implied.
- Verified (read-only investigation, no code change needed): `offer`/`payment` are both in `NO_BACK_SCREENS`, which hides Telegram's native `tg.BackButton` on those screens — but the app also has its own always-visible, unconditionally-wired in-app `#back-button` chevron in the header (`backButton.addEventListener("click", goBack)`, not gated by `NO_BACK_SCREENS`). Confirmed this in-app button remains clickable during preview, so the new `goBack()` exit branch is actually reachable by the blogger without any further change.

## Deviations from Plan

None (functional) — plan executed exactly as specified. Two minor implementation-detail choices are logged above under "Decisions Made" (emoji-entity consistency, and a small refactor of `loadSubscriberState()` to avoid triplicating the banner-toggle call) — neither changes behavior described in the plan, both fall under normal implementation judgment rather than Rule 1-4 deviations.

## Issues Encountered

The plan's `260720-prv-PLAN.md` file existed only as an untracked file in the main repo (`/Users/tema/Desktop/subscription_bot/.planning/quick/260720-prv-my-profile-subscriber-preview/`), not yet committed there and therefore absent from this worktree's checked-out branch. Copied the plan file into the worktree before starting execution — no plan content was altered.

## User Setup Required

None — no external service configuration required. No backend/DB changes; reuses existing `GET /api/blogger/settings` and `GET /api/subscriber/state` endpoints as-is.

## Next Phase Readiness

- Frontend-only change, fully self-contained. `node --check frontend/app.js` passes; all 4 task-level verification gates passed.
- `PYTHONPATH=. .venv/bin/pytest -q` (run via the main repo's `.venv`, since this worktree has no venv of its own): **135 passed**, 0 failed. No backend files were touched by this task, so this count reflects whatever `quick-260720-rdt` (a concurrent task touching the backend/migrations) has landed in this worktree's base at time of this run — not a fixed target, per task instructions.
- Not deployed to Railway — deferred to the orchestrator per task constraints.
- Known limitation (by design, matches plan's explicit scope): only the offer/payment screens are previewable; the `status`/`subscription` (existing-subscriber cabinet) screens are out of scope for this task.

---
*Quick task: 260720-prv*
*Completed: 2026-07-20*

## Self-Check: PASSED

All modified files present on disk (frontend/index.html, frontend/app.js, frontend/styles.css, this SUMMARY.md). All 4 task commits (d232adf, 6391811, 75ed7ed, a5d5fc6) confirmed present in `git log --oneline --all`.
