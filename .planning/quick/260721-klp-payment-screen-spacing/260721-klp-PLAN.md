---
quick_id: 260721-klp
description: Fix two spacing defects on the subscriber Payment screen (#payment-content) — (1) the "Сумма" channel-list card and the "Ссылка на оплату" link-card below it sit flush with a 0px gap, and (2) the overall screen reads sparse/floaty. Add a small scoped gap between Сумма and the link-card, and tighten the vertical spacing between the Payment screen's stacked blocks so it reads as a denser, intentional group — all scoped to #payment-content only, without touching the shared .channel-list / .link-card / .cta-button / .instruction-list base rules used by other screens.
date: 2026-07-21
---

# Quick Task 260721-klp: Payment screen spacing (close Сумма↔link gap, tighten sparse blocks)

## Context

The subscriber-facing Payment screen (`#payment-section` → `#payment-content` in `frontend/index.html`, lines 340-364; also seen by the blogger via `previewMode` "Мой профиль") has two confirmed visual defects the user reported from a live screenshot. Both are already scoped by the coordinator — do NOT re-investigate, widen, or add content.

**Problem 1 — Сумма card and Ссылка-на-оплату card sit flush (0px gap).** The "Сумма" row is a `<ul class="channel-list"><li class="list-row">` (index.html 341-346); directly below it is `<a class="link-card" id="payment-link-card">` (index.html 348-354). `.channel-list` has `margin: 0` (zero bottom margin) and `.link-card` has `margin-bottom` but **no `margin-top`** — so there is nothing separating them vertically and they visually touch. Confirmed in CSS (see measured values below).

**Problem 2 — screen reads sparse/floaty.** The user confirmed (via a direct question) they want this fixed by **TIGHTENING** the vertical spacing between the Payment screen's existing stacked blocks (Сумма card → Ссылка-на-оплату card → numbered instructions → "Перейти к оплате" button → "Написать в поддержку" link), so the blocks read as a denser, intentional group — **NOT** by adding new content and **NOT** by stretching anything to fill the viewport. The goal is a visually denser, less-sparse screen using the same elements.

### Measured current CSS (re-verified against the live `frontend/styles.css` this session — reproduced so the executor does NOT re-derive, but SHOULD confirm each still reads these values before editing)

Screen container:
- `.screen { padding: var(--space-md); }` (styles.css 188-190) — 16px all around the whole screen.

The five stacked blocks inside `#payment-content`, top → bottom, with their exact current margins:

1. `.channel-list` (Сумма) — styles.css **203-210**: `background; border-radius:10px; overflow:hidden; list-style:none; margin: 0; padding: 0;` → **margin-bottom: 0** (nothing below it).
2. `.link-card` (`#payment-link-card`) — styles.css **914-925**: `display:flex; ...; gap:var(--space-md); background:var(--color-accent); border-radius:10px; padding:var(--space-md); margin-bottom: var(--space-md);` → **margin-bottom: 16px, NO margin-top** (sits flush against the Сумма card above → Problem 1).
3. `.instruction-list` (`<ol>`) — styles.css **945-948**: `list-style:decimal; padding-left:var(--space-lg); margin: 0 0 var(--space-md) 0;` → **margin-bottom: 16px**, no margin-top. Items `.instruction-list li` (951-957): `line-height:1.5; margin-bottom: var(--space-sm)` (8px between items); `li:last-child { margin-bottom: 0 }` (959-961).
4. `.cta-button` (`#payment-cta-button`, "Перейти к оплате") — styles.css **413-427**: `display:block; width:100%; margin-top: var(--space-lg); padding:var(--space-md); min-height:44px; ...` → **margin-top: 24px**.
5. `.secondary-link` (`#payment-support-link`, "Написать в поддержку") — styles.css **689-702**: `display:block; width:100%; margin-top: var(--space-md); padding:var(--space-sm); ...` → **margin-top: 16px**.

**Resulting inter-block vertical gaps today** (adjacent block margins collapse to the larger of the two):
- Сумма → link-card: `0 (channel-list mb) + 0 (link-card mt)` = **0px** ← Problem 1
- link-card → instruction-list: `16 + 0` = **16px**
- instruction-list → cta-button: `max(16 mb, 24 mt)` = **24px**
- cta-button → secondary-link: `0 + 16` = **16px**

Spacing tokens (styles.css 63-69): `--space-xs: 4px --space-sm: 8px --space-md: 16px --space-lg: 24px --space-xl: 32px --space-2xl: 48px`.

### Hard constraints (project conventions — follow strictly)

- **All spacing changes MUST be scoped to `#payment-content`.** `#payment-content` (index.html line 340) is a Payment-screen-only wrapper id — confirmed the only occurrence in index.html. The blogger's "Мой профиль" preview (`previewMode` in app.js) reuses this exact `#payment-content` markup verbatim, so a scoped fix applies there too automatically and correctly (that is expected — no separate code path).
- **Do NOT modify the shared base class rules.** These classes are reused on other screens and must render identically there:
  - `.channel-list` — used on 4 screens: channel-picker (`#channel-list`, index.html 55), Settings (`#settings-list`, 174), Payment (unscoped `<ul>` in `#payment-content`, 341), cabinet (`#cabinet-list`, 389). Base rule (203-210) MUST stay `margin: 0`.
  - `.cta-button` — used on 15+ buttons app-wide (grep `cta-button` in index.html: onboarding continue, publish, copy-link, settings saves, offer accept, status, subscription, dashboard apply, support submit, etc.). Base `margin-top: var(--space-lg)` (416) MUST stay unchanged.
  - `.link-card` / `.instruction-list` — grep shows these appear ONLY inside `#payment-content` in index.html today, but scope the changes to `#payment-content` anyway (per convention + future-proofing), do NOT edit their base rules.
- **Layer new SCOPED rules** (e.g. `#payment-content #payment-link-card { … }`, `#payment-content .cta-button { … }`) rather than editing the base selectors. Same pattern as the immediately-preceding offer-screen tasks (260721-2mc: "Added scoped `#offer-section` block spacing, global `.card-white` margin unchanged").
- **Must NOT break the screen in "Мой профиль" preview mode** — same markup, so the scoped fix applies there automatically and correctly.
- **Reduce, do not eliminate.** Tighten gaps to make the blocks a denser group; do not collapse them to 0 (except Problem 1 which goes from 0 → a small positive gap) and do not stretch/fill the viewport. Note the physical reality: tightening the top gaps pulls the lower blocks UP, so a short screen will still have some viewport-bottom whitespace — that is acceptable per the user's explicit chosen treatment (denser grouping, not viewport-filling). The screenshot task confirms the group reads tighter and intentional, nothing cramped or overlapping.
- **Frontend-only:** no backend, no schema, no DB, no app.js logic change. `railway up --service web` redeploys the static assets served by FastAPI.
- **A sibling quick task is running concurrently** (reset-compliance-on-channel-switch) touching `app/services/blogger_service.py` and tests only — zero file overlap with this task (frontend/styles.css + frontend/index.html marker only). Safe to run in parallel; no coordination needed.

<files_to_read>
- .planning/quick/260721-2mc-offer-hero-card/260721-2mc-PLAN.md (immediately-preceding CSS quick task — structural precedent for this plan's format, the scoped-spacing pattern, and the Playwright/deploy/curl/test conventions)
- .planning/STATE.md (skim recent quick entries for the build-marker sequence — last value 20260720z set by 260721-3ow; the always-run-tests and always-deploy-and-curl-confirm conventions; note prior dark-theme regressions)
- frontend/index.html (`#payment-content` lines 340-364 — exact current markup; the 4 build-marker sync points at lines 6, 12, 554, 557)
- frontend/styles.css (measured values above: `.channel-list` 203-210; `.link-card` 914-925; `.instruction-list` 945-948 + `li` 951-961; `.cta-button` 413-427; `.secondary-link` 689-702; `.screen` 188-190; spacing tokens 63-69)
</files_to_read>

## Recommended implementation (starting values — the executor confirms/tunes them in the screenshot task, staying within the constraints above)

Append ONE new scoped block to `frontend/styles.css` (near the other Payment-screen rules, e.g. after the `.instruction-list` rules ~961). All selectors prefixed with `#payment-content`:

```css
/* Payment screen spacing — scoped to #payment-content only (quick-260721-klp).
   Does NOT touch the shared .channel-list / .link-card / .cta-button /
   .instruction-list base rules (reused on other screens). */

/* Problem 1: separate the Сумма channel-list from the Ссылка-на-оплату card
   (base .channel-list has margin:0 and base .link-card has no margin-top → 0px). */
#payment-content #payment-link-card {
  margin-top: var(--space-sm);   /* 8px — was 0 */
}

/* Problem 2: tighten the stacked blocks so the screen reads as a denser group. */
#payment-content .cta-button {
  margin-top: var(--space-md);   /* 16px — was 24px (base --space-lg) */
}
```

Rationale for the starting values (all derived from the measured gaps above, tune in Task 2):
- Сумма → link-card: 0 → **8px** (small, clearly separates without re-opening a sparse gap).
- instruction-list → cta-button: 24 → **16px** (the biggest single gap on the screen; the primary sparse-feel contributor).
- Leave link-card → instruction-list (16px) and cta-button → secondary-link (16px) as-is for the first render; if the screenshot still reads sparse, the executor MAY additionally add scoped `#payment-content .link-card { margin-bottom: var(--space-sm) }` and/or `#payment-content .instruction-list { margin-bottom: var(--space-sm) }` (16→8px) — but ONLY if the render justifies it, and always scoped to `#payment-content`. Do not add reductions blindly.

Do NOT reduce any gap to 0 (except the Problem-1 gap, which moves 0→8). Do NOT alter `.instruction-list li` line-height or item spacing enough to hurt readability of the numbered steps.

## Tasks

### Task 1: Scoped Payment-screen spacing fixes (Problems 1 & 2)

**Files:** `frontend/styles.css`

**Action:**
1. First confirm the measured base values are still current (defensive, in case another task moved them): `grep -nE '\.channel-list \{|\.link-card \{|\.cta-button \{|\.instruction-list \{' frontend/styles.css` and eyeball that `.channel-list` still has `margin: 0`, `.link-card` still has `margin-bottom: var(--space-md)` and no `margin-top`, `.cta-button` still has `margin-top: var(--space-lg)`.
2. Append the ONE new scoped CSS block (per the "Recommended implementation" snippet above) — `#payment-content #payment-link-card { margin-top: var(--space-sm) }` (Problem 1) and `#payment-content .cta-button { margin-top: var(--space-md) }` (Problem 2). Do NOT edit any base selector.
3. Do NOT touch `frontend/index.html` markup in this task (only the build-marker bump in Task 3 edits index.html) and do NOT touch `frontend/app.js`.

**Verify:**
```bash
grep -c '#payment-content' frontend/styles.css                         # expect >=2 (the two new scoped rules)
grep -nE '^\.channel-list \{' -A7 frontend/styles.css | grep -c 'margin: 0'   # expect 1 — base .channel-list unchanged
grep -nE '^\.cta-button \{' -A3 frontend/styles.css | grep -c 'margin-top: var(--space-lg)'  # expect 1 — base .cta-button unchanged
grep -nE '^\.link-card \{' -A9 frontend/styles.css | grep -c 'margin-top'      # expect 0 — base .link-card still has no margin-top
```

**Done when:** the two scoped `#payment-content` rules exist, the base `.channel-list` / `.link-card` / `.cta-button` / `.instruction-list` rules are byte-for-byte unchanged, and no other screen's spacing is affected.

### Task 2: Playwright screenshot verification, both themes, before vs after (before shipping)

**Files:** none (verification only; any helper script + PNGs go in the session scratchpad, NEVER in the repo or `/tmp`)

**Action:** Per this project's established practice for visual/spacing changes (see STATE.md: 260720-flt, 260720-dsh, 260721-2mc all Playwright-verified before shipping — do NOT ship on CSS reasoning alone), render the real Payment screen locally with Playwright (`npx playwright`, v1.61.x) and eyeball it BEFORE deploying. Load the real `frontend/index.html` + `frontend/styles.css`, reveal `#payment-section` and `#payment-content` (remove their `hidden` classes; also ensure `#payment-blocked` stays hidden), and inject representative loaded-state data:
- `#payment-price-value` → a realistic price, e.g. `500 ₽`.
- `#payment-instruction-price` → `500`.
- `#payment-link-card` `href` → a real-looking payment link (e.g. `https://example-pay.ru/abc123`).

Capture `#payment-section` (or `#payment-content`) in BOTH themes AND both before/after:
- **Light theme:** default `:root` tokens.
- **Dark theme:** emulate `applyTelegramTheme()`'s dark overrides (dark `--color-bg` / `--color-card` / `--color-text`) so the Сумма card, the accent link-card, the instructions, and both buttons are confirmed correct against a dark background (this project has repeatedly been bitten by dark-theme-only regressions).
- **Before:** render once with the base styles.css checked out / with the new scoped block temporarily removed (or diff against a saved baseline PNG) so the 0px Сумма↔link gap is captured for comparison.
- **After:** render with Task 1's changes applied.

Write the throwaway script and PNGs under the session scratchpad only. Read all renders and confirm:
1. **Problem 1 closed:** a clear (~8px) gap now separates the Сумма card from the Ссылка-на-оплату card — they no longer touch.
2. **Problem 2 improved:** the stacked blocks read as a tighter, intentional group vs the before render — the largest gap (instructions → "Перейти к оплате") is visibly reduced.
3. **Nothing broke:** no overlap, nothing cramped, the numbered instructions stay readable, both buttons stay tappable-looking (min-height intact), and BOTH light and dark renders look correct.

If the after render still reads sparse, apply the optional additional scoped reductions noted in "Recommended implementation" (link-card / instruction-list bottom margins, 16→8, scoped to `#payment-content`) and re-render before proceeding. Fold any tuning back into styles.css.

**Verify:** All renders captured and read; the executor states in the SUMMARY that the Сумма↔link gap is closed, the blocks read tighter, and both light AND dark look correct with nothing overlapping/cramped.

**Done when:** before/after renders in both themes are captured, visually confirmed, and any tuning is folded into styles.css.

### Task 3: Cache-busting build-marker bump (all 4 sync points)

**Files:** `frontend/index.html`

**Action:** The current marker is `20260720z` (set by the preceding quick task 260721-3ow — the concurrent sibling task is backend-only and does NOT bump the marker, so `20260720z` should still be live). Confirm in-file first: `grep -c '20260720z' frontend/index.html` (expect 4). Then bump ALL FOUR sync points to **`20260721a`**:
- line 6 — `<meta name="app-build" content="20260721a" />`
- line 12 — `<link rel="stylesheet" href="/styles.css?v=20260721a" />`
- line 554 — `#build-marker` on-screen text → `build 20260721a`
- line 557 — `<script src="/app.js?v=20260721a"></script>`

**Marker reasoning (day rollover past `z`):** The convention is `YYYYMMDD` + a single lowercase letter suffix. Precedent (STATE.md) shows the team kept the date frozen at `20260720` and just incremented the letter even across into the 21st (…v, w, x, y, z on 2026-07-21 commits). But `z` is now the last available single letter, so the letter sequence is exhausted. The clean, reasoned next step that both (a) resolves the past-`z` problem and (b) realigns the date with reality (today is 2026-07-21) is to roll the date forward and restart the letter: `20260720z` → **`20260721a`**. This is exactly the day-rollover case the convention anticipates.

If a concurrent task unexpectedly already advanced the marker past `20260720z`, take the next available value following the same rule instead and note it in the SUMMARY.

**Verify:**
```bash
grep -c '20260721a' frontend/index.html   # expect 4
grep -c '20260720z' frontend/index.html   # expect 0
```

**Done when:** all four sync points read `20260721a` and no stale `20260720z` remains.

### Task 4: Run the test suite

**Files:** none (verification only)

**Action:** Run the project's pytest suite from the repo root. This is a pure frontend CSS/markup change so the suite should be unaffected, but project convention is to always run tests before a quick task is done.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/pytest -q
```
(Fall back to `python3 -m pytest -q` if `.venv/bin/pytest` is absent.)

**Done when:** the full suite passes with no new failures (expect the same count as the last STATE.md entry, 139/139 — backend untouched).

### Task 5: Deploy and confirm live

**Files:** none (deploy only)

**Action:** Deploy to Railway and confirm the new build marker is live, per this project's always-deploy-and-curl-confirm convention.

```bash
railway up --service web
curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'
```

**Done when:** the curl output shows `v=20260721a` (deploy live and serving the new marker).

## Notes

- **Shared-class safety is the #1 risk.** `.channel-list` (4 screens) and `.cta-button` (15+ buttons) are heavily reused — the ONLY reason the other screens keep their spacing is that every change here is scoped under `#payment-content` and the base selectors are never edited. Any change to a base selector is a multi-screen regression.
- **The Problem-1 gap is the only 0→positive change; everything else is a reduction.** Do not over-tighten — "reduce, not eliminate." A short screen will still show some viewport-bottom whitespace after tightening (tightening pulls content up); that is acceptable per the user's explicit chosen treatment (denser grouping, not viewport-filling), confirmed via a direct question.
- **"Мой профиль" preview reuses `#payment-content` verbatim** (`previewMode` in app.js), so the scoped fix applies there automatically and correctly — expected, no separate code path, no app.js change.
- **Dark theme is a first-class check**, not an afterthought — this project has repeatedly shipped dark-theme-only regressions; Task 2 confirms both themes.
- Frontend-only: no backend response fields, no schema, no DB. `railway up --service web` redeploys the static assets served by the FastAPI app.
- **Standard close-out:** atomic commit, write `260721-klp-SUMMARY.md` in this directory, and append a one-line entry to `.planning/STATE.md`'s quick-task table (matching the existing row format, including the new build marker and test count).
