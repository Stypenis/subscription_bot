---
phase: 260720-shr
plan: 01
subsystem: ui
tags: [css, javascript, mini-app, dashboard, regression-fix]

requires:
  - phase: 260720-bdg
    provides: "the min-width:108px badge rule this plan corrects"
provides:
  - "DASHBOARD_LEFT_BADGE_VARIANTS.revoked.text shortened to 'Закрыт' (Dashboard-only; cabinet list and detail-screen 'Доступ закрыт' left untouched)"
  - ".dashboard-sub-row .status-badge min-width corrected from 108px to 100px, matching the new post-shortening natural badge widths"
affects: [blogger-dashboard-list-rows]

tech-stack:
  added: []
  patterns:
    - "Empirically measure natural content widths (Playwright headless-Chrome render) before choosing a min-width value, rather than estimating from character count — the 108px value this plan replaces was an unmeasured guess that shipped a regression"

key-files:
  created: []
  modified:
    - frontend/app.js
    - frontend/styles.css
    - frontend/index.html

key-decisions:
  - "Shortened only DASHBOARD_LEFT_BADGE_VARIANTS.revoked.text — left CABINET_BADGE_VARIANTS.revoked.badge and the subscription-detail STATUS_VARIANTS.revoked.badge as full 'Доступ закрыт', per the plan's explicit scope (those screens weren't reported as broken and the longer text reads better as a standalone hero status there)"
  - "Used the plan's pre-measured 100px min-width value verbatim rather than re-deriving it — plan documented it was verified via Playwright render at 393px width before being written"

patterns-established: []

requirements-completed: []

coverage:
  - id: D1
    description: "DASHBOARD_LEFT_BADGE_VARIANTS.revoked.text shortened from 'Доступ закрыт' to 'Закрыт'; CABINET_BADGE_VARIANTS and detail-screen revoked.badge untouched (exactly 2 occurrences of the full text remain)"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js && grep -A2 'var DASHBOARD_LEFT_BADGE_VARIANTS' frontend/app.js | grep -q '\"Закрыт\"' && [ \"$(grep -c '\"Доступ закрыт\"' frontend/app.js)\" = 2 ]"
        status: pass
    human_judgment: false
  - id: D2
    description: ".dashboard-sub-row .status-badge min-width corrected from 108px to 100px"
    verification:
      - kind: unit
        ref: "grep -A3 '\\.dashboard-sub-row \\.status-badge {' frontend/styles.css | grep -q 'min-width: 100px;'"
        status: pass
    human_judgment: true
    rationale: "Visual regression fix (subscriber names wrapping on every Dashboard row) — the grep only proves the CSS value changed, not that names actually stop wrapping on a live render. The plan states this was verified via Playwright before being written, but this executor did not re-render; needs the user's visual confirmation in Telegram that 'Подписчик #1'/#2/#3 style names no longer wrap."
  - id: D3
    description: "Cache-busting build marker bumped from 20260720o to 20260720p across all 4 sync points (app-build meta, styles.css?v=, #build-marker text, app.js?v=)"
    verification:
      - kind: unit
        ref: "[ \"$(grep -c '20260720p' frontend/index.html)\" = \"4\" ] && [ \"$(grep -c '20260720o' frontend/index.html)\" = \"0\" ]"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-shr: Fix badge-width regression + shorten "Доступ закрыт" Summary

**Corrected a same-day regression from quick-260720-bdg: shortened the Dashboard-only "revoked" badge label from "Доступ закрыт" to "Закрыт" and fixed `.dashboard-sub-row .status-badge`'s `min-width` from an unmeasured 108px (too small to constrain the actual long label, but wide enough to squeeze every short-label row) to an empirically-measured 100px.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-07-20T00:00:00Z (approx, worktree spawn)
- **Completed:** 2026-07-20T00:08:00Z
- **Tasks:** 3/3 completed
- **Files modified:** 3

## Accomplishments
- `DASHBOARD_LEFT_BADGE_VARIANTS.revoked.text` in `frontend/app.js` changed from `"Доступ закрыт"` to `"Закрыт"` — `CABINET_BADGE_VARIANTS` and the subscription-detail `STATUS_VARIANTS.revoked.badge` left untouched (verified exactly 2 remaining `"Доступ закрыт"` occurrences).
- `.dashboard-sub-row .status-badge` in `frontend/styles.css` corrected from `min-width: 108px` to `min-width: 100px`, snug against the new post-shortening max natural width ("Отменена" at ~99.5px).
- Bumped all 4 cache-busting sync points in `frontend/index.html` from `20260720o` to `20260720p` (`<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`).

## Task Commits

Each task was committed atomically:

1. **Task 1: Shorten the Dashboard "revoked" badge label** - `4e5487a` (fix)
2. **Task 2: Correct the badge min-width value** - `1a29bba` (fix)
3. **Task 3: Bump cache-busting build marker** - `f838498` (chore)

**Plan metadata:** committed separately by the orchestrator (docs commit, not included here per this session's constraints).

## Files Created/Modified
- `frontend/app.js` - `DASHBOARD_LEFT_BADGE_VARIANTS.revoked.text` shortened to "Закрыт".
- `frontend/styles.css` - `.dashboard-sub-row .status-badge` `min-width` corrected from `108px` to `100px`.
- `frontend/index.html` - Cache-busting build marker bumped `20260720o` → `20260720p` at all 4 sync points.

## Decisions Made
- Implemented the plan's pre-measured values verbatim (label text "Закрыт", min-width 100px) rather than re-deriving them — the plan documented these were empirically verified via Playwright headless-Chrome render at 393px mobile width before being written, and the task instructions said to implement verbatim.
- Kept scope strictly to `DASHBOARD_LEFT_BADGE_VARIANTS` per the plan's explicit exclusion list — did not touch `CABINET_BADGE_VARIANTS` (cabinet-list "Мои подписки") or the detail-screen `STATUS_VARIANTS.revoked.badge`, both of which retain the full "Доступ закрыт" text.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. All three tasks' verification gates passed on first run. Full test suite run afterward (`PYTHONPATH=. pytest -q`, using the main repo's `.venv` since no `.venv` exists inside this worktree) stayed at 135/135 passing, confirming no backend files were touched.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness
- Code changes are committed (`4e5487a`, `1a29bba`, `f838498`) and structurally verified; ready for deploy.
- Live visual confirmation in Telegram is still needed from the user — specifically that "Подписчик #1"/"#2"/"#3"-style names no longer wrap to 2 lines on any Dashboard row (Активен/Отменена/Закрыт), and that the "Закрыт" label reads clearly given the "Отписавшиеся" section header context.
- No blockers for other work — isolated CSS/JS/HTML change, no backend or data-model impact.

---
*Phase: 260720-shr-shorten-badge-fix-width-regression*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: frontend/app.js
- FOUND: frontend/styles.css
- FOUND: frontend/index.html
- FOUND: .planning/quick/260720-shr-shorten-badge-fix-width-regression/260720-shr-SUMMARY.md
- FOUND: commit 4e5487a
- FOUND: commit 1a29bba
- FOUND: commit f838498
