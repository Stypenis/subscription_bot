---
quick_id: 260721-3ow
status: complete
subsystem: frontend Mini App navigation (showScreen/goBack, initApp routing)
tags: [frontend, navigation, back-button, bugfix, preview-mode, regression-guard]
dependency-graph:
  requires: ["NO_BACK_SCREENS gate (app.js 326-333)", "native tg.BackButton toggle in showScreen() (app.js 368-374)", "previewMode flag set by enterProfilePreview()/reset by enterSubscriberFlow() (Quick Task 260720-prv)", "flash-free apiFetch->renderChannels->showScreen(\"channels\") pattern already used in goBack()'s settings/published branch and resolveNonBloggerEntry()"]
  provides: ["custom #back-button visibility toggle synced to NO_BACK_SCREENS && !previewMode", "previewMode preview-exit guard now covers offer/payment/status", "initApp() owner-of-slug branch routed through showScreen(\"channels\") instead of a bare loadChannels()"]
  affects: ["showScreen() (app.js)", "goBack() (app.js)", "initApp() owner-of-slug branch (app.js)", "index.html cache-busting build markers (4 sync points)"]
tech-stack:
  added: []
  patterns: ["Custom in-header back button now follows the exact same NO_BACK_SCREENS gate as the native Telegram back button, with an explicit !previewMode carve-out documented inline", "Owner-of-slug branch now mirrors the established fetch->render->show sequencing already used twice elsewhere in the file, instead of a third, divergent one-liner"]
key-files:
  created: []
  modified:
    - frontend/app.js
    - frontend/index.html
decisions:
  - "Problem 1's hide condition is NO_BACK_SCREENS[name] && !previewMode, not a verbatim copy of the native gate — the custom #back-button is the ONLY control that exits \"Мой профиль\" preview mode (the preview banners have no exit button of their own), so hiding it unconditionally on NO_BACK_SCREENS would have broken preview-exit entirely and made Problem 2's new status branch dead code. This was the plan's stated CRITICAL cross-fix interaction and was implemented exactly as specified."
  - "Kept the plan's own grep-based Task 1 verify count (\"expect 4 NO_BACK_SCREENS occurrences\") as informational only — actual count is 5 because a pre-existing unrelated comment (app.js line 310, about the \"subscription\" screen) already mentions NO_BACK_SCREENS and wasn't accounted for in the plan's grep. Confirmed by direct inspection this is not a bug; the real code change (the single toggle call) matches the plan's snippet verbatim."
  - "Similarly, Task 3's grep -c 'loadChannels()' verify (\"expect 3, one fewer than before\") landed at 4 instead of 3 — the new inline comment I added text-matches the literal string \"loadChannels()\" once, offsetting the one real call site that was removed. Confirmed by listing all match locations directly: only one real loadChannels() call remains anywhere in the file (an unrelated pre-existing catch-fallback at line 2572), plus the function declaration and two comment mentions (one pre-existing, one new). node --check and a full functional Playwright pass (Task 6) both confirm the actual behavior is correct regardless of this grep-count mismatch."
metrics:
  duration: "~35 min"
  completed: 2026-07-21
---

# Quick Task 260721-3ow: Navigation / back-button fixes (custom #back-button gating, preview-status back, owner-slug routing) Summary

Fixed three related navigation defects in `frontend/app.js` found by a read-only integration-checker audit: the always-visible custom `#back-button` was silently closing the whole Mini App on entry-point screens (channels/offer/payment/status/cabinet/cabinet-empty) via `goBack()`'s `tg.close()` fallback; the preview-mode exit guard didn't cover the `status` screen; and `initApp()`'s owner-of-slug branch skipped `showScreen()`'s section/header/back-button management by calling `loadChannels()` directly. All three fixes are surgical, JS-only (plus a 4-point cache-bust marker bump in `index.html`), with no refactor of `showScreen`/`goBack` beyond the stated scope.

## What changed

**`frontend/app.js`:**

