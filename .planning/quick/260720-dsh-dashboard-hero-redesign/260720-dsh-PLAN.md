---
quick_id: 260720-dsh
description: Merge the Dashboard's separate hero/metric-cards/revenue-card into one unified hero card with directional stat pills — visually verified via Playwright before writing this plan
date: 2026-07-20
---

# Quick Task 260720-dsh: Unified Dashboard hero card

## Context

User: "дашборд простовато выглядит, сделать более красивше, изучи этот вопрос по дизайну" (the dashboard looks too plain, make it nicer, look into this design question) — no specific reference given this time.

**Design work already done and visually verified this session** (via the `frontend-design` skill's guidance + a local headless-Chrome/Playwright screenshot render, the same verify-before-ship discipline established earlier this session for the icon redesign): the current Dashboard splits its most important content — the greeting, the revenue figure, and the two joined/left counts — across THREE separate visual blocks (a plain gradient hero with only text, two flat white `.metric-card`s, and a separate dark-gradient revenue card). This scatters the screen's single most important number (revenue) away from the greeting and reduces it to competing for attention with two smaller cards. The redesign merges all three into ONE dominant hero card — revenue becomes the headline figure directly under the greeting, and Пришли/Ушли become compact inline "stat pills" with directional arrow icons (▲ green / ▼ red) inside that same card, rather than separate white boxes. This is a standard, well-justified pattern for a REVENUE dashboard specifically (a "big number + supporting stats" hero is not a lazy default here — it's the correct hierarchy for a financial summary screen) — confirmed as the right call by rendering both the old and new layouts side by side and visually comparing.

**Stays entirely within the existing token system** — reuses `--color-dashboard-revenue-gradient-start/-end` (deep navy→blue, already used for the old revenue card) as the hero's own background instead of the flatter `--color-dashboard-hero-gradient-start/-end`, and reuses `--color-success`/`--color-destructive` (already the app-wide semantic colors for up/down) for the two stat-pill icons. No new color tokens needed beyond that gradient reassignment.

**Critical constraint — element IDs must not change.** `frontend/app.js` populates `#dashboard-metric-joined`, `#dashboard-metric-left`, `#dashboard-revenue-value`, `#dashboard-revenue-caption` by ID (search for these 4 ids in app.js to confirm before editing) — this redesign is a pure markup/CSS restructure around those exact same 4 elements, moving where they sit in the DOM and how they're styled, without touching any JS population logic, event listeners, or the IDs themselves.

<files_to_read>
- .planning/STATE.md (read recent entries for this session's established verify-before-ship pattern and build-marker convention)
- ./.claude/CLAUDE.md (project guidelines — vanilla JS/CSS, no build step, theme-safe fixed tokens)
- frontend/index.html (read lines ~427-480 in full — the CURRENT `#dashboard-section` markup from `.dashboard-hero` through the `dashboard-subscribers-link` button — this is exactly what gets restructured; confirm current line numbers before editing, other tasks may have shifted them)
- frontend/styles.css (read `.dashboard-hero`/`.dashboard-hero__greet`/`.dashboard-hero__title`/`.dashboard-metrics`/`.metric-card*`/`.dashboard-revenue-card*`/`.dashboard-revenue__figure`/`.dashboard-revenue__caption` in full, ~lines 1123-1236, and the `:root` token block ~lines 40-49 for the exact gradient/color values to reuse)
- frontend/app.js (grep for `dashboard-metric-joined`, `dashboard-metric-left`, `dashboard-revenue-value`, `dashboard-revenue-caption` — confirm exactly how each is populated, e.g. `.textContent = ...`, to make sure the new nested markup position doesn't break `document.getElementById(...)` lookups — it won't, since IDs are global and unique regardless of DOM nesting depth, but read the actual call sites to be certain no code also reads `.parentElement`/sibling relationships that assume the OLD structure)
</files_to_read>

## Target implementation (already designed and visually verified, do not re-derive)

**HTML** (`frontend/index.html`) — replace the current 3-block structure (`.dashboard-hero` + `.dashboard-metrics` + `#dashboard-revenue-card`) with ONE merged card. The month-switcher row, custom-period toggle/range picker, and "Все подписчики →" link stay exactly where they are (right after this card), untouched:

```html
<div class="dashboard-hero">
  <div class="dashboard-hero__greet">Привет 👋</div>
  <div class="dashboard-hero__label">Выручка за период</div>
  <div class="dashboard-hero__figure" id="dashboard-revenue-value">— ₽</div>
  <div class="dashboard-hero__caption" id="dashboard-revenue-caption">0 подтверждённых оплат</div>

  <div class="dashboard-hero__stats">
    <div class="dashboard-stat-pill dashboard-stat-pill--up">
      <span class="dashboard-stat-pill__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M12 19V5"/><path d="M5 12l7-7 7 7"/></svg></span>
      <span class="dashboard-stat-pill__text">
        <span class="dashboard-stat-pill__value" id="dashboard-metric-joined">0</span>
        <span class="dashboard-stat-pill__label">Пришли</span>
      </span>
    </div>
    <div class="dashboard-stat-pill dashboard-stat-pill--down">
      <span class="dashboard-stat-pill__icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" focusable="false"><path d="M12 5v14"/><path d="M19 12l-7 7-7-7"/></svg></span>
      <span class="dashboard-stat-pill__text">
        <span class="dashboard-stat-pill__value" id="dashboard-metric-left">0</span>
        <span class="dashboard-stat-pill__label">Ушли</span>
      </span>
    </div>
  </div>
</div>
```

Note: `#dashboard-revenue-value` moves from being a standalone `.dashboard-revenue__figure` div to `.dashboard-hero__figure` — it's still populated the exact same way by app.js (full text like `"1 000 ₽"` set via `.textContent`), only its wrapping class/context changes. Same for `#dashboard-revenue-caption` (was `.dashboard-revenue__caption`, now `.dashboard-hero__caption`) and the two metric values (were inside separate `.metric-card`s with a `.metric-card__label`, now inside `.dashboard-stat-pill__text` alongside a `.dashboard-stat-pill__label` span with the same "Пришли"/"Ушли" text).

**CSS** (`frontend/styles.css`) — replace the `.dashboard-hero`/`.dashboard-hero__greet`/`.dashboard-hero__title`/`.dashboard-metrics`/`.metric-card*` block (~1150-1214) and the `.dashboard-revenue-card*` block (~1216-1235) with:

```css
.dashboard-hero {
  background: linear-gradient(160deg, var(--color-dashboard-revenue-gradient-start), var(--color-dashboard-revenue-gradient-end) 65%, #0d2a4d);
  border-radius: 14px;
  padding: var(--space-lg) var(--space-md);
  position: relative;
  overflow: hidden;
}

.dashboard-hero::before {
  content: "";
  position: absolute;
  top: -60px;
  right: -60px;
  width: 180px;
  height: 180px;
  background: radial-gradient(circle, rgba(52, 199, 89, 0.18), transparent 70%);
  pointer-events: none;
}

.dashboard-hero__greet {
  font-size: var(--font-label-size);
  font-weight: 400;
  color: var(--color-on-dark-secondary);
  position: relative;
}

.dashboard-hero__label {
  font-size: 11px;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.5px;
  color: var(--color-on-dark-secondary);
  margin-top: var(--space-md);
  position: relative;
}

.dashboard-hero__figure {
  font-size: 36px;
  font-weight: 700;
  color: var(--color-on-dark);
  letter-spacing: -0.5px;
  margin-top: 2px;
  position: relative;
}

.dashboard-hero__caption {
  font-size: var(--font-body-size);
  font-weight: 400;
  color: var(--color-on-dark-secondary);
  margin-top: 2px;
  position: relative;
}

.dashboard-hero__stats {
  display: flex;
  gap: var(--space-sm);
  margin-top: var(--space-md);
  position: relative;
}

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

.dashboard-stat-pill__icon {
  width: 26px;
  height: 26px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex: none;
}

.dashboard-stat-pill__icon svg {
  width: 14px;
  height: 14px;
  display: block;
}

.dashboard-stat-pill--up .dashboard-stat-pill__icon {
  background: rgba(52, 199, 89, 0.18);
  color: var(--color-success);
}

.dashboard-stat-pill--down .dashboard-stat-pill__icon {
  background: rgba(255, 59, 48, 0.18);
  color: var(--color-destructive);
}

.dashboard-stat-pill__text {
  display: flex;
  flex-direction: column;
  line-height: 1.2;
  min-width: 0;
}

.dashboard-stat-pill__value {
  font-size: 17px;
  font-weight: 700;
  color: var(--color-on-dark);
}

.dashboard-stat-pill__label {
  font-size: 11px;
  color: var(--color-on-dark-secondary);
}
```

(The `position: relative` on the hero's direct children is needed so they stack above the `::before` radial-glow pseudo-element, which is `position: absolute` inside the same stacking context.)

**Do not delete** `--color-dashboard-hero-gradient-start`/`-end` tokens from `:root` even though this specific card no longer uses them — check if anything else in the file references them before removing (if truly unused elsewhere, note it in the SUMMARY but leave the token declarations in place; removing unused CSS custom properties is out of scope for a visual polish task).

## Tasks

### Task 1: Restructure the Dashboard hero markup

**Files:** `frontend/index.html`

**Action:** Replace the current `.dashboard-hero` + `.dashboard-metrics` + `#dashboard-revenue-card` block with the single merged `.dashboard-hero` card specified above. The month-switcher row and everything after it stays untouched and in the same relative position (right after this card).

**Verify:**
```bash
grep -q 'class="dashboard-hero__figure" id="dashboard-revenue-value"' frontend/index.html && \
grep -q 'class="dashboard-stat-pill__value" id="dashboard-metric-joined"' frontend/index.html && \
grep -q 'class="dashboard-stat-pill__value" id="dashboard-metric-left"' frontend/index.html && \
grep -q 'class="dashboard-hero__caption" id="dashboard-revenue-caption"' frontend/index.html && \
! grep -q 'class="metric-card"' frontend/index.html && \
! grep -q 'id="dashboard-revenue-card"' frontend/index.html
```

**Done when:** all checks pass — confirms all 4 populated elements exist under their NEW classes/structure, and the OLD `.metric-card`/`#dashboard-revenue-card` markup is fully gone.

### Task 2: Replace the CSS

**Files:** `frontend/styles.css`

**Action:** Replace the old `.dashboard-hero*`/`.dashboard-metrics`/`.metric-card*`/`.dashboard-revenue-card*` rules with the new rule set specified above, in the same general location in the file.

**Verify:**
```bash
grep -q "\.dashboard-hero__figure {" frontend/styles.css && \
grep -q "\.dashboard-stat-pill {" frontend/styles.css && \
grep -q "\.dashboard-stat-pill--up \.dashboard-stat-pill__icon {" frontend/styles.css && \
! grep -q "^\.metric-card {" frontend/styles.css
```

**Done when:** all checks pass.

### Task 3: Visual re-verification before considering this done

**Action:** Using the same technique established this session (a local Playwright render of the real `frontend/index.html` + `frontend/styles.css`, or a minimal standalone test page reusing the exact new markup/CSS), render the new Dashboard hero at a realistic mobile width (~390-430px) with representative data (e.g. revenue "1 000 ₽", joined "1", left "1") and visually inspect the screenshot yourself before marking this task done. Confirm: the two stat pills fit side by side without wrapping/overflow at this width, the revenue figure is clearly the dominant element, and nothing looks clipped or misaligned.

**Done when:** you have looked at an actual rendered screenshot (not just read the CSS) and confirmed it looks correct.

### Task 4: Cache-busting bump

**Files:** `frontend/index.html`

**Action:** Bump all 4 build-marker sync points to the next letter after the current value (check the file first — should be `20260720s` after quick-260720-slg, bump to `20260720t`).

**Verify:** standard 4-occurrences-of-new/0-of-old grep check.

**Done when:** verified.

## Notes

Pure frontend visual change, no backend/JS-logic changes (app.js's population code for the 4 IDs is untouched — only their surrounding HTML/CSS changes). Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is.

The month-switcher row directly below this card currently uses a plain `.card-white`/dark list-style background (`#1c1c1e`-ish) — no changes to it are in scope for this task, but if it visually clashes badly against the new bolder hero card once you see the real screenshot, note that as a possible follow-up rather than silently expanding this task's scope to fix it too.
