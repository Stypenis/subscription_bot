---
quick_id: 260720-chv
description: Replace the Unicode "›" chevron with a hand-authored inline SVG so it sits visually flush with the row edge, matching the icon tile's left-side inset exactly
date: 2026-07-20
---

# Quick Task 260720-chv: SVG chevron for true visual symmetry

## Context

Three prior passes this session (260720-9nh, 260720-pad, 260720-sym) tuned `.list-row`'s CSS padding trying to make the left icon and right chevron sit at equal visual distance from the card edges, matching the Tribute reference. The last pass (260720-sym) made the CSS box padding genuinely equal (`padding: var(--space-sm);`, 8px all sides) — but the user annotated a fresh screenshot circling the icon tile and the chevron specifically, saying it still doesn't look equal, "ты вообще не то делаешь" (you're doing something else entirely).

Root cause, finally correctly diagnosed: this was never a padding problem. `.list-row__chev` renders the Unicode character `&#8250;` (›, U+203A) as plain text (`frontend/index.html` lines 179/185/195/200, and dynamically via `frontend/app.js` line ~2015 for the subscriber-cabinet screen's chevron). Unicode angle-quote glyphs carry significant built-in left/right bearing (invisible whitespace baked into the font's glyph metrics) — so even with mathematically equal CSS box padding, the *visible ink* of the chevron mark sits noticeably farther from the box edge than the icon tile does, because the icon tile is an almost-edge-to-edge solid colored square with no comparable invisible bearing.

This exact class of bug already has a precedent fix in this codebase: quick-260719-x60 replaced raw Unicode icon glyphs (₽/✎/↗/▦) with hand-authored inline `<svg>` icons for the identical reason — "uneven optical weight" from font-glyph bearing, confirmed live via screenshot. Apply the same fix here: replace the Unicode chevron with an inline SVG path whose viewBox tightly bounds the visible mark, so CSS padding becomes the *sole* source of the visual gap on both sides — matching the icon tile's behavior exactly.

**Scope note:** `.list-row__chev` is a shared class used in two places — the 4 static Settings rows (`frontend/index.html`) AND the subscriber-cabinet screen's dynamically-built row accessory (`frontend/app.js`, `chev.textContent = "›"`, inside the function building `.cabinet-card__accessory`). Both call sites must switch to the SVG form together, or the cabinet screen's chevron breaks (CSS sizing will target `.list-row__chev svg`, which won't exist if app.js still sets `.textContent`). This mirrors x60's own scope — that fix touched every icon-tile call site, not just the one the user happened to screenshot.

<files_to_read>
- .planning/STATE.md (read the quick-260719-x60 row in "Quick Tasks Completed" for the precedent fix's exact reasoning and pattern)
- ./.claude/CLAUDE.md (project guidelines — vanilla JS/CSS, no build step, theme-safe tokens)
- frontend/index.html (read the 4 `.list-row__chev` spans, lines ~179-200, and the neighboring `.list-row__icon` inline SVG markup on the same rows to copy the exact SVG attribute convention: `viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"`)
- frontend/app.js (read the chevron-creation code around line 2015, inside the function building `.cabinet-card__accessory` — currently `document.createElement("span")` + `.textContent = "›"`)
- frontend/styles.css (read `.list-row__chev` ~line 723 and `.list-row__icon svg` ~line 738 to model the new `.list-row__chev svg` sizing rule on the same pattern; also check the two comments referencing `list-row__chev's "›"` at ~line 283 and ~line 942 — update or remove them since the unicode character is going away)
</files_to_read>

## Target implementation (already decided, do not re-derive)

**SVG markup** (replaces `&#8250;` in all 5 call sites — 4 static + 1 dynamic):
```html
<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 6l6 6-6 6"/></svg>
```
This path draws a simple angle-bracket chevron (`>`), tightly bounded within the viewBox with no extra bearing — same visual weight/stroke style as the existing icon-tile SVGs.

**CSS** (`frontend/styles.css`, replace the current `.list-row__chev` rule):
```css
.list-row__chev {
  display: inline-flex;
  align-items: center;
  color: var(--color-text-secondary);
  margin-left: auto;
}

.list-row__chev svg {
  width: 14px;
  height: 14px;
  display: block;
}
```
(Drops `font-size: 18px` — no longer meaningful once the glyph is an SVG, not text. `margin-left: auto` behavior is unchanged.)

**HTML** (`frontend/index.html`, all 4 occurrences): replace
```html
<span class="list-row__chev" aria-hidden="true">&#8250;</span>
```
with
```html
<span class="list-row__chev" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 6l6 6-6 6"/></svg></span>
```

**JS** (`frontend/app.js`, the cabinet-accessory chevron builder): replace the `chev.textContent = "›";` line's approach — since a plain `<span>` can't hold inline SVG via `.textContent`, either (a) set `chev.innerHTML` to the SVG markup string above (safe here — the content is a fixed, non-user-controlled literal, not interpolated user data, so no XSS risk), or (b) build the `<svg>`/`<path>` nodes via `document.createElementNS("http://www.w3.org/2000/svg", ...)`. Prefer whichever matches this file's existing conventions for building small fixed markup fragments elsewhere (check for existing `.innerHTML =` usage with fixed strings in app.js before deciding — use that same style for consistency).

## Tasks

### Task 1: Replace chevron markup and CSS

**Files:** `frontend/index.html`, `frontend/styles.css`

**Action:**
1. In `frontend/styles.css`, replace the `.list-row__chev` rule and add the new `.list-row__chev svg` rule as specified above. Update or remove the two comments at ~line 283 and ~line 942 that reference `list-row__chev's "›"` (the unicode character no longer exists after this change).
2. In `frontend/index.html`, replace all 4 occurrences of the `&#8250;` chevron span with the SVG version specified above.

**Verify:**
```bash
[ "$(grep -c '&#8250;' frontend/index.html)" = "0" ] && \
[ "$(grep -c 'list-row__chev.*<svg' frontend/index.html)" = "4" ] && \
grep -q "\.list-row__chev svg {" frontend/styles.css
```

**Done when:** zero remaining `&#8250;` references in index.html, exactly 4 SVG-based chevron spans, and the new CSS sizing rule exists.

### Task 2: Update the dynamic cabinet-screen chevron in app.js

**Files:** `frontend/app.js`

**Action:** Update the chevron-creation code (~line 2015, inside the `.cabinet-card__accessory` builder function) to produce the same SVG markup instead of `chev.textContent = "›"`, per the JS guidance above (match this file's existing convention for inserting small fixed markup).

**Verify:**
```bash
node --check frontend/app.js && ! grep -q '"›"' frontend/app.js
```

**Done when:** app.js has valid syntax and no longer sets the Unicode chevron character anywhere.

### Task 3: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Current build marker is `20260720l` (4 sync points: `<meta name="app-build">`, `styles.css?v=`, `#build-marker` text, `app.js?v=`). Bump all 4 occurrences to `20260720m`.

**Verify:**
```bash
[ "$(grep -c '20260720m' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720l' frontend/index.html)" = "0" ]
```

**Done when:** exactly 4 occurrences of `20260720m`, zero of `20260720l`.

## Notes

Run the Python test suite (`PYTHONPATH=. .venv/bin/pytest -q`) after all 3 tasks — this is a frontend-only change but the project convention is to confirm the suite still passes (134/134 expected, no backend touched) before considering the quick task done.

This directly addresses why the padding-equalization passes (9nh/pad/sym) never visually resolved the complaint: the box padding was already correct or close to it by the `sym` pass, but the chevron's own glyph bearing was invisibly eating into that padding on the right side only. No further padding-value changes should be needed after this — if the user still sees asymmetry after this deploy, re-measure from a fresh screenshot rather than guessing at another padding number.
