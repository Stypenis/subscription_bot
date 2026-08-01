---
phase: 05-white-label-per-blogger-bots
plan: 07
subsystem: auth
tags: [fastapi, aiogram, hmac, initdata, fernet, sqlalchemy, mini-app-auth]

# Dependency graph
requires:
  - phase: 05-02
    provides: "app/services/blogger_bot.py: encrypt_token/decrypt_token (Fernet, CorruptTokenError), create_or_replace_blogger_bot, get_by_webhook_secret, get_row"
provides:
  - "app/services/blogger_bot.get_active_bot_credentials: (blogger_bot_id, decrypted_token) list for status=active rows only, corrupt-row-safe"
  - "app/api/deps.get_current_blogger: bot-aware Mini App initData auth (platform-token fast path + active-blogger-bot fallback)"
  - "AuthenticatedBlogger.resolved_blogger_bot_id: int | None -- which BloggerBot row's token (if any) resolved this session"
  - "tests/conftest.sign_init_data(bot_token=...): optional param for signing initData with a non-platform token in tests"
affects: [05-03-webhook-routing, 05-04, 05-05, 05-06]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Auth-dependency fast-path/fallback pattern: try the overwhelmingly common credential first, only iterate a fallback credential set on ValueError -- avoids O(n) verify cost on the common path"

key-files:
  created:
    - tests/test_deps_bot_aware_auth.py
  modified:
    - app/api/deps.py
    - app/services/blogger_bot.py
    - tests/conftest.py

key-decisions:
  - "get_active_bot_credentials lives on the existing blogger_bot service module (not a new module) -- mirrors get_by_webhook_secret/get_row's query style and reuses decrypt_token verbatim, per the plan's constraint not to re-implement Fernet decryption"
  - "First-match-wins in the fallback loop (not exhaustive-verify-then-pick) -- platform token tried first so a platform-bot session structurally cannot fall through to a blogger-bot match; cross-key HMAC collision is a ~2^-256 event, documented inline as the threat model's mitigation reasoning (T-05-07-01)"
  - "sign_init_data's new bot_token kwarg defaults to TEST_BOT_TOKEN -- zero changes required to any of the dozens of existing call sites across the test suite"

patterns-established:
  - "Bot-aware Mini App auth: fast path against the platform token, fallback iterates only ACTIVE BloggerBot rows (never pending/revoked), first HMAC match wins, resolved credential id threaded onto the auth result as an additive/defaulted field so no existing route is forced to consume it"

requirements-completed: [D-02, D-05, D-10]

coverage:
  - id: D1
    description: "get_active_bot_credentials returns (blogger_bot_id, decrypted_token) for status=active BloggerBot rows only, skipping a row whose token fails to decrypt (CorruptTokenError) without raising, and returning [] when there are no active rows"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_active_bot_credentials_returns_only_active_rows_credentials"
        status: pass
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_active_bot_credentials_skips_corrupt_row_credentials"
        status: pass
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_active_bot_credentials_empty_when_no_active_rows_credentials"
        status: pass
    human_judgment: false
  - id: D2
    description: "A Mini App request signed by the PLATFORM bot token still authenticates exactly as before (regression), with resolved_blogger_bot_id None"
    requirement: "D-02"
    verification:
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_current_blogger_platform_token_regression"
        status: pass
    human_judgment: false
  - id: D3
    description: "A Mini App request signed by an ACTIVE blogger bot's own token now authenticates (previously a silent 401), with resolved_blogger_bot_id set to that BloggerBot row's id -- the D-02/D-10 subscriber-facing-via-blogger-bot path"
    requirement: "D-10"
    verification:
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_current_blogger_active_blogger_bot_new_path"
        status: pass
    human_judgment: false
  - id: D4
    description: "Genuinely invalid/unsigned initData still raises the unchanged 401 'Invalid initData'; initData signed by a non-active (pending/revoked) blogger bot token also still 401s"
    requirement: "D-02"
    verification:
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_current_blogger_invalid_init_data_still_401"
        status: pass
      - kind: unit
        ref: "tests/test_deps_bot_aware_auth.py::test_get_current_blogger_inactive_blogger_bot_still_401"
        status: pass
    human_judgment: false
  - id: D5
    description: "Full existing test suite (239 tests) stays green -- no route regressed by the added session dependency or the additive AuthenticatedBlogger field"
    verification:
      - kind: unit
        ref: "python -m pytest -q (239 passed)"
        status: pass
    human_judgment: false

# Metrics
duration: 12min
completed: 2026-08-01
status: complete
---

# Phase 05 Plan 07: Bot-Aware Mini App initData Auth (Gap Closure) Summary

**`get_current_blogger` now tries the platform bot token first, then falls back to iterating ACTIVE blogger bot tokens, closing the auth gap that silently 401'd every Mini App request opened through a blogger's own bot -- the entire D-02/D-10 subscriber-facing white-label flow.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-08-01T22:30:00Z
- **Completed:** 2026-08-01T22:42:34Z
- **Tasks:** 2 (both `tdd="true"`, RED test coverage combined into one commit, two separate GREEN commits)
- **Files modified:** 1 created (tests/test_deps_bot_aware_auth.py), 2 modified (app/api/deps.py, app/services/blogger_bot.py), 1 modified (tests/conftest.py)

