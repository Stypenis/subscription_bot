---
quick_id: 260720-ulr
description: Fix the real root cause of the Settings icon/chevron "asymmetry" complaint — .channel-list (a <ul>) is missing a list-style/margin/padding reset, so the browser's default ~40px UA padding-left was pushing every row's content right on the left side only
date: 2026-07-20
---

# Quick Task 260720-ulr: Reset .channel-list's missing UA default padding

## Context

This session ran FOUR separate padding-tuning passes on `.list-row` (quick-260720-9nh, -pad, -sym, -chv) trying to make the icon (left) and chevron (right) sit at equal distance from the Settings card's edges, matching the Tribute reference — none of them visibly worked, and the user kept reporting the same "asymmetry" after every deploy.

**Root cause finally found via direct pixel measurement**, not another visual guess:
1. Downloaded and analyzed the user's actual annotated screenshot files directly from disk (`~/Library/.../shared-pasteboard/items/.../IMG_8676.jpeg`) using PIL — measured the card's left edge at x≈48 and the icon's left edge at x≈192 in the 1170px-wide (3x-scale) screenshot, a ~144px image-space gap (~48px CSS-equivalent) — nowhere close to the expected 8px from `.list-row`'s own padding.
2. Rendered the ACTUAL `frontend/index.html` Settings markup with the REAL `frontend/styles.css` via a local headless-Chrome (Playwright) instance and read `getComputedStyle()` on `#settings-list` (the `<ul class="channel-list" id="settings-list">` element) directly: **`padding-left: 40px`, `padding-right: 0px`** — confirmed empirically, not inferred.

`.channel-list` (`frontend/styles.css` ~line 202) only sets `background`, `border-radius`, `overflow: hidden` — it never resets `list-style`, `margin`, or `padding`, so the browser's default `<ul>` user-agent stylesheet (`padding-inline-start: 40px` in WebKit) was silently adding 40px of extra padding on the LEFT ONLY (padding-inline-start only affects the start/left side in LTR text direction, never the right) — completely swamping the ~8px `.list-row` padding this session spent 4 passes tuning. This explains why every prior fix was invisible: the actual asymmetry was ~40px+8px vs ~8px, and none of those passes ever touched the 40px component because none of them looked at the `<ul>` container itself.

**The codebase already has the correct pattern right next to this bug** — `.dashboard-sub-list` (`frontend/styles.css` ~line 1212, the Dashboard's own `<ul>` container) already has:
```css
list-style: none;
margin: 0;
padding: 0;
```
`.channel-list` is simply missing the equivalent reset.

**Blast radius — this is bigger than just the Settings screen.** `.channel-list` is used as the `<ul>` class in FOUR places in `frontend/index.html`:
- `#channel-list` (line 55, channel-picker screen)
- `#settings-list` (line 174, Settings screen — the one the user has been reporting)
- an unlabeled `<ul class="channel-list">` (line 317, inside the "Приём оплат" payment-info screen)
- `#cabinet-list` (line 365, subscriber's own "Мои подписки" cabinet screen)

All four have been silently affected by the same 40px-left-only UA padding this whole time — fixing `.channel-list` fixes all four screens at once, not just Settings.

<files_to_read>
- .planning/STATE.md (read the recent 260720-9nh/pad/sym/chv rows in Quick Tasks Completed for the full history of failed attempts this fix finally resolves)
- ./.claude/CLAUDE.md (project guidelines)
- frontend/styles.css (read `.channel-list` ~line 202 and `.dashboard-sub-list` ~line 1212 side by side to confirm the exact reset pattern to copy)
- frontend/index.html (confirm current cache-busting build marker — should be 20260720p after quick-260720-shr — bump to 20260720q)
</files_to_read>

## Target implementation (already verified via computed-style measurement, do not re-derive)

**CSS** (`frontend/styles.css`, `.channel-list` rule):
```css
.channel-list {
  background: var(--color-card);
  border-radius: 10px;
  overflow: hidden;
  list-style: none;
  margin: 0;
  padding: 0;
}
```
(Adds exactly the 3 properties `.dashboard-sub-list` already has — `list-style: none; margin: 0; padding: 0;` — no other property changes.)

## Tasks

### Task 1: Add the missing list-style/margin/padding reset to `.channel-list`

**Files:** `frontend/styles.css`

**Action:** Add `list-style: none; margin: 0; padding: 0;` to the `.channel-list` rule, exactly as shown in "Target implementation" above. Do not modify `.dashboard-sub-list` or any other rule.

**Verify:**
```bash
grep -A6 "^\.channel-list {" frontend/styles.css | grep -q "list-style: none;" && \
grep -A6 "^\.channel-list {" frontend/styles.css | grep -q "margin: 0;" && \
grep -A6 "^\.channel-list {" frontend/styles.css | grep -q "padding: 0;"
```

**Done when:** all three greps pass.

### Task 2: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Bump all 4 cache-busting sync points (`<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720p` to `20260720q`.

**Verify:**
```bash
[ "$(grep -c '20260720q' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720p' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720q`, zero of `20260720p`.

## Notes

Pure CSS fix (3 properties on one existing rule), no HTML/JS changes needed — the `<li>` rows already individually set their own `list-style: none` in a few places as defensive belt-and-suspenders (per an existing comment at ~line 1222), but the missing piece was specifically the parent `<ul>`'s own margin/padding never being reset.

**Before marking this done, re-verify empirically** (do not just trust the CSS diff): reload `frontend/index.html` + `frontend/styles.css` via the same local Playwright technique used to find this bug, and confirm `getComputedStyle(document.querySelector('#settings-list')).paddingLeft` now reads `0px`, not `40px`. This bug went undetected through 4 prior passes specifically because nobody empirically checked computed styles before — don't repeat that mistake on the fix itself.

Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is.
