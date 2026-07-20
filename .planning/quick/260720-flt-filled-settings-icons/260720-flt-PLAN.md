---
quick_id: 260720-flt
description: Replace stroke/outline Settings icon glyphs with bold filled icons, matching the Tribute reference's visual weight
date: 2026-07-20
---

# Quick Task 260720-flt: Filled Settings icon glyphs

## Context

User compared our Settings screen's icon tiles against Tribute Mini App multiple times this session (quick-260720-icn already fixed tile size/radius, quick-260720-pad/sym/chv already fixed spacing/symmetry). The user's final, decisive feedback: "иконки будут как у trible?" (will the icons be like Tribute's?) confirming the actual remaining gap is ICON STYLE, not size or position — our icons (`frontend/index.html`, `.list-row__icon` spans) are thin 2px-stroke outline glyphs with a lot of internal whitespace (small glyph centered in a mostly-empty tile), while Tribute's icons (star, heart, briefcase, gift, chat bubble) are bold, solid/filled shapes that fill most of the tile — reading as "positioned" rather than "delicately centered."

**This was visually verified before implementation** — 5 candidate filled icons were built in an isolated HTML test page (`/private/tmp/.../scratchpad/icon_test.html`), rendered via a local headless-Chrome (Playwright) screenshot, and visually inspected before being written into this plan. This is NOT a blind guess like several padding-only passes earlier this session — the exact paths below are the ones that were actually confirmed to look correct/clean/legible on their real tile background colors before being specified here.

## Target implementation (already visually verified, do not re-derive)

Replace all 5 icon `<svg>` bodies in `frontend/index.html` (lines noted below — re-verify exact line numbers before editing, other quick tasks may have shifted them slightly) from `fill="none" stroke="currentColor" stroke-width="2" ...` (outline style) to `fill="currentColor"` (filled style, no stroke). Each icon's inner markup changes as follows — the `<span class="list-row__icon list-row__icon--X">` wrapper and its attributes (`aria-hidden`, class) stay exactly as-is, only the `<svg>...</svg>` inside changes:

**1. Цена (price, `--price`, currently ~line 176)** — filled banknote with a punched-out circle (uses the tile's own background color for the circle, NOT `currentColor`, to fake a cutout):
```html
<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><rect x="2" y="6" width="20" height="12" rx="2.5"/><circle cx="12" cy="12" r="2.6" fill="var(--color-tile-price-bg)"/></svg>
```

**2. О себе (about, `--about`, currently ~line 182)** — filled pencil/edit icon (standard Material Design "edit" filled path):
```html
<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M3 17.25V21h3.75L17.81 9.94l-3.75-3.75L3 17.25zM20.71 7.04a1 1 0 0 0 0-1.41l-2.34-2.34a1 1 0 0 0-1.41 0l-1.83 1.83 3.75 3.75 1.83-1.83z"/></svg>
```

**3. Ссылка на страницу (link, `--link`, currently ~line 188)** — filled external-link icon (standard Material Design "open_in_new" filled path):
```html
<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M19 19H5V5h7V3H5c-1.11 0-2 .9-2 2v14c0 1.1.89 2 2 2h14c1.1 0 2-.9 2-2v-7h-2v7zM14 3v2h3.59l-9.83 9.83 1.41 1.41L19 6.41V10h2V3h-7z"/></svg>
```

**4. Дашборд (dashboard, `--dashboard`, currently ~line 193)** — same 4-square grid layout, converted from stroke outline squares to filled solid squares:
```html
<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/><rect x="3" y="13" width="8" height="8" rx="2"/><rect x="13" y="13" width="8" height="8" rx="2"/></svg>
```
(Note: rect width/height/position changed slightly from the old stroke version's 7×7 grid to a cleaner 8×8 grid with 2px gaps — this was the exact geometry visually verified in the test render, not the old stroke icon's dimensions.)

**5. Приём оплат (payment, `--payment`, currently ~line 198)** — filled credit-card icon (standard Material Design "credit_card" filled path, the stripe is carved by the path itself via its subpaths, no separate stroke line needed):
```html
<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M20 4H4c-1.11 0-1.99.89-1.99 2L2 18c0 1.11.89 2 2 2h16c1.11 0 2-.89 2-2V6c0-1.11-.89-2-2-2zm0 14H4v-6h16v6zm0-10H4V6h16v2z"/></svg>
```

**CSS** (`frontend/styles.css`, `.list-row__icon svg` rule, currently ~line 738): bump the glyph size from `17px`/`20px` (check current value — quick-260720-icn set it to 20px) to **22px**, matching the visually-verified test render's proportions (filled bold icons read better slightly larger within the same 36px tile than the old thin-stroke glyphs did):
```css
.list-row__icon svg {
  width: 22px;
  height: 22px;
  display: block;
}
```

## Tasks

### Task 1: Replace all 5 icon SVGs with filled versions

**Files:** `frontend/index.html`

**Action:** Replace each of the 5 `<svg>` bodies inside their `.list-row__icon--*` spans exactly as specified in "Target implementation" above. Do not change the surrounding `<span>` wrapper, its classes, `aria-hidden`, or the row structure around it.

**Verify:**
```bash
[ "$(grep -c 'stroke="currentColor"' frontend/index.html | head -1)" != "" ] && \
grep -c 'list-row__icon--' frontend/index.html && \
grep -c 'fill="currentColor" aria-hidden="true" focusable="false"><rect x="2" y="6"' frontend/index.html
```
More precisely — confirm each of the 5 icons individually:
```bash
grep -q 'circle cx="12" cy="12" r="2.6" fill="var(--color-tile-price-bg)"' frontend/index.html && echo "price OK"
grep -q 'M3 17.25V21h3.75L17.81' frontend/index.html && echo "about OK"
grep -q 'M19 19H5V5h7V3H5' frontend/index.html && echo "link OK"
grep -q 'rect x="3" y="3" width="8" height="8" rx="2"/><rect x="13" y="3" width="8" height="8" rx="2"/>' frontend/index.html && echo "dashboard OK"
grep -q 'M20 4H4c-1.11 0-1.99.89-1.99 2L2 18c0 1.11.89 2 2 2h16c1.11 0 2-.89 2-2V6c0-1.11-.89-2-2-2zm0 14H4v-6h16v6zm0-10H4V6h16v2z' frontend/index.html && echo "payment OK"
```

**Done when:** all 5 "OK" lines print, and no `.list-row__icon` span still uses `stroke="currentColor"`/`fill="none"` (check via `grep -B1 'stroke="currentColor"' frontend/index.html` — any remaining stroke-style icons must belong to OTHER components, not `.list-row__icon`, e.g. the chevron precedent already uses `stroke="currentColor"` too for a *different* class `.list-row__chev` — do not touch that, only the 5 `.list-row__icon--*` ones).

### Task 2: Bump icon glyph size in CSS

**Files:** `frontend/styles.css`

**Action:** In `.list-row__icon svg` (~line 738), change `width`/`height` from their current value to `22px` each, per "Target implementation" above.

**Verify:**
```bash
grep -A3 "^\.list-row__icon svg {" frontend/styles.css | grep -q "width: 22px;" && \
grep -A3 "^\.list-row__icon svg {" frontend/styles.css | grep -q "height: 22px;"
```

**Done when:** both greps pass.

### Task 3: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Find the current build marker value (check `#build-marker` text — should be `20260720n` after quick-260720-bdg). Bump all 4 sync points (`<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`) to `20260720o`.

**Verify:**
```bash
[ "$(grep -c '20260720o' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720n' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720o`, zero of `20260720n`.

## Notes

Pure frontend visual change (HTML + CSS only, no JS/backend). Run `PYTHONPATH=. .venv/bin/pytest -q` after — should stay whatever the current passing count is (no backend files touched).

If the user still doesn't like the SPECIFIC glyph choices (e.g. wants a literal ₽ symbol instead of the banknote-with-hole for price) after seeing this live, that's a legitimate follow-up — but the STYLE (filled vs outline) and SIZING should now be correct, since that was the actual, explicitly-confirmed complaint.
