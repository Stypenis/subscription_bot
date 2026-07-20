---
quick_id: 260720-pad
description: Reduce Settings list-row left padding further so icon tiles sit closer to the card's left edge, matching the Tribute reference
date: 2026-07-20
---

# Quick Task 260720-pad: Tighter Settings row left padding

## Context

User compared our Settings screen against Tribute Mini App's list rows and circled the gap between the card's left edge and the icon tile as too wide — wants it tighter, like Tribute's.

`.list-row`'s left padding was already reduced once this session (quick-260720-9nh, commit 65a95c1): `var(--space-md)` (16px) → `var(--space-sm)` (8px). User confirms it's still too wide after that fix. This pass goes one step further: `var(--space-sm)` (8px) → `var(--space-xs)` (4px), the next token down in the existing `--space-xs/-sm/-md` scale (frontend/styles.css lines 62-64).

Scope: only `.list-row`'s left padding. Do not touch `.screen`'s outer padding (affects every screen, not just Settings) or any other spacing.

## Tasks

### Task 1: Reduce `.list-row` left padding

**Files:** `frontend/styles.css`

**Action:** In the `.list-row` rule (~line 685), change:
```css
padding: var(--space-sm) var(--space-md) var(--space-sm) var(--space-sm);
```
to:
```css
padding: var(--space-sm) var(--space-md) var(--space-sm) var(--space-xs);
```
Only the 4th value (left) changes, from `var(--space-sm)` to `var(--space-xs)`. Top/right/bottom stay as-is.

**Verify:**
```bash
grep -A5 "^\.list-row {" frontend/styles.css | grep "padding: var(--space-sm) var(--space-md) var(--space-sm) var(--space-xs);"
```
Must match exactly one line.

**Done when:** the grep above finds the new padding value and no other `.list-row` properties changed.

### Task 2: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Current build marker is `20260720j` (4 sync points: `<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`). Bump all 4 occurrences to `20260720k`.

**Verify:**
```bash
[ "$(grep -c '20260720k' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720j' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720k`, zero of `20260720j`.

## Notes

Pure CSS one-line value change + standard cache bump. No JS, no other screens, no icon/color changes — icons themselves were already resized correctly in quick-260720-icn; this only tightens the row's own left inset.
