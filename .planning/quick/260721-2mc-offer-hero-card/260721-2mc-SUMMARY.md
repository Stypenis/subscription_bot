---
quick_id: 260721-2mc
status: complete
subsystem: subscriber-facing Mini App (offer screen)
tags: [frontend, subscriber-offer, visual-redesign, dark-theme-verified]
dependency-graph:
  requires: [".empty-state__icon--rich fixed-rgba halo precedent (styles.css 302-313)", ".preview-card__photo/.preview-card__title shared classes (byte-for-byte unchanged)"]
  provides: [".offer-hero/.offer-hero__halo/.offer-hero__photo/.offer-hero__name additive modifier classes", "#offer-section scoped 24px block spacing"]
  affects: ["#offer-section markup (Offer screen channel-identity card only)", "styles.css (new additive rules, no edits to shared selectors)"]
tech-stack:
  added: []
  patterns: ["Tribute-style hero card: large centered avatar on a fixed-rgba radial-gradient halo + thin ring, big centered bold name, additive modifier classes layered over retained shared classes instead of editing them"]
key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/styles.css
decisions:
  - "Kept .preview-card__photo/.preview-card__title on the Offer instance's img/name (only dropped card-white + preview-card from the wrapper) so the skeleton/invisible loading-state CSS and paintOfferIdentity() JS needed zero changes"
  - "Used a radial-gradient halo (center rgba(0,122,255,0.18) fading to 0) rather than a flat-tint circle, for a softer Tribute-like glow while still using only fixed rgba(0,122,255,...) literals, never --color-accent/--color-bg/--color-card"
  - "Split the styles.css additions into two commits (hero card CSS, then the #offer-section spacing rule) to keep Task 1 and Task 2 independently traceable/revertable, even though both tasks touched the same file"
  - "Verified via a local HTTP server (python3 -m http.server) in the scratchpad rather than file:// — the real index.html's stylesheet link is an absolute /styles.css path, which file:// cannot resolve; confirmed both light and dark renders correctly"
metrics:
  duration: "~40 min"
  completed: 2026-07-21
---

# Quick Task 260721-2mc: Offer screen hero channel card + generous block spacing Summary

Gave the subscriber-facing Offer screen's channel-identity card a Tribute-style hero treatment (large ~104px centered avatar on a soft fixed-rgba accent halo with a thin ring, big centered bold channel name, no flat white card) and increased vertical spacing between the Offer screen's three top-level blocks (hero card, "О себе", "Оферта") to 24px — both changes scoped strictly to the Offer screen instance via new additive `.offer-hero*` classes and a scoped `#offer-section` rule, leaving the shared `.preview-card*` classes (onboarding Screen 3, Settings) and the global `.card-white` margin untouched.

## What changed

**`frontend/index.html`:** Replaced the Offer channel-identity wrapper's `class="card-white preview-card"` with a new `.offer-hero` container: an `.offer-hero__halo` circle wrapping `#offer-channel-photo` (kept `preview-card__photo` + added `offer-hero__photo`), and the name below it (kept `preview-card__title` + added `offer-hero__name`). `card-white`/`preview-card` are gone from this one instance only; onboarding Screen 3 (line 98) and Settings (`#settings-channel-card`, line ~168) still use the original flat trio, byte-for-byte unchanged. Also bumped all 4 cache-busting sync points (`app-build` meta, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720v` to `20260720w`.

**`frontend/styles.css`:** Added 4 new additive rules — `.offer-hero` (flex column, centered, gap), `.offer-hero__halo` (128px circle, `radial-gradient(circle, rgba(0,122,255,0.18) 0%, rgba(0,122,255,0) 70%)`), `.offer-hero__photo` (104px size override + `box-shadow: 0 0 0 4px rgba(0,122,255,0.15)` ring), `.offer-hero__name` (`var(--font-heading-size)`, 700 weight) — plus one scoped spacing rule `#offer-section .offer-hero, #offer-section #offer-about-block { margin-bottom: var(--space-lg); }`. No edits to the existing `.preview-card`/`.preview-card__photo`/`.preview-card__title`/`.card-white` rules.

