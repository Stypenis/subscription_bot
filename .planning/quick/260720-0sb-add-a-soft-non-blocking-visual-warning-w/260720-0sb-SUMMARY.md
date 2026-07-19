---
phase: quick-260720-0sb
plan: 01
subsystem: ui
tags: [frontend, vanilla-js, settings, compliance, payment-link]

requires:
  - phase: quick-260719-mpb
    provides: colored icon-tile pattern (--color-tile-*-bg tokens + .list-row__icon--* modifiers) reused for the new payment tile
provides:
  - Persistent "Приём оплат" Settings row (always navigates to settingsCompliance regardless of payments_ready)
  - Soft, non-blocking inline warning on the payment-link field for implausible values
affects: [settings-screen, compliance-flow]

tech-stack:
  added: []
  patterns:
    - "Reused .field-error (hidden-by-default) class for a passive, non-blocking inline hint instead of introducing new warning CSS"
    - "Reused the fixed-token + inline-SVG stroke=currentColor icon-tile pattern from quick-260719-mpb for a 5th tile color (teal)"

key-files:
  created: []
  modified:
    - frontend/styles.css
    - frontend/index.html
    - frontend/app.js

key-decisions:
  - "Persistent payment row placed immediately after the Дашборд row, mirroring its name+chevron-only shape (no value span)"
  - "Payment-link plausibility check is a simple client-side heuristic (strip optional http(s):// scheme, flag values with no dot) -- purely advisory, never blocks Save, never touches normalize_payment_link()"
  - "Build marker bumped 20260720a -> 20260720b in all four required places (meta tag, styles.css link, app.js script, visible #build-marker div)"

requirements-completed: [QUICK-260720-0sb]

coverage:
  - id: D1
    description: "Persistent Settings row ('Приём оплат') always opens the compliance screen, regardless of payments_ready"
    requirement: "QUICK-260720-0sb"
    verification:
      - kind: unit
        ref: "node -e structural check (Task 3 verify block) -- confirms settingsPaymentRow click handler wired to showScreen(\"settingsCompliance\") unconditionally"
        status: pass
    human_judgment: true
    rationale: "Structural checks confirm the handler is wired unconditionally in source, but actual runtime behavior (row visible and functional after payments_ready=true, in both Telegram light and dark theme) needs a human to open the Mini App and tap it."
  - id: D2
    description: "Soft inline warning appears for implausible payment-link values and disappears for plausible/empty ones; Save is never blocked"
    requirement: "QUICK-260720-0sb"
    verification:
      - kind: unit
        ref: "node -e structural check (Task 3 verify block) -- confirms updatePaymentLinkWarning() heuristic and input-listener wiring exist; node --check frontend/app.js passes"
        status: pass
    human_judgment: true
    rationale: "The heuristic logic is verified structurally, but the plan explicitly calls for manual confirmation of the visual behavior (warning shows/hides correctly while typing, Save still works, renders correctly in both Telegram themes) -- this is a UX/visual judgment call, not something the structural regex checks can confirm."

duration: 15min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-0sb: Persistent payment Settings row + soft payment-link warning Summary

**Added an always-visible "Приём оплат" Settings row (mirrors the existing colored icon-tile pattern) so bloggers can re-open payment/compliance setup after completion, plus a soft non-blocking inline warning for implausible payment-link values -- both pure frontend, zero backend changes.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-07-20 (session start)
- **Completed:** 2026-07-20
- **Tasks:** 3/3 completed
- **Files modified:** 3 (`frontend/styles.css`, `frontend/index.html`, `frontend/app.js`)

## Accomplishments

- Closed the "no persistent path back to payment/compliance screen" gap: a new `settings-payment-row` li, placed after the Дашборд row, always calls `showScreen("settingsCompliance")` with no `payments_ready` guard -- unlike `complianceBanner`, which hides itself once setup is complete and remains the only prior entry point.
- Closed the "no feedback for garbage payment links" gap: a new `settings-payment-link-warning` paragraph (reusing the existing `.field-error` class) toggles visible when the payment-link value, after stripping an optional `http(s)://` scheme, contains no `.` character -- purely advisory, the Save handler and `PATCH /api/blogger/compliance` payload are untouched.
- New teal (`#30B0C7`) fixed, theme-independent tile color token (`--color-tile-payment-bg`) and `.list-row__icon--payment` modifier, following the exact convention of the four existing tile tokens from quick-260719-mpb.
- Cache-busting build marker bumped `20260720a` -> `20260720b` in all four required places.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add payment tile color token and icon-tile modifier (CSS)** - `ae08799` (feat)
2. **Task 2: Add persistent payment Settings row, inline warning element, and bump build marker (HTML)** - `f8c0559` (feat)
3. **Task 3: Wire persistent-row navigation and non-blocking link warning heuristic (JS)** - `c92d0dd` (feat)

_Note: this quick task's docs commit (SUMMARY.md/STATE.md) is handled by the orchestrator in a later step, per this task's constraints._

## Files Created/Modified

- `frontend/styles.css` - New `--color-tile-payment-bg` token + `.list-row__icon--payment` modifier
- `frontend/index.html` - New `settings-payment-row` li, `settings-payment-link-warning` paragraph, build marker bump (4 places)
- `frontend/app.js` - New element refs, unconditional click handler for the row, `updatePaymentLinkWarning()` heuristic wired on input + on entering `settingsCompliance`

## Decisions Made

- Reused `.field-error` (already theme-aware, hidden-by-default) for the new warning element instead of introducing a new CSS class -- matches the plan's explicit instruction and keeps styling consistent with every other inline field hint in the app (price/about/inn errors).
- Reused the existing fixed-token + inline-SVG `stroke="currentColor"` icon-tile pattern (from quick-260719-mpb) for the new payment tile rather than inventing a new visual treatment, keeping the Settings list visually consistent.
- Chose iOS system teal (`#30B0C7`) for the new tile since it's an unused hue among the existing four tokens (blue/green/orange/indigo).

## Deviations from Plan

None - plan executed exactly as written. All three tasks' automated structural verification checks passed on first attempt; no auto-fixes were needed.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. Manual Telegram light/dark-theme visual verification (per the plan's `<verification>` section) is still recommended but not required to close this task technically -- structural/automated checks all pass and the backend test suite is unaffected.

## Next Phase Readiness

- `frontend/index.html`'s build marker is now `20260720b` -- this needs to be deployed (`railway up --service web`) before the fix is live for the user to visually confirm, per the project's established build-marker verification pattern (see STATE.md session history).
- No blockers for future work. The new payment row and warning element follow established patterns closely enough that future Settings-screen additions can reuse the same shape directly.

---
*Phase: quick-260720-0sb*
*Completed: 2026-07-20*

## Self-Check: PASSED

All modified files (frontend/styles.css, frontend/index.html, frontend/app.js, this SUMMARY.md) confirmed present on disk. All three task commit hashes (ae08799, f8c0559, c92d0dd) confirmed present in git log.
