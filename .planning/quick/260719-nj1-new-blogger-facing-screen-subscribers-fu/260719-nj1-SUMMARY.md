---
phase: quick-260719-nj1
plan: 01
subsystem: full-stack
tags: [subscribers, dashboard, dark-theme, migration]
status: complete
dependency-graph:
  requires: []
  provides:
    - subscriber-name-username-capture
    - subscribers-list-endpoint
    - subscribers-screen
  affects:
    - app/db/models.py
    - app/api/deps.py
    - app/api/subscriber.py
    - app/api/blogger.py
    - app/api/schemas.py
    - app/bot/handlers.py
    - app/services/subscriber_service.py
    - app/services/subscribers_service.py
    - frontend/index.html
    - frontend/app.js
tech-stack:
  added: []
  patterns:
    - Refresh-on-read, never-clobber-with-null name/username caching (mirrors existing channel_title/photo pattern)
    - New pure service module (subscribers_service.py) keeps dashboard_service.py's existing lists untouched
key-files:
  created:
    - app/db/migrations/versions/5aec6a53332d_add_subscriber_name_username.py
    - app/services/subscribers_service.py
    - tests/test_subscribers_screen.py
  modified:
    - app/db/models.py
    - app/api/deps.py
    - app/api/subscriber.py
    - app/api/blogger.py
    - app/api/schemas.py
    - app/bot/handlers.py
    - app/services/subscriber_service.py
    - tests/conftest.py
    - frontend/index.html
    - frontend/app.js
decisions:
  - "Name/username captured at BOTH the Mini App auth path (AuthenticatedBlogger now carries first_name/last_name/username from validated initData, reused by the subscriber auth path since both share get_current_blogger) AND the bot DM receipt-intake path (message.from_user) — the two real places a subscriber identity ever reaches the backend"
  - "get_or_create_subscriber uses a COALESCE-style guard: refreshes cached name/username on every touch but never overwrites a previously captured value with a later None (e.g. a user without a username visiting again doesn't wipe a username captured earlier from a different code path)"
  - "New endpoint GET /api/blogger/subscribers backed by a new pure app/services/subscribers_service.py::list_active_subscribers, kept separate from dashboard_service.py so the existing period-scoped joined/left/expiring_soon lists are untouched, per the user's explicit decision to NOT add this to the Dashboard directly"
  - "'Active' subscriber = Subscription.status == 'active' (grace/provisional/revoked excluded) — documented in the service"
  - "Frontend screen reuses the Dashboard's existing .dashboard-sub-list/.dashboard-sub-row/.dashboard-avatar/.dashboard-section-empty classes verbatim — zero new hardcoded colors, theme-safe by construction (no new dark-theme contrast risk)"
  - "Entry point: 'Все подписчики →' link on the Dashboard screen, under the revenue card (per user's own framing of the request)"
  - "Russian pluralization (день/дня/дней, месяц/месяца/месяцев) implemented in computeSubscriptionDuration for the 'с [date]' / duration display"
metrics:
  duration: ~35min
  completed: 2026-07-19
---

# Quick Task 260719-nj1: "Подписчики" Subscribers Screen Summary

New dedicated blogger-facing screen listing all currently-active subscribers with real Telegram name/username (previously never captured — dashboard showed a "Подписчик #123" placeholder) and how long each has been subscribed, per the user's explicit decision to keep this off the already-busy Dashboard.

## What Was Built

**Task 1 (commit `25d8f30`):** Added nullable `first_name`/`last_name`/`username` columns to the `Subscriber` model, via Alembic migration `5aec6a53332d` (down_revision `e15c7896161f`, the prior head).

**Task 2 (commit `ace4aac`):** Wired real capture of these fields at both points a subscriber's Telegram identity ever reaches the backend — the Mini App's validated-initData auth path (`app/api/deps.py`'s `AuthenticatedBlogger`, shared by blogger and subscriber routes alike) and the bot DM receipt-intake path (`app/bot/handlers.py`, `message.from_user`). `get_or_create_subscriber` (`app/services/subscriber_service.py`) refreshes the cached name/username on every touch without ever clobbering an already-captured value with a later `None`. Added `app/services/subscribers_service.py::list_active_subscribers` (pure function, ownership resolved by the caller) and `GET /api/blogger/subscribers` (`app/api/blogger.py`, reuses `_resolve_owned_blogger` — same IDOR boundary as `get_dashboard`) plus `SubscriberRowOut`/`SubscribersOut` schemas. New `tests/test_subscribers_screen.py` (289 lines) covers name capture, the never-clobber-with-null guard, active-only filtering + ordering, and the IDOR boundary. 125/125 tests pass.

**Task 3 (commit `03171f5`):** New `#subscribers-section` screen in `frontend/index.html`, reusing the Dashboard's existing `.dashboard-sub-list`/`.dashboard-sub-row`/`.dashboard-avatar`/`.dashboard-section-empty` classes verbatim (zero new hardcoded colors — theme-safe by construction, no new dark-theme contrast risk). Added a "Все подписчики →" entry-point link on the Dashboard screen, under the revenue card. `frontend/app.js` gained `loadSubscribers()`/`renderSubscribers()`/`renderSubscriberRow()` (fetch + render, name-fallback-chain, join date, and `computeSubscriptionDuration()` for a correctly-pluralized Russian duration string — день/дня/дней, месяц/месяца/месяцев). Back navigation returns to the Dashboard. Cache-busting build marker bumped to `20260719b` in all 4 required places.

## Deviations from Plan

None — plan executed exactly as written, strictly sequential (migration → capture/endpoint → frontend), per the plan's own execution recommendation.

## Verification

- Full suite: 125/125 tests pass (up from 121 pre-task, +4 net new covering this feature — test file itself is more extensive but several assertions share setup).
- `git diff --stat` across all three commits confirms only the files listed in `key-files` changed.
- IDOR boundary verified by test: `GET /api/blogger/subscribers` only ever returns the authenticated blogger's own subscribers, never trusts a client-supplied blogger id (mirrors `get_dashboard`'s existing pattern).

## Known Stubs

None.

## Threat Flags

- New read-only endpoint (`GET /api/blogger/subscribers`) exposes subscriber name/username/join-date to the owning blogger only — same trust boundary as the existing Dashboard lists, no new exposure surface. IDOR-safe by construction (ownership check identical to `get_dashboard`).

## Self-Check: PASSED

- FOUND: `app/db/migrations/versions/5aec6a53332d_add_subscriber_name_username.py`, `app/services/subscribers_service.py`, `tests/test_subscribers_screen.py` all present.
- FOUND: `app/db/models.py` Subscriber gains `first_name`/`last_name`/`username`.
- FOUND: `frontend/index.html` contains `#subscribers-section`; `frontend/app.js` contains `loadSubscribers`/`renderSubscribers`/`computeSubscriptionDuration`; build marker `20260719b` present.
- FOUND commits: `25d8f30` (Task 1), `ace4aac` (Task 2), `03171f5` (Task 3).
- FOUND: full test suite passes (125/125) in the project's `.venv`.

## Note on Session Interruption

The executing agent's connection was cut immediately after all three commits landed and tests were verified passing, right as it began writing this SUMMARY.md ("Now let's write the SUMMARY.md." was its last message). This file was reconstructed by the orchestrating session directly from `git log`/`git show` on the completed commits and a fresh `pytest -q` run in the same worktree (125 passed) — no code was written or altered to produce this summary, only documentation of already-verified, already-committed work.
