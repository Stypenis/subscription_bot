---
phase: quick-260720-icn
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/styles.css
  - frontend/index.html
autonomous: true
requirements:
  - ICN-01
must_haves:
  truths:
    - "Settings screen icon tiles render at 36x36px with a ~10px squircle radius and 20px glyphs"
    - "Settings icon rows have a more generous 52px min-height; payment/toggle rows are visually unchanged"
    - "Telegram in-app browser serves the fresh bundle (cache marker bumped to 20260720j) instead of a stale cached one"
  artifacts:
    - frontend/styles.css
    - frontend/index.html
  key_links:
    - ".list-row__icon size/radius rule -> the 5 inline SVG tiles in index.html sized via .list-row__icon svg"
    - "4 cache-bust sync points (meta, styles.css ?v=, build-marker, app.js ?v=) must all match"
---

<objective>
Enlarge and round the Settings screen's icon tiles for a more premium/polished look matching the Tribute reference: 29px -> 36px tiles, 7px -> 10px radius (squircle-like ~28%), 17px -> 20px glyphs, and a more generous row height on the icon rows only. Then bump the standard cache-busting build marker so Telegram serves the fresh CSS.

Purpose: Close the visual gap where our Settings list reads smaller/sharper/more utilitarian than the competitor's premium squircle-tile rows.
Output: Updated `.list-row__icon` sizing in styles.css and refreshed cache markers in index.html.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md
@frontend/styles.css
@frontend/index.html

Scoping decision (constraint: `.list-row` is reused beyond Settings):
- `.list-row__icon`, `.list-row__icon svg`, and the `--price/--about/--link/--dashboard/--payment` modifiers apply ONLY to the 5 Settings rows (`#settings-*-row`) — those are the only rows that render icon tiles. So tile size / radius / glyph changes are inherently Settings-only; no extra scoping needed.
- `.list-row` `min-height` is shared: two other instances have NO icon tile — the payment "Сумма" row (index.html ~line 318) and `subscription-toggle-row` (~line 394). Bumping the base rule globally to 52px would leave those icon-less rows tall with awkward empty space. Therefore scope the height bump to rows that actually contain a tile via `.list-row:has(.list-row__icon)`. `:has()` is supported in both Telegram WebViews (iOS WKWebView / Android Chromium) well before 2026, and matches only the 5 Settings rows.
- The inline `<svg>` tiles use `viewBox` only (no hardcoded width/height attributes) — glyph size is controlled entirely by the `.list-row__icon svg` CSS rule, so no HTML icon markup edits are required.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Enlarge and round Settings icon tiles in styles.css</name>
  <files>frontend/styles.css</files>
  <action>
    In the `.list-row__icon` rule (~line 725): change `width: 29px` -> `width: 36px` and `height: 29px` -> `height: 36px`, and `border-radius: 7px` -> `border-radius: 10px`. Leave all other properties (display/flex/color/font-size/line-height, background modifiers) untouched.
    In the `.list-row__icon svg` rule (~line 738): change `width: 17px` -> `width: 20px` and `height: 17px` -> `height: 20px`.
    Do NOT edit the base `.list-row { min-height: 44px }` rule (~line 686) — that rule is shared with icon-less rows. Instead ADD a new scoped rule immediately after the `.list-row:last-child` block: `.list-row:has(.list-row__icon) { min-height: 52px; }`. This makes only the 5 Settings icon rows taller, leaving the payment "Сумма" and renewal-toggle rows at 44px.
    Do NOT touch icon colors/backgrounds, SVG paths/shapes, or any other screen — size/radius/height only.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && grep -A12 '^\.list-row__icon {' frontend/styles.css | grep -q 'width: 36px' && grep -A12 '^\.list-row__icon {' frontend/styles.css | grep -q 'border-radius: 10px' && grep -A4 '^\.list-row__icon svg {' frontend/styles.css | grep -q 'width: 20px' && grep -q 'list-row:has(.list-row__icon)' frontend/styles.css && grep -A3 'list-row:has(.list-row__icon)' frontend/styles.css | grep -q 'min-height: 52px' && grep -A8 '^\.list-row {' frontend/styles.css | grep -q 'min-height: 44px' && echo PASS</automated>
  </verify>
  <done>Settings icon tiles are 36px with 10px radius and 20px glyphs; a `:has()`-scoped rule sets 52px min-height on icon rows only; the base `.list-row` min-height stays 44px.</done>
</task>

<task type="auto">
  <name>Task 2: Bump cache-busting build marker 20260720i -> 20260720j</name>
  <files>frontend/index.html</files>
  <action>
    Replace the build marker at all 4 sync points from `20260720i` to `20260720j`:
    1. `<meta name="app-build" content="20260720i" />` (~line 6)
    2. `<link rel="stylesheet" href="/styles.css?v=20260720i" />` (~line 12)
    3. `<div id="build-marker" ...>build 20260720i</div>` (~line 526)
    4. `<script src="/app.js?v=20260720i"></script>` (~line 529)
    All four must end up identical (`20260720j`) or the stale-bundle auto-reload check compares mismatched values. No other index.html changes — the inline SVG icon markup needs no edits (no hardcoded width/height attributes).
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && [ "$(grep -c '20260720j' frontend/index.html)" = "4" ] && [ "$(grep -c '20260720i' frontend/index.html)" = "0" ] && echo PASS</automated>
  </verify>
  <done>All 4 cache-bust markers read `20260720j`; zero stale `20260720i` references remain.</done>
</task>

</tasks>

<verification>
- `.list-row__icon` = 36x36px, radius 10px; `.list-row__icon svg` = 20x20px.
- New `.list-row:has(.list-row__icon)` rule sets min-height 52px; base `.list-row` still 44px.
- Payment "Сумма" row and `subscription-toggle-row` visually unchanged (no icon tile, still 44px).
- 4 cache markers all `20260720j`, no `20260720i` remaining.
- No changes to icon colors, SVG paths, or other screens.
</verification>

<success_criteria>
Settings screen icon tiles render larger (36px) and rounder (10px squircle radius) with proportionally scaled 20px glyphs and roomier 52px rows, matching the premium Tribute reference; icon-less rows on other screens are untouched; Telegram serves the fresh bundle.
</success_criteria>

<output>
Create `.planning/quick/260720-icn-larger-settings-icon-tiles/260720-icn-SUMMARY.md` when done
</output>
