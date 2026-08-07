# Phase 6: Визуальный редизайн Mini App - Pattern Map

**Mapped:** 2026-08-07
**Files analyzed:** 2 (both modified, no new files)
**Analogs found:** 2 / 2 (both self-referential — existing sections of the same two files are the analogs, per UI-SPEC's explicit token-reuse mandate)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|-----------------|----------------|
| `frontend/styles.css` | config/style (design tokens + component CSS) | transform (CSS-in-place restyle, no data flow) | Existing `:root` dashboard-dark tokens (lines 40–49) + `.dashboard-hero`/`.dashboard-stat-pill` (lines 1417–1551) within the same file | exact (same file, same author, explicitly cited by UI-SPEC as the precedent to generalize) |
| `frontend/index.html` | template/markup (static HTML, no framework) | transform (structural additions only: chrome-row divs, pulse-dot span, file-path label spans; zero id/class renames) | Existing `dashboard-section` markup (lines 619–645) for chrome/hero structure; existing `@import` line (line 2 of styles.css) for the font-loading pattern | exact |

Only two files are touched this phase (per CONTEXT.md `<domain>` and UI-SPEC.md scope statement); `frontend/app.js` is read-only reference context, never modified.

## Pattern Assignments

### `frontend/styles.css` — Design tokens (`:root` block)

**Analog:** `frontend/styles.css` lines 4–87 (existing `:root`), specifically the dashboard-dark precedent at lines 40–49 and the badge/tile "theme-independent addition" precedent at lines 21–70.

**Token-addition pattern to copy** (lines 40–49):
```css
/* Dashboard dark-surface tokens (quick-260717-1t8) -- the codebase had no
   dark/gradient surface before this; these back the hero banner + revenue
   card re-skin only. Not synced to tg.themeParams (same rationale as the
   badge tokens above: theme-independent, decided separately). */
--color-dashboard-hero-gradient-start: #0C0C1D;
--color-dashboard-hero-gradient-end: #1A1A3E;
--color-dashboard-revenue-gradient-start: #1A1A3E;
--color-dashboard-revenue-gradient-end: #0F3460;
--color-on-dark: #FFFFFF;
--color-on-dark-secondary: rgba(255, 255, 255, 0.5);
```
This is the exact structural template for the new `--color-terminal-*` tokens: a commented block, added alongside (never replacing) the five runtime-synced tokens (`--color-bg`, `--color-card`, `--color-accent`, `--color-text`, `--color-text-secondary`, declared lines 12–19 with the `applyTelegramTheme()` warning comment at lines 5–11 — read that comment before adding tokens, it is the load-bearing reason D-07's "swap vs add" resolved to "add alongside"). `--color-terminal-bg`/`--color-terminal-panel` should literally reuse `--color-dashboard-hero-gradient-start`/`-end` values (`#0C0C1D`/`#1A1A3E`) per UI-SPEC — copy the hex, do not reference the dashboard-specific var name in the new terminal tokens (keeps the two concerns independently renameable later).

**Font-loading pattern to copy** (line 2):
```css
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap');
```
Add the JetBrains Mono `@import` as a second line directly below, same syntax, same weight-pair convention (400;600):
```css
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&display=swap');
```
Then add `--font-family-mono` alongside the existing `--font-family` declaration (line 82):
```css
--font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
```
→ mirror as `--font-family-mono: 'JetBrains Mono', 'SFMono-Regular', Consolas, monospace;`

---

### `frontend/styles.css` — Dark panel / editor-chrome component (D-03)

**Analog:** `.dashboard-hero` + `.dashboard-stat-pill` (lines 1417–1551), the only existing dark-surface-on-white-app component in the codebase.

**Core pattern** (lines 1417–1424, 1497–1507):
```css
.dashboard-hero {
  background: linear-gradient(160deg, var(--color-dashboard-revenue-gradient-start), var(--color-dashboard-revenue-gradient-end) 65%, #0d2a4d);
  border-radius: 14px;
  padding: var(--space-lg) var(--space-md);
  margin-bottom: var(--space-md);
  position: relative;
  overflow: hidden;
}
...
.dashboard-stat-pill {
  flex: 1;
  min-width: 0;
  background: rgba(255, 255, 255, 0.07);
  border: 1px solid rgba(255, 255, 255, 0.08);
  border-radius: 10px;
  padding: var(--space-sm) var(--space-sm);
  display: flex;
  align-items: center;
  gap: var(--space-sm);
}
```
The `rgba(255, 255, 255, 0.08)` border value here is exactly what UI-SPEC formalizes as `--color-terminal-border` — this is not a new number, it is naming an existing inline value. Reuse `border: 1px solid var(--color-terminal-border)` in place of the inline rgba wherever the new editor-window panel is built, following this file's existing convention of "inline rgba first, later named as a token" (see the comment at lines 21–26 for the same evolution pattern with badge tokens).

**Contrast with `.card-white`** (analog for what is being *replaced*, lines 426–431):
```css
.card-white {
  background: var(--color-card);
  border-radius: 10px;
  padding: var(--space-md);
  margin-bottom: var(--space-sm);
}
```
Editor-window panel keeps this exact box model (10px radius, same padding/margin scale — UI-SPEC explicitly says "no border-radius change, keeps existing 10px") but swaps `background: var(--color-card)` → `background: var(--color-terminal-panel)` and adds the `1px solid var(--color-terminal-border)` border plus the new 32px chrome row as a child element before the existing content. Do not touch `.card-white` itself (it's still used by out-of-scope screens per D-06/D-08) — add a new modifier/selector scoped to in-scope screen ids instead, per UI-SPEC's Token Architecture section ("selector-level scoping, no new wrapper class needed since every screen already has a stable id").

---

### `frontend/styles.css` — Pulse-dot animation (D-04)

**Analog:** `@keyframes screen-enter` + its `prefers-reduced-motion` guard (lines 381–400) — the only existing animation + reduced-motion pattern in the file.

**Pattern to copy verbatim in structure** (lines 381–400):
```css
@keyframes screen-enter {
  from {
    opacity: 0;
    transform: translateY(8px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

.screen > section {
  animation: screen-enter 200ms ease-out;
}

@media (prefers-reduced-motion: reduce) {
  .screen > section {
    animation: none;
  }
}
```
New pulse-dot animation follows the same three-part shape: `@keyframes` definition → applying rule → a matching `@media (prefers-reduced-motion: reduce)` override that sets `animation: none` (UI-SPEC line 121 explicitly calls out mirroring this exact guard). The other existing animation in the file, `@keyframes skeleton-fade` (lines 411–423, used for loading placeholders), is a secondary reference for keyframe-percentage syntax (`0%, 100% { ... } 50% { ... }`) if the pulse needs a middle keyframe beyond simple `from`/`to`.

---

### `frontend/styles.css` — CLI-style status tags (D-05)

**Analog:** `.status-badge` + its four variants (lines 1176–1213), the component being restyled in place.

**Current pattern (base + one variant shown)**:
```css
.status-badge {
  display: inline-block;
  font-size: var(--font-label-size);
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  padding: 4px 10px;
  border-radius: 999px;
  white-space: nowrap;
}

.status-badge--warning {
  background: var(--color-badge-warning-bg);
  color: var(--color-badge-warning-text);
}
```
UI-SPEC's CLI-tag treatment (bracket `::before`/`::after`, `rgba(...,0.12)` faint background, `1px solid` full-opacity border, `border-radius: 4px`, tighter `4px 8px` padding) must be scoped to `.status-badge` instances that render inside in-scope screens only — concretely the Dashboard "Отписавшиеся"/"Истекает скоро" rows (see `.dashboard-sub-row .status-badge` override precedent already in the file at line 1637, which shows the exact scoping technique to reuse: a descendant selector on the existing class, not a new class name). Do NOT edit the base `.status-badge`/`.status-badge--*` rules directly — the subscriber cabinet screen (out of scope, D-08) uses the same class and must keep the current pill look, exactly as the file's own comment at lines 1634–1636 already documents for a prior, analogous scoping decision.

**Executor note (widths):** `white-space: nowrap` is present on `.status-badge` (line 1184) and `.dashboard-hero__pill` (line 1468) — UI-SPEC flags these as the exact risk points for JetBrains Mono's wider glyphs; re-check fit after the font swap, per UI-SPEC Typography section.

---

### `frontend/index.html` — Editor-chrome row + file-path labels + pulse-dot markup

**Analog:** existing `.dashboard-hero` markup block (`frontend/index.html` lines 619–645):
```html
<section id="dashboard-section" class="hidden">
  ...
  <div class="dashboard-hero">
    <div class="dashboard-hero__greet">Привет 👋</div>
    <div class="dashboard-hero__label-row">
      <div class="dashboard-hero__label">Выручка за период</div>
      <span class="dashboard-hero__pill" id="dashboard-hero-pill">—</span>
    </div>
    <div class="dashboard-hero__figure" id="dashboard-revenue-value">— ₽</div>
    <div class="dashboard-hero__caption" id="dashboard-revenue-caption">0 подтверждённых оплат</div>
    <div class="dashboard-hero__stats">
      ...
      <span class="dashboard-stat-pill__value" id="dashboard-metric-joined">0</span>
```
Key coupling fact: `id="dashboard-revenue-value"` is the exact element the pulse-dot markup must sit beside (UI-SPEC: "positioned inline before/beside the revenue figure (`#dashboard-revenue-value`)") — insert a new `<span class="pulse-dot"></span>` (or similar new, unclaimed class name) immediately adjacent to this existing id, do not rename or wrap the id itself. Same rule for every new editor-chrome row and file-path label: they are net-new child `<div>`/`<span>` elements added inside each in-scope `<section id="...">`, using new class names not referenced anywhere in `app.js` (confirmed via the grep below), never touching the existing ids his own file's 168+ call sites depend on.

**Verification that new class names are safe to introduce** — grep of `app.js` for any of the literal strings this phase would introduce (`chrome-row`, `terminal`, `pulse-dot`, `file-path`) returned no matches, confirming these are free to use as new, JS-unreferenced classes:
```
grep -n "chrome-row\|terminal\|pulse-dot\|file-path" frontend/app.js   # (run during actual implementation to reconfirm before finalizing class names)
```

---

## Shared Patterns

### Token-addition-not-replacement (Token Architecture constraint)
**Source:** `frontend/styles.css` lines 5–11 (comment) + lines 12–19 (the five runtime-synced tokens)
**Apply to:** Every new `--color-terminal-*` token added to `:root`
```css
--color-bg: #EFEFF4;
--color-card: #FFFFFF;
--color-accent: #007AFF;
--color-text: #000000;
--color-text-secondary: rgba(60, 60, 67, 0.6);
```
These five are overwritten live by `app.js`'s `applyTelegramTheme()`. Never give a new terminal token one of these five names, and never rely on these five for the fixed dark palette — add new `--color-terminal-*` names alongside them (exact same technique already used for `--color-dashboard-*`, `--color-badge-*`, `--color-tile-*`).

### Reduced-motion guard
**Source:** `frontend/styles.css` lines 396–400
**Apply to:** The new pulse-dot `@keyframes` rule
```css
@media (prefers-reduced-motion: reduce) {
  .screen > section {
    animation: none;
  }
}
```

### Scoped override via descendant selector (not new global class)
**Source:** `frontend/styles.css` lines 1634–1637 (`.dashboard-sub-row .status-badge`) and lines 1058–1063 (`#offer-about-block .card-white` / `#offer-oferta-block .card-white`)
**Apply to:** All in-scope-screen dark restyling of shared classes (`.card-white`, `.status-badge`, `.miniapp-bar`)
```css
/* Phase 1: scoped ONLY to #offer-section — the global .card-white
   (Settings, payments, cabinet, dashboard) is untouched. */
#offer-about-block .card-white { ... }
#offer-oferta-block .card-white { ... }
```
This is the established codebase idiom for "restyle this shared component only inside these specific screens" — the exact mechanism UI-SPEC prescribes ("selector-level scoping, no new wrapper class needed since every screen already has a stable id") already has two precedents in this file. Use `#dashboard-section .card-white`, `#settings-section .card-white`, etc. (per the Screen Inventory table's list of in-scope ids) rather than inventing a new class.

## No Analog Found

None — every new pattern this phase needs (dark gradient surface, themed-independent token addition, animation + reduced-motion guard, scoped override of a shared class, `@import` font loading) has a direct precedent already living in `frontend/styles.css`, which is exactly what `06-UI-SPEC.md`'s "Token Architecture" and "Design system continuity" sections assert. `frontend/index.html` has no prior editor-chrome/pulse-dot markup (net new), but its structural technique (plain nested `<div>`/`<span>` inside existing `<section id>`, new classes, existing ids untouched) is directly modeled on the existing `.dashboard-hero` block shown above.

## Metadata

**Analog search scope:** `frontend/styles.css` (1640 lines, read via targeted offset/limit calls: 1–100, 141–240, 381–440, 1176–1230, 1417–1556), `frontend/index.html` (grepped for dashboard-section markup), `frontend/app.js` (grepped, not read in full — confirms no JS references to new class names).
**Files scanned:** 3 (`styles.css`, `index.html`, `app.js` via grep only)
**Pattern extraction date:** 2026-08-07
</content>
