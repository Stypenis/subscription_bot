---
phase: 06-mini-app
plan: 01
subsystem: ui
tags: [css, html, mini-app, terminal-reskin, jetbrains-mono, design-tokens, regression-tests]

# Dependency graph
requires:
  - phase: 04-blogger-operations-platform-billing
    provides: Dashboard hero/stat-pill markup this plan's tokens/scoping build on
  - phase: 01-blogger-onboarding-subscription-page
    provides: base --color-*/--font-family design tokens and the runtime-synced applyTelegramTheme() contract
provides:
  - "tests/test_frontend_terminal_theme.py — 7-test static regression module locking app.js's 165 getElementById ids, 8 classList literals, 3 querySelector selectors, terminal-scope scoping, and the 5 runtime-synced tokens"
  - "terminal-scope marker class on exactly the 19 in-scope <section> elements"
  - "12 --color-terminal-* tokens + --font-family-mono in :root, additive alongside the 5 runtime-synced tokens"
  - "JetBrains Mono webfont loading (400/600, Cyrillic-covered)"
  - "Dark grid canvas (html:has(.terminal-scope:not(.hidden))) + mono/Inter typography split, primary/secondary text color, placeholders, navigational blue, press-feedback tint, and a mono-width guard, all scoped by terminal-scope"
affects: [06-mini-app plan 02, 06-mini-app plan 03]

# Tech tracking
tech-stack:
  added: ["JetBrains Mono (Google Fonts @import, weights 400/600)"]
  patterns:
    - "terminal-scope marker class for selector-level dark-reskin scoping (chosen over a repeated 19-id :is() list)"
    - "Token-addition-not-replacement: new --color-terminal-* tokens added alongside, never replacing, the 5 tokens applyTelegramTheme() rewrites live"
    - "html:has(.terminal-scope:not(.hidden)) as the single page-canvas switch, not a per-screen rule"

key-files:
  created:
    - tests/test_frontend_terminal_theme.py
  modified:
    - frontend/index.html
    - frontend/styles.css

key-decisions:
  - "terminal-scope literal confirmed collision-free with app.js's classList/getElementById/querySelector call sites before use"
  - "--color-terminal-chevron (#0A84FF) introduced as a dedicated fixed token for the back chevron, since it may take neither the reserved green accent nor the runtime-synced --color-accent (06-01-PLAN.md's resolution of a UI-SPEC internal contradiction)"
  - "body { background: transparent } added so html alone owns the full-viewport canvas — a no-op until Task 3's :has() rule made it load-bearing"

patterns-established:
  - "Static regression test module mirroring tests/test_frontend_header_boot.py: sync, fixture-free, no app.* import, guards a purely-visual reskin against severing app.js's DOM contract"

requirements-completed: [D-01, D-02, D-07, D-08]

coverage:
  - id: D1
    description: "Regression harness locks app.js's 165-id/8-class/3-selector DOM contract before any markup edit"
    requirement: "D-07"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_every_app_js_element_id_exists_in_index_html"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_app_js_classlist_literals_still_styled_or_structural"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_app_js_query_selectors_still_present_in_markup"
        status: pass
    human_judgment: false
  - id: D2
    description: "terminal-scope marks exactly the 19 in-scope sections, none of the 6 out-of-scope sections or the nested setup-checklist"
    requirement: "D-08"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_terminal_scope_marks_exactly_the_in_scope_sections"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_all_sections_still_start_hidden"
        status: pass
    human_judgment: false
  - id: D3
    description: "12 --color-terminal-* tokens + --font-family-mono added alongside (never replacing) the 5 runtime-synced tokens; JetBrains Mono loads with Cyrillic coverage"
    requirement: "D-07"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_runtime_synced_tokens_are_not_repainted_dark"
        status: pass
    human_judgment: false
  - id: D4
    description: "Dark grid canvas + mono/Inter typography split render correctly on real in-scope screens in a live Telegram client, out-of-scope screens stay light, palette survives a live theme toggle"
    verification: []
    human_judgment: true
    rationale: "Visual/live-client rendering (Cyrillic glyph rendering, grid subtlety, theme-toggle flicker) cannot be verified from this environment — plan's Task 3 <human-check> block requires a real Telegram client walkthrough, not yet performed"