1. **Custom `#back-button` visibility gate** (inside `showScreen()`, right after the existing native `tg.BackButton` toggle): added `backButton.classList.toggle("hidden", !!NO_BACK_SCREENS[name] && !previewMode)`. This mirrors the native Telegram back-button gate exactly for real (non-preview) sessions, while deliberately staying visible during `previewMode` — the custom button is the *only* control that exits "Мой профиль" preview (the preview banners carry no exit button of their own), so an unconditional `NO_BACK_SCREENS[name]` hide would have broken preview-exit and made fix #2 below unreachable dead code.

2. **`goBack()`'s preview-exit guard extended to `status`**: `previewMode && (currentScreen === "offer" || currentScreen === "payment")` → added `|| currentScreen === "status"`. A blogger previewing their own profile whose subscriber-state resolves to the `status` screen (i.e. they're also a paying subscriber of their own channel) can now exit preview cleanly back to Settings via the back button, instead of falling through to `tg.close()`. Real (non-preview) status-screen sessions are unaffected — the branch stays gated by `previewMode`, and for them the back button is hidden anyway by fix #1.

3. **`initApp()`'s owner-of-slug branch routed through `showScreen("channels")`**: replaced the bare `loadChannels();` call (inside the `apiFetch("/api/blogger/settings")` `response.ok` branch) with the established `apiFetch("/api/blogger/channels") → renderChannels(channels) → showScreen("channels")` sequence (with a `renderChannels([]); showScreen("channels");` catch fallback), mirroring the exact pattern already used verbatim in `goBack()`'s settings/published branch and `resolveNonBloggerEntry()`. This routes the owner-of-slug entry through `hideAllSections()`/`SCREEN_META`/back-button management instead of relying on a coincidence (all sections start hidden in HTML, default header text happened to match).

**`frontend/index.html`:** Bumped all 4 cache-busting build-marker sync points from `20260720y` to `20260720z` (`app-build` meta, `styles.css?v=`, `#build-marker` on-screen text, `app.js?v=`) — warranted because fix #1 changes visible behavior (the custom back button becomes conditionally hidden).

## Verification performed

- `grep -n 'backButton.classList.toggle("hidden"' frontend/app.js` → exactly 1 hit, inside `showScreen()`, matching the plan's snippet verbatim.
- `grep -n 'previewMode && (currentScreen === "offer" || currentScreen === "payment" || currentScreen === "status")' frontend/app.js` → 1 hit; `grep -c 'currentScreen === "status"'` → 1 (this guard; real-subscriber status handling elsewhere is unaffected).
- `node --check frontend/app.js` → parses cleanly; `renderChannels(channels);` now appears in 3 places (`goBack`, `resolveNonBloggerEntry`, and the new owner-of-slug branch), confirming the pattern was mirrored correctly.
- `grep -c '20260720z' frontend/index.html` → 4; `grep -c '20260720y'` → 0.
- `PYTHONPATH=. .venv/bin/pytest -q` → **139 passed** (unchanged; pure frontend change, zero backend impact).
- **Playwright functional check** (throwaway script, session scratchpad only — served the real `frontend/index.html` + `styles.css` + `app.js` over a local HTTP server, not `file://`; the external `telegram-web-app.js` was stubbed with a minimal fake `Telegram.WebApp` object since the sandbox has no outbound network access, letting the real native `tg.BackButton.show()/hide()` calls be spied on too; the test-only exposer (`window.__test = { showScreen, goBack, setPreviewMode, getPreviewMode, getCurrentScreen }`) was injected only into the bytes served to the browser via Playwright route interception — the on-disk `frontend/app.js` was never modified for this):
  - **(a) Visibility matches the native gate, `previewMode` falsy:** all 6 `NO_BACK_SCREENS` screens (`channels`, `offer`, `payment`, `status`, `cabinet`, `cabinet-empty`) — `#back-button` carries `.hidden` AND the native `tg.BackButton` is hidden. All 7 sampled non-`NO_BACK_SCREENS` screens (`about`, `price`, `settings`, `dashboard`, `subscribers`, `subscription`, `offerFulltext`) — `#back-button` has no `.hidden` class AND the native button is shown. 13/13 pass.
  - **(b) Regression check — normal back-navigation still works:** clicked the real `#back-button` DOM element (exercising the actual event-listener wiring, not calling `goBack()` directly) on 4 representative screens: `about → channels`, `price → about`, `subscribers → dashboard`, `offerFulltext → offer`. All 4 navigated to the expected screen and `tg.close()` was NOT called in any case. 4/4 pass.
  - **(c) Preview-exit still works — the critical cross-fix interaction:** with `previewMode` forced `true`, on each of `offer`/`payment`/`status`: `#back-button` was confirmed VISIBLE (not hidden), clicking it routed to `settings`, reset `previewMode` to `false`, and did NOT call `tg.close()`. 3/3 pass — confirms fix #1 did not break preview-exit and fix #2's new `status` case now correctly exits preview instead of closing the app.
  - Full script output: `allPass: true`. Only console noise was expected 404s from `initApp()`'s own startup fetches and the `subscription` back-nav case's `loadCabinet()` re-fetch hitting the local static file server (no `/api/*` routes exist there) — unrelated to the fixes under test.
