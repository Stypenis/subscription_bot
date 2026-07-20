---
quick_id: 260720-mrg
description: Fix the visual seam between the new unified Dashboard hero card and the month-switcher row directly below it
date: 2026-07-20
---

# Quick Task 260720-mrg: Dashboard hero-to-month-switcher spacing/radius fix

## Context

Quick-260720-dsh merged the Dashboard's hero/metrics/revenue into one bold 14px-radius gradient card. User sent a fresh screenshot with a hand-drawn red line specifically underlining the seam between that new hero card and the `.month-switcher-row` directly below it — this was anticipated in quick-260720-dsh's own plan Notes ("if it visually clashes badly once you see the real screenshot, note that as a possible follow-up") and is now confirmed live.

Root cause: `.month-switcher-row` (`frontend/styles.css` ~1084) uses `.card-white`'s generic 10px radius and only `margin-bottom: var(--space-sm)` (8px) for spacing — both values predate the new hero's bolder 14px radius and more dramatic gradient, so the tight 8px gap plus the radius mismatch (14px hero vs 10px switcher) makes the switcher read as a disconnected leftover from the old flat design rather than a deliberate secondary control.

## Target implementation (already decided, do not re-derive)

**CSS** (`frontend/styles.css`):
1. `.dashboard-hero` — add `margin-bottom: var(--space-md);` (16px, up from the implicit ~8px gap) so the hero reads as a distinct, breathing block rather than crowding the switcher.
2. `.month-switcher-row` — add `border-radius: 14px;` (overriding `.card-white`'s 10px for this specific instance, matching the hero's radius so the two cards feel like one consistent visual family) — add this as a new rule (`.month-switcher-row { border-radius: 14px; }`) rather than editing the shared `.card-white` base rule, since `.card-white` is reused elsewhere (date-range-row, revenue card in other contexts) where 10px should stay unchanged.

## Tasks

### Task 1: Adjust hero spacing and month-switcher radius

**Files:** `frontend/styles.css`

**Action:** Add `margin-bottom: var(--space-md);` to `.dashboard-hero`. Add a new `.month-switcher-row { border-radius: 14px; }` rule (scoped, does not touch the shared `.card-white` rule).

**Verify:**
```bash
grep -A10 "^\.dashboard-hero {" frontend/styles.css | grep -q "margin-bottom: var(--space-md);" && \
grep -q "^\.month-switcher-row {" frontend/styles.css && \
grep -A2 "^\.month-switcher-row {" frontend/styles.css | grep -q "border-radius: 14px;"
```

**Done when:** both checks pass.

### Task 2: Visual re-verification

**Action:** Render the real Dashboard section (same technique as quick-260720-dsh — local Playwright against real index.html/styles.css with representative data) and visually confirm the seam now reads as intentional spacing, not a jammed-together mismatch.

**Done when:** you have looked at an actual screenshot and confirmed the improvement.

### Task 3: Cache-busting bump

**Files:** `frontend/index.html`

**Action:** Bump all 4 build-marker sync points to the next letter after the current value (check the file first — should be `20260720t` after quick-260720-dsh, bump to `20260720u`).

**Verify:** standard 4-occurrences grep check.

**Done when:** verified.

## Notes

Pure CSS spacing/radius fix. Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is.
