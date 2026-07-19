---
phase: quick-260719-mpb
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/styles.css
  - frontend/index.html
autonomous: true
requirements: [DESIGN-TILES]
must_haves:
  truths:
    - On the blogger Settings screen, each of the four rows (Цена / О себе / Ссылка на страницу / Дашборд) shows a colored rounded-square icon tile immediately to the left of the row name.
    - The four tiles use four distinct fixed background colors (blue / green / orange / indigo) with a white glyph on each — the iOS-app-icon / Tribute grid look.
    - The tiles render identically in both light and dark Telegram themes (fixed colors, not theme-synced tokens; white glyph never falls back to a multicolor emoji).
    - Row text no longer shifts horizontally versus the previous flat list — the icon is a fixed-width flex child using the row's existing gap, and value/chevron stay right-aligned.
  artifacts:
    - frontend/styles.css
    - frontend/index.html
  key_links:
    - New --color-tile-*-bg tokens in :root (theme-independent, same convention as --color-badge-* / --color-dashboard-* tokens) → consumed by .list-row__icon--* background rules → applied to the four <span class="list-row__icon"> elements added as the first child of each settings <li>.
    - Glyph color reuses the existing fixed --color-on-dark (#FFFFFF) token → white glyph is theme-independent like the tile background.
---

<objective>
Add colored icon tiles before each row of the blogger Settings list (Цена / О себе / Ссылка на страницу / Дашборд), mirroring Tribute's colorful square-icon grid (STATE.md part 13, candidate (a)). Today the Settings list is flat text with no visual anchors; this adds a fixed-color rounded-square tile with a white glyph to the left of each row name.

Purpose: Give the Settings screen the "alive", scannable iOS-app-icon feel the user asked for after comparing this bot to Tribute — the cheapest, most isolated of the three scoped Tribute-inspired candidates (CSS + markup only, no backend, no JS logic).
Output: New theme-independent tile color tokens + `.list-row__icon` styles in styles.css, four icon `<span>`s added to the settings rows in index.html, and the cache-bust build marker bumped so Telegram picks up the new CSS.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@frontend/styles.css
@frontend/index.html
</context>

<design_rationale>
Theme-safety is the load-bearing constraint here (this project has repeatedly shipped dark-theme-only contrast bugs). How each is handled:

- **Tile background colors are FIXED tokens, not theme-synced.** At runtime `applyTelegramTheme()` overwrites only the five UI-chrome vars (`--color-bg/card/accent/text/text-secondary`) from `tg.themeParams`. The new `--color-tile-*-bg` tokens follow the exact convention already established for `--color-badge-*` (styles.css line ~27) and `--color-dashboard-*` (line ~44): fixed semantic colors deliberately NOT synced to themeParams. A tile is fully self-contained (fixed background + fixed white glyph), so its appearance is identical in light and dark theme — the class of bug that hit the badge/skeleton/avatar work cannot occur here. Do NOT use `var(--color-accent)` for a tile: accent is theme-synced and would shift the blue tile under a custom theme.

- **Glyph color reuses the existing fixed `--color-on-dark` (#FFFFFF)** token (styles.css line ~48), the same white already used for on-dark surfaces — theme-independent by design.

- **Glyphs are text-default unicode, not emoji.** Emoji ignore `color` and render multicolor, which would break the uniform white-on-color look and read inconsistently across themes/platforms. The chosen characters (₽, ✎, ↗ + text-variation-selector, ▦) are text-presentation-default so `color: #FFFFFF` applies and renders a clean white monochrome glyph. They are decorative — marked `aria-hidden="true"` — so no accessible-name/contrast text rule applies to them.

- **Palette: blue / green / orange / indigo.** The user's example was "синий/зелёный/оранжевый/жёлтый", but a white glyph on pure yellow is low-contrast and hard to read; using a dark glyph only on the yellow tile would break the uniform white-glyph system. Indigo (#5856D6, iOS system indigo) keeps four distinct bright tiles with a legible white glyph. This is the one intentional deviation from the "например" color list, made for legibility.
</design_rationale>

<tasks>

<task type="auto">
  <name>Task 1: Add fixed tile color tokens and .list-row__icon styles to styles.css</name>
  <files>frontend/styles.css</files>
  <action>Two edits in frontend/styles.css.

(1) In the `:root` block, immediately after the `--color-dashboard-*` / `--color-on-dark` group (ends ~line 49, before the `/* Spacing scale */` comment), add four new fixed tile-background tokens following the EXACT same convention and comment style as the neighbouring `--color-badge-*` and `--color-dashboard-*` tokens (a short comment noting they are theme-independent, deliberately NOT synced to `tg.themeParams`): `--color-tile-price-bg: #007AFF;` (blue), `--color-tile-about-bg: #34C759;` (green), `--color-tile-link-bg: #FF9500;` (orange), `--color-tile-dashboard-bg: #5856D6;` (indigo). Do NOT reuse `var(--color-accent)` for the blue tile — accent is theme-synced and must stay fixed here.

(2) After the existing `.list-row__chev` rule (ends ~line 625), add a `.list-row__icon` base rule and four `--price/--about/--link/--dashboard` background modifiers. Base rule: `display: inline-flex; align-items: center; justify-content: center; flex: none; width: 29px; height: 29px; border-radius: 7px; color: var(--color-on-dark); font-size: 16px; line-height: 1;` (flex:none keeps it fixed-width so the row's existing `gap: var(--space-sm)` on `.list-row` spaces it and `.list-row__value { flex: 1 }` still pushes value/chevron to the right — no other layout change needed). Each modifier sets only `background:` to the matching `--color-tile-*-bg` token. Reuse `var(--color-on-dark)` for the glyph color — do not hardcode `#fff` or use a theme-synced text token. Do NOT modify the `.list-row`, `.list-row__name`, `.list-row__value`, or `.list-row__chev` rules themselves — the icon is additive.</action>
  <verify>
    <automated>node -e "const s=require('fs').readFileSync('frontend/styles.css','utf8'); ['--color-tile-price-bg','--color-tile-about-bg','--color-tile-link-bg','--color-tile-dashboard-bg'].forEach(t=>{if(!s.includes(t)) throw new Error('missing token '+t)}); if(!/\.list-row__icon\s*\{/.test(s)) throw new Error('missing .list-row__icon base rule'); ['--price','--about','--link','--dashboard'].forEach(m=>{if(!new RegExp('\\\\.list-row__icon'+m+'\\\\s*\\\\{').test(s)) throw new Error('missing .list-row__icon'+m)}); const base=s.match(/\.list-row__icon\s*\{[^}]*\}/)[0]; if(!/color:\s*var\(--color-on-dark\)/.test(base)) throw new Error('glyph color must reuse var(--color-on-dark)'); if(/\.list-row__icon[^{]*\{[^}]*var\(--color-accent\)/.test(s)) throw new Error('tile must not use theme-synced --color-accent'); console.log('OK');"</automated>
    <human-check>Open the Mini App as a blogger with a connected channel, go to Настройки: each of the four rows (Цена / О себе / Ссылка на страницу / Дашборд) shows a colored rounded-square tile to the left of the row name — blue, green, orange, indigo respectively — with a crisp white glyph. Toggle Telegram between light and dark theme: the tiles look identical in both (bright colored square, white glyph readable in both).</human-check>
  </verify>
  <done>styles.css defines the four fixed --color-tile-*-bg tokens (in the theme-independent token group), a .list-row__icon base rule whose glyph color is var(--color-on-dark), and four background modifiers; no existing .list-row* rule is altered; no tile uses --color-accent.</done>
</task>

<task type="auto">
  <name>Task 2: Add icon markup to the four settings rows and bump the build marker</name>
  <files>frontend/index.html</files>
  <action>Two edits in frontend/index.html.

(1) In the `#settings-list` `<ul>` (lines ~174-193), add one icon `<span>` as the FIRST child of each of the four `<li>` rows, before the existing `.list-row__name` span. Each is decorative so include `aria-hidden="true"`. Use text-presentation unicode glyphs (NOT emoji — emoji ignore the white `color` and render multicolor) rendered white by the CSS from Task 1:
  - `#settings-price-row`: `<span class="list-row__icon list-row__icon--price" aria-hidden="true">&#8381;</span>` (₽ ruble sign) before "Цена".
  - `#settings-about-row`: `<span class="list-row__icon list-row__icon--about" aria-hidden="true">&#9998;</span>` (✎ pencil, U+270E) before "О себе".
  - `#settings-link-row`: `<span class="list-row__icon list-row__icon--link" aria-hidden="true">&#8599;&#65038;</span>` (↗ north-east arrow U+2197 + U+FE0E text-presentation variation selector to force monochrome text rendering, not the emoji arrow) before "Ссылка на страницу".
  - `#settings-dashboard-row`: `<span class="list-row__icon list-row__icon--dashboard" aria-hidden="true">&#9638;</span>` (▦ square with grid, U+25A6) before "Дашборд".
  Leave the existing `.list-row__name`, `.list-row__value`, and `.list-row__chev` spans in each row unchanged and in their current order.

(2) Bump the cache-bust build marker so Telegram fetches the new CSS. Change all version literals currently reading `20260718b` to `20260719a` in these four places: the `<meta name="app-build" content="...">` (line ~6), the `/styles.css?v=...` link href (line ~12), the `/app.js?v=...` script src (line ~485), and the visible `#build-marker` div text `build 20260718b` (line ~482). Keep all four in sync at `20260719a` (the version-mismatch auto-reload logic compares the app-build meta against the served value). No other change to index.html.</action>
  <verify>
    <automated>node -e "const s=require('fs').readFileSync('frontend/index.html','utf8'); ['list-row__icon--price','list-row__icon--about','list-row__icon--link','list-row__icon--dashboard'].forEach(c=>{if(!s.includes(c)) throw new Error('missing icon class '+c)}); if(s.includes('20260718b')) throw new Error('stale build marker 20260718b still present'); const n=(s.match(/20260719a/g)||[]).length; if(n<4) throw new Error('expected build marker 20260719a in >=4 places, found '+n); const li=s.match(/id=\"settings-price-row\"[\s\S]*?<\/li>/)[0]; if(li.indexOf('list-row__icon')>li.indexOf('list-row__name')) throw new Error('icon span must come before the name span'); console.log('OK');"</automated>
    <human-check>After deploy, confirm the visible build marker at the bottom-left of the Mini App reads 20260719a, then open Настройки and confirm all four rows show their colored tile + white glyph and the row names/values are not misaligned (value and chevron still flush right, text not clipped).</human-check>
  </verify>
  <done>Each of the four settings rows has a leading `.list-row__icon` span (aria-hidden, correct color modifier, text-glyph) as its first child; all four build-marker version references read 20260719a; no backend/Python file touched.</done>
</task>

</tasks>

<verification>
- `node -e` structural checks in both tasks pass (tokens, classes, icon ordering, build-marker bump).
- Grep confirms no Python/backend file is in the diff: `git diff --name-only` lists only `frontend/styles.css` and `frontend/index.html`.
- Manual: tiles render as four distinct bright colored squares with white glyphs, identical in light and dark Telegram theme; Settings row text stays aligned.
</verification>

<success_criteria>
Blogger Settings screen shows a colored rounded-square icon tile with a white glyph before each of the four row names (blue Цена / green О себе / orange Ссылка / indigo Дашборд), matching the Tribute colorful-grid look, working identically in light and dark theme, with no backend change and the build marker bumped so the change is served.
</success_criteria>

<output>
Create `.planning/quick/260719-mpb-colored-icon-tiles-before-each-settings-/260719-mpb-SUMMARY.md` when done
</output>
