---
phase: quick-260722-6of
plan: 01
subsystem: ui
tags: [frontend, vanilla-js, settings, onboarding, tribute-inspired]

requires: []
provides:
  - "#setup-checklist Tribute-style progress card on the blogger Settings screen"
  - "renderSetupChecklist(data) in frontend/app.js, called from both loadSettings() paint paths"
  - "de-duplicated compliance nudge (checklist supersedes the standalone #compliance-banner while visible)"
affects: [settings-screen, onboarding-nudges]

tech-stack:
  added: []
  patterns:
    - "Tribute-style progress checklist card reusing .card-white surface + --color-tile-* tokens"
    - "Array.prototype.forEach.call(nodeList, fn) for NodeList iteration (existing codebase convention)"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/styles.css
    - frontend/app.js

key-decisions:
  - "The 'published' step's click handler is a haptic-only no-op in the incomplete branch: Settings is only ever reached for an already-published blogger (initApp()'s published-flag gate), so this state cannot occur in practice; routing to the onboarding 'compliance' screen would regress UX (its fields aren't pre-populated from lastSettings) for a path that never fires."
  - "Compliance de-duplication implemented as a one-way force-hide (checklist visible => hide #compliance-banner) rather than removing the banner's own toggle logic, so the banner's pre-existing payments_ready-based hide/show behavior is untouched when the checklist itself is hidden (all steps done)."

requirements-completed: [COMP-01, ONBD-02, ONBD-04, PRICE-01]

coverage:
  - id: D1
    description: "Setup-checklist card renders on Settings for a blogger with any incomplete step, showing 'N из 4' and per-step done/incomplete state driven only by data.price/about/payments_ready/published"
    requirement: "PRICE-01"
    verification:
      - kind: unit
        ref: "grep gate: id=\"setup-checklist\" + 4x data-step= present in frontend/index.html; function renderSetupChecklist present + called >=3x in frontend/app.js"
        status: pass
    human_judgment: true
    rationale: "Visual card layout, progress text rendering, and correct done/undone state per real blogger data require a human to open Settings in Telegram (or a local render) and confirm the card looks right and reflects the true setup state — this is a UI polish/nudge feature, not something a grep gate can fully prove."
  - id: D2
    description: "Incomplete steps are tappable and navigate to the existing priceEdit/aboutEdit/settingsCompliance screens; done steps are non-interactive"
    requirement: "ONBD-02"
    verification:
      - kind: unit
        ref: "code review: click handler in frontend/app.js checks setup-step--done before navigating, dispatches showScreen('priceEdit'|'aboutEdit'|'settingsCompliance') per data-step"
        status: pass
    human_judgment: true
    rationale: "Tap-to-navigate behavior is best confirmed by actually tapping each incomplete step in the running app rather than trusting static code inspection alone."
  - id: D3
    description: "Card vanishes entirely when all 4 steps are done; compliance step is nudged exactly once (checklist force-hides #compliance-banner while visible)"
    requirement: "COMP-01"
    verification:
      - kind: unit
        ref: "code review: renderSetupChecklist toggles 'hidden' on #setup-checklist when doneCount>=4, and force-adds 'hidden' to complianceBanner when !allDone"
        status: pass
    human_judgment: true
    rationale: "Confirming the old banner is genuinely never shown alongside the new checklist for the same gap, and that the card fully disappears once done, needs a live look at a fully-set-up blogger's Settings screen."
  - id: D4
    description: "published field persisted in the cached sb_settings_snapshot so the 'Опубликуйте страницу' step paints correctly from cache on repeat visits"
    requirement: "ONBD-04"
    verification:
      - kind: unit
        ref: "grep gate: 'published:' present in frontend/app.js snapshot-write object"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-07-22
status: complete
---

# Quick Task 260722-6of: Tribute-inspired setup checklist nudge — Summary

**Added a Tribute-style "N из 4" setup-progress card to the top of the blogger Settings screen, driven entirely by existing `/api/blogger/settings` fields (price/about/payments_ready/published) — no new backend surface — that hides itself once all four steps are complete and de-duplicates the old standalone compliance banner.**

