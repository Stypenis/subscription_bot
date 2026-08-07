---
phase: 06-mini-app
reviewed: 2026-08-07T00:00:00Z
depth: standard
files_reviewed: 3
files_reviewed_list:
  - frontend/index.html
  - frontend/styles.css
  - tests/test_frontend_terminal_theme.py
findings:
  critical: 1
  warning: 1
  info: 2
  total: 4
status: issues_found
---

# Phase 06: Code Review Report

**Reviewed:** 2026-08-07T00:00:00Z
**Depth:** standard
**Files Reviewed:** 3
**Status:** issues_found

## Summary

Reviewed the dark terminal/code-editor reskin added across Phase 6's three
plans (06-01 grid canvas + typography split, 06-02 flat panels + chrome
rows, 06-03 CLI status tags + pulse indicator). `frontend/app.js` is
out of scope per `06-CONTEXT.md` and was not reviewed; confirmed via `git
diff --stat` across the phase's six commits that it was never touched.

The reskin is unusually well-disciplined: every rule is additive and
scoped by the `.terminal-scope` marker class, the shared/light-theme base
rules are provably untouched (locked by
`test_shared_base_rules_untouched_by_the_reskin`), the five
`applyTelegramTheme()`-synced tokens are protected from being repainted
dark (`test_runtime_synced_tokens_are_not_repainted_dark`), and the
regression suite locks the exact 165/8/3 `app.js` DOM contract this task
was asked to protect. All 14 tests in `test_frontend_terminal_theme.py`
pass.

One real visual regression was found: `.compliance-banner` (4 instances,
all inside in-scope sections) has its text repainted white for the dark
theme but its *background* was never added to the "flatten to dark panel"
rule, so in Telegram's default light theme the banner renders white text
on a white card — the exact class of bug this review was asked to watch
for ("accidental breakage" from a rule the reskin forgot to reach). A
second, lower-severity issue reuses a runtime-synced accent token in a
place the codebase's own established convention says not to. No
XSS-relevant issues found in the new markup (all `terminal-chrome__path`
labels are static, non-interpolated strings that `app.js` never writes
into), and the decorative dots/chrome rows are correctly `aria-hidden`
with no interactive affordance, matching the task's accessibility ask.

## Critical Issues

### CR-01: `.compliance-banner` text is repainted white for the dark reskin, but its background is never darkened — white-on-white in Telegram's default light theme

**File:** `frontend/styles.css:814-821` (base rule), `:1770-1798` (Rules 5/6
that repaint the text), `:1915-1917` (the one terminal-scope override that
*does* exist for this class)

**Issue:** The base rule:

```css
.compliance-banner {
  background: var(--color-card);   /* runtime-synced, e.g. white in light Telegram theme */
  border-radius: 10px;
  padding: var(--space-md);
  margin-bottom: var(--space-md);
  cursor: pointer;
  border-left: 3px solid var(--color-accent);
}
```

is never included in Plan 06-02's "flatten to dark panel" rule, which
lists exactly `.card-white, .channel-list, .dashboard-sub-list,
.setup-checklist`:

```css
.terminal-scope :is(.card-white, .channel-list, .dashboard-sub-list, .setup-checklist) {
  background: var(--color-terminal-panel);
  border: 1px solid var(--color-terminal-border);
  box-shadow: none;
}
```

`.compliance-banner` is not combined with `.card-white` anywhere in
`index.html` (verified — its three real instances carry only
`compliance-banner[ hidden| --hint| channel-admin-banner]`), so its
background stays `var(--color-card)` inside terminal-scope screens too.

Meanwhile, Plan 06-01's Rule 5/6 text-color passes *do* include this
class's children:

```css
.terminal-scope :is( ... .compliance-banner__label ... ) { color: var(--color-terminal-text); }        /* white */
.terminal-scope :is( ... .compliance-banner__body ...  ) { color: var(--color-terminal-text-secondary); } /* white @ 50% */
```