- Deployed via `railway up --service web`; polled `curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'` until it returned `v=20260720z` — **confirmed live** (8th poll, ~65s after deploy trigger).

## Deviations from Plan

### Auto-fixed / noted, not code deviations

**1. [Verify-script mismatch, not a bug] Task 1's `grep -c 'NO_BACK_SCREENS'` expected 4, got 5.**
- **Found during:** Task 1 verification.
- **Cause:** A pre-existing, unrelated comment at `app.js` line 310 (documenting why "subscription" is deliberately not in `NO_BACK_SCREENS`) already mentions the string `NO_BACK_SCREENS` and wasn't accounted for in the plan's grep expectation.
- **Resolution:** Confirmed by direct inspection the actual code change matches the plan's snippet verbatim (`backButton.classList.toggle("hidden", !!NO_BACK_SCREENS[name] && !previewMode)`, exactly 1 hit). No code fix needed — informational only.

**2. [Verify-script mismatch, not a bug] Task 3's `grep -c 'loadChannels()'` expected 3, got 4.**
- **Found during:** Task 3 verification.
- **Cause:** My new explanatory comment text-matches the literal string `loadChannels()` once (referencing the old call being replaced), offsetting the one real call site removed from the owner-of-slug branch.
- **Resolution:** Listed all match locations directly — only one real `loadChannels()` call remains anywhere in the file (an unrelated pre-existing catch-fallback), plus the function declaration and two comment mentions. `node --check` and the full Task 6 Playwright functional pass both confirm correct behavior. No code fix needed.

None of the above required any code changes beyond what the plan specified — both are grep-expectation artifacts in the plan's verify blocks, not defects in the implementation.

## Known Stubs

None.

## Threat Flags

None. Pure client-side navigation/visibility-state logic change (a button's `hidden` class, an `if` condition, and a fetch-then-render sequencing swap for a branch that already existed) — no new endpoint, no new trust boundary, no new user input path, no change to any server-received data or auth flow.

## Self-Check: PASSED

- `frontend/app.js` — FOUND, contains the `backButton.classList.toggle("hidden", ...)` gate, the extended `previewMode` guard with `status`, and the owner-of-slug branch routed through `showScreen("channels")`.
- `frontend/index.html` — FOUND, all 4 build-marker sync points read `20260720z`, no `20260720y` remains.
- Commits `7f701b5`, `2a1865b`, `8dfc2cc`, `4e743f9` — all present in `git log --oneline`.
- `PYTHONPATH=. .venv/bin/pytest -q` — 139 passed.
- Playwright functional check — `allPass: true` across all 13 (a) + 4 (b) + 3 (c) sub-checks (20/20).
- Live curl confirms `v=20260720z` served from `https://web-production-ce857.up.railway.app/index.html`.

## Human Verification Outstanding

Automated verification (grep/node --check structural checks, 20/20 Playwright functional sub-checks including the critical preview-mode regression guard, 139/139 backend tests, live curl marker confirmation) is complete and all passed. Per the plan's Task 7, on-device human confirmation in the live Telegram Mini App — opening an entry-point screen (e.g. status/payment as a subscriber, or channels) and confirming the `‹` back button no longer appears where it would close the app, plus confirming normal back-navigation still works elsewhere — has not yet been performed by the user. Flagging this as the one remaining "Done when" item from the plan, consistent with how prior same-day quick tasks (e.g. 260721-3a3) have left final live human confirmation as a follow-up rather than a blocker.
