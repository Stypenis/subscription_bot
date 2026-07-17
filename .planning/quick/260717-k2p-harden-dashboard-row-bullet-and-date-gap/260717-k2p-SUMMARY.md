---
phase: 260717-k2p-harden-dashboard-row-bullet-and-date-gap
plan: 01
subsystem: frontend
tags: [css, defensive-hardening, dashboard]
dependency-graph:
  requires: []
  provides: [dashboard-row-list-style-and-gap-fallbacks]
  affects: [frontend/styles.css]
tech-stack:
  added: []
  patterns: [redundant-li-level-list-style, gap-margin-fallback, scoped-not-global-badge-spacing]
key-files:
  created: []
  modified:
    - frontend/styles.css
decisions:
  - "Added list-style: none directly on .dashboard-sub-row (the <li>), redundant with the existing .dashboard-sub-list (<ul>) rule, so a bullet can't reappear even if list-style inheritance is ever bypassed."
  - "Added margin-left: var(--space-sm) to .dashboard-sub-row__date as a fallback alongside the existing flex gap on .dashboard-sub-row, in case gap is ever not honored."
  - "Scoped the badge-spacing fallback to .dashboard-sub-row .status-badge rather than the shared .status-badge base rule, since that base rule is also used in unrelated contexts (subscriber Screen 3 hero, cabinet rows) where this margin is not wanted."
metrics:
  duration: "~10 minutes"
  completed: 2026-07-17
status: complete
---

# Quick Task 260717-k2p: Harden dashboard row against bullet marker and glued name/date text Summary

Added two small, additive CSS fallbacks to `frontend/styles.css`'s dashboard subscriber-row rules, on top of the existing (already believed-correct) `.dashboard-sub-list`/`.dashboard-sub-row` CSS, per user request for defensive hardening against a phone screenshot report of a visible bullet marker and a glued-together name/date.

## Context

Prior investigation (not redone here) found:
- `.dashboard-sub-list` already had `list-style: none; margin: 0; padding: 0;` (commit e340ed5).
- `.dashboard-sub-row` already had `display: flex; gap: var(--space-sm);`.
- An isolated repro of the exact current CSS/markup did not reproduce either symptom in headless Chrome or desktop Safari/WebKit.
- The deployed Railway CSS was curled directly and already contains the list-style fix.
- This strongly suggests the reporting phone was viewing a stale cached bundle from before commit e340ed5, not a live bug in the current source.

Given this project's own precedent (commit e068191 added a redundant inline-style fix for a dashboard-avatar cascade issue in this same list that was never fully root-caused), this task adds a second, independent layer of defense for the two specific symptoms, without removing or relying differently on the existing correct rules.

## What Changed

`frontend/styles.css`:

1. **`.dashboard-sub-row`** — added `list-style: none;` directly on the rule (the `<li>` itself), redundant with `.dashboard-sub-list`'s existing `list-style: none;` (the `<ul>`). Both rules now carry it; neither was removed.

2. **`.dashboard-sub-row__date`** — added `margin-left: var(--space-sm);`, a fallback alongside the parent `.dashboard-sub-row`'s existing `gap: var(--space-sm);`. The `gap` declaration was not touched.

3. New rule **`.dashboard-sub-row .status-badge`** — added `margin-left: var(--space-sm);`, scoped specifically to a badge inside a dashboard row (checked `renderDashboardListRow` in `frontend/app.js` ~line 1263-1268: the optional `<span class="status-badge ...">` is appended right after the date span, both flex siblings). Deliberately did NOT add this margin to the shared, unscoped `.status-badge` base rule (line ~680), since that rule is reused in unrelated contexts (subscriber Screen 3 confirmation hero, subscriber cabinet rows) where this spacing is not wanted and would be an unrequested behavior change elsewhere.

No changes to `.dashboard-avatar`, `frontend/index.html` (including its `<link>`/`<script>` tags, left untouched per instruction to avoid conflicting with the parallel cache-busting task), or any other file.

## Tasks Completed

1. **Task 1 — `list-style: none` on `.dashboard-sub-row`.** Done. Automated verify passed: both the `<li>`-level and `<ul>`-level rules carry `list-style: none`.
2. **Task 2 — `margin-left` fallback on `.dashboard-sub-row__date`, plus scoped badge fallback.** Done. Automated verify passed: `.dashboard-sub-row__date` has `margin-left: var(--space-sm)`, and a `.dashboard-sub-row .status-badge` rule exists.

## Verification

```
cd frontend && grep -A6 '^\.dashboard-sub-row {' styles.css | grep -q 'list-style: none' \
  && grep -A8 '^\.dashboard-sub-list {' styles.css | grep -q 'list-style: none' && echo PASS
→ PASS

grep -A5 '^\.dashboard-sub-row__date {' styles.css | grep -q 'margin-left: var(--space-sm)' \
  && grep -q '\.dashboard-sub-row \.status-badge' styles.css && echo PASS
→ PASS
```

Confirmed `frontend/index.html` has zero diff against `main` (`git diff main -- frontend/index.html` empty) — the `<link>`/`<script>` cache-busting lines were not touched.

No visual/browser verification was performed in this session (no browser automation tooling available, and per the investigation already done, both symptoms don't reproduce in current source in either Chrome or Safari — these are purely additive defensive fallbacks with no expected visual change in the correct case). If the phone still shows the bug after these changes deploy, it confirms the stale-cache theory rather than a cascade issue, since these two failure modes are now doubly guarded against.

## Deviations from Plan

None. Both tasks executed exactly as planned.

## Self-Check: PASSED

- `frontend/styles.css` modified, contains both fallback rules: FOUND
- `frontend/index.html` untouched (zero diff vs main): CONFIRMED
- `.dashboard-avatar` rule untouched: CONFIRMED (not in diff)