## Performance

- **Duration:** ~25 min
- **Tasks:** 2/2 completed
- **Files modified:** 3 (frontend/index.html, frontend/styles.css, frontend/app.js)

## Accomplishments
- `#setup-checklist` card (4 static step rows: price/about/compliance/published) added to `#settings-section`, positioned above `#compliance-banner`, starting hidden
- `.setup-checklist` / `.setup-step` styles added, reusing `.card-white`'s surface treatment and the existing `--color-tile-price/-about/-payment/-dashboard-bg` tokens — no new color literals
- `renderSetupChecklist(data)` computes per-step done state strictly from `data.price`, `data.about`, `data.payments_ready`, `data.published`, toggles `setup-step--done` per row, sets the "N из 4" progress text, hides the whole card once all 4 are done, and force-hides `#compliance-banner` while the checklist itself is visible (single compliance nudge)
- Wired into both `loadSettings()` paint paths (instant snapshot paint + live `/api/blogger/settings` fetch), mirroring the existing `loadSettingsChannel` dual-call pattern
- `published` added to the cached `sb_settings_snapshot` object so the "Опубликуйте страницу" step paints correctly from cache from the second Settings visit onward
- Incomplete steps navigate to the existing `priceEdit`/`aboutEdit`/`settingsCompliance` screens on tap; done steps are non-interactive no-ops

## Task Commits

Each task was committed atomically:

1. **Task 1: Add the setup-checklist card markup and styles (HTML + CSS)** - `5793f37` (feat)
2. **Task 2: Wire the checklist to live settings data and de-duplicate the compliance banner (JS)** - `ccf39fa` (feat)

_Note: no docs/metadata commit was created per this run's explicit constraint (SUMMARY/STATE/PLAN commits handled separately by the orchestrator)._

## Files Created/Modified
- `frontend/index.html` - added `#setup-checklist` card markup (4 `data-step` rows) inside `#settings-section`, before `#compliance-banner`
- `frontend/styles.css` - added `.setup-checklist`/`.setup-step*` rules reusing `.card-white` treatment and existing `--color-tile-*` tokens
- `frontend/app.js` - added element refs, `renderSetupChecklist(data)`, step click handlers, two call sites in `loadSettings()`, and `published` in the cached snapshot

## Decisions Made
- The "published" step's incomplete branch is a haptic-only no-op rather than routing anywhere: Settings is only ever reached for an already-published blogger (per `initApp()`'s `data.published` gate confirmed by reading the existing entry-routing logic), so this branch cannot actually fire in production. Routing it to the onboarding `compliance` screen was rejected because that screen's fields aren't pre-populated from `lastSettings`, which would be a real UX regression on a path that never executes anyway.
- Compliance de-duplication implemented as an additive force-hide (`if (!allDone) complianceBanner.classList.add("hidden")`) layered on top of the banner's existing `payments_ready`-based toggle, rather than removing/replacing that toggle — keeps the banner's own hide-when-payments_ready-true behavior intact for the all-done case with zero risk of re-introducing a double nudge.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
- `python`/`python3 -m pytest` was not available directly in this worktree (no local `.venv`); the main repo's `.venv` at `/Users/tema/Desktop/subscription_bot/.venv` was used instead (`/Users/tema/Desktop/subscription_bot/.venv/bin/python -m pytest -q`) to run the suite against this worktree's code. Not a plan deviation — purely a local environment-discovery step, no code or plan changes involved. All 193 backend tests passed.

## User Setup Required

None - no external service configuration required. This is a pure frontend addition with no backend/DB changes.

## Next Phase Readiness
- Feature is complete and self-contained; no follow-up work required by this task.
- Not yet visually confirmed in Telegram — per project convention, a future deploy of this change should bump `#build-marker`, the `?v=` cache-bust on `styles.css`/`app.js`, and the `app-build` meta tag together (out of scope for this execution, which only produced commits — no deploy was requested or performed).

---
*Phase: quick-260722-6of*
*Completed: 2026-07-22*