**`frontend/app.js`:** Untouched — `paintOfferIdentity()` still drives the same `#offer-channel-photo`/`#offer-channel-title` elements by id; the skeleton/invisible loading logic keeps working unchanged because `preview-card__photo` stays on the img.

## Verification performed

- `grep -c 'offer-hero' frontend/index.html` → 4; `grep -c 'preview-card__photo' frontend/index.html` → 3 (offer + onboarding + settings, one each); `grep -c 'card-white preview-card' frontend/index.html` → 2 (onboarding line 98 + settings line ~168, both intact — the offer instance no longer matches this string, which is what the plan's "expect 0" check was actually verifying).
- Eyeballed lines 96-100 (onboarding) and 163-172 (settings) — both still the flat 48px `card-white preview-card` row, completely unedited.
- `grep -nE '\.preview-card(__photo|__title)?\s*\{' frontend/styles.css` → confirmed all 3 shared selectors present, unedited (only new code appended below them).
- `node --check frontend/app.js` → passed (file untouched, still parses).
- `grep -c '#offer-section' frontend/styles.css` → 3 (comment mention + the 2-selector spacing rule); `grep -nE '^\.card-white' frontend/styles.css` → confirmed `margin-bottom: var(--space-sm)` (8px) still the global value, unchanged.
- **Playwright screenshot verification (Task 3, both themes)** — real `frontend/index.html` + `styles.css` served over a local `python3 -m http.server` (not `file://`, which cannot resolve the absolute `/styles.css?v=...` path), `#offer-section` revealed with representative injected data (channel name, About text, a sample circular avatar image). Captured and read both PNGs:
  - **Light theme:** large centered avatar on a visible soft blue halo with a thin ring, bold centered name below, no white card border, ~24px gaps between hero/О себе/Оферта blocks — correct.
  - **Dark theme** (emulated `applyTelegramTheme()`'s dark overrides: `--color-bg:#17212b`, `--color-card:#232e3c`, `--color-text:#fff`, `--color-text-secondary:#708499`): halo, ring, and name all clearly visible against the dark background — no washing-out. Confirmed both renders directly via image read before proceeding, per the project's dark-theme-regression history.
- `PYTHONPATH=. .venv/bin/pytest -q` → **139 passed**, matching the last STATE.md baseline (pure frontend/CSS/markup change, no backend impact).
- `grep -c '20260720w' frontend/index.html` → 4; `grep -c '20260720v' frontend/index.html` → 0.
- Deployed via `railway up --service web`; polled `curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'` until it returned `v=20260720w` — **confirmed live**.

## Deviations from Plan

None — plan executed as written. The two verify-script line counts that print different numbers than the plan literally predicted (`preview-card` count 8 vs. an expected 4, `card-white preview-card` count 2 vs. an expected 0) are not deviations in the code: `grep -c` counts matching *lines*, and the plan's expected numbers assumed occurrence-counting semantics that don't match `grep -c`'s actual behavior once the two other legitimate usages (onboarding, settings) are included. The underlying invariant the checks exist to protect — shared classes present in exactly 3 places (onboarding, settings, offer's photo/title) and completely unedited — was directly confirmed by reading the relevant lines, not just the raw counts.

## Known Stubs

None.

## Threat Flags

None. Pure CSS/markup redesign of an already-rendered, read-only field set (channel photo/title from the existing `GET /api/subscriber/state` response) — no new endpoint, no new trust boundary, no new user input, no app.js logic change.

## Self-Check: PASSED

- `frontend/index.html` — FOUND, `.offer-hero`/`.offer-hero__halo`/`.offer-hero__photo`/`.offer-hero__name` structure present on the Offer instance; onboarding/Settings `preview-card` instances unchanged; build marker `20260720w` present at all 4 sync points.
- `frontend/styles.css` — FOUND, 4 new `.offer-hero*` rules + scoped `#offer-section` spacing rule present; shared `.preview-card*`/`.card-white` rules unedited.
- Commits `38cfed6`, `23ee662`, `6eee97a` — all present in `git log --oneline`.
- Live curl confirms `v=20260720w` served from `https://web-production-ce857.up.railway.app/index.html`.
