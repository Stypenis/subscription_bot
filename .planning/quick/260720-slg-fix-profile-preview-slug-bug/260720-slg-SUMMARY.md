---
phase: quick-260720-slg
plan: 260720-slg
subsystem: ui
tags: [vanilla-js, mini-app, telegram, cache-busting]

# Dependency graph
requires:
  - phase: quick-260720-prv
    provides: "Мой профиль" Settings row calling enterProfilePreview(), built against an assumed data.slug field that GET /api/blogger/settings never actually returns
provides:
  - enterProfilePreview() now correctly gates on the server-computed `published` boolean and extracts the real slug from `page_url`'s `startapp=` query param via regex
  - Cache-busting build marker bumped to 20260720s across all 4 sync points
affects: [frontend-profile-preview, cache-busting-marker]

# Tech tracking
tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified:
    - frontend/app.js
    - frontend/index.html

key-decisions:
  - "Used the already-server-computed `published` boolean as the primary guard (matches SettingsOut's documented purpose for Mini App entry routing), extracting the slug value via regex against page_url's startapp= query param since the backend never sends slug as a standalone field."

patterns-established: []

requirements-completed: []

coverage:
  - id: D1
    description: "enterProfilePreview() correctly enters preview mode for an already-published blogger instead of always showing the 'publish first' alert"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js + grep verification of data.published/startapp= presence and data.slug absence (plan's own verification gate)"
        status: pass
    human_judgment: true
    rationale: "No automated test suite covers this frontend-only Mini App flow (no frontend test framework in this project); needs the user's live visual confirmation in Telegram that Мой профиль now opens the real preview for a published blogger."
  - id: D2
    description: "Cache-busting build marker bumped to 20260720s across all 4 sync points so the fix is loaded by Telegram's Mini App WebView"
    verification:
      - kind: unit
        ref: "grep -c 20260720s frontend/index.html == 4 && grep -c 20260720r frontend/index.html == 0 (plan's own verification gate)"
        status: pass
    human_judgment: false

# Metrics
duration: ~10min
completed: 2026-07-20
status: complete
---

# Quick Task 260720-slg: Fix profile-preview's slug bug Summary

**Fixed `enterProfilePreview()` to gate on the server-computed `published` boolean and extract the real slug from `page_url`'s `startapp=` param, instead of checking a `data.slug` field the settings endpoint never returns.**

## Performance

- **Duration:** ~10 min
- **Completed:** 2026-07-20T17:50:11Z
- **Tasks:** 2/2
- **Files modified:** 2

## Accomplishments
- "Мой профиль" no longer always shows "Сначала опубликуйте страницу" for an already-published blogger — the guard now checks `data.published` (which `GET /api/blogger/settings` actually returns) instead of the nonexistent `data.slug`.
- The actual slug value is now correctly recovered via regex against `page_url`'s `startapp=` query param, the only place it's embedded in the response.
- Cache-busting build marker bumped to `20260720s` across all 4 sync points (app-build meta tag, styles.css `?v=`, `#build-marker` text, app.js `?v=`) so Telegram's Mini App WebView picks up the fix.

## Task Commits

Each task was committed atomically:

1. **Task 1: Fix the slug extraction in enterProfilePreview()** - `6fdee57` (fix)
2. **Task 2: Bump cache-busting build marker** - `1ce6d11` (chore)

**Plan metadata:** committed separately by the orchestrator after this SUMMARY.

## Files Created/Modified
- `frontend/app.js` - `enterProfilePreview()`'s `.then()` callback now checks `data.published` + a regex match on `data.page_url` (`/[?&]startapp=([^&]+)/`) instead of the nonexistent `data.slug` field; extracted slug is decoded via `decodeURIComponent`.
- `frontend/index.html` - Build marker bumped `20260720r` → `20260720s` at all 4 sync points.

## Decisions Made
None beyond what the plan already specified — implemented the plan's `Target implementation` verbatim, since the plan documented the exact root cause (verified against `SettingsOut`/`blogger_service.get_settings()`) and the exact fix.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None. Mentally traced the regex against a real `page_url` shape (`https://t.me/some_bot?startapp=abc123`) and confirmed via a quick Node.js check that it correctly extracts `abc123` before committing Task 1 — this matches the plan's explicit request to double-check the regex against the real shape of `page_url`, not just assume it works.

## User Setup Required

None - no external service configuration required. This is a pure frontend fix with no backend/DB changes.

## Next Phase Readiness

Code fix and cache-bust are committed and verified locally (138/138 backend tests still pass, no backend files touched). Not yet deployed to Railway or visually reconfirmed by the user in Telegram — deployment is explicitly out of scope for this executor run (orchestrator handles deploy after review). Once deployed, ask the user to reopen "Мой профиль" in Telegram for an already-published blogger and confirm the real subscriber-view preview now opens instead of the "publish first" alert.

---
*Quick task: 260720-slg*
*Completed: 2026-07-20*

## Self-Check: PASSED

- FOUND: frontend/app.js
- FOUND: frontend/index.html
- FOUND: .planning/quick/260720-slg-fix-profile-preview-slug-bug/260720-slg-SUMMARY.md
- FOUND: commit 6fdee57
- FOUND: commit 1ce6d11
