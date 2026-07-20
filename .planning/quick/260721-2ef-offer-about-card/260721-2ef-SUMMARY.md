---
quick_id: 260721-2ef
status: complete
subsystem: subscriber-facing Mini App (offer screen)
tags: [frontend, subscriber-offer, markup-restructure]
dependency-graph:
  requires: [".screen__label + .card-white pattern (existing, from the Оферта block)"]
  provides: ["#offer-about-block wrapper owning offer-about's visibility"]
  affects: ["#offer-section markup", "app.js offer-identity toggle block"]
tech-stack:
  added: []
  patterns: [".screen__label + .card-white labeled-card pattern reused verbatim, no new CSS"]
key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/app.js
decisions:
  - "Kept a single wrapper (#offer-about-block) owning visibility rather than toggling hidden on both the label and the card separately, so About stays all-or-nothing exactly as it was before (bare #offer-about hidden when empty)"
  - "Bumped all 4 cache-busting sync points (app-build meta, styles.css?v=, #build-marker text, app.js?v=) even though the plan's Task 2 only named the two ?v= markers — matches the file's own comment and the established project convention confirmed in commit d3b8f84 (260720-off)"
metrics:
  duration: "~15 min"
  completed: 2026-07-21
---

# Quick Task 260721-2ef: Offer screen "О себе" about card Summary

Restructured the subscriber-facing offer screen's "О себе" about text from a bare floating `<p>` into a labeled white card (`.screen__label` + `.card-white`), matching the existing "Оферта" block directly below it, so it no longer renders as unstyled text sandwiched between two properly-carded sections.

## What changed

**`frontend/index.html`:** Replaced the bare `<p class="offer-body hidden" id="offer-about"></p>` with a new `#offer-about-block` wrapper `<div>` containing a `<div class="screen__label">О себе</div>` and a `<div class="card-white">` holding the same `<p class="offer-body" id="offer-about">`. The wrapper (not the inner `<p>` anymore) carries the `hidden` class as its initial/empty state, so visibility stays all-or-nothing — when the blogger has no About text, the label and card both disappear together, matching the prior behavior exactly. No new CSS was added; `.screen__label` and `.card-white` are reused verbatim from the existing "Оферта" block pattern.

**`frontend/app.js`:** Added `var offerAboutBlock = document.getElementById("offer-about-block");` next to the existing `offerAbout` declaration. In the offer-identity toggle block (inside the function that paints `/api/subscriber/state` data onto `#offer-section`), both `hidden`-class add/remove calls now target `offerAboutBlock` instead of `offerAbout`; the `offerAbout.textContent` assignments are unchanged.

**Cache-busting (`frontend/index.html`):** bumped all 4 sync points (`app-build` meta tag, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720u` to `20260720v`.

## Verification performed

- `node --check frontend/app.js` → passed.
- `grep -c 'offer-about-block' frontend/index.html` → 1 (expected).
- `grep -c 'offerAboutBlock' frontend/app.js` → 3 (1 declaration + 2 toggle uses, expected).
- `grep -n 'id="offer-about"' frontend/index.html` → confirmed `class="offer-body"` only, no `hidden` on the inner `<p>` anymore.
- `PYTHONPATH=. .venv/bin/pytest -q` → 139/139 passed (pure frontend/JS change, no test count regression from the last STATE.md entry).
- `grep -c 'v=20260720v' frontend/index.html` → 2 (expected); `grep -c 'v=20260720u' frontend/index.html` → 0 (expected).
- Deployed via `railway up --service web`; polled `curl -s https://web-production-ce857.up.railway.app/index.html | grep -o 'v=2026[0-9a-z]*'` until it returned `v=20260720v` — confirmed live.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - missing critical functionality] Bumped all 4 build-marker sync points instead of only the 2 named in the plan**
- **Found during:** Task 2
- **Issue:** the plan's Task 2 only named the two `?v=` markers (styles.css line 12, app.js line ~544). The file's own inline comment (lines 8-11) explicitly says the `app-build` meta tag and `#build-marker` on-screen text must be bumped "at the same time" as the `?v=` markers — this is the established, hard-won project convention (self-heal script reads the meta tag, the user reads the on-screen marker to confirm which build is live). Leaving those two stale would silently break that mechanism for this deploy while looking correct against the plan's literal verify commands.
- **Fix:** bumped `app-build` meta content, `#build-marker` div text, and both `?v=` markers together, matching the exact pattern of commit d3b8f84 (260720-off).
- **Files modified:** `frontend/index.html`
- **Commit:** 50aab92

No other deviations — Task 1's markup/JS changes matched the plan's "Target implementation" exactly, byte for byte.

## Known Stubs

None.

## Threat Flags

None. Pure markup/visibility restructure on an already-rendered, read-only field (`data.about`, sourced from the existing `GET /api/subscriber/state` response) — no new endpoint, no new trust boundary, no new user input.

## Self-Check: PASSED

- `frontend/index.html` — FOUND, `#offer-about-block` wrapper present with `.screen__label` "О себе" + `.card-white` + `#offer-about`; build marker `20260720v` present at all 4 sync points.
- `frontend/app.js` — FOUND, `offerAboutBlock` declared and used in both toggle branches.
- Commits `a425872`, `50aab92` — both present in `git log --oneline`.
- Live curl confirms `v=20260720v` served from `https://web-production-ce857.up.railway.app/index.html`.
