---
quick_id: 260721-2xi
status: complete
subsystem: subscriber-facing Mini App (offer screen)
tags: [frontend, subscriber-offer, cta-gating, checkbox, interactive-control]
dependency-graph:
  requires: [".checkbox-row component (styles.css 604-620)", ".cta-button:disabled (styles.css 429-432)", "#support-submit-button disabled-in-markup precedent (index.html line 540)"]
  provides: ["#offer-confirm-checkbox two-way gate on #offer-accept-button", "reset-on-fresh-load hook inside paintOfferIdentity()"]
  affects: ["#offer-section markup (Оферта card)", "app.js offer-screen event wiring", "paintOfferIdentity() fresh-load reset logic"]
tech-stack:
  added: []
  patterns: ["Checkbox-gated CTA: native `disabled` attribute in markup for correct first-paint state, plain `change` listener toggling `.disabled` two-way (no framework/state-library), reset scoped to the genuine fresh-load function rather than the screen-show function so navigation round-trips preserve user input"]
key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/app.js
decisions:
  - "Reset lives inside paintOfferIdentity() (called only from loadSubscriberState(), the genuine fresh-load path for both real subscribers and blogger preview), NOT inside showScreen(\"offer\") — the full-text→\"Назад\" round-trip routes through showScreen(\"offer\") without re-fetching state, so putting the reset there would wipe the checkbox after reading the full text, breaking the intended read-then-check flow"
  - "New checkbox row is a bare <div class=\"checkbox-row\"> (not card-white checkbox-row) since it lives inside the existing Оферта card rather than as its own standalone card, unlike the two existing checkbox-row precedents (onboarding Screen 3.5, Settings)"
  - "previewMode guard left untouched — it only lives in the accept-button click handler; the checkbox's change handler is independent, so blogger preview sees the same accurate disabled→enabled behavior as a real subscriber"
metrics:
  duration: "~35 min"
  completed: 2026-07-21
---

# Quick Task 260721-2xi: Offer acceptance checkbox gating the "Принимаю" button Summary

Added a confirmation checkbox ("Я ознакомился(-ась) с условиями оферты") inside the subscriber Offer screen's Оферта card, and gated the "Принимаю" (`#offer-accept-button`) CTA behind it: disabled/gray by default, enabled the instant the checkbox is checked, and re-disabled if unchecked — a genuine two-way gate, not one-way. State resets to unchecked+disabled on every real fresh load (reopening the Mini App, entering blogger preview) but persists across a round-trip to the full-text offer screen and back. Pure frontend change; the accept-offer API and its behavior are untouched.

## What changed

