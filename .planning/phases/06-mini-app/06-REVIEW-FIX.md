---
phase: 06-mini-app
fixed_at: 2026-08-07T07:11:51Z
review_path: .planning/phases/06-mini-app/06-REVIEW.md
iteration: 1
findings_in_scope: 2
fixed: 2
skipped: 0
status: all_fixed
---

# Phase 06: Code Review Fix Report

**Fixed at:** 2026-08-07T07:11:51Z
**Source review:** .planning/phases/06-mini-app/06-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 2 (critical_warning scope — IN-01, IN-02 excluded per scope)
- Fixed: 2
- Skipped: 0

## Fixed Issues

### CR-01: `.compliance-banner` text is repainted white for the dark reskin, but its background is never darkened — white-on-white in Telegram's default light theme

**Files modified:** `frontend/styles.css`
**Commit:** `9168bf6`
**Applied fix:** Added `.compliance-banner` to Plan 06-02 Rule 1's dark-panel
`:is()` selector list (`.terminal-scope :is(.card-white, .channel-list,
.dashboard-sub-list, .setup-checklist, .compliance-banner)`), so its
background now flattens to the fixed `var(--color-terminal-panel)` under
`.terminal-scope`, matching the text-color repaints Rules 5/6 already apply
to its children. Confirmed all 4 live instances
(`#compliance-banner`, `#channel-admin-banner`, `#recipient-name-hint`,
`#settings-recipient-name-hint`) carry the `.compliance-banner` class (no
separate id-based rules needed). Rule 6's existing border-left restoration
(fixed `--color-terminal-chevron`) still applies after Rule 1, unchanged.
Ran the full test suite (`tests/test_frontend_terminal_theme.py` — 14/14,
and the full suite — 308/308) after the fix: all pass, no regressions.

### WR-01: `#offer-oferta-block`'s accent styling still used the runtime-synced `--color-accent` on the newly-fixed dark panel, contradicting the project's own `--color-terminal-chevron` convention

**Files modified:** `frontend/styles.css`
**Commit:** `e3b257a`
**Applied fix:** Rather than editing the pre-existing shared base rules at
`#offer-oferta-block .card-white` (line 1112-1114) and `#offer-oferta-block
.label-icon` (line 1136-1138) in place — which would violate this
codebase's own "shared base rules stay untouched, every dark repaint is an
additive `.terminal-scope`-scoped override" convention (locked by
`test_shared_base_rules_untouched_by_the_reskin`) — added two new scoped
override rules following the exact pattern already used for
`.compliance-banner` (Rule 6) and the Rule 8 text list:
`.terminal-scope #offer-oferta-block .card-white { border-left-color:
var(--color-terminal-chevron); }` and `.terminal-scope #offer-oferta-block
.label-icon { color: var(--color-terminal-chevron); }` (both specificity
(1,2,0), beating the base rules' (1,1,0) regardless of source order).
Also swapped the third cited occurrence, Rule 12's chrome-row
`border-left: 3px solid var(--color-accent)` (offer oferta stripe
continuity), to `var(--color-terminal-chevron)` to match. Confirmed
`#offer-section` always carries `.terminal-scope` statically in
`index.html` (it is not conditionally light-themed), so the new scoped
rules apply unconditionally wherever the base rules match — no visual
behavior change beyond fixing the runtime-sync trap. Ran the full test
suite after the fix: 308/308 pass, no regressions.

## Skipped Issues

None — both in-scope findings were fixed.

_Note: IN-01 (Google Fonts external dependency) and IN-02 (dead
`.status-body` selector) were intentionally not touched — out of
`fix_scope=critical_warning`._

---

_Fixed: 2026-08-07T07:11:51Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
