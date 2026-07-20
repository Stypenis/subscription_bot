---
phase: quick-260720-9sk
plan: 01
subsystem: frontend
tags: [css, dashboard, bugfix, mini-app]
dependency-graph:
  requires: []
  provides: [dashboard-sub-row-name-truncation]
  affects: [frontend/styles.css, frontend/index.html]
tech-stack:
  added: []
  patterns: ["white-space:nowrap; overflow:hidden; text-overflow:ellipsis on a flex:1;min-width:0 child — mirrors .list-row__value"]
key-files:
  created: []
  modified:
    - frontend/styles.css
    - frontend/index.html
decisions:
  - "Mirrored the existing .list-row__value ellipsis-truncation pattern onto .dashboard-sub-row__name instead of inventing a new approach"
  - "Bumped app.js?v= alongside styles.css?v= even though app.js itself is unchanged, per the project's established cache-busting convention (all four markers must stay in sync)"
metrics:
  duration: 5 min
  completed: 2026-07-20
status: complete
---

# Phase quick-260720-9sk Plan 01: Fix Dashboard subscriber name wrap Summary

Added the missing ellipsis-truncation properties to `.dashboard-sub-row__name` and bumped the app's cache-busting build marker so a long subscriber name (e.g. "Подписчик #3") now truncates on one line instead of wrapping to two and knocking the trailing `.status-badge` off vertical center.

## What Was Built

**Task 1 — CSS fix:** `.dashboard-sub-row__name` in `frontend/styles.css` (~line 1238) already had `flex: 1; min-width: 0;` but was missing the three truncation properties. Added `white-space: nowrap;`, `overflow: hidden;`, `text-overflow: ellipsis;`, mirroring the proven `.list-row__value` pattern (~lines 704-714) elsewhere in the same file. No other CSS rule touched.

**Task 2 — Cache-busting bump:** Replaced every occurrence of `20260720g` with `20260720h` in `frontend/index.html` (4 occurrences: `<meta name="app-build">`, `/styles.css?v=`, `#build-marker` text, `/app.js?v=`), keeping all four in sync per the project's established convention so Telegram's WebView self-heal script and the on-screen build marker both reflect the fresh build.

## Deviations from Plan

None — plan executed exactly as written.

## Verification

- `.dashboard-sub-row__name` contains all three of `white-space: nowrap`, `overflow: hidden`, `text-overflow: ellipsis` alongside its existing `flex: 1; min-width: 0` — confirmed via grep.
- `frontend/index.html` has exactly 4 occurrences of `20260720h` and zero of `20260720g` — confirmed via grep/test.
- `git diff` of `frontend/styles.css` across both commits touches only the `.dashboard-sub-row__name` rule block; no JS files changed.

## Commits

- `13f7321`: fix(quick-260720-9sk): add ellipsis truncation to dashboard-sub-row__name
- `3593f16`: chore(quick-260720-9sk): bump cache-busting build marker to 20260720h

## Post-Execution (Not Done Here — Manual Step)

Per the plan's `<output>` section, this is left for the user to do after review:
- Deploy via `railway up --service web`
- Confirm `20260720h` is live via curl on `/styles.css?v=20260720h` and the app-build meta
- Visually confirm the previously-wrapped subscriber-name row now truncates with an ellipsis

## Self-Check: PASSED

- FOUND: frontend/styles.css contains the three added properties on `.dashboard-sub-row__name`
- FOUND: frontend/index.html contains exactly 4 occurrences of `20260720h`, 0 of `20260720g`
- FOUND: commit 13f7321
- FOUND: commit 3593f16
