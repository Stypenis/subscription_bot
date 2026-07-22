---
phase: quick-260722-pe9
plan: 01
subsystem: frontend
tags: [frontend, offer-screen, background-image, bugfix]
status: complete
dependency-graph:
  requires: [quick-260722-6z0]
  provides: []
  affects: [frontend/app.js]
tech-stack:
  added: []
  patterns:
    - "Preload network images via new Image() + onload/onerror before applying them to elements whose visibility state is not yet guaranteed, instead of relying on CSS background-image fetch timing."
key-files:
  created: []
  modified:
    - frontend/app.js
    - frontend/index.html
decisions:
  - "Applied the direct fix (preload-then-apply via new Image()) instead of the plan's 3-task instrumentation-first structure -- the orchestrator authorized this shortcut based on strong static-analysis evidence already captured in the PLAN.md's <context> section (confirmed call order: paintOfferIdentity() runs before showScreen() reveals #offer-section), skipping the separate on-device diagnostic deploy+checkpoint round trip."
metrics:
  duration: "~15 minutes"
  completed: 2026-07-22
---

# Phase quick-260722-pe9 Plan 01: Fix background photo not appearing on the offer/preview screen Summary

Fixed the custom offer-page background never visually rendering on "Мой профиль" preview (and the real subscriber offer screen) by preloading the background image with `new Image()` before applying it, instead of assigning a `url(...)` CSS background to a still-hidden (`display:none`) element.

## What Was Built

**Root cause (confirmed via static trace, not re-derived):** `paintOfferIdentity()` in `frontend/app.js` sets `offerSection.style.backgroundImage` and adds the `.offer-section--has-bg` class, but it always runs **before** `showScreen()` removes the `.hidden` class from `#offer-section`. Setting a network `url(...)` background-image on a `display:none` element defers the browser's subresource fetch, and Telegram's in-app WKWebView does not reliably trigger that deferred fetch/repaint once the element becomes visible afterward. Every other image in the app (channel photos, Settings' background preview) is a base64 `data:` URI with no fetch to defer -- the one distinguishing property between what worked and what silently failed.

**Fix applied (`frontend/app.js`, `paintOfferIdentity()`):**
- Immediately clear any existing background style/class (unchanged default-fallback behavior when `data.background_url` is absent).
- When `data.background_url` is present, preload it via `new Image()` -- image decoding happens independently of DOM visibility.
  - `onload`: assign `offerSection.style.backgroundImage` and add `.offer-section--has-bg`, guarded by a check that `lastSubscriberState.background_url` still matches the probed URL (protects against a stale/late `onload` firing after the state has since changed or been cleared).
  - `onerror`: leave the default background untouched -- no class added, no throw.
- Because both the real subscriber flow (`enterSubscriberFlow -> loadSubscriberState -> paintOfferIdentity`) and the "Мой профиль" preview flow (`enterProfilePreview -> loadSubscriberState -> paintOfferIdentity`) share this exact function, one fix covers both surfaces.
- Absent-background behavior (clear style, remove class) is unchanged from before.

**Cache-busting (`frontend/index.html`):** bumped `app-build` meta, `styles.css` query string, `#build-marker` text, and `app.js` query string from `20260722a` to `20260722b`, per the project's existing convention (all four bumped together so the self-heal script and the on-screen build marker both reflect the new deploy).

## Deviations from Plan

### Modified execution approach (orchestrator-authorized, not a Rule 1-4 deviation)

The plan (`260722-pe9-PLAN.md`) specified a 3-task, checkpoint-gated structure: Task 1 (on-device diagnostic instrumentation behind `?debug=1`, deployed to Railway), a blocking `checkpoint:human-verify` for the human to read back four diagnostic facts, then Task 2 (apply the fix chosen from those facts, remove diagnostics, run tests).

This execution applied the fix **directly**, skipping the separate instrumentation/deploy/checkpoint round trip. This was an explicit orchestrator decision (communicated in the execution prompt), based on the static-analysis evidence already captured verbatim in the plan's `<context>` section -- the call order (`paintOfferIdentity()` before `showScreen()` reveals the section) was already grep/read-confirmed during planning, matching the plan's own "leading hypothesis" for the failing layer. No new diagnostic logging was added or removed; none was needed.

**Trade-off, as required to be noted:** this fix has **not been confirmed on a live device** the way the plan's Task 1 would have proven the failure layer before writing code. See "Known Stubs / Pending Verification" below.

### Auto-fixed Issues

None -- no bugs, missing functionality, or blocking issues were encountered beyond the one fix described above.

## Known Stubs / Pending Verification

**Live device confirmation is still pending.** This fix is applied on strong static-analysis evidence (the confirmed call-order bug: background style is assigned while `#offer-section` is `display:none`) and the preload-then-apply pattern is a standard, low-risk mitigation for exactly this class of WebView deferred-fetch issue. However:

- No on-device diagnostic run was performed to directly observe the failure (the plan's Task 1 approach was intentionally skipped per orchestrator instruction).
- The fix has not yet been visually verified against a real device / real Telegram WKWebView after deploy.

**Next step for the user:** after this deploys to Railway, open "Мой профиль" preview (Settings -> Мой профиль) with a custom background set, and confirm the background photo now renders behind the offer content on the actual phone. Also confirm removing the background still reverts to the default background (no regression), and that a real subscriber's offer screen shows the same background.

## Verification

- `frontend/app.js`: `paintOfferIdentity()` preloads `data.background_url` via `new Image()` and only applies the style/class on a confirmed `onload`; absent-background fallback path unchanged.
- Backend test suite: `/Users/tema/Desktop/subscription_bot/.venv/bin/python -m pytest -q` -> **201 passed**, 0 failures (frontend-only change, confirmed no backend regressions).
- Cache-busting markers bumped consistently across `frontend/index.html` (`app-build` meta, `styles.css` query, `app.js` query, `#build-marker` text) -> all now `20260722b`.
- No temporary diagnostics, `?debug=1` scaffolding, or `eruda` loader were introduced (the instrumentation-only task was skipped entirely, so there was nothing to remove).

## Commits

- `c64fcca` -- `fix(260722-pe9): preload offer background image before applying it` (frontend/app.js, frontend/index.html)

## Self-Check

- `frontend/app.js` contains the `new Image()` preload block inside `paintOfferIdentity()`: FOUND
- `frontend/index.html` build markers read `20260722b` in all four locations: FOUND
- Commit `c64fcca` exists in worktree branch history: FOUND
- Backend suite: 201/201 passed

## Self-Check: PASSED
