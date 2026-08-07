---
phase: 06-mini-app
plan: 03
subsystem: ui
tags: [css, html, mini-app, terminal-reskin, status-badge, pulse-animation, cache-busting, regression-tests]

# Dependency graph
requires:
  - phase: 06-mini-app
    plan: 01
    provides: terminal-scope marker on 19 sections, 13 --color-terminal-* tokens (incl. all four --color-terminal-tag-* hues and --color-terminal-accent), JetBrains Mono, dark grid canvas + mono/Inter typography split, 7-test regression module
  - phase: 06-mini-app
    plan: 02
    provides: flat dark panel rules, the .terminal-chrome component, 17 chrome rows across 15 in-scope screens
provides:
  - "frontend/styles.css .terminal-scope .status-badge CLI tag rules (shell, bracket pseudo-elements, four hue variants) -- base .status-badge pill untouched"
  - "frontend/styles.css @keyframes pulse-dot-glow + .pulse-dot rule + prefers-reduced-motion guard"
  - "frontend/styles.css .terminal-scope .card-white:has(...):focus accent border rule -- completes the reserved --color-terminal-accent list"
  - "frontend/index.html single .pulse-dot span as first child of .dashboard-hero__label-row"
  - "tests/test_frontend_terminal_theme.py extended to 14 tests (7 new), locking the chrome-row placement contract, pulse-dot exclusivity, reduced-motion compliance, the preserved out-of-scope pill, the reserved-accent budget, untouched shared base rules, and terminal-scope non-leakage"
  - "frontend/index.html build id bumped 20260804a -> 20260807a in all four coupled references"
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "currentColor + border: 1px solid for a per-variant hairline without four extra border declarations"
    - "rgba(...) channel-split hardcoding (with a comment naming the source token) when a scoped rule needs an alpha variant of a hex custom property"
    - "Sibling-first-child placement for a decorative element beside an app.js-managed text node, never nested inside it"
    - ":has(:is(...):focus) on the containing panel to fake a focus ring on inputs that declare border: none; outline: none"

key-files:
  modified:
    - frontend/styles.css
    - frontend/index.html
    - tests/test_frontend_terminal_theme.py

key-decisions:
  - "CLI tag type size dropped to 11px and text-transform to none (sentence case) to keep the widest in-scope value inside the existing 100px .dashboard-sub-row .status-badge width budget, matching 06-CONTEXT.md's own [Активен] steering example rather than the base rule's uppercase convention"
  - "Reserved --color-terminal-accent list closed at exactly two uses (pulse-dot background, focused-input border) and locked by a dedicated test -- .status-badge--success uses the separate --color-terminal-tag-success token (same hex value, different token), not the accent"
  - "test_terminal_scope_selectors_never_leak_to_out_of_scope_sections and test_reserved_accent_is_not_over_applied implemented via a lightweight comment-stripping selector/body splitter (not a full CSS parser) since this file's only nesting is the reduced-motion @media guards"

patterns-established:
  - "CSS regression tests that parse selector/body pairs from the raw stylesheet text (comments stripped, @media wrappers dropped) to assert containment/leakage invariants without hand-picking every offending pattern"

requirements-completed: [D-04, D-05]

coverage:
  - id: D1
    description: "Status values render as bracketed monospace CLI tags on in-scope screens; the three out-of-scope screens (cabinet, subscription, payment/status) keep the original rounded pastel pill, enforced by unchanged base .status-badge/.status-badge--* rules"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_status_badge_pill_preserved_outside_terminal_scope"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_terminal_scope_selectors_never_leak_to_out_of_scope_sections"
        status: pass
    human_judgment: false
  - id: D2
    description: "Exactly one pulsing green dot marks Dashboard revenue (sibling of #dashboard-revenue-value, never a child), no other metric has one, and it goes static under prefers-reduced-motion"
    requirement: "D-04"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_pulse_dot_is_dashboard_revenue_only"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_pulse_animation_respects_reduced_motion"
        status: pass
    human_judgment: false
  - id: D3
    description: "The reserved --color-terminal-accent token is applied to exactly its two sanctioned uses (pulse dot, focused-input border) and no more"
    requirement: "D-04"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_reserved_accent_is_not_over_applied"
        status: pass
    human_judgment: false
  - id: D4
    description: "17 .terminal-chrome rows match the placement contract's exact path-label multiset and are all aria-hidden with no interactive attributes"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_terminal_chrome_rows_match_the_placement_contract"
        status: pass
    human_judgment: false
  - id: D5
    description: "Shared base rules (.card-white, .channel-list, .setup-checklist, .dashboard-sub-list, base .status-badge) are byte-identical to their pre-phase form across the whole phase; frontend/app.js has zero diff"
    verification:
      - kind: unit
        ref: "tests/test_frontend_terminal_theme.py#test_shared_base_rules_untouched_by_the_reskin"
        status: pass
      - kind: other
        ref: "git diff --stat 339f921^..HEAD -- frontend/app.js (empty output)"
        status: pass
    human_judgment: false
  - id: D6
    description: "A redeploy serves fresh CSS/JS to Telegram's in-app WebView -- build id bumped in all four coupled references"
    requirement: "D-04"
    verification:
      - kind: unit
        ref: "grep -c 20260807a frontend/index.html == 4; grep -c 20260804a == 0"
        status: pass
      - kind: unit
        ref: "tests/test_frontend_header_boot.py#test_build_id_consistent_across_all_four_references"
        status: pass
    human_judgment: false
  - id: D7
    description: "Visual/live-client verification of the CLI tags, pulse animation, focused-input border, and a real deploy reaching a device"
    verification: []
    human_judgment: true
    rationale: "Bracket rendering, glow timing, focus-ring appearance, and on-device build-marker confirmation cannot be verified from this environment -- no live Telegram client available. Task 1/2/3's <human-check> blocks specify the exact walkthrough (Dashboard status tags + bot-admin badge, cabinet/subscription pill unchanged, pulse on revenue only, Reduce Motion static check, focus border on all three input types, on-device build marker after redeploy, full 19-in-scope/6-out-of-scope screen walk, one completed price-change flow) -- none of this has been performed live yet."