duration: 25min
completed: 2026-08-07
status: complete
---

# Phase 06 Plan 01: Dark Terminal Reskin Foundation Summary

**Locked app.js's 165-id DOM contract with a 7-test regression harness, then added the terminal-scope marker on exactly 19 in-scope sections, 12 fixed `--color-terminal-*` tokens + JetBrains Mono, and the dark grid canvas with a mono/Inter typography split — zero changes to `app.js`.**

## Performance

- **Duration:** ~25 min
- **Completed:** 2026-08-07
- **Tasks:** 3
- **Files modified:** 3 (1 created, 2 modified)

## Accomplishments
- Created `tests/test_frontend_terminal_theme.py`, a sync/fixture-free static regression module (mirrors `tests/test_frontend_header_boot.py`) that locks all 165 `app.js` `getElementById` ids, its 8 `classList` literals, its 3 `querySelector` selectors, the `terminal-scope` scoping contract, and the 5 runtime-synced design tokens `applyTelegramTheme()` depends on.
- Verified the scoping test fails RED (non-zero exit, all 19 offending ids named in the assertion message) before any markup change, per the plan's TDD-style gate discipline.
- Added `terminal-scope` to exactly the 19 in-scope `<section>` elements in `frontend/index.html` (Onboarding 6, Settings 9, Dashboard 2, Subscriber offer 2); left the 6 out-of-scope sections and the nested `setup-checklist` untouched. Zero `id`, order, or text-content changes.
- Added a second Google Fonts `@import` for JetBrains Mono (400/600), 12 new `--color-terminal-*` custom properties plus `--font-family-mono` in `:root` (additive, alongside the 5 runtime-synced tokens), and a `body { background: transparent }` rule so `html` alone owns the full-viewport canvas.
- Appended an 11-rule, `terminal-scope`-scoped CSS section painting the dark grid canvas (`html:has(.terminal-scope:not(.hidden))`), the mono Label/Display typography split, primary/secondary text colors, placeholder colors, navigational-blue links (via the dedicated `--color-terminal-chevron` token), press-feedback/selection tints, and a mono-width guard on `.dashboard-hero__label` — with zero edits to any pre-existing rule.
- Full test suite: 301/301 passing throughout (started at 300, +1 net after the new module's tests were folded in — the module itself contributes 7 tests, one of which was deliberately RED at the Task 1 checkpoint).

## Task Commits

Each task was committed atomically:

1. **Task 1: Lock the app.js DOM contract and token architecture with a static regression module** - `339f921` (test)
2. **Task 2: Add the terminal-scope marker, the JetBrains Mono webfont, and the 13 terminal design tokens** - `c031a9a` (feat)
3. **Task 3: Paint the dark grid canvas and apply the mono/Inter typography split on in-scope screens** - `d1787a0` (feat)

**Plan metadata:** (this commit, pending) - `docs(06-01): complete plan`

## Files Created/Modified
- `tests/test_frontend_terminal_theme.py` - New 7-test static regression module; standing guard for the whole Phase 6 reskin against a severed `app.js` DOM reference
- `frontend/index.html` - `terminal-scope` class added to exactly 19 `<section>` elements; no other change
- `frontend/styles.css` - Second `@import` (JetBrains Mono), 12 `--color-terminal-*` tokens + `--font-family-mono`, `body { background: transparent }`, and an 11-rule appended Phase 6 CSS section

## Decisions Made
- `--color-terminal-bg`/`--color-terminal-panel` copy `--color-dashboard-hero-gradient-start/-end`'s literal hex values rather than referencing those variables, keeping the two concerns independently renameable later (per `06-PATTERNS.md`).
- `--color-terminal-chevron: #0A84FF` introduced as a dedicated fixed token for the `.miniapp-bar` back chevron, resolving the UI-SPEC's internal contradiction (chevron can take neither the reserved green accent nor the runtime-synced `--color-accent`) — documented in the plan and reused verbatim here.
- No existing rule in `styles.css` was modified; all Phase 6 styling is additive and scoped by `terminal-scope`, confirmed via `git diff` showing pre-existing lines untouched (aside from the two additive insertions called out in Task 2/3 acceptance criteria).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Corrected a factually-incorrect assertion in the plan's own test-authoring instructions**
- **Found during:** Task 1 (writing `test_app_js_query_selectors_still_present_in_markup`)
- **Issue:** The plan instructed asserting the literal `class="channel-row` occurs in `frontend/index.html`. It does not — `app.js` creates channel-row `<li>` elements entirely dynamically (`li.className = "channel-row"`, app.js line ~819) and the literal never appears in static markup. A test written exactly as specified would fail permanently against the unmodified, correct codebase.
- **Fix:** Replaced the assertion with a check that `.channel-row` is still a styled selector in `frontend/styles.css` — the meaningful invariant `app.js`'s dynamic-creation pattern actually depends on.
- **Files modified:** `tests/test_frontend_terminal_theme.py`
- **Verification:** All 6 non-deselected Task 1 tests pass; full suite 301/301.
- **Committed in:** `339f921` (Task 1 commit)

**2. [Rule 1 - Bug] Fixed a self-inflicted double-count in Task 3's own grep acceptance criterion**
- **Found during:** Task 3 (verifying `grep -c "html:has(.terminal-scope:not(.hidden))" frontend/styles.css` reports exactly 1)
- **Issue:** Task 2's canvas-ownership comment (added earlier in this same plan) quoted the exact selector string `html:has(.terminal-scope:not(.hidden))` in prose, so once Task 3 added the real rule, the grep counted 2 occurrences instead of the required 1.
- **Fix:** Paraphrased the Task 2 comment to describe the mechanism ("the html-level dark-canvas :has() switch") instead of quoting the selector literally.
- **Files modified:** `frontend/styles.css`
- **Verification:** `grep -c` now reports exactly 1; full suite still 301/301.
- **Committed in:** `d1787a0` (Task 3 commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 — bugs in the plan's own literal instructions, not in the shipped product code)
**Impact on plan:** Both fixes were necessary for the plan's own verification gates to be meaningful and pass. No scope creep — no product behavior changed beyond what the plan specified.

## Issues Encountered
- The plan's Task 1 acceptance criteria claims the deselected test run "succeeds with `DATABASE_URL` pointing at a non-existent database." This does not hold in this repo: `tests/conftest.py` has a session-scoped `autouse=True` `pytest_asyncio` fixture (`_prepare_schema`) that always attempts a real Postgres connection regardless of which test file is collected, including for the pre-existing precedent file `tests/test_frontend_header_boot.py` (confirmed identically fails with a fake `DATABASE_URL`). This is pre-existing repo behavior, not something this plan introduced or could fix within its own scope (touching `conftest.py` is out of scope for a purely-visual reskin plan). All verification in this plan was instead run against the real local dev database, where the module runs in ~0.1s and needs no fixtures of its own.

## User Setup Required
None - no external service configuration required. The JetBrains Mono `@import` is a client-side subresource load (same trust pattern as the existing Inter `@import`), not a server-side dependency.

## Next Phase Readiness
- The `terminal-scope` marker, all 13 new tokens, and the dark grid canvas + typography split are in place for plan 06-02 (editor-chrome panels) and 06-03 (pulse-dot, status tags, build-id bump) to build directly on top of.
- **Pending live human verification** (not yet performed, no live Telegram client available in this environment): open the Mini App and step through the 19 in-scope screens plus a payment/status/cabinet/subscription/support screen per Task 3's `<human-check>` block — confirm the dark grid reads as subtle (not a visible ruler), the mono/Inter split is correct including Cyrillic glyph rendering, out-of-scope screens stay light, and toggling the Telegram client's theme while a Dashboard screen is open does not flicker or revert the dark background. This is coverage item D4 above (`human_judgment: true`).
- No blockers for plans 06-02/06-03 — the token/scope foundation is complete and test-locked.

---
*Phase: 06-mini-app*
*Completed: 2026-08-07*

## Self-Check: PASSED

- FOUND: tests/test_frontend_terminal_theme.py
- FOUND: frontend/index.html
- FOUND: frontend/styles.css
- FOUND: .planning/phases/06-mini-app/06-01-SUMMARY.md
- FOUND commit: 339f921
- FOUND commit: c031a9a
- FOUND commit: d1787a0
