---
phase: 05-white-label-per-blogger-bots
plan: 09
subsystem: bot
tags: [aiogram, fastapi, white-label, gap-closure, tdd]

# Dependency graph
requires:
  - phase: 05-02
    provides: "app/services/blogger_bot.py: get_blogger_bot, BloggerBotNotConfiguredError, CorruptTokenError"
  - phase: 05-04
    provides: "sweep_expired_resubmissions/sweep_renewal_grace resolve per-blogger bot pattern, adapted here into a raise-503-instead-of-skip variant for a single-request call site"
  - phase: 05-08
    provides: "CHAT_ADMIN_REQUIRED investigation that found and deferred this exact bug (app/api/subscriber.py::get_invite_link hardcoded the platform bot)"
provides:
  - "app/api/subscriber.py::get_invite_link now resolves the target blogger's own bot via blogger_bot_service.get_blogger_bot before minting, with an explicit 503 guard on the two resolution failure modes"
  - "The 'unresolvable-bot -> raise 503' shape for a single-live-subscriber-request call site, distinct from both the sweep skip-and-continue pattern (05-04) and the status-poll bool-fallback pattern (05-08's _live_bot_is_channel_admin)"
affects: [05-white-label-per-blogger-bots]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Single-request bot resolution guard: try/except around blogger_bot_service.get_blogger_bot immediately after subscriber resolution, raising HTTPException 503 on (BloggerBotNotConfiguredError, CorruptTokenError) rather than falling through to a platform-bot default or a bare 500 -- the third documented shape alongside the sweep skip-and-continue (05-04) and status-poll bool-fallback (05-08) patterns"

key-files:
  created: []
  modified:
    - app/api/subscriber.py
    - tests/test_invite_link.py

key-decisions:
  - "503 Service Unavailable chosen over 404/500/silent-fallback: this is a single live subscriber request with no 'next blogger' to fall through to (unlike the sweep pattern), and unlike the status-poll _live_bot_is_channel_admin there is no safe bool fallback to return -- 503 reads as 'retry later', distinct from the file's existing 404s which describe a permanent fact about the caller"
  - "Platform bot import (app/bot/bot.py's bot singleton) retained in app/api/subscriber.py -- post_support_message is a confirmed live consumer (D-11: blogger-facing messaging stays on the platform bot), verified via grep after editing"
  - "tests/test_invite_link.py extended, not replaced -- new _mock_get_blogger_bot(monkeypatch) helper mirrors tests/test_join_detection.py's exactly, retargeted at app.api.subscriber's module namespace"

requirements-completed: [D-02, D-10]

coverage:
  - id: D1
    description: "get_invite_link resolves the target blogger's own bot via blogger_bot_service.get_blogger_bot and mints through it -- the platform bot's create_chat_invite_link is never awaited for a resolved-bot request"
    requirement: "D-02"
    verification:
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_mints_via_bloggers_own_bot_not_platform_bot"
        status: pass
    human_judgment: false
  - id: D2
    description: "An unresolvable blogger bot (BloggerBotNotConfiguredError or CorruptTokenError) produces a 503, never a silent platform-bot fallback and never an uncaught 500"
    requirement: "D-10"
    verification:
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_returns_503_when_blogger_bot_not_configured"
        status: pass
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_returns_503_when_blogger_bot_token_corrupt"
        status: pass
    human_judgment: false
  - id: D3
    description: "The four pre-existing invite-link behaviors (fresh mint, already-member no-mint, IDOR 404, unban-before-mint) remain behaviorally unchanged with the resolver mocked"
    verification:
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_mints_fresh_link_for_non_member_confirmed_subscriber"
        status: pass
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_reports_already_member_without_minting"
        status: pass
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_scoped_to_callers_own_subscription"
        status: pass
      - kind: unit
        ref: "tests/test_invite_link.py#test_invite_link_unbans_kicked_subscriber_before_minting"
        status: pass
    human_judgment: false

# Metrics
duration: 20min
completed: 2026-08-02
status: complete
---

# Phase 05 Plan 09: Invite-link resolves blogger's own bot Summary

