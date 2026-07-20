---
quick_id: 260720-dsh
subsystem: ui
tags: [dashboard, css, html, vanilla-js, mini-app]

provides:
  - Unified Dashboard hero card merging greeting + revenue figure + Пришли/Ушли stat pills into one card
affects: [dashboard, blogger-dashboard, frontend-design]

tech-stack:
  added: []
  patterns:
    - "Dashboard hero card: dominant headline figure + inline directional stat pills, reusing existing gradient/semantic-color tokens instead of introducing new ones"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/styles.css

key-decisions:
  - "Reused --color-dashboard-revenue-gradient-start/-end (deep navy->blue) as the hero's own background instead of the flatter --color-dashboard-hero-gradient-start/-end, per the pre-validated design"
  - "Left --color-dashboard-hero-gradient-start/-end tokens in :root even though now unused by this card, matching plan's explicit instruction not to remove unused tokens as part of a visual-polish task"

patterns-established:
  - "Stat pill pattern (.dashboard-stat-pill/__icon/__text/__value/__label) for compact directional metrics inside a dark hero card"

requirements-completed: []

coverage:
  - id: D1
    description: "Dashboard hero, metric cards, and revenue card merged into one unified hero card with revenue as the headline figure and Пришли/Ушли as inline stat pills"
    verification:
      - kind: automated_ui
        ref: "Local Playwright render of the real frontend/index.html dashboard-section + frontend/styles.css at 410px viewport width, screenshot inspected"
        status: pass
    human_judgment: false
  - id: D2
    description: "4 populated element IDs (dashboard-metric-joined, dashboard-metric-left, dashboard-revenue-value, dashboard-revenue-caption) unchanged, app.js population logic untouched"
    verification:
      - kind: unit
        ref: "grep-based Task 1/2 plan verification gates (old .metric-card/#dashboard-revenue-card markup fully gone, new IDs present under new classes)"
        status: pass
    human_judgment: false
  - id: D3
    description: "No backend/JS-logic regression from the pure HTML/CSS restructure"
    verification:
      - kind: unit
        ref: "PYTHONPATH=. .venv/bin/pytest -q -- 138 passed"
        status: pass
    human_judgment: false

duration: 25min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-dsh: Unified Dashboard hero card Summary

**Merged the Dashboard's three separate visual blocks (plain greeting hero, two flat metric-cards, dark revenue card) into one dominant hero card — revenue is now the headline figure directly under the greeting, with Пришли/Ушли as compact inline stat pills with directional arrow icons.**

## Performance

- **Duration:** ~25 min
- **Started:** 2026-07-20T17:35:00Z
- **Completed:** 2026-07-20T18:00:00Z
- **Tasks:** 4 (all completed)
- **Files modified:** 2 (`frontend/index.html`, `frontend/styles.css`)

## Accomplishments

