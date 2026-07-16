---
phase: quick-260717-0sr
plan: 01
subsystem: api
tags: [fastapi, pydantic, mini-app-routing, telegram, d-05]

# Dependency graph
requires:
  - phase: Phase 1 (blogger onboarding/settings)
    provides: SettingsOut/get_settings() contract, resolve_own_blogger/get_or_create_blogger auto-create behavior
  - phase: Quick Task 260712-jjp
    provides: Prior returning-blogger entry-routing fix this task extends (D-05 blogger-flow-wins pattern)
provides:
  - SettingsOut.published server-computed boolean (blogger.slug is not None)
  - blogger_service.get_settings() published key, reused by all three GET/PATCH settings routes
  - Corrected initApp() no-start_param routing: Settings only when published=true, else resolveNonBloggerEntry()
affects: [mini-app-entry-routing, subscriber-cabinet, channel-picker, onboarding]

# Tech tracking
tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified:
    - app/api/schemas.py
    - app/services/blogger_service.py
    - tests/test_settings_and_gate.py
    - frontend/app.js

key-decisions:
  - "published is derived from the same slug-presence fact page_url already reflects (blogger.slug is not None) -- no new identity/ownership logic introduced"
  - "resolve_own_blogger / get_or_create_blogger auto-create behavior left untouched -- the fix is entry-routing only, not auth/ownership"
  - "start_param branch of initApp() left byte-for-byte unchanged -- an owner opening their own startapp link is always published, so response.ok was already correct there"

patterns-established:
  - "Server-computed routing booleans (published) rather than relying on HTTP status codes as an implicit signal, when an endpoint's 200 contract is shared by multiple distinct entity states"

requirements-completed: [D-05]

coverage:
  - id: D1
    description: "get_settings() dict and SettingsOut both carry a published boolean equal to blogger.slug is not None"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_published_false_for_channels_only_blogger"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_published_true_after_publish"
        status: pass
    human_judgment: false
  - id: D2
    description: "GET /api/blogger/settings still returns 200 for an established-but-unpublished blogger (200 contract unchanged, price/compliance editing intact)"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_published_false_for_channels_only_blogger"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_price_change_updates_and_settings_reflects_it"
        status: pass
    human_judgment: false
  - id: D3
    description: "initApp() no-start_param branch (Menu Button entry) routes to Settings only when published=true; otherwise delegates to resolveNonBloggerEntry() (channel picker / subscriber cabinet)"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js"
        status: pass
    human_judgment: true
    rationale: "The routing branch is statically verified (syntax check + code read confirms data.published gating replaces response.ok), but the actual three-way UX split (pure subscriber -> cabinet, mid-onboarding -> channel picker, published -> Settings) can only be confirmed by exercising the real Telegram Mini App per the plan's <human-check> verify step -- no headless JS test harness exists in this project for frontend/app.js."
  - id: D4
    description: "start_param branch of initApp() (owner revisiting their own startapp link) is unchanged"
    verification: []
    human_judgment: true
    rationale: "Confirmed by direct source diff -- the start_param branch's apiFetch/.then/.catch block is byte-for-byte identical before and after this change. No behavior changed, so nothing to assert against, but worth a human diff-eyeball given it borders the edited code."

duration: 15min
completed: 2026-07-17
status: complete
---

# Quick Task 260717-0sr: Fix Mini App entry routing (opening via the Menu Button) Summary

**A server-computed `published` boolean on GET /api/blogger/settings replaces `response.ok` as the Menu-Button entry routing signal, fixing every subscriber and mid-onboarding blogger being silently misrouted to the blogger Settings screen.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-07-17T00:41:00+03:00
- **Completed:** 2026-07-17T00:44:00+03:00
- **Tasks:** 2
- **Files modified:** 4

## Accomplishments
- `SettingsOut.published: bool` added in `app/api/schemas.py`, documented as a server-computed routing signal the client can never set
- `blogger_service.get_settings()` now includes `"published": blogger.slug is not None` in its dict, automatically propagating to all three routes that build `SettingsOut` from it (`GET /settings`, `PATCH /price`, `PATCH /compliance`)
- Two regression tests added to `tests/test_settings_and_gate.py`: `published=False` for a channels-only (never-published) blogger while the 200 contract is preserved, and `published=True` after a successful `POST /api/blogger/publish`
- `frontend/app.js` `initApp()`'s no-start_param branch now parses the response body and only shows Settings when `data.published` is true; every other case (not published, non-ok, network/parse error) falls through to `resolveNonBloggerEntry()` exactly as before
- `start_param` branch and `resolveNonBloggerEntry()`/`loadCabinet()`/`renderCabinetList()` left completely untouched, per the plan's explicit scope boundary

## Task Commits

Each task was committed atomically:

1. **Task 1: Expose server-computed `published` flag on the settings payload (backend)** - `4612041` (feat)
2. **Task 2: Route the no-start_param Menu-Button entry on `published` (frontend)** - `41821bd` (fix)

**Plan metadata:** commit handled separately by orchestrator per this quick task's constraints (SUMMARY.md/STATE.md/PLAN.md not committed by this agent).

## Files Created/Modified
- `app/api/schemas.py` - `SettingsOut` gains `published: bool` with no masking default, documented as server-computed and client-unsettable
- `app/services/blogger_service.py` - `get_settings()` dict gains `"published": blogger.slug is not None`, reusing the same slug-presence fact `page_url` already derives
- `tests/test_settings_and_gate.py` - two new regression tests: `test_settings_published_false_for_channels_only_blogger`, `test_settings_published_true_after_publish`
- `frontend/app.js` - `initApp()`'s no-start_param branch now branches on the parsed `published` flag instead of `response.ok`; comment above the branch updated to explain the auto-create-row root cause and the D-05 blogger-flow-wins-but-only-for-published-bloggers rationale

## Decisions Made
- Reused the existing slug-presence signal (`page_url` is non-null iff slug is set) rather than introducing a new identity/ownership check -- `published` is the explicit, self-documenting boolean form of the same fact
- Did not touch `resolve_own_blogger`, `get_or_create_blogger`, or `_resolve_owned_blogger` -- auto-create behavior (needed by `/channels`, `/onboarding-details`, `/publish` onboarding bootstrap) and ownership resolution stay exactly as-is
- Did not modify the `start_param` branch of `initApp()` -- an owner opening their own `startapp` link is always published, so that flow was already correct

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered
None. `.venv` lives in the main repo (`/Users/tema/Desktop/subscription_bot/.venv`), not inside this worktree, so all test runs used `/Users/tema/Desktop/subscription_bot/.venv/bin/python -m pytest` from the worktree's working directory.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- The Menu-Button misrouting bug (every subscriber landing on blogger Settings) is fixed at the routing-signal level; a real device/Telegram Mini App walkthrough (plan's `<human-check>` verify step) is the remaining confirmation step, not blocking further backend/frontend work.
- No blockers for Phase 04 remaining work (dashboard/support/billing live UAT tests, per STATE.md).

---
*Phase: quick-260717-0sr*
*Completed: 2026-07-17*

## Self-Check: PASSED

All modified files (`app/api/schemas.py`, `app/services/blogger_service.py`, `tests/test_settings_and_gate.py`, `frontend/app.js`) and this SUMMARY.md verified present on disk. Both task commits (`4612041`, `41821bd`) verified present in git log. Full test suite (`pytest -q`) confirmed green: 112 passed, 0 failed.