**Fixed `POST /api/subscriber/invite-link` to mint via the calling blogger's OWN bot (resolved through `blogger_bot_service.get_blogger_bot`) instead of the hardcoded platform bot singleton, with an explicit 503 (not a silent fallback, not a 500) when that bot is unresolvable — closing the fourth and last platform-bot-hardcoding gap 05-08's investigation deferred.**

## Performance

- **Duration:** 20 min
- **Started:** 2026-08-02T02:20:00Z (approx, session start)
- **Completed:** 2026-08-02
- **Tasks:** 1 completed (TDD: RED + GREEN)
- **Files modified:** 2

## Accomplishments
- `get_invite_link` now resolves `blogger_bot_service.get_blogger_bot(session, blogger.id)` before minting, and passes that resolved bot into `subscriber_service.mint_invite_link` — the "Перейти в канал" retry-tap now genuinely uses the credentials that hold channel-admin rights under white-label (D-02/D-10)
- `BloggerBotNotConfiguredError`/`CorruptTokenError` both produce a 503 "Blogger bot unavailable" — the route's first-ever 5xx, deliberately distinct from its existing 404s (which describe permanent facts about the caller, not transient bot state)
- `tests/test_invite_link.py` extended with a `_mock_get_blogger_bot` helper (mirroring `tests/test_join_detection.py`), all 4 pre-existing tests updated to mock the resolver, and 3 new regression tests added — one of which specifically proves the platform bot's `create_chat_invite_link` is NOT awaited when the resolver returns a distinct stand-in bot, the actual point of this plan
- Platform bot import retained with its live consumer (`post_support_message`, D-11) confirmed via grep

## Task Commits

Each task was committed atomically (TDD: RED then GREEN):

1. **Task 1 RED: add failing regression tests** - `cba4eed` (test)
2. **Task 1 GREEN: resolve blogger's own bot, 503 on unresolvable** - `664ae22` (feat)

**Plan metadata:** commit pending (docs: complete plan)

## Files Created/Modified
- `app/api/subscriber.py` - `get_invite_link` resolves the blogger's own bot via `blogger_bot_service.get_blogger_bot`, raises 503 on `(BloggerBotNotConfiguredError, CorruptTokenError)`, mints via the resolved bot; adds `import logging` + module `logger`; adds `blogger_bot_service` import alias; platform `bot` import retained for `post_support_message`
- `tests/test_invite_link.py` - adds `_mock_get_blogger_bot(monkeypatch)` helper; updates all 4 existing tests to mock the resolver; adds 3 new tests (mints via own bot not platform bot, 503 on not-configured, 503 on corrupt token)

## Decisions Made
- 503 over 404/500/silent-fallback for the unresolvable-bot path — see key-decisions in frontmatter for full reasoning (single-request, no fallthrough, no safe bool default)
- Kept the mint call (`subscriber_service.mint_invite_link(session, blogger_bot, subscriber, blogger)`) on one line to match the plan's exact verification grep pattern (`mint_invite_link(session, blogger_bot,`) rather than the more conventionally-wrapped multi-line form

## Deviations from Plan

None — plan executed exactly as written. Every read_first file, action step, and verification grep in 05-09-PLAN.md was followed as specified; the only in-flight adjustment was reformatting one function call from multi-line to single-line to satisfy the plan's own literal verification grep, which is not a deviation from intent.

## Issues Encountered
None.

## User Setup Required
None — no external service configuration required, no migration, no new dependency.

## Next Phase Readiness
This closes the fourth and final known platform-bot-hardcoding gap for Phase 05 (white-label-per-blogger-bots), all four of which trace back to 05-08's investigation. Full suite is green at 255 passing (252 baseline + 3 new). No further known gaps of this class remain in this phase; ready for phase-level verification/UAT.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-02*

## Self-Check: PASSED

- FOUND: app/api/subscriber.py
- FOUND: tests/test_invite_link.py
- FOUND: .planning/phases/05-white-label-per-blogger-bots/05-09-SUMMARY.md
- FOUND: cba4eed (test commit)
- FOUND: 664ae22 (feat commit)
