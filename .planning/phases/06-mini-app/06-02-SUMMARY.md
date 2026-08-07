---
phase: 06-mini-app
plan: 02
subsystem: ui
tags: [css, html, mini-app, terminal-reskin, editor-chrome, flat-panels]

# Dependency graph
requires:
  - phase: 06-mini-app
    plan: 01
    provides: terminal-scope marker on 19 sections, 13 --color-terminal-* tokens (incl. --color-terminal-chevron), JetBrains Mono, dark grid canvas + mono/Inter typography split
provides:
  - "Unconditionally dark .miniapp-bar (header) on all 25 screens, per D-06"
  - "Flat dark panel rules (.card-white, .channel-list, .dashboard-sub-list, .setup-checklist, .dashboard-hero) scoped to .terminal-scope -- no shadow, gradient or glow"
  - "The complete .terminal-chrome component: 32px chrome row, three traffic-light dots, monospaced file-path label, panel-join rule, standalone-chip guard"
  - "17 .terminal-chrome rows inserted as panel siblings across 15 in-scope screens (2 on the Dashboard)"
affects: [06-mini-app plan 03]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Sibling-before chrome-row placement (never nested inside app.js-managed <ul>s that get innerHTML = \"\")"
    - "Source-order-dependent CSS pairs at equal specificity (0,2,0): flat-panel rule then join rule, so the join rule's border-top: none reliably wins"
    - ":has(+ .hidden) guard for a chrome row whose panel starts hidden (#subscribers-list)"

key-files:
  modified:
    - frontend/styles.css
    - frontend/index.html

key-decisions:
  - "Task 1's .miniapp-bar* edits are the one place in this plan (and the whole phase) where an existing rule body is modified rather than a scoped rule appended -- required because D-06 makes the header unconditionally dark on ALL 25 screens, including the 6 out-of-scope ones"
  - "17 chrome rows use the exact placement/label table from 06-02-PLAN.md verbatim; every anchor on a screen with multiple identical .card-white elements was disambiguated by the id it wraps (e.g. #inn-input, #settings-inn-input, #offer-oferta-block), never by position alone"

requirements-completed: [D-03, D-06, D-07]

coverage:
  - id: T1
    description: "Header bar (.miniapp-bar and its 4 sub-parts) is unconditionally dark on all 25 screens with a legible title and a dedicated chevron token"
    requirement: "D-06"
    verification:
      - kind: unit
        ref: ".venv/bin/python -m pytest tests/ -q (301/301)"
        status: pass
      - kind: unit
        ref: "grep -c \"var(--color-card)\" frontend/styles.css decreased from 6 to 5"
        status: pass
    human_judgment: true
    rationale: "Visual legibility of the dark header on a real Telegram client (light/dark theme, all 5 screen groups) is Task 1's <human-check> and has not yet been performed live"
  - id: T2
    description: "Flat dark panel rules and the .terminal-chrome component exist, are scoped by terminal-scope, and provably do not touch any base rule"
    requirement: "D-03, D-07"
    verification:
      - kind: unit
        ref: ".venv/bin/python -m pytest tests/ -q (301/301)"
        status: pass
      - kind: unit
        ref: "git diff frontend/styles.css shows zero deleted lines outside Task 1's .miniapp-bar* block -- Rule 1-12 are pure appends"
        status: pass
    human_judgment: false
  - id: T3
    description: "17 chrome rows render as siblings of their panels across 15 in-scope screens with no DOM-contract regression"
    requirement: "D-03, D-06, D-07"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py::test_no_decorative_file_path_label_matches_a_real_repo_path"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py::test_every_app_js_element_id_exists_in_index_html (165 ids)"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py::test_terminal_scope_marks_exactly_the_in_scope_sections + test_all_sections_still_start_hidden"
        status: pass
    human_judgment: true
    rationale: "Live-client visual check (chrome bar flush on panel, no doubled hairline, standalone-chip on empty Все подписчики, absence on the 3 panel-less screens) is Task 3's <human-check> and has not yet been performed live"

duration: 20min
completed: 2026-08-07
status: complete
---

# Phase 06 Plan 02: Editor-Chrome Panels & Dark Header Summary

**Restyled the shared header bar to the terminal treatment on every screen, added flat dark editor-window panel rules plus the full `.terminal-chrome` component (dots + monospaced file-path label), and inserted 17 chrome rows as panel siblings across 15 in-scope screens — zero changes to `app.js`.**

## Performance

- **Duration:** ~20 min
- **Completed:** 2026-08-07
- **Tasks:** 3
- **Files modified:** 2 (frontend/styles.css, frontend/index.html)

## Accomplishments
- Edited the five existing `.miniapp-bar*` rules in place (the one unconditional, non-scoped edit in this phase, per D-06): background/border now use `--color-terminal-panel`/`--color-terminal-border`, the back chevron uses the dedicated `--color-terminal-chevron` token, and the title gained an explicit `color: var(--color-terminal-text)` (it previously inherited `--color-text`, which is black on a dark header in a light Telegram theme — unreadable). Documented the intentional dark-header-over-light-body look on the 6 out-of-scope screens directly in the block comment.
- Appended a 12-rule, `terminal-scope`-scoped CSS section: flat dark panels for `.card-white`/`.channel-list`/`.dashboard-sub-list`/`.setup-checklist` (removes `.dashboard-sub-list`'s drop shadow via `box-shadow: none`), a unified 10px window radius, a flattened `.dashboard-hero` (gradient replaced with the flat panel fill, decorative radial glow killed via `display: none` on `::before`), dark hairlines on list rows, a dark avatar/photo placeholder, the compliance-banner stripe restored with the fixed chevron token, the full `.terminal-chrome` component (32px row, traffic-light dots reusing existing tag hues, monospaced truncating path label), the chrome-to-panel seam-join rule (source-order dependent on the flat-panel rule), a standalone-chip guard for the hidden subscribers list, and offer-oferta stripe continuity.
- Inserted the 17 `.terminal-chrome` blocks into `frontend/index.html` at the exact positions specified by the plan's placement contract — 15 in-scope screens, 2 rows on the Dashboard (revenue.ts + period.ts). Every ambiguous anchor (screens with more than one `.card-white`) was disambiguated by the `id` it wraps, never by position. Added an explanatory HTML comment above the first row (channel-list-section).
- Full test suite: 301/301 passing after every task, including the now-populated `test_no_decorative_file_path_label_matches_a_real_repo_path`.

## Task Commits

Each task was committed atomically:

1. **Task 1: Restyle the shared header bar to the terminal treatment on every screen** - `a705e99` (feat)
2. **Task 2: Build the flat dark panel and editor-chrome component rules** - `3714c24` (feat)
3. **Task 3: Insert the 17 editor-chrome rows with their file-path labels** - `b739dea` (feat)

**Plan metadata:** (this commit, pending) - `docs(06-02): complete plan`

## Files Created/Modified
- `frontend/styles.css` - `.miniapp-bar*` reskinned in place (unconditional D-06 edit); new Phase 6 Plan 02 section appended (12 rules: flat panels, unified radius, flattened hero, dark hairlines, dark photo placeholder, compliance stripe, `.terminal-chrome` + dots + path label, seam-join rule, standalone guard, offer stripe continuity)
- `frontend/index.html` - 17 `.terminal-chrome` blocks inserted as panel siblings across 15 `<section>`s; no `id` added or changed, no Cyrillic copy touched, `app.js` untouched

## Decisions Made
- Task 1's `.miniapp-bar*` edits modify existing rule bodies rather than appending scoped ones — this is the single sanctioned exception in the whole phase, required because D-06 mandates the header be dark unconditionally on every screen (in-scope and out-of-scope alike), which a `.terminal-scope`-scoped rule could not achieve on the 6 out-of-scope screens.
- Every one of the 17 chrome rows uses the identical single-line markup shape from the plan, varying only the `terminal-chrome__path` label text — no per-screen markup variation was introduced.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected a self-contradicting grep acceptance criterion in the plan itself (dot count)**
- **Found during:** Task 3 verification (`grep -c 'terminal-chrome__dot ' frontend/index.html` expected to report 51)
- **Issue:** `grep -c` counts *matching lines*, not occurrences. The plan's own "Chrome row markup shape" section mandates every chrome row be a single-line block (all 3 dots on one line), so `grep -c` can only ever report 17 (one line per row), never 51 (3 dots × 17 rows) — the criterion as literally written is internally inconsistent with the plan's own markup-shape mandate.
- **Fix:** Verified the actual dot count with `grep -o 'terminal-chrome__dot ' frontend/index.html | wc -l`, which correctly reports 51. The real invariant (51 dot spans exist) holds; only the literal `grep -c` incantation in the plan's acceptance criteria was unable to express it given the single-line markup constraint the same plan mandates.
- **Files modified:** None — verification-only, no code changed.
- **Verification:** `grep -o 'terminal-chrome__dot ' frontend/index.html | wc -l` → 51. Full suite still 301/301.
- **Committed in:** N/A (verification step only, no separate commit)

---

**Total deviations:** 1 auto-fixed (verification-method correction; no product code affected)
**Impact on plan:** None on shipped behavior — this was purely a mismatch between the plan's chosen shell command and its own markup-shape requirement. All 51 dots exist exactly as specified.

## Issues Encountered
None beyond the deviation above.

## User Setup Required
None — pure CSS/HTML edits, no external service configuration.

## Next Phase Readiness
- The flat dark panel system and `.terminal-chrome` component are fully in place for plan 06-03 (pulse-dot, status tags, build-id bump) to build on top of.
- **Pending live human verification** (not yet performed, no live Telegram client available in this environment):
  - Task 1's human-check: header dark/legible on one screen from each of the 5 groups (onboarding, Settings, Dashboard, offer, an out-of-scope screen), confirming the dark-header-over-light-body look on the out-of-scope screen is the accepted transitional look, not a defect.
  - Task 3's human-check: walking all 15 in-scope screens (17 chrome bars, 2 on the Dashboard) confirming each bar sits flush on its panel with a single hairline and no doubled seam or rounded-corner gap; confirming the standalone fully-rounded chip on an empty Все подписчики; confirming no chrome bar appears on the 3 panel-less screens (empty-channels, "Ждём токен", "Бот подключён").
- No blockers for plan 06-03 — the panel/chrome foundation is complete and test-locked (301/301, including the 165-id DOM contract).

---
*Phase: 06-mini-app*
*Completed: 2026-08-07*

## Self-Check: PASSED

- FOUND: frontend/styles.css
- FOUND: frontend/index.html
- FOUND: .planning/phases/06-mini-app/06-02-SUMMARY.md
- FOUND commit: a705e99
- FOUND commit: 3714c24
- FOUND commit: b739dea