The author clearly *knew* `.compliance-banner` needed a terminal-scope
touch — Rule 6 of Plan 06-02 restores its `border-left` after Rule 1's
shorthand would have reset it, with a comment saying exactly that
("Rule 1's `border` shorthand resets `.compliance-banner`'s border-left;
restore it here") — but Rule 1 never actually reaches `.compliance-banner`
in the first place, and no rule sets its background. The net effect: in
Telegram's default **light** theme, `--color-card` stays white/near-white,
and all four live instances of this component render (near-)white text on
a (near-)white card, inside three in-scope sections:

- `#compliance-banner` ("Приём оплат не подключён") — `settings-section`
- `#channel-admin-banner` ("Бот больше не администратор канала") — `settings-section`
- `#recipient-name-hint` ("Без ФИО чеки о переводе проверяются вручную…") — `compliance-section`
- `#settings-recipient-name-hint` (same copy) — `settings-compliance-section`

These aren't decorative — they carry compliance/status-critical copy
(COMP-01, D-06/D-09's self-attestation flow, the "bot lost admin" warning).
This wouldn't be caught by testing exclusively against a Telegram client
set to dark theme, since a dark `--color-card` would accidentally mask the
bug — which is likely how it shipped.

**Fix:** Add `.compliance-banner` to Plan 06-02 Rule 1's dark-panel `:is()`
list (or give it its own `.terminal-scope .compliance-banner { background:
var(--color-terminal-panel); border: 1px solid var(--color-terminal-border);
}` rule mirroring it), placed so Rule 6's existing border-left restoration
still applies afterward. Recommend also adding a regression test in
`tests/test_frontend_terminal_theme.py` (this module doesn't currently
check that a class whose *text* is repainted also has its *background*
repainted — this bug would slip past every existing test) — e.g. assert
that every selector appearing in Rule 5/6's `:is()` text lists is either a
direct section child or nested under an ancestor selector that also
appears in the dark-panel background `:is()` list.

## Warnings

### WR-01: `#offer-oferta-block`'s accent styling still uses the runtime-synced `--color-accent` on the newly-fixed dark panel, contradicting the project's own `--color-terminal-chevron` convention

**File:** `frontend/styles.css:1112-1114`, `:1136-1138` (pre-existing,
now exposed by this phase), `:2001-2007` (new this phase)

**Issue:** The codebase explicitly documents, at the definition of
`--color-terminal-chevron` (`styles.css:88-93`), that `--color-accent`
must not be used on a fixed dark surface because
`applyTelegramTheme()` can rewrite it "to something arbitrarily dark" from
live `tg.themeParams` — and Plan 06-01 Rule 8 correctly migrates most
accent-blue text (`.secondary-link`, `.add-admin-row`,
`.offer-fulltext-link`, `.link-row__value`, `.month-switcher__nav`) to the
fixed `--color-terminal-chevron` for exactly this reason. Plan 06-02 Rule
6 does the same for `.compliance-banner`'s border-left, with a comment
calling out the swap explicitly ("using the fixed chevron blue rather than
the runtime-synced `--color-accent`").

`#offer-oferta-block` was missed. Its `.card-white` border-left and
`.label-icon` glyph both still use `var(--color-accent)` verbatim (lines
1112-1114, 1136-1138) — harmless before this phase, since `.card-white`'s
background was itself runtime-synced and moved together with the accent;
now that Plan 06-02 Rule 1 flattens `.card-white`'s background to the
*fixed* `--color-terminal-panel`, the accent-blue border/glyph is the only
piece left tracking the live theme, so it can be silently rewritten dark
against a background that no longer moves with it. Plan 06-03's new Rule
12 then *propagates* the same unfixed token to the chrome row for
"continuity" with the (already-latent-buggy) card:

```css
.terminal-scope #offer-oferta-block .terminal-chrome {
  border-left: 3px solid var(--color-accent);
}
```

Worst case is a barely-visible or invisible 3px accent stripe/glyph on the
Offer screen's "Оферта" card and its chrome row — lower severity than
CR-01 since it's decorative, not primary text, but it's the same
underlying mistake the codebase went out of its way to prevent elsewhere,
reintroduced in a place that should have been swept during the Rule 1
flatten pass.

**Fix:** Swap all three occurrences (`:1113`, `:1137`, `:2006`) to
`var(--color-terminal-chevron)` under `.terminal-scope`, matching the
pattern already used for `.compliance-banner` and the Rule 8 text list.

## Info

### IN-01: New Google Fonts `@import` for JetBrains Mono adds an external network dependency, with no self-hosted fallback

**File:** `frontend/styles.css:3`

**Issue:** `@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&display=swap');`
is new this phase (the pre-existing Inter import on line 2 predates Phase
6). If `fonts.googleapis.com` is unreachable — a real possibility for this
project's stated audience (RF-based bloggers, per this repo's
`.claude/CLAUDE.md` jurisdiction constraint; Google's font CDN has a
documented history of intermittent unreliability from Russian networks —
the mono-styled Label/Display text (`.screen__label`, `.status-badge`,
`.dashboard-hero__figure`, the price input, etc.) silently falls back to
the generic `monospace` in the declared stack
(`'JetBrains Mono', 'SFMono-Regular', Consolas, monospace`). Not a
functional break (`display: swap` avoids FOIT, and the fallback stack is
present) — purely a "the terminal aesthetic degrades on some networks"
note, worth being aware of rather than a required fix.

### IN-02: `.status-body` is listed in the terminal-scope primary-text rule but is currently unreachable — dead selector

**File:** `frontend/styles.css:1759-1780` (Rule 5's `:is()` list)

**Issue:** `.status-body` appears in Plan 06-01 Rule 5's white-text
selector list, but the only two elements carrying that class
(`#status-body` in `#status-section`, `#subscription-body` in
`#subscription-section`) sit in sections the phase's own contract locks as
permanently out of `terminal-scope`
(`OUT_OF_SCOPE_SECTION_IDS` in the test module). The selector can never
currently match anything. Harmless (no visual effect, no test failure),
but worth pruning or annotating — as written it reads like `.status-body`
renders dark somewhere, which could mislead whoever edits this list next
into thinking a change here affects `#status-section`.

---

_Reviewed: 2026-08-07T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
