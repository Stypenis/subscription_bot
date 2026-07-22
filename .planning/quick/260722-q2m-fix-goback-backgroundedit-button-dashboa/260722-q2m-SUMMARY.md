---
phase: quick-260722-q2m
plan: 260722-q2m
subsystem: ui
tags: [vanilla-js, mini-app, telegram, cache-busting, fastapi-middleware, dashboard]

# Dependency graph
requires:
  - phase: quick-260722-6z0
    provides: "Фон страницы" backgroundEdit screen that goBack() never had a route home from
  - phase: quick-260722-pe9
    provides: paintOfferIdentity() image-preload rewrite, the most recent change to the "Мой профиль" preview call chain before this task
provides:
  - goBack() branch for currentScreen === "backgroundEdit" -> showScreen("settings")
  - Cache-Control: no-store on every /api/* response (app/main.py no_cache_shell middleware)
  - cache: "no-store" on every apiFetch() request (frontend/app.js)
  - Cache-busting build marker bumped to 20260722c across all 4 sync points
affects: [frontend-navigation, frontend-profile-preview, dashboard-api, api-caching, cache-busting-marker]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Cache-Control: no-store applied uniformly to all /api/* responses (not just the HTML shell) to prevent Telegram WKWebView from replaying a stale GET response for a URL that stays identical across a long window (e.g. Dashboard's month-scoped query string)"
    - "apiFetch() now sets cache: no-store on every request-level fetch call, mirroring the stronger request-level bypass already used by index.html's self-heal script, rather than relying on the response header alone"

key-files:
  created: []
  modified:
    - frontend/app.js
    - app/main.py
    - frontend/index.html

key-decisions:
  - "BUG 3 root cause: ruled OUT a backend/ORM bug by reproducing the exact live request (GET /api/blogger/dashboard with period_start=2026-07-01T00:00:00.000Z&period_end=2026-08-01T00:00:00.000Z, milliseconds+Z included) through the real FastAPI route with a matching seeded blogger/payments -- it returned the correct revenue=1000/confirmed_count=2. Combined with the already-verified facts (raw SQL correct, /api/* had zero Cache-Control handling, this project's own precedent of the identical WKWebView stale-shell bug), a stale cached API response is the only hypothesis consistent with every observed fact, and is the one applied."
  - "BUG 2 (\"Мой профиль\" button): traced enterProfilePreview() -> loadSubscriberState() -> paintOfferIdentity() -> showScreen() line by line, including the diff of quick-260722-pe9 (the most recent change to that exact call chain). No thrown/uncaught exception exists anywhere in this chain -- every failure path (fetch .catch(), Image onerror, the not-yet-published early return) already resolves to a visible outcome (an alert or a screen change), so a pure JS bug cannot explain a fully silent failure. enterProfilePreview()'s FIRST fetch (GET /api/blogger/settings) goes through the exact same apiFetch() helper with the exact same static-URL staleness exposure just confirmed for BUG 3 -- so the leading, evidence-backed explanation is the same root cause, not a second, independent frontend defect. No separate code change was made for BUG 2 beyond the BUG 3 fix, which already covers this fetch too."

patterns-established:
  - "Any goBack() screen added in the future must get its own branch in the same function -- there is no catch-all fallback that maps to a screen other than tg.close(), so a missing branch silently closes the whole Mini App instead of erroring visibly."

requirements-completed: []

coverage:
  - id: T1
    description: "goBack() from the backgroundEdit screen returns to Settings instead of closing the Mini App"
    verification:
      - kind: unit
        ref: "grep -n backgroundEdit frontend/app.js (branch present) + node --check frontend/app.js (syntax pass)"
        status: pass
    human_judgment: true
    rationale: "No frontend test framework in this project; needs the user's live confirmation in Telegram that back from \"Фон страницы\" returns to Settings, not a closed app."
  - id: T2
    description: "\"Мой профиль\" button investigation -- root cause identified as the same GET-response staleness as BUG 3, not a separate JS bug"
    verification:
      - kind: unit
        ref: "Full static trace of enterProfilePreview/loadSubscriberState/paintOfferIdentity/showScreen and the c64fcca diff -- no uncaught exception path found"
        status: pass
    human_judgment: true
    rationale: "This is an inferred-but-evidence-backed root cause, not a live reproduction (no device access in this environment). Needs the user's confirmation post-fix that the button now works; if it still fails, a genuine separate frontend bug remains undiscovered and needs a fresh investigation pass."
  - id: T3
    description: "Dashboard shows correct revenue/count instead of zero for a period with confirmed payments"
    verification:
      - kind: unit
        ref: "Direct reproduction test (temporary, deleted before finishing) hit the real GET /api/blogger/dashboard route with the exact live query string and seeded data, confirming the backend/ORM path returns the correct 1000/2 -- ruling out hypothesis (c). Cache-Control: no-store + apiFetch cache:no-store applied for hypothesis (a)."
        status: pass
      - kind: test
        ref: "python -m pytest -q -- 201/201 passed (no existing test previously asserted on Cache-Control headers)"
        status: pass
    human_judgment: true
    rationale: "Cannot force-confirm the WKWebView-caching hypothesis without live device access. Needs the user to reopen the Dashboard (after deploy) and confirm it now reads the real revenue/count, not zero."
  - id: T4
    description: "Full regression run after all 3 fixes"
    verification:
      - kind: test
        ref: "python -m pytest -q"
        status: pass
    human_judgment: false

# Metrics
duration: ~40min
completed: 2026-07-22
status: complete
---

# Quick Task 260722-q2m: Fix three live regressions Summary

**Added the missing `backgroundEdit` branch to `goBack()`, extended `/api/*` responses and every `apiFetch()` call to forbid caching (`Cache-Control: no-store` + fetch-level `cache: "no-store"`) after ruling out a backend/ORM bug via direct reproduction of the live Dashboard request, and traced the "Мой профиль" button's full call chain to the same caching root cause rather than a separate JS defect.**

## What was built

### Task 1 — `goBack()` missing `backgroundEdit` branch

`goBack()` (`frontend/app.js`) had no branch for `currentScreen === "backgroundEdit"`, so pressing back from the "Фон страницы" screen fell through to the final `else if (tg) { tg.close(); }` catch-all, closing the entire Mini App. Added a branch identical in shape to the existing `priceEdit`/`aboutEdit`/`settingsCompliance` branches, targeting `showScreen("settings")`.

Verified: `grep -n backgroundEdit frontend/app.js` shows the new branch; `node --check frontend/app.js` passes.

### Task 2 — "Мой профиль" button investigation

Traced the full call chain end to end: `settingsProfilePreviewRow`'s click handler -> `enterProfilePreview()` -> `loadSubscriberState()` -> `paintOfferIdentity()` -> `showScreen()`, and diffed commit `c64fcca` (quick-260722-pe9, the most recent change touching this exact chain) line by line.

**Finding: no thrown/uncaught exception exists anywhere in this chain.**
- `enterProfilePreview()`'s own fetch (`GET /api/blogger/settings`) has a `.catch()` that shows a visible alert on failure, and an explicit "not published yet" branch that also shows a visible alert -- neither is silent.
- `loadSubscriberState()`'s promise chain is `.then().then().catch()`; even if `paintOfferIdentity(data)` or `showScreen(screenName)` inside the second `.then()` threw synchronously, the rejection would be caught by the trailing `.catch()`, which falls back to `showScreen("offer")` -- always a visible screen change, never silence.
- `paintOfferIdentity()`'s new `c64fcca` code (the `new Image()` background preload) is guarded: `bgProbe.onerror` is a no-op that leaves the default background untouched; it never throws, and it runs asynchronously after `showScreen()` has already fired, so it cannot block navigation either way.
- All DOM refs used inside `paintOfferIdentity` (`offerChannelPhoto`, `offerChannelTitle`, `offerAbout`, `offerAboutBlock`, `offerSection`, `offerAcceptButton`, `offerConfirmCheckbox`) are queried at module load and exist in `frontend/index.html` (confirmed via `grep`).
- `enterProfilePreview()` already gates correctly on the server-computed `published` boolean and extracts the slug via `page_url`'s `startapp=` regex (this exact bug was already fixed by quick-260720-slg on 2026-07-20; today's code still matches that fix, no regression there).

Given no code-level bug reproduces a fully silent failure, and given `enterProfilePreview()`'s very first fetch (`GET /api/blogger/settings`) goes through the exact same `apiFetch()` helper with the exact same static, never-changing URL exposure just confirmed as the live root cause of BUG 3 (see Task 3 below), the most evidence-consistent explanation is the **same underlying cache-staleness root cause**, not a second, independent frontend defect -- e.g. a stale cached `published: false` response silently short-circuiting the preview into an alert path that reads as "nothing happened." No separate code change was made for Task 2; the Task 3 fix (`Cache-Control: no-store` + `apiFetch` `cache: "no-store"`, both apply project-wide, not endpoint-specific) already covers this fetch.

**Still needs live device confirmation**, flagged below.

### Task 3 — Dashboard shows zero despite confirmed data existing

Followed the plan's investigation order rather than jumping straight to the caching fix:

1. **Ruled out hypothesis (c) (backend/ORM bug reachable only through the request path).** Wrote a temporary reproduction test (added, run, then deleted -- not part of the permanent suite) that called the real `GET /api/blogger/dashboard` route through FastAPI's test client with the *exact* live query string (`period_start=2026-07-01T00:00:00.000Z&period_end=2026-08-01T00:00:00.000Z`, milliseconds + `Z` suffix included, matching how the frontend actually serializes dates) against a blogger seeded with 2 confirmed payments totaling 1000 inside that window. The route returned `{"revenue": 1000, "confirmed_count": 2, ...}` -- correct, matching the direct-Postgres-query result already established in the plan. This conclusively rules out a datetime-parsing/ORM-path-specific bug: the backend is correct end to end, through the real route, not just via raw SQL.
2. **Hypothesis (b) (frontend rendering bug)** was checked by reading `renderDashboard()`/`loadDashboard()` (`frontend/app.js` ~1612-1653) -- both are a direct passthrough (`dashboardRevenueValue.textContent = data.revenue + " ₽"`) with no transformation that could turn a correct non-zero body into a displayed zero.
3. **Hypothesis (a) (stale cached API response)** is therefore the only hypothesis consistent with every observed fact: the request logged as "200 OK" in Railway is real, but nothing rules out that log line being the *first-ever* hit for this exact URL (made before any payment was confirmed, when the true answer legitimately was zero) rather than the most recent viewing session's own request -- if Telegram's WKWebView served a cached copy of that first response for the current view without a real network round-trip, no fresh log line for the current view would even need to exist. This exact class of bug (WKWebView replaying a stale response for a URL it has seen before) is already documented and fixed once in this same codebase for the HTML shell (`app/main.py`'s `no_cache_shell` middleware docstring). The Dashboard's default month-scoped query string is uniquely exposed to this because it stays byte-for-byte identical for an entire calendar month, unlike most other endpoints.

**Fix applied:**
- Extended `no_cache_shell` (`app/main.py`) so any request path starting with `/api/` gets `Cache-Control: no-store` (stronger than the shell's `no-cache`: forbids keeping a cached copy at all, not just requiring revalidation) -- on top of the pre-existing `"/"`/`"/index.html"` handling, left unchanged.
- Set `cache: "no-store"` on every `apiFetch()` call (`frontend/app.js`) -- this project's own history shows a response header alone was not fully trusted for this exact bug class (the part-8 self-heal script needed the stronger *request-level* fetch flag to reliably force a real network hit), so the same proven mechanism is now applied to every API call, not just the shell's self-heal check.
- Bumped the cache-busting build marker to `20260722c` across all 4 sync points (`app-build` meta tag, `styles.css?v=`, `#build-marker` text, `app.js?v=`) per this project's own documented convention (`frontend/index.html`'s own comment) -- without this, the fix would be invisible to the self-heal/on-screen-marker loop this project relies on to confirm a real deploy landed. No deploy was performed as part of this quick task (out of scope here); this only prepares the code for one.

**Still needs live device confirmation** (see below) -- the caching hypothesis cannot be force-verified without a real WKWebView session.

### Task 4 — Full regression run

`.venv/bin/python -m pytest -q` (bare `python3` in this environment has no project dependencies installed) -- **201/201 passed**, run twice: once immediately after the middleware/apiFetch change, once again after the build-marker bump. No existing test asserted on `Cache-Control` headers, so this is a purely additive change with zero observed regression risk.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - missing critical functionality] Bumped the cache-busting build marker (`frontend/index.html`) to `20260722c`**
- **Found during:** Task 3, after the `apiFetch`/`app.js` change
- **Issue:** This project's own documented convention requires bumping the `app-build` meta tag, `#build-marker` text, and both `?v=` query strings together on any deploy touching `app.js`; skipping it would mean the very anti-staleness fix being shipped here would itself be invisible to the self-heal/build-marker mechanism this project relies on to confirm a real deploy landed -- directly undermining Task 3's own fix.
- **Fix:** Bumped all 4 occurrences from `20260722b` to `20260722c`.
- **Files modified:** `frontend/index.html`
- **Commit:** `66066fa`

No other deviations -- Tasks 1 and 3's code changes match the plan's described scope exactly; Task 2 concluded with no code change (see rationale above), which is itself the plan's own possible outcome ("Apply the minimal correct fix once the actual cause is found").

## Still needs live device confirmation (per plan's Output requirement)

1. **BUG 1 (goBack `backgroundEdit`):** confirm on a real device that pressing back from "Фон страницы" returns to Settings instead of closing the Mini App entirely.
2. **BUG 2 ("Мой профиль"):** confirm the button now opens the real subscriber preview. If it still silently does nothing after this deploy, the caching-based explanation is wrong and a genuine, still-undiscovered frontend bug remains -- re-investigate with device-level tooling (e.g. Safari Remote Web Inspector, per this project's own precedent) rather than re-guessing statically.
3. **BUG 3 (Dashboard zero):** confirm the Dashboard now shows the correct (non-zero) revenue/count for the current month. If it still shows zero after a confirmed fresh deploy (verify via the `20260722c` build marker on-screen), the caching hypothesis is also wrong, and the investigation should escalate to comparing the exact response body via device-level network inspection rather than log-based inference.
4. **Deployment itself** was not performed as part of this quick task -- these fixes need to actually reach Railway (`railway up --service web`, or the user's normal deploy flow) before any of the above can be confirmed live.

## Self-Check: PASSED

- FOUND: frontend/app.js (backgroundEdit branch, apiFetch cache:no-store)
- FOUND: app/main.py (no_cache_shell /api/* no-store branch)
- FOUND: frontend/index.html (build marker 20260722c, 4/4 occurrences)
- FOUND commit 13f3462 (fix: goBack backgroundEdit branch)
- FOUND commit b1887f4 (fix: /api/* no-store + apiFetch cache:no-store)
- FOUND commit 66066fa (chore: build marker bump)
- 201/201 tests passing, zero regressions
