---
quick_id: 260720-bdg
description: Give dashboard status badges a fixed min-width so row name-wrap behavior is consistent regardless of which badge variant appears
date: 2026-07-20
---

# Quick Task 260720-bdg: Fixed-width dashboard status badges

## Context

User reported that on the Dashboard's subscriber list, the date next to a subscriber's row appears to shift/misalign depending on the row — specifically called out around the "Доступ закрыт" (revoked) badge.

Root cause: `.dashboard-sub-row__accessory` (frontend/styles.css, added by quick-260717-1tb-style precedent / quick-260720-vwr) groups the date + `.status-badge` with no fixed width — it sizes purely to content. Badge text length varies significantly by variant (`frontend/app.js` lines ~1236-1237, ~1339-1346, ~1947-1951):
- "Активен" (7 chars)
- "Истекает" (8 chars)
- "Отменена" (8 chars)
- "Доступ закрыт" (13 chars) — nearly double the others

Since `.dashboard-sub-row__name` has `flex: 1; min-width: 0` (natural wrap, per quick-260720-vwr), whichever row has the widest badge leaves the LEAST remaining horizontal space for the name column — so an identical-length subscriber name can wrap to 2 lines on a "Доступ закрыт" row while staying on 1 line on an "Активен" row. This makes row heights inconsistent in a way that reads as visual drift/misalignment between rows, which is what the user is seeing as "the date shifts."

Fix: give `.status-badge` instances inside `.dashboard-sub-row` a fixed `min-width` sized to comfortably fit the longest label ("ДОСТУП ЗАКРЫТ", uppercase via `text-transform: uppercase`), plus `text-align: center` so shorter labels don't look lopsided inside the wider pill. This makes the accessory column's width consistent across all dashboard rows regardless of badge variant, so name-wrap behavior depends only on the name's own length — never on which badge happens to be showing.

Also add `white-space: nowrap` to the base `.status-badge` rule (currently missing) as a small defensive addition — `display: inline-block` badges wrap internally by default if squeezed, which would look broken for a 2-word label like "Доступ закрыт"; this guarantees the pill itself never breaks onto 2 lines regardless of available width.

**Scope:** `.status-badge` is used in multiple screens (Dashboard, subscriber cabinet). The `white-space: nowrap` addition to the base rule is safe everywhere (badges should never wrap on any screen). The `min-width` fix must be SCOPED to `.dashboard-sub-row .status-badge` only (mirroring the existing scoped-rule convention already used for this exact selector, see the comment at styles.css ~1276 about `.dashboard-sub-row .status-badge` being deliberately scoped, not global) — do NOT widen badges on the subscriber cabinet screen, which has its own layout and hasn't been reported as having this problem.

<files_to_read>
- .planning/STATE.md (search for "dashboard-sub-row__accessory" and quick-260720-vwr's row in Quick Tasks Completed for the accessory-group precedent this builds on)
- ./.claude/CLAUDE.md (project guidelines — vanilla JS/CSS, no build step, theme-safe tokens)
- frontend/styles.css (read `.status-badge` base rule ~line 894 and all `--warning/--success/--neutral/--destructive` variants ~900-930; read `.dashboard-sub-row__accessory` and the scoped `.dashboard-sub-row .status-badge` rule ~1264-1280)
- frontend/app.js (confirm the exact Russian badge label strings at lines ~1236-1237, ~1339-1346, ~1947-1951 to identify the longest one — "Доступ закрыт" — for sizing the min-width)
- frontend/index.html (find the cache-busting `?v=` convention and `#build-marker` text — current value should be 20260720m, bump to 20260720n)
</files_to_read>

## Target implementation (already decided, do not re-derive)

**CSS** (`frontend/styles.css`):

1. Add `white-space: nowrap;` to the base `.status-badge` rule (~line 894-902).

2. Add a new scoped rule (near the existing `.dashboard-sub-row .status-badge` scoped rule ~line 1276):
```css
.dashboard-sub-row .status-badge {
  min-width: 108px;
  text-align: center;
}
```
(If a `.dashboard-sub-row .status-badge` scoped rule already exists with other properties like `margin-left`, ADD these two properties to that existing rule rather than creating a duplicate selector block — check the actual current state of that rule before deciding whether to extend or add new.)

The `108px` figure is a reasonable estimate for "ДОСТУП ЗАКРЫТ" (uppercase, 13px font, 600 weight, 0.5px letter-spacing, 10px horizontal padding each side per the base rule) — if you have a way to verify this more precisely (e.g. a headless browser check), do so and adjust the value; otherwise this estimate is acceptable and can be visually corrected in a follow-up if the user reports it's off.

## Tasks

### Task 1: Add nowrap + fixed-width dashboard badge CSS

**Files:** `frontend/styles.css`

**Action:** Per "Target implementation" above — add `white-space: nowrap` to `.status-badge` base rule, and add/extend the `.dashboard-sub-row .status-badge` scoped rule with `min-width: 108px; text-align: center;`.

**Verify:**
```bash
grep -A10 "^\.status-badge {" frontend/styles.css | grep -q "white-space: nowrap;" && \
grep -A5 "\.dashboard-sub-row \.status-badge" frontend/styles.css | grep -q "min-width: 108px;"
```

**Done when:** both greps pass.

### Task 2: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Current build marker is `20260720m` (4 sync points: `<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`). Bump all 4 occurrences to `20260720n`.

**Verify:**
```bash
[ "$(grep -c '20260720n' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720m' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720n`, zero of `20260720m`.

## Notes

Pure CSS change, no JS/backend touched. Run `PYTHONPATH=. .venv/bin/pytest -q` after — should stay 134/134 (no backend files touched by this task).
