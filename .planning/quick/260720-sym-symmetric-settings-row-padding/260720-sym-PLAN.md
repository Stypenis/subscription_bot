---
quick_id: 260720-sym
description: Make Settings list-row left/right padding symmetric — fixes lopsided look from the previous left-only tightening pass
date: 2026-07-20
---

# Quick Task 260720-sym: Symmetric Settings row padding

## Context

Two prior passes this session only ever touched `.list-row`'s LEFT padding:
- quick-260720-9nh: left `var(--space-md)` (16px) → `var(--space-sm)` (8px)
- quick-260720-pad: left `var(--space-sm)` (8px) → `var(--space-xs)` (4px)

The RIGHT padding was never touched and has stayed at `var(--space-md)` (16px) this whole time. Current rule (frontend/styles.css ~line 685):
```css
padding: var(--space-sm) var(--space-md) var(--space-sm) var(--space-xs);
```
= top 8px, right 16px, bottom 8px, left 4px — a 4x left/right asymmetry (4px vs 16px).

User compared against Tribute reference again and clarified precisely: Tribute's left/right insets are "+/- equal" (roughly symmetric), while ours "looks very awkward" — correctly diagnosing the asymmetry itself as the problem, not either side's absolute size. Fix: make left and right equal. Target: `var(--space-sm)` (8px) both sides — splits the difference between the two mismatched values, undoing the over-tightening from the 260720-pad pass while also tightening the right side down from its untouched 16px.

Scope: only `.list-row`'s left/right padding values. No other spacing (top/bottom padding, icon size, gaps) changes.

## Tasks

### Task 1: Make `.list-row` left/right padding symmetric

**Files:** `frontend/styles.css`

**Action:** In the `.list-row` rule (~line 685), change:
```css
padding: var(--space-sm) var(--space-md) var(--space-sm) var(--space-xs);
```
to:
```css
padding: var(--space-sm);
```
(shorthand for all four sides equal to `var(--space-sm)`, 8px — equivalent to `var(--space-sm) var(--space-sm) var(--space-sm) var(--space-sm)`, matches existing project convention of using the shortest valid shorthand elsewhere in this file).

**Verify:**
```bash
grep -A5 "^\.list-row {" frontend/styles.css | grep "padding: var(--space-sm);"
```
Must match exactly one line.

**Done when:** the grep above finds the new padding value and no other `.list-row` properties changed.

### Task 2: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Current build marker is `20260720k` (4 sync points: `<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`). Bump all 4 occurrences to `20260720l`.

**Verify:**
```bash
[ "$(grep -c '20260720l' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720k' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720l`, zero of `20260720k`.

## Notes

Pure CSS shorthand simplification + standard cache bump. No JS, no other screens, no icon/color changes.
