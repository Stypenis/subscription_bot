---
quick_id: 260720-shr
description: Fix a regression from quick-260720-bdg — the 108px badge min-width squeezed subscriber names into wrapping on EVERY dashboard row, not just the long-badge one
date: 2026-07-20
---

# Quick Task 260720-shr: Fix badge-width regression + shorten "Доступ закрыт"

## Context

Quick-260720-bdg tried to fix inconsistent Dashboard row heights by giving `.dashboard-sub-row .status-badge` a `min-width: 108px`, guessed without measuring. User just reported live that subscriber names ("Подписчик #1", "#2", "#3") are now wrapping to 2 lines on EVERY row, which never happened before that fix.

Root cause, confirmed via direct measurement (Playwright, real `frontend/styles.css`, real row markup, actual `DASHBOARD_LEFT_BADGE_VARIANTS` text, at a realistic 393px mobile width):

- Natural (unconstrained) badge widths: "Активен" 87px, "Отменена" 99.5px, **"Доступ закрыт" 142px**.
- The chosen `min-width: 108px` was **smaller than "Доступ закрыт"'s own natural width (142px)** — so it did NOTHING for the row that actually needed fixing (min-width only applies when it exceeds natural content width). It only forced the two SHORT badges ("Активен", "Отменена") up to 108px — wider than they'd ever naturally been — adding new squeeze to rows that previously fit fine. Net effect: made every row's name column measurably narrower than before, with zero improvement to the original inconsistency. Confirmed via rendered screenshot: all 3 test rows wrapped to 2 lines, where before quick-260720-bdg only a "Доступ закрыт" row would have.

**Correct fix, also empirically verified before writing this plan:** shorten the "Доступ закрыт" label to **"Закрыт"** (single word, matches the register of "Активен"/"Отменена"/"Истекает" — all single-word status adjectives) in the Dashboard-specific badge map ONLY (`DASHBOARD_LEFT_BADGE_VARIANTS`, `frontend/app.js` ~line 1237 — the section header "Отписавшиеся" already establishes context, so "Закрыт" alone reads clearly as "access closed"). After shortening, natural widths become: "Активен" 87px, "Закрыт" 79px, "Отменена" 99.5px — a much tighter 12.5px spread. Re-measured with `min-width: 100px` (snug fit just above the new max of 99.5px) applied: confirmed via a fresh render — all 3 rows fit on one line, badges render at equal width, no wrap.

**Scope — do NOT touch:**
- `CABINET_BADGE_VARIANTS` (`frontend/app.js` ~line 1951, the subscriber's own cross-blogger "Мои подписки" list) — same word "Доступ закрыт" appears there too, but this screen hasn't been reported as having the wrap-regression bug, and per this session's established practice, fix only what's confirmed broken, not speculatively pre-fix unreported screens.
- The `STATUS_VARIANTS` entry at `frontend/app.js` ~line 2144 (subscriber's own subscription-DETAIL screen, `revoked.badge`) — this is a standalone status hero display, not squeezed inside a name+date+badge row, so the longer/more descriptive "Доступ закрыт" is fine and arguably better there. Do not shorten this one.

<files_to_read>
- .planning/STATE.md (read the 260720-bdg row in Quick Tasks Completed — this is the regression it introduced, being corrected here)
- ./.claude/CLAUDE.md (project guidelines)
- frontend/app.js (confirm exact current line numbers for all 3 "Доступ закрыт" occurrences — 1237/1951/2144 area — before editing; only touch the one inside `DASHBOARD_LEFT_BADGE_VARIANTS`)
- frontend/styles.css (confirm exact current line for `.dashboard-sub-row .status-badge { min-width: 108px; ... }`, added by 260720-bdg)
- frontend/index.html (find current cache-busting build marker — should be 20260720o after quick-260720-flt — bump to 20260720p)
</files_to_read>

## Target implementation (already measured and verified, do not re-derive)

**JS** (`frontend/app.js`, `DASHBOARD_LEFT_BADGE_VARIANTS` only):
```js
var DASHBOARD_LEFT_BADGE_VARIANTS = {
  cancelled: { text: "Отменена", badgeClass: "status-badge--neutral" },
  revoked: { text: "Закрыт", badgeClass: "status-badge--destructive" },
};
```
(Only the `revoked` value's `text` changes, from `"Доступ закрыт"` to `"Закрыт"`. Nothing else in this object changes.)

**CSS** (`frontend/styles.css`, `.dashboard-sub-row .status-badge` rule added by 260720-bdg):
```css
.dashboard-sub-row .status-badge {
  min-width: 100px;
  text-align: center;
}
```
(Only the `min-width` value changes, from `108px` to `100px`.)

## Tasks

### Task 1: Shorten the Dashboard "revoked" badge label

**Files:** `frontend/app.js`

**Action:** In `DASHBOARD_LEFT_BADGE_VARIANTS` (search for this exact variable name), change the `revoked` entry's `text` from `"Доступ закрыт"` to `"Закрыт"`. Do NOT touch `CABINET_BADGE_VARIANTS` or the `STATUS_VARIANTS`/detail-screen `revoked.badge` entry — both keep the full "Доступ закрыт" text.

**Verify:**
```bash
node --check frontend/app.js && \
grep -A2 "var DASHBOARD_LEFT_BADGE_VARIANTS" frontend/app.js | grep -q '"Закрыт"' && \
grep -c '"Доступ закрыт"' frontend/app.js
```
The last grep must still report exactly **2** remaining occurrences (cabinet list + detail screen, both intentionally untouched) — if it reports 1 or 0, too much was changed; if 3, nothing changed.

**Done when:** all conditions above hold.

### Task 2: Correct the badge min-width value

**Files:** `frontend/styles.css`

**Action:** In `.dashboard-sub-row .status-badge` (search for this exact selector), change `min-width: 108px;` to `min-width: 100px;`.

**Verify:**
```bash
grep -A3 "\.dashboard-sub-row \.status-badge {" frontend/styles.css | grep -q "min-width: 100px;"
```

**Done when:** the grep passes.

### Task 3: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Current build marker should be `20260720o`. Bump all 4 sync points (`<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`) to `20260720p`.

**Verify:**
```bash
[ "$(grep -c '20260720p' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720o' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720p`, zero of `20260720o`.

## Notes

Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is.

This fix was verified empirically before being written into this plan (real CSS, real row markup, real badge text, rendered via local headless-Chrome/Playwright at 393px width, before AND after the change) — not a blind estimate like the 108px value it replaces. If you want to re-verify after implementing, the same technique works: load `frontend/index.html`'s actual dashboard row markup with `frontend/styles.css`, render at ~390-430px width, and visually/programmatically confirm no `.dashboard-sub-row__name` wraps for a name as short as "Подписчик #1".