**`frontend/index.html`:** Added a bare `<div class="checkbox-row">` (input `#offer-confirm-checkbox` + label) inside the existing Оферта `card-white`, directly below the unchanged "Открыть полный текст →" link. Reused `.checkbox-row` verbatim — no new CSS. Added the native `disabled` attribute to `#offer-accept-button` so it renders gray on first paint before any JS runs (mirrors the existing `#support-submit-button` precedent). Also bumped all 4 cache-busting sync points (`app-build` meta, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720w` to `20260720x`.

**`frontend/app.js`:** Declared `offerConfirmCheckbox` alongside the existing `offerAcceptButton` ref. Registered a `change` listener (not guarded by `previewMode`) that sets `offerAcceptButton.disabled = !offerConfirmCheckbox.checked` — a plain two-way toggle. Added a reset (`checked = false`, `disabled = true`) at the end of `paintOfferIdentity(data)`, the function called only from `loadSubscriberState()` — the genuine fresh-load path for both real subscribers (`enterSubscriberFlow`) and blogger preview (`previewMode` entry). Deliberately did **not** touch the `showScreen("offer")` branch (~line 410), which only does `offerSection.classList.remove("hidden")` and is also the route `goBack()` takes from `offerFulltext` — leaving it untouched is what makes the checkbox state survive the full-text round-trip. The accept-button click handler (previewMode guard, its own `disabled` toggling around the API call) is completely unchanged.

## Verification performed

- `grep -c 'offer-confirm-checkbox' frontend/index.html` → 2 (input id + label `for=`); `grep -c 'checkbox-row' frontend/index.html` → 3 (Screen 3.5 + Settings + new offer row); `#offer-accept-button` line confirmed carrying `disabled`; `offer-fulltext-link` still present, unchanged; confirmed the new row is a bare `checkbox-row`, not `card-white checkbox-row`.
- `node --check frontend/app.js` → parses. `grep -c 'offer-confirm-checkbox' frontend/app.js` → 1 (getElementById); `grep -c 'offerConfirmCheckbox'` → 6 (decl + change handler ref×2 + reset×2 + `if` guard). `offerConfirmCheckbox.checked = false` confirmed to live inside `paintOfferIdentity`, and the `showScreen("offer")` branch (line 410, `} else if (name === "offer") { offerSection.classList.remove("hidden"); }`) eyeballed to have zero checkbox reset.
- **Playwright functional render** (real `frontend/index.html`+`styles.css`+`app.js` served over a local `python3 -m http.server`, not `file://`; all sections force-hidden except `#offer-section`, representative channel name + avatar injected): confirmed and screenshotted the full two-way sequence —
  1. Initial: `checkboxChecked:false`, `buttonDisabled:true`, computed opacity `0.4` (visibly gray).
  2. Click checkbox → `checkboxChecked:true`, `buttonDisabled:false`, opacity `1` (fully blue/opaque) — waited 250ms for the existing `.15s` opacity transition to settle before reading computed style.
  3. Click again → `checkboxChecked:false`, `buttonDisabled:true`, opacity back to `0.4` — proves the gate is genuinely two-way, not one-way.
  All three states also visually confirmed by reading the PNG screenshots directly (label text renders correctly, checkbox check-state and button color/opacity match the JS-reported state at each step).
- **Persist-vs-reset reasoning** (code-path confirmation, not a live navigation-stack Playwright run — the pure-DOM harness above doesn't exercise `showScreen`/`goBack`): `goBack()` for `offerFulltext` (app.js) calls `showScreen("offer")`, whose `offer` branch does only `classList.remove("hidden")` — no reset, so a subscriber who taps "Открыть полный текст →" then "Назад" keeps their checked state. `paintOfferIdentity()` is reachable only via `loadSubscriberState()`, called from `enterSubscriberFlow` and `previewMode` entry — both genuine fresh-load paths — and now resets the checkbox+button there. This matches the plan's pre-verified hook analysis exactly.
- `PYTHONPATH=. .venv/bin/pytest -q` → **139 passed** (unaffected backend, sanity check only — no test references offer markup or `offer-accept-button`).
- `grep -c '20260720x' frontend/index.html` → 4; `grep -c '20260720w'` → 0.
- Deployed via `railway up --service web`; polled `curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'` until it returned `v=20260720x` — **confirmed live** (6th poll, ~60s after deploy trigger).

## Deviations from Plan

None — plan executed exactly as written. The Playwright harness needed one addition beyond the plan's literal script description: force-hiding all `<section>` elements before revealing `#offer-section`, because `app.js`'s own init flow (with no real Telegram/API context) auto-reveals the blogger-onboarding empty-state screen by default; without that, screenshots showed both screens stacked. This is scaffolding for the verification script itself (scratchpad-only), not a change to shipped code, so not logged as a Rule 1-3 deviation.

## Known Stubs

None.

## Threat Flags

None. Pure client-side gating of an existing CTA — no new endpoint, no new trust boundary, no new server-received input. `POST /api/subscriber/accept-offer` is unreachable until the checkbox is checked, but the endpoint itself performs no new validation and was already the sole gate for actually recording acceptance server-side; this change only adds a client-side UX precondition in front of an unchanged, already-idempotent-per-subscriber endpoint.

## Self-Check: PASSED

- `frontend/index.html` — FOUND, `#offer-confirm-checkbox` checkbox-row present inside the Оферта card below the fulltext link; `#offer-accept-button` carries `disabled`; build marker `20260720x` present at all 4 sync points.
- `frontend/app.js` — FOUND, `offerConfirmCheckbox` declared, `change` listener wired, reset present inside `paintOfferIdentity()` only.
- Commits `f478984`, `b6341bc`, `179b686` — all present in `git log --oneline`.
- Live curl confirms `v=20260720x` served from `https://web-production-ce857.up.railway.app/index.html`.