## Accomplishments
- Added `get_active_bot_credentials(session)` to `app/services/blogger_bot.py`: returns `(blogger_bot_id, decrypted_token)` for every `status="active"` `BloggerBot` row, reusing the existing `decrypt_token` Fernet helper verbatim. A row whose token fails to decrypt (`CorruptTokenError`) is logged by id only and skipped rather than aborting the whole lookup. Documented the deliberate O(n)-over-active-bots MVP scaling limit inline (no cache/index built now).
- Made `app/api/deps.get_current_blogger` bot-aware: tries `settings.bot_token` first (fast path, unchanged behavior/regression-safe), and on `ValueError` iterates `get_active_bot_credentials`, trying each token until one HMAC-validates. The resolving bot's id is threaded onto a new `AuthenticatedBlogger.resolved_blogger_bot_id: int | None = None` field (additive/defaulted, no existing route forced to consume it). The `init_data.user is None` and replay-window (`MAX_INIT_DATA_AGE`) checks still run exactly once, after whichever token resolved the signature -- not duplicated per branch.
- Extended `tests/conftest.py`'s `sign_init_data` with an optional `bot_token: str = TEST_BOT_TOKEN` keyword (secret-key derivation + signature both use it), so tests can produce blogger-bot-signed initData without touching any of the dozens of existing call sites that only pass `first_name`/etc.
- 7 new tests in `tests/test_deps_bot_aware_auth.py`: 3 for the credentials helper (active-only, corrupt-row-skip, empty-list) and 4 for `get_current_blogger` (platform regression, new active-blogger-bot path with correct `resolved_blogger_bot_id`, invalid/unsigned still 401, inactive-bot-token still 401). Full suite (239 tests) stays green.

## Task Commits

Each task followed the plan's `tdd="true"` RED→GREEN flow:

1. **RED (both tasks' test coverage, combined into one commit, mirrors Plan 02's precedent):** `9aa4306` (test)
2. **Task 1: get_active_bot_credentials lookup helper (GREEN)** - `8d32d8c` (feat)
3. **Task 2: get_current_blogger bot-aware auth + resolved_blogger_bot_id (GREEN)** - `1e2e443` (feat)

## Files Created/Modified
- `tests/test_deps_bot_aware_auth.py` - 7 tests: 3 for `get_active_bot_credentials` (active-only rows, corrupt-row skip, empty list), 4 for `get_current_blogger` (platform regression, new blogger-bot path, invalid-401, inactive-bot-401)
- `app/services/blogger_bot.py` - new `get_active_bot_credentials(session)` helper, reusing `decrypt_token`
- `app/api/deps.py` - `get_current_blogger` restructured with platform-fast-path + active-bot-fallback loop; `AuthenticatedBlogger` gains `resolved_blogger_bot_id`; added `session: AsyncSession = Depends(get_session)` param
- `tests/conftest.py` - `sign_init_data` gains optional `bot_token` kwarg (backward compatible default)

## Decisions Made
- Combined both tasks' RED test coverage into a single `tests/test_deps_bot_aware_auth.py` commit rather than writing it incrementally per task, mirroring Plan 02's established precedent for this exact situation (both tasks' `<behavior>` specs were fully known upfront). The RED→GREEN gate sequence itself (`test(...)` commit, then two `feat(...)` commits after) is intact and verifiable in git log.
- First-match-wins in the fallback loop rather than validating every active token and picking the "best" one -- the plan's threat model reasoning (T-05-07-01) treats a cross-key HMAC collision as cryptographically negligible (~2^-256), and the platform token is always tried first, so a genuine platform-bot session structurally cannot be misattributed to a blogger bot. Restated this reasoning as an inline code comment per the plan's explicit requirement.
- Did not build any caching/indexing layer for the active-bot lookup (T-05-07-03/T-05-07-04 accept the O(n) cost and timing-side-channel as negligible at current scale) -- matches the plan's explicit "do not over-engineer" constraint.

## Deviations from Plan

None - plan executed exactly as written. Both tasks' `<action>` specs (helper shape, restructured `get_current_blogger`, `sign_init_data` extension, test coverage) were implemented as described on the first pass; no auto-fixes, no architectural questions, no auth gates encountered.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required. This is a pure code fix to an existing, already-deployed auth dependency; no new environment variables, no new dependencies (`grep -c "Fernet(" app/api/deps.py` returns 0, confirming Fernet decryption was reused via `blogger_bot.get_active_bot_credentials`, never re-implemented in `deps.py`).

## Next Phase Readiness
- The D-02/D-10 subscriber-facing-via-blogger-bot path is now functional end to end at the auth layer: a Mini App session opened through a blogger's own active bot authenticates and carries `resolved_blogger_bot_id` for any downstream handler that wants it (none currently consume it -- purely additive).
- Platform-bot sessions (blogger's own admin/dashboard use, and any pre-Phase-5 traffic) authenticate byte-for-byte as before -- confirmed via the regression test plus the full 239-test suite staying green.
- Real-device verification (the original trigger for this gap-closure plan) should be re-run against a deployed build to confirm the fix resolves the observed silent-401/confusing-empty-state behavior in production, once this plan is merged and deployed.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-01*

## Self-Check: PASSED

All created/modified files (app/api/deps.py, app/services/blogger_bot.py, tests/conftest.py, tests/test_deps_bot_aware_auth.py, this SUMMARY.md) and task commits (9aa4306, 8d32d8c, 1e2e443, 232f0c6) verified present on disk / in git log.
