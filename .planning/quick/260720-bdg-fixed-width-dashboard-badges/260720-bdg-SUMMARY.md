---
phase: 260720-bdg
plan: 01
subsystem: ui
tags: [css, flexbox, mini-app, dashboard]

requires: []
provides:
  - ".dashboard-sub-row .status-badge now has a fixed min-width (108px) + text-align:center, so .dashboard-sub-row__accessory's total width is consistent regardless of which status-badge variant (Активен/Истекает/Отменена/Доступ закрыт) is showing on a given row"
affects: [blogger-dashboard-list-rows]

tech-stack:
  added: []
  patterns:
    - "Fixed min-width badge sizing scoped to a specific row context (.dashboard-sub-row .status-badge), mirroring the existing scoped-rule convention already used for this selector, rather than widening .status-badge globally"

key-files:
  created: []
  modified:
    - frontend/styles.css
    - frontend/index.html

key-decisions:
  - "Kept the min-width fix scoped to .dashboard-sub-row .status-badge only, per the plan's explicit instruction — did NOT widen badges on the subscriber cabinet screen, which has its own layout and hasn't reported this problem"
  - "Added white-space: nowrap to the base .status-badge rule (applies everywhere, safe) as the plan's small defensive addition so the 2-word 'Доступ закрыт' label can never wrap internally"

patterns-established: []

requirements-completed: []

coverage:
  - id: D1
    description: "Base .status-badge rule gets white-space: nowrap"
    verification:
      - kind: unit
        ref: "grep -A10 '^\\.status-badge {' frontend/styles.css | grep -q 'white-space: nowrap;'"
        status: pass
    human_judgment: false
  - id: D2
    description: ".dashboard-sub-row .status-badge gets min-width: 108px; text-align: center so the accessory column width is consistent across badge variants"
    verification:
      - kind: unit
        ref: "grep -A5 '\\.dashboard-sub-row \\.status-badge' frontend/styles.css | grep -q 'min-width: 108px;'"
        status: pass
    human_judgment: true
    rationale: "This is a visual-consistency fix (row heights / name-wrap behavior depending on badge width) — the automated grep only proves the CSS property exists, not that it visually resolves the reported row misalignment on the actual Dashboard. The 108px figure is an estimate per the plan (uppercase 13px/600-weight/0.5px-letter-spacing text + 10px padding each side), not measured in a live browser. Needs the user's visual confirmation in Telegram."
  - id: D3
    description: "Cache-busting build marker bumped from 20260720m to 20260720n across all 4 sync points (app-build meta, styles.css?v=, #build-marker text, app.js?v=)"
    verification:
      - kind: unit
        ref: "[ \"$(grep -c '20260720n' frontend/index.html)\" = \"4\" ] && [ \"$(grep -c '20260720m' frontend/index.html)\" = \"0\" ]"
        status: pass
    human_judgment: false

duration: 6min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-bdg: Fixed-width dashboard status badges Summary

**`.dashboard-sub-row .status-badge` now has `min-width: 108px; text-align: center`, plus `white-space: nowrap` added to the base `.status-badge` rule — the widest badge label ("ДОСТУП ЗАКРЫТ") no longer eats extra horizontal space from the row name column, so name-wrap behavior on the Dashboard depends only on the name's own length, never on which badge variant happens to be showing.**

## Performance

- **Duration:** 6 min
- **Started:** 2026-07-20T16:16:00Z (approx, worktree spawn)
- **Completed:** 2026-07-20T16:22:55Z
- **Tasks:** 2/2 completed
- **Files modified:** 2

## Accomplishments
- Added `white-space: nowrap;` to the base `.status-badge` rule (`frontend/styles.css` ~line 894) — global, safe everywhere, prevents the 2-word "Доступ закрыт" label from ever wrapping internally.
- Added a new scoped rule `.dashboard-sub-row .status-badge { min-width: 108px; text-align: center; }` right after `.dashboard-sub-row__date` — no pre-existing scoped rule for this selector was found, so this created a new block rather than extending one.
- Bumped all 4 cache-busting sync points in `frontend/index.html` from `20260720m` to `20260720n` (`<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`).

## Task Commits

Each task was committed atomically:

1. **Task 1: Add nowrap + fixed-width dashboard badge CSS** - `d5798bd` (fix)
2. **Task 2: Bump cache-busting build marker** - `719b715` (chore)

**Plan metadata:** committed separately by the orchestrator (docs commit, not included here per this session's constraints).

## Files Created/Modified
- `frontend/styles.css` - Added `white-space: nowrap` to base `.status-badge`; added new `.dashboard-sub-row .status-badge` scoped rule with `min-width: 108px; text-align: center`.
- `frontend/index.html` - Bumped cache-busting build marker `20260720m` → `20260720n` at all 4 sync points.

## Decisions Made
- No pre-existing `.dashboard-sub-row .status-badge` scoped rule existed in the file, so a new rule block was added (per the plan's own conditional instruction) rather than extending an existing one.
- Followed the plan's `108px` estimate as-is — no headless-browser measurement tool was available in this session to verify more precisely; acceptable per the plan's own fallback language ("can be visually corrected in a follow-up if the user reports it's off").

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. Both tasks' verification gates passed on first run. Full test suite run afterward (`PYTHONPATH=. pytest -q`, using the main repo's `.venv` since no `.venv` exists inside this worktree) stayed at 134/134 passing, confirming no backend files were touched.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Code changes are committed (`d5798bd`, `719b715`) and structurally verified; ready for deploy.
- Live visual confirmation in Telegram (does the "Доступ закрыт" row's badge now look uniform width with the other variants, and does row height / name-wrap now depend only on name length) is still needed from the user — the 108px figure is an estimate, not pixel-measured.
- No blockers for other work — isolated CSS/HTML change, no backend or data-model impact.

---
*Phase: 260720-bdg-fixed-width-dashboard-badges*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: frontend/styles.css
- FOUND: frontend/index.html
- FOUND: .planning/quick/260720-bdg-fixed-width-dashboard-badges/260720-bdg-SUMMARY.md
- FOUND: commit d5798bd
- FOUND: commit 719b715
