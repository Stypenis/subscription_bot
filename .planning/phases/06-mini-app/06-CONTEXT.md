# Phase 6: Визуальный редизайн Mini App - Context

**Gathered:** 2026-08-07
**Status:** Ready for planning

<domain>
## Phase Boundary

Replace the Mini App's visual language on four screen groups — **Dashboard, Settings (Настройки), onboarding screens, and the subscriber offer screen** — with a dark, terminal/code-editor-inspired aesthetic (dark grid background, JetBrains Mono for data/labels/statuses, flat editor-window panels, pulsing live indicator on revenue, CLI-style status tags). The shared header bar component is also restyled, since it renders on every screen.

Purely visual — `styles.css` and `index.html` only. No backend, no business logic, no route/data changes. Every existing `id` attribute and CSS class that `app.js` references (168+ call sites via `getElementById`/`querySelector`/`classList`) must be preserved exactly — app.js itself is not touched.

</domain>

<decisions>
## Implementation Decisions

### Background & panels
- **D-01:** Screen background moves from flat light gray (`#EFEFF4`) to dark with a subtle grid pattern (not a flat fill) — sets the "console" mood site-wide within scope.
- **D-03:** Cards/panels become flat — no shadow, no tilt/rotation — styled like a code editor window: a top chrome row with three decorative dots + a file-path-style label, instead of the current plain white rounded card.

### Typography
- **D-02:** JetBrains Mono (with Cyrillic support — the typeface ships a Cyrillic subset) is used for data, labels, and statuses (prices, counters, field labels, status text, CLI-style tags). Ordinary prose — about-text descriptions, button copy, long help text — **stays in the current Inter font**, already loaded, no new body typeface. This is a deliberate two-font split, not mono-everywhere: long Cyrillic prose in mono was explicitly rejected as harder to read.

### Live indicators & status
- **D-04:** The pulsing live-indicator dot is used **only on the Dashboard revenue metric** — the single most "alive" number. Other Dashboard metrics (subscriber counts, churn, etc.) stay static; applying pulse everywhere would dilute it as an accent.
- **D-05:** Status values (e.g. "Активен") render as CLI-style tags (bracket/mono-tag look), not the current colored pill badges (`--color-badge-*`).

### Scope boundary & shared chrome
- **D-06:** The header bar (back-chevron + title/subtitle, `01-UI-SPEC.md` "persistent structural component") is restyled to the new look on **every screen**, including screens outside this phase's scope (subscriber cabinet, payment-instructions, access/review-status screens). This deliberately produces a dark header over an otherwise still-light screen body on out-of-scope screens — confirmed as an **acceptable transitional look** until a future phase redesigns the rest of the app. Do not attempt to make the header conditionally styled per screen — one consistent header treatment everywhere is simpler and was the explicit choice over a two-variant header.
- **D-08:** In scope: Dashboard (`04-UI-SPEC.md` DASH screens), Settings/cabinet-management screens (`01-UI-SPEC.md` Screen 5/5a), all onboarding screens (channel picker, about text, price, payment-link/compliance Screen 3.5, published confirmation Screen 4), and the subscriber offer screen (`02-UI-SPEC.md` OFFER-01/02, Screens 1/1a). **Out of scope, unchanged except header:** subscriber cabinet detail/list, payment-instructions screen, access/review-status screen (provisional/confirmed/cancelled/closed variants).

### Palette & decorative detail
- **D-07:** No existing mockup file/screenshot to reference — exact hex values for the dark background, grid line color/spacing/opacity, panel colors, and the editor-chrome "file path" label content are **not locked here**. The brief (dark + subtle grid, flat editor-window panels, pulse accent, CLI tags) is the steering direction; concrete token values are Claude's discretion, worked out at `/gsd-ui-phase 6` / planning time using the `frontend-design` skill, not re-litigated with the user unless something looks off.

### Claude's Discretion
- Exact color tokens (background, grid, panel border, accent) within the "dark + subtle grid" direction.
- Editor-chrome details: exact three-dot styling and what text each panel's "file path" label shows (decorative, not a real path/link).
- Whether existing `--color-*` custom properties are value-swapped in place or new tokens are added alongside — implementation detail, not user-facing.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Current design system (baseline being replaced)
- `.planning/phases/01-blogger-onboarding-subscription-page/01-UI-SPEC.md` — original design contract (Inter font, iOS light palette, 8pt spacing scale, screen inventory for onboarding Screens 1–5a). Redesign supersedes its Color/Font rows; spacing scale and screen inventory still apply.
- `.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md` — offer screen (OFFER-01/02) and payment/access screen specs (payment/access screens are out of scope this phase, offer screen is in scope).
- `.planning/phases/04-blogger-operations-platform-billing/04-UI-SPEC.md` — Dashboard screen spec (DASH-01..04).
- `frontend/styles.css` — current implementation; `:root` (lines 4–90) holds all design tokens (`--color-*`, `--space-*`, `--font-family`) to be updated in place. Dashboard already has a dark gradient hero card (`--color-dashboard-hero-gradient-*`, lines 44–47) — a partial precedent for dark UI this phase generalizes.
- `.claude/CLAUDE.md` — stack constraint: vanilla HTML/CSS/JS, no build step, no framework. Redesign must stay within this (plain CSS + a Google Fonts `@import` for JetBrains Mono, same pattern already used for Inter).

### Coupling constraint
- `frontend/app.js` (3673 lines) — 168+ `getElementById`/`querySelector`/`classList` call sites. Every `id` and class name referenced here is a hard contract; do not rename, only restyle.

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- CSS custom properties already centralize all design tokens in `frontend/styles.css` `:root` — redesign should update these values rather than hardcoding new colors/fonts inline throughout the file.
- Dashboard's existing dark gradient hero card is a working precedent for dark styling within the current codebase.

### Established Patterns
- No build step, no CSS framework, no component library — hand-authored CSS with BEM-ish class names (`.dashboard-hero`, `.cabinet-card__accessory`, etc.). Font loading via `@import url(...)` at the top of `styles.css`.
- Font previously added the same way JetBrains Mono will be added: `@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600&display=swap')`.

### Integration Points
- `frontend/styles.css` (1640 lines) and `frontend/index.html` (741 lines) are the only files touched. `frontend/app.js` is read-only context (to confirm which ids/classes exist) but not modified.

</code_context>

<specifics>
## Specific Ideas

- Dark background with a barely-visible grid, evoking a code editor's background grid/dot pattern, not a bold or high-contrast grid.
- Editor-window chrome: three small dots top-left of each panel (decorative, macOS-traffic-light-style, not functional buttons) plus a small file-path-style label (e.g. something like `~/dashboard/revenue`) — flavor text establishing the "you're looking at a file" metaphor, not real navigation.
- Pulsing dot specifically on the revenue metric — a small circular indicator with a CSS pulse/glow animation, signaling "this number is live."
- Status tags styled like CLI output (e.g. bracketed or monospace-background tags: `[Активен]`-style) rather than today's rounded colored pill badges.

</specifics>

<deferred>
## Deferred Ideas

- Full redesign of subscriber cabinet, payment-instructions, and access/review-status screens to match the new dark/mono aesthetic — explicitly deferred to a future phase; this phase only restyles their shared header bar (D-06).

### Reviewed Todos (not folded)
None — no pending todos matched this phase.

</deferred>

---

*Phase: 06-mini-app*
*Context gathered: 2026-08-07*