- Replaced `.dashboard-hero` (text-only) + `.dashboard-metrics`/`.metric-card` + `#dashboard-revenue-card` with a single merged `.dashboard-hero` card in `frontend/index.html`
- Revenue figure/caption (`#dashboard-revenue-value`/`#dashboard-revenue-caption`) now render as the card's dominant headline element, directly under the greeting
- Пришли/Ушли (`#dashboard-metric-joined`/`#dashboard-metric-left`) now render as `.dashboard-stat-pill` elements with green ▲/red ▼ SVG icons, sitting side by side inside the same card
- Replaced the corresponding CSS block in `frontend/styles.css` — new hero background reuses `--color-dashboard-revenue-gradient-start/-end` (deep navy→blue), stat-pill icons reuse `--color-success`/`--color-destructive`
- Visually re-verified via a local Playwright render of the real markup/CSS at 410px width with representative data (revenue "1 000 ₽", joined "1", left "1") — pills sit side by side without wrapping, revenue figure is clearly dominant, nothing clipped
- Bumped all 4 cache-busting sync points (`app-build` meta, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720s` to `20260720t`

## Task Commits

Each task was committed atomically:

1. **Task 1: Restructure the Dashboard hero markup** - `9c30c69` (feat)
2. **Task 2: Replace the CSS** - `32592f4` (feat)
3. **Task 3: Visual re-verification** - no commit (visual-only verification step; confirmation documented below and folded into this SUMMARY per plan instructions)
4. **Task 4: Cache-busting bump** - `9e30b6f` (chore)

## Files Created/Modified

- `frontend/index.html` - Replaced the 3-block `.dashboard-hero`/`.dashboard-metrics`/`#dashboard-revenue-card` markup with one merged `.dashboard-hero` card (revenue headline + 2 stat pills); bumped cache-busting build marker to `20260720t`
- `frontend/styles.css` - Replaced `.dashboard-hero`/`.dashboard-hero__title`/`.dashboard-metrics`/`.metric-card*`/`.dashboard-revenue-card*` rules with the new merged-card rule set (`.dashboard-hero`, `.dashboard-hero__label/__figure/__caption`, `.dashboard-hero__stats`, `.dashboard-stat-pill*`)

## Decisions Made

- Followed the plan's pre-validated design verbatim (HTML/CSS were already brainstormed via the frontend-design skill and validated via a local Playwright screenshot render before this plan was written) — no redesign performed, only implementation.
- Left `--color-dashboard-hero-gradient-start`/`-end` tokens in `:root` even though this card no longer uses them, per the plan's explicit instruction that removing unused CSS custom properties is out of scope for a visual-polish task.
- Left the base `.dashboard-revenue__figure`/`.dashboard-revenue__caption` rules (styles.css ~line 1126-1137, outside the block the plan named for replacement) in place even though no HTML now references those exact classes — same rationale as the token: removing dead CSS was not in this task's scope, and the plan only named the `.dashboard-hero*`/`.dashboard-metrics`/`.metric-card*`/`.dashboard-revenue-card*` block for replacement, not this earlier block. Flagging here for a future cleanup pass if desired.

## Deviations from Plan

None - plan executed exactly as written. The HTML/CSS specified in the plan's "Target implementation" section was implemented verbatim.

## Issues Encountered

None.

## Visual Verification (Task 3)

Rendered the real `frontend/index.html` dashboard-section markup + `frontend/styles.css` via a local headless-Chrome Playwright script at a 410px mobile viewport, with representative data injected (revenue "1 000 ₽", 1 confirmed payment, joined "1", left "1"). Confirmed via both the screenshot and Playwright bounding-box measurements:

- The two stat pills (`.dashboard-stat-pill--up` / `.dashboard-stat-pill--down`) sit at the same y-position (190px) and same height (~51.6px), side by side, no wrapping or overflow at this width.
- The revenue figure ("1 000 ₽") renders at 36px/700-weight, clearly the dominant element of the card, directly below the "ВЫРУЧКА ЗА ПЕРИОД" label and the "Привет 👋" greeting.
- Nothing is clipped or misaligned; the card's radial-glow `::before` pseudo-element sits behind the content (`position: relative` on children works as intended).
- The month-switcher row below the hero card renders untouched, in its original position.

No code changes resulted from this task — it was a pass/fail visual check, and it passed.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

- The unified Dashboard hero card is implemented, tested, and visually verified locally — ready for the orchestrator to deploy to Railway and get the user's live visual confirmation in Telegram.
- Per the plan's note: the month-switcher row directly below this card still uses its older plain `.card-white` dark list-style background, which was explicitly out of scope for this task. If it visually clashes against the new bolder hero card once seen live in Telegram, that would be a natural, separate follow-up quick task — not something to silently expand into this one.

---
*Quick task: 260720-dsh*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: frontend/index.html
- FOUND: frontend/styles.css
- FOUND: .planning/quick/260720-dsh-dashboard-hero-redesign/260720-dsh-SUMMARY.md
- FOUND commit: 9c30c69 (Task 1)
- FOUND commit: 32592f4 (Task 2)
- FOUND commit: 9e30b6f (Task 4)
