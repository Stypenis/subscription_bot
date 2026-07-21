---
quick_id: 260721-klp
status: complete
subsystem: subscriber-facing Mini App (payment screen)
tags: [frontend, subscriber-payment, css-spacing, dark-theme-verified]
dependency-graph:
  requires: [".channel-list/.link-card/.cta-button/.instruction-list shared base rules (byte-for-byte unchanged)"]
  provides: ["#payment-content scoped spacing rules (Сумма↔link-card gap, tightened instructions→CTA gap)"]
  affects: ["#payment-content markup (Payment screen only, also reused verbatim by blogger's Мой профиль previewMode)", "styles.css (new additive scoped rules, no edits to shared selectors)"]
tech-stack:
  added: []
  patterns: ["Scoped #payment-content selector overrides layered over retained shared classes, same pattern as 260721-2mc's #offer-section spacing rule"]
key-files:
  created: []
  modified:
    - frontend/styles.css
    - frontend/index.html
decisions:
  - "Used the plan's exact starting values (margin-top: var(--space-sm) on #payment-link-card, margin-top: var(--space-md) on .cta-button) without further tuning — the Playwright before/after render confirmed both problems visually fixed on the first pass, no need for the plan's optional additional link-card/instruction-list margin-bottom reductions"
  - "Rendered 'before' via a temp scratchpad copy of frontend/ with git HEAD~1's styles.css (pre-fix) served on a separate local http.server port, rather than toggling CSS at runtime — gives a true diff against the actual pre-commit state"
  - "Left link-card→instruction-list (16px) and cta-button→secondary-link (16px) gaps untouched as the plan allowed, since the after-render did not read sparse enough to justify additional tightening"
metrics:
  duration: "~35 min"
  completed: 2026-07-21
---

# Quick Task 260721-klp: Payment screen spacing (close Сумма↔link gap, tighten sparse blocks) Summary

Fixed two spacing defects on the subscriber Payment screen (`#payment-content`): the "Сумма" card and "Ссылка на оплату" card sat flush with a 0px gap, and the overall screen read sparse/floaty due to a 24px gap between the instructions and the CTA button. Both fixed via two new additive rules scoped strictly to `#payment-content`, leaving the shared `.channel-list`/`.link-card`/`.cta-button`/`.instruction-list` base rules (used on 4+ other screens/buttons app-wide) completely untouched.

## What changed

**`frontend/styles.css`:** Added one new scoped block after the `.instruction-list li:last-child` rule (~line 962):
- `#payment-content #payment-link-card { margin-top: var(--space-sm); }` — closes the Problem-1 gap: `.channel-list` (Сумма row) has `margin: 0` and `.link-card` has no `margin-top`, so the two cards touched with 0px between them. Now separated by 8px.
- `#payment-content .cta-button { margin-top: var(--space-md); }` — Problem-2 fix: reduces the largest single gap on the screen (instructions → "Перейти к оплате") from 24px (base `.cta-button`'s `margin-top: var(--space-lg)`) to 16px, the biggest contributor to the sparse feel.

No edits to the base `.channel-list`, `.link-card`, `.cta-button`, or `.instruction-list` selectors — verified byte-for-byte unchanged via grep before and after.

**`frontend/index.html`:** Bumped all 4 cache-busting sync points (`app-build` meta tag, `styles.css?v=`, `#build-marker` on-screen text, `app.js?v=`) from `20260720z` to `20260721a` — the letter suffix was exhausted at `z` on 2026-07-21 commits, so per convention the date rolled forward and the letter restarted at `a`. No other markup changes; `#payment-content` structure (Сумма `<ul>`, `#payment-link-card`, instructions `<ol>`, CTA + support buttons) is unmodified.

**`frontend/app.js`:** Untouched — this is a pure CSS/markup-marker change, no logic changes needed.

## Verification performed

- Confirmed measured base values still current before editing: `.channel-list` margin:0, `.link-card` margin-bottom:var(--space-md) with no margin-top, `.cta-button` margin-top:var(--space-lg) — all matched the plan's pre-derived values exactly (styles.css lines 203-210, 914-925, 413-427, 945-961).
- `grep -c '#payment-content' frontend/styles.css` → 3 (comment + 2 scoped rules, >=2 expected).
- `grep -nE '^\.channel-list \{' -A7 frontend/styles.css | grep -c 'margin: 0'` → 1 (base unchanged).
- `grep -nE '^\.cta-button \{' -A3 frontend/styles.css | grep -c 'margin-top: var(--space-lg)'` → 1 (base unchanged).
- `grep -nE '^\.link-card \{' -A9 frontend/styles.css | grep -c 'margin-top'` → 0 (base still has no margin-top, as expected).
- **Playwright screenshot verification (both themes, before vs after)** — real `frontend/index.html` + `styles.css` served over two local `python3 -m http.server` instances (port 8935 = pre-fix styles.css from `git show HEAD~1`, port 8934 = post-fix), `#payment-section` revealed with representative injected data (`500 ₽` price, real-looking payment link). Captured and read all 4 PNGs (before/after × light/dark):
  - **Problem 1 confirmed closed:** before renders show the Сумма card and the blue "Ссылка на оплату" card visibly touching with zero gap in both light and dark; after renders show a clear ~8px separation.
  - **Problem 2 confirmed improved:** the gap between the numbered instructions and "Перейти к оплате" is visibly reduced in the after renders vs before — the stacked blocks (Сумма/Ссылка/Инструкции/Перейти к оплате/Написать в поддержку) read as a tighter, more intentional group.
  - **Nothing broke:** no overlap, nothing cramped, numbered instructions stayed readable, both buttons stayed tappable-looking, and both light and dark renders looked correct — no dark-theme-only regression.
- `PYTHONPATH=. .venv/bin/pytest -q` → **142 passed** (139 baseline + 3 new tests from the concurrent sibling quick task 260721-kl9, which landed a commit mid-session — backend untouched by this task, no new failures).
- `grep -c '20260721a' frontend/index.html` → 4; `grep -c '20260720z' frontend/index.html` → 0.
- Deployed via `railway up --service web`; polled `curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'` until it returned `v=20260721a` — **confirmed live** (took ~7 polling attempts, ~56s, for the new container to roll out).

## Deviations from Plan

None — plan executed as written. The plan anticipated the test count might exceed 139 if the concurrent sibling task (260721-kl9, backend-only, reset-compliance-on-channel-switch) landed first; it did (commit `91497bf`, adding 3 tests), so 142/142 passing is the correct expectation, not a deviation.

## Known Stubs

None.

## Threat Flags

None. Pure CSS spacing change plus a cache-busting version-string bump — no new endpoint, no new trust boundary, no new user input, no schema change.

## Self-Check: PASSED

- `frontend/styles.css` — FOUND, `#payment-content #payment-link-card` and `#payment-content .cta-button` scoped rules present after `.instruction-list li:last-child`; shared base rules unedited.
- `frontend/index.html` — FOUND, all 4 build-marker sync points read `20260721a`.
- Commits `77d3b65`, `156bee0` — both present in `git log --oneline`.
- Live curl confirms `v=20260721a` served from `https://web-production-ce857.up.railway.app/index.html`.