duration: 20min
completed: 2026-08-07
status: complete
---

# Phase 06 Plan 03: CLI Status Tags, Pulse Indicator & Build Bump Summary

**Restyled status values as bracketed 11px monospace CLI tags on in-scope screens only, added the single pulsing-green revenue indicator with a reduced-motion guard and the focused-input accent border, extended the regression module to 14 tests, and bumped the cache-busting build id to 20260807a — zero changes to `app.js`.**

## Performance

- **Duration:** ~20 min
- **Completed:** 2026-08-07
- **Tasks:** 3
- **Files modified:** 3 (frontend/styles.css, frontend/index.html, tests/test_frontend_terminal_theme.py)

## Accomplishments
- Appended `.terminal-scope .status-badge` CLI tag rules to `frontend/styles.css`: a transparent, `currentColor`-bordered, 4px-radius shell at 11px sentence-case type (dropped from the base 13px uppercase to stay inside `.dashboard-sub-row .status-badge`'s existing 100px width budget), bracket `::before`/`::after` pseudo-elements at 70% opacity, and four hue variants (`success`/`warning`/`neutral`/`destructive`) each pairing a `--color-terminal-tag-*` token with a hardcoded 12%-alpha rgba tint. The base `.status-badge` rule and its four `--color-badge-*` variants are untouched, so the subscriber cabinet, payment-instructions and subscription screens keep the original rounded pastel pill.
- Inserted exactly one `<span class="pulse-dot" aria-hidden="true">` as the first child of `.dashboard-hero__label-row` in `frontend/index.html` — a sibling of `#dashboard-revenue-value`, never nested inside it (which `app.js` rewrites on every render). Added `@keyframes pulse-dot-glow` (an expanding, fading `box-shadow` ring) and the `.pulse-dot` rule to `frontend/styles.css`, mirroring the existing `screen-enter` three-part shape (keyframes / applying rule / `prefers-reduced-motion` guard).
- Added `.terminal-scope .card-white:has(:is(.text-input, .about-textarea, .price-input):focus) { border-color: var(--color-terminal-accent); }`, closing the reserved-accent list at exactly two uses (pulse dot + focused input) — `.text-input`/`.about-textarea`/`.price-input` all declare `border: none; outline: none`, so the focus affordance has to live on the containing panel.
- Extended `tests/test_frontend_terminal_theme.py` from 7 to 14 tests: chrome-row placement contract (17 rows, 51 dots, exact path-label multiset, `aria-hidden` with no interactive attributes), pulse-dot exclusivity to Dashboard revenue, reduced-motion compliance, the preserved out-of-scope `.status-badge` pill, the reserved-accent budget (exactly 2 occurrences, both inside `.pulse-dot`/`:focus` rules), untouched shared base rules (`.card-white`/`.channel-list`/`.setup-checklist`/`.dashboard-sub-list`), and `terminal-scope` never combined with any of the six out-of-scope section ids.
- Bumped all four coupled build-id references in `frontend/index.html` (meta `app-build`, `styles.css?v=`, `app.js?v=`, `#build-marker` text) from `20260804a` to `20260807a` in one pass.
- Full test suite: 308/308 passing after every task (301 at plan start + 7 new).

## Task Commits

Each task was committed atomically:

1. **Task 1: Restyle status values as bracketed CLI tags on in-scope screens only** - `7062dc2` (feat)
2. **Task 2: Add the Dashboard revenue pulse indicator and the focused-input accent border** - `8ea31d4` (feat)
3. **Task 3: Lock the finished reskin with regression assertions and bump the cache-busting build id** - `3d47718` (test)

**Plan metadata:** (this commit, pending) - `docs(06-03): complete plan`

## Files Created/Modified
- `frontend/styles.css` - Appended CLI tag rules (shell, brackets, 4 hues), pulse-dot component (`@keyframes pulse-dot-glow`, `.pulse-dot`, reduced-motion guard), and the focused-input accent border rule; zero edits to any pre-existing rule
- `frontend/index.html` - Single `.pulse-dot` span inserted as first child of `.dashboard-hero__label-row`; build id bumped in all four coupled places
- `tests/test_frontend_terminal_theme.py` - Extended from 7 to 14 tests, adding a `_css_selector_body_pairs()` helper and the seven new regression assertions this plan specified

## Decisions Made
- CLI tag size dropped to 11px with `text-transform: none` (sentence case) rather than keeping the base rule's 13px/uppercase — required to stay inside `.dashboard-sub-row .status-badge`'s existing 100px min-width budget, and matches `06-CONTEXT.md`'s own `[Активен]` steering example (uppercase is an Inter-era pill convention, not how CLI output reads).
- `.status-badge--success`'s green comes from the separate `--color-terminal-tag-success` token (same `#30D158` hex as `--color-terminal-accent`, different token name), not from the reserved accent token itself — keeps the "exactly two accent uses" invariant literally true and testable.
- Implemented the two file-wide leakage/budget tests (`test_reserved_accent_is_not_over_applied`, `test_terminal_scope_selectors_never_leak_to_out_of_scope_sections`) via a small comment-stripping selector/body splitter rather than hand-picking every possible offending literal pattern — this file's only CSS nesting is the two `prefers-reduced-motion` `@media` guards, so a full CSS parser wasn't warranted.

## Deviations from Plan

### Auto-fixed Issues

None — plan executed exactly as written. All acceptance-criteria greps (7 for `.status-badge` CLI tag rules, 4 for the pulse-dot/reduced-motion/accent budget, 14-test count, build-id bump) were verified to match the plan's stated expectations without needing a correction, unlike plans 06-01 and 06-02, which each found one self-contradicting grep instruction in the plan text itself.

---

**Total deviations:** 0
**Impact on plan:** None — no scope creep, no corrections needed.

## Issues Encountered
None.

## User Setup Required
None — pure CSS/HTML/test edits, no external service configuration. A Railway redeploy is required to serve the bumped build id to Telegram's in-app WebView, but that is a deployment action for the user/operator to trigger, not a code-level setup step.

## Next Phase Readiness
- Phase 06 (mini-app dark terminal reskin) is now feature-complete across all three plans: token/canvas foundation (06-01), editor-chrome panels and dark header (06-02), and CLI status tags plus the pulse indicator (06-03). `frontend/app.js` has zero diff across the entire phase, confirmed by `git diff --stat 339f921^..HEAD -- frontend/app.js` producing no output.
- **Pending live human verification** (not yet performed, no live Telegram client available in this environment) — this is coverage item D7 above (`human_judgment: true`) and covers all three plans' outstanding `<human-check>` items:
  - Plan 06-01: dark grid canvas subtlety, mono/Inter typography split incl. Cyrillic glyph rendering, out-of-scope screens staying light, no flicker on a live Telegram theme toggle.
  - Plan 06-02: header dark/legible across all 5 screen groups, chrome bars flush on their panels with no doubled hairline, the standalone chip on an empty "Все подписчики", no chrome bar on the 3 panel-less screens.
  - Plan 06-03: bracketed CLI tags on Dashboard + the bot-admin step read correctly (brackets, hairline, tint, no name-wrapping), cabinet/subscription pills unchanged, the pulse dot animates on revenue only and goes fully static under Reduce Motion, the green focus border appears on the About textarea / ИНН field / price field, the on-screen build marker reads `20260807a` after redeploy, and one completed price-change flow works end to end.
- No blockers. Next step is deploying to Railway, confirming the build marker via curl or the on-screen marker, and walking the full human-check list above on a real device.

---
*Phase: 06-mini-app*
*Completed: 2026-08-07*

## Self-Check: PASSED

- FOUND: frontend/styles.css
- FOUND: frontend/index.html
- FOUND: tests/test_frontend_terminal_theme.py
- FOUND: .planning/phases/06-mini-app/06-03-SUMMARY.md
- FOUND commit: 7062dc2
- FOUND commit: 8ea31d4
- FOUND commit: 3d47718
