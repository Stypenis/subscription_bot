---
phase: 05-white-label-per-blogger-bots
plan: 02
subsystem: bot
tags: [aiogram, fernet, cryptography, sqlalchemy, session-middleware, telegram-bot-api]

# Dependency graph
requires:
  - phase: 05-01
    provides: "BloggerBot ORM model, blogger_bot_token_encryption_key required setting, alembic migration"
provides:
  - "app/services/blogger_bot.py: encrypt_token/decrypt_token (Fernet, CorruptTokenError)"
  - "create_or_replace_blogger_bot (D-09 replace-not-patch CRUD), get_by_webhook_secret, get_row"
  - "mark_token_revoked (D-08: flips status, evicts cache, DMs blogger via platform bot)"
  - "get_blogger_bot: process-lifetime cached Bot resolver keyed by blogger_id"
  - "_revocation_detecting_middleware: centralized 401/TelegramUnauthorizedError detection per Bot instance"
  - "register_webhook (D-06: secret-in-path set_webhook + Mini App menu button)"
  - "close_all_blogger_bots wired into app/main.py's lifespan shutdown"
affects: [05-03-webhook-routing, 05-04, 05-05, 05-06]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "aiogram client-session request middleware (bot_instance.session.middleware(...)) for centralized cross-cutting Bot-API concerns, attached once at Bot-construction time -- not scattered per-call-site try/except"
    - "Process-lifetime in-memory cache (dict[int, Bot]) keyed by tenant id, with an explicit _evict helper called from every state-mutating write path (replace, revoke)"

key-files:
  created:
    - tests/test_blogger_bot.py
  modified:
    - app/services/blogger_bot.py
    - app/main.py

key-decisions:
  - "Combined Task 1 and Task 2's RED test coverage into a single tests/test_blogger_bot.py file/commit (rather than two separate RED commits per task) since both tasks' behavior specs were already fully known from the plan -- Task 1's GREEN and Task 2's GREEN remained two separate feat commits, satisfying the RED-then-GREEN gate sequence"
  - "get_blogger_bot raises a plain BloggerBotNotConfiguredError(Exception) for a blogger with no BloggerBot row, per the plan's 'clear error, not silently-broken Bot' requirement"
  - "register_webhook does not early-return when settings.public_base_url is unset (unlike app/main.py's _register_webhook) -- it's invoked explicitly at token-acceptance time by Plan 03, not at process startup, so the caller is expected to only invoke it once public_base_url is configured"

patterns-established:
  - "Revocation-detecting middleware pattern: attach once per cached Bot instance via functools.partial binding blogger_id, catch TelegramUnauthorizedError specifically (not the broader TelegramAPIError), call the shared revoke-and-notify helper, then re-raise"

requirements-completed: [D-05, D-06, D-08, D-09]

coverage:
  - id: D1
    description: "A blogger's raw bot token can be encrypted to bytes at rest and decrypted back exactly; foreign/corrupt bytes raise CorruptTokenError instead of a silent fallback"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_encrypt_decrypt_round_trip"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_decrypt_foreign_bytes_raises_corrupt_token_error"
        status: pass
    human_judgment: false
  - id: D2
    description: "create_or_replace_blogger_bot replaces (not patches) any existing row per blogger, keeping exactly one row with a fresh webhook_secret each call (D-09)"
    requirement: "D-09"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_create_or_replace_blogger_bot_creates_one_row"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_create_or_replace_blogger_bot_replaces_existing_row"
        status: pass
    human_judgment: false
  - id: D3
    description: "get_by_webhook_secret hit/miss lookup, and mark_token_revoked flips BloggerBot.status to revoked and DMs the blogger via the platform bot without ever interpolating the token/secret"
    requirement: "D-08"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_get_by_webhook_secret_hit_and_miss"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_mark_token_revoked_flips_status_and_notifies"
        status: pass
    human_judgment: false
  - id: D4
    description: "get_blogger_bot returns one cached, long-lived Bot per blogger (identical object on repeat calls) and raises a clear error for a blogger with no configured bot"
    requirement: "D-06"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_get_blogger_bot_returns_cached_identical_instance"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_get_blogger_bot_raises_for_missing_row"
        status: pass
    human_judgment: false
  - id: D5
    description: "The attached session middleware detects a 401 (TelegramUnauthorizedError) on any outbound call through a blogger Bot, flips status to revoked, and re-raises"
    requirement: "D-08"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_revocation_middleware_marks_token_revoked_and_reraises"
        status: pass
    human_judgment: false
  - id: D6
    description: "register_webhook sets the per-blogger webhook URL (secret-in-path) and the Mini App menu button on the blogger's own bot"
    requirement: "D-06"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_register_webhook_sets_secret_in_path_and_menu_button"
        status: pass
    human_judgment: false
  - id: D7
    description: "close_all_blogger_bots closes every cached Bot's session and empties the cache; wired into app/main.py's lifespan shutdown alongside scheduler.shutdown()"
    requirement: "D-06"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py::test_close_all_blogger_bots_empties_cache"
        status: pass
      - kind: unit
        ref: "grep -c close_all_blogger_bots app/main.py -> 1"
        status: pass
    human_judgment: false

duration: 9min
completed: 2026-08-01
status: complete
---

# Phase 05 Plan 02: White-Label Per-Blogger Bots -- Blogger Bot Service Summary

**`app/services/blogger_bot.py` -- Fernet-encrypted token CRUD (D-09 replace-not-patch), a process-lifetime cached-Bot resolver keyed by blogger_id, a centralized aiogram session middleware that detects a revoked token (401) and DMs the blogger via the platform bot (D-08), and per-blogger webhook + Mini App menu-button registration (D-06), all covered by 11 passing tests.**

## Performance

- **Duration:** 9 min
- **Started:** 2026-08-01T13:49:38Z
- **Completed:** 2026-08-01T13:58:29Z
- **Tasks:** 2 (both `tdd="true"`, RED test coverage combined into one commit, two separate GREEN commits)
- **Files modified:** 1 created (tests/test_blogger_bot.py), 2 modified (app/services/blogger_bot.py created via 2 GREEN commits, app/main.py)

## Accomplishments
- Built the full `app/services/blogger_bot.py` public surface specified in the plan: `encrypt_token`/`decrypt_token` (Fernet, `CorruptTokenError` on `InvalidToken`), `create_or_replace_blogger_bot` (D-09's replace-not-patch discipline -- deletes any existing row and inserts a fresh one with a new `secrets.token_urlsafe(32)` webhook_secret), `get_by_webhook_secret`, `get_row`, `mark_token_revoked` (D-08: flips status, evicts cache, DMs the owning blogger via the platform bot, never interpolating the token/secret)
- Added the process-lifetime `_bot_cache: dict[int, Bot]` and `get_blogger_bot` resolver: returns the identical cached `Bot` instance on repeat calls for the same blogger, builds+caches on first use, raises `BloggerBotNotConfiguredError` for a blogger with no row
- Implemented `_revocation_detecting_middleware` + `_build_bot`, attached once per blogger `Bot` instance at construction via `bot_instance.session.middleware(...)` (verified the exact aiogram 3.29.1 middleware callable signature `(make_request, bot, method)` directly against the installed package source before writing it, per the plan's source-verify instruction) -- catches `TelegramUnauthorizedError` specifically, calls `mark_token_revoked`, then re-raises
- Added `register_webhook` (D-06: secret-in-path `set_webhook` + `set_chat_menu_button` with a `WebAppInfo` Mini App menu button) and `close_all_blogger_bots` (guards each session close individually so one failure never skips the rest), wired the latter into `app/main.py`'s `lifespan()` shutdown alongside the existing `scheduler.shutdown(wait=False)`
- 11 new tests in `tests/test_blogger_bot.py` cover every behavior in both tasks' `<behavior>` blocks; full suite (212 tests) still green

## Task Commits

Each task followed the plan's `tdd="true"` RED→GREEN flow:

1. **RED (both tasks' test coverage, combined into one commit):** `e7e7dc1` (test)
2. **Task 1: Fernet encryption + BloggerBot CRUD (GREEN)** - `2423f82` (feat)
3. **Task 2: Bot-instance cache + resolver, 401-detection middleware, webhook/menu-button registration, shutdown close-all (GREEN)** - `2aebc2e` (feat)

## Files Created/Modified
- `tests/test_blogger_bot.py` - 11 tests covering encrypt/decrypt round-trip, CorruptTokenError, create-or-replace, webhook-secret lookup, mark_token_revoked, cached Bot identity, missing-row error, revocation middleware, register_webhook, close_all_blogger_bots
- `app/services/blogger_bot.py` - new module, full public surface per plan artifact list
- `app/main.py` - `from app.services import blogger_bot as blogger_bot_service` import; `await blogger_bot_service.close_all_blogger_bots()` added to `lifespan()`'s shutdown block, individually try/excepted like the existing `scheduler.shutdown()` call

## Decisions Made
- Combined both tasks' RED test coverage into a single `tests/test_blogger_bot.py` commit rather than writing it incrementally per task -- both tasks' `<behavior>` specs were fully known upfront from the plan, so writing the complete test file once avoided re-editing the same test module twice with no behavioral difference. The RED→GREEN gate sequence itself (`test(...)` commit, then `feat(...)` commit(s) after) is still intact and verifiable in git log.
- `get_blogger_bot` raises `BloggerBotNotConfiguredError` (a plain, undecorated `Exception` subclass) rather than a more specific HTTP-mapped exception -- the plan only required "a clear error, not a silently-broken Bot"; Plan 03's webhook route is expected to catch and map this to an appropriate response.
- `register_webhook` does not early-return when `settings.public_base_url` is unset, unlike `app/main.py`'s `_register_webhook` (which runs unconditionally at every app startup and must no-op when unconfigured). `register_webhook` is instead invoked explicitly, once, at token-acceptance time by Plan 03 -- the calling flow is expected to only reach this step once `public_base_url` is configured, mirroring how `_build_bot`/`get_blogger_bot` also assume a fully-configured environment.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Revocation-middleware test bypassed the middleware entirely**
- **Found during:** Task 2 verification (first full-suite run)
- **Issue:** The test originally monkeypatched `bot_instance.get_me` directly to raise `TelegramUnauthorizedError`. Since `get_me()` is a normal Python method being replaced wholesale, this bypassed `Bot.__call__` -> `session.__call__` -> the middleware chain entirely, so the assertion that `mark_token_revoked` actually ran via the attached middleware was not being genuinely exercised (it happened to pass only because the test called `mark_token_revoked`'s effect indirectly through a path that never touched the middleware).
- **Fix:** Patched `bot_instance.session.make_request` instead (the actual innermost callable the middleware manager wraps via `wrap_middlewares`), confirmed via reading the installed aiogram 3.29.1 source (`BaseSession.__call__`, `RequestMiddlewareManager.wrap_middlewares`) that this is the correct interception point.
- **Files modified:** tests/test_blogger_bot.py
- **Verification:** `python -m pytest tests/test_blogger_bot.py -x -q` -- 11/11 pass, test now genuinely exercises the attached middleware.
- **Committed in:** `2aebc2e` (part of Task 2's GREEN commit)

**2. [Rule 1 - Bug] register_webhook test failed on settings.public_base_url being None**
- **Found during:** Task 2 verification
- **Issue:** `tests/conftest.py` does not set `PUBLIC_BASE_URL`, so `settings.public_base_url` is `None` in the test environment by default -- `register_webhook`'s `WebAppInfo(url=settings.public_base_url)` raised a pydantic `ValidationError` (url must be a string, got None) rather than exercising the intended behavior.
- **Fix:** The test monkeypatches `blogger_bot_service.settings.public_base_url` to a fake URL before calling `register_webhook`, mirroring the existing precedent in `tests/test_start_command.py` (which does the same per-test monkeypatch rather than a global conftest env var, since some tests deliberately need it `None`).
- **Files modified:** tests/test_blogger_bot.py
- **Verification:** `python -m pytest tests/test_blogger_bot.py -x -q` -- passes.
- **Committed in:** `2aebc2e` (part of Task 2's GREEN commit)

---

**Total deviations:** 2 auto-fixed (both Rule 1 -- test-correctness bugs found while verifying Task 2, no production-code scope creep).
**Impact on plan:** Both fixes were to the test file only (making the tests genuinely verify what they claim to), not to `app/services/blogger_bot.py`'s production logic, which matched the plan's action/behavior spec on the first implementation pass for both tasks.

## Issues Encountered
None beyond the two auto-fixed test issues documented above.

## User Setup Required

None new for this plan. Per Plan 01's `05-01-SUMMARY.md`, `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` must still be set on Railway's `web` service before this module can boot in production -- confirmed as **not yet set** as of Plan 01's completion. This plan's code (`Fernet(settings.blogger_bot_token_encryption_key.encode())` at module import time) makes that requirement load-bearing the moment this module is imported by `app/main.py` -- deploying Plan 02 without that env var set will crash the app at startup. This blocker was already flagged in Plan 01's summary and remains open; it must be resolved before any Plan 02+ deploy.

## Next Phase Readiness
- `app/services/blogger_bot.py`'s full public surface (encrypt/decrypt, create-or-replace CRUD, cached Bot resolver, centralized 401-detection+revoke+notify, per-blogger webhook+menu-button registration, shutdown close-all) is ready for Plan 03's webhook routing (`get_by_webhook_secret` + `get_blogger_bot` resolve the request; `register_webhook` is called once at token-acceptance time) and for Plans 04/05/06's call-site migrations (each subscriber-facing send site resolves a bot via `get_blogger_bot` instead of importing the platform singleton).
- Blocker carried forward from Plan 01, still open: `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` must be set on Railway's `web` service before any Plan 02+ code is deployed, or the app will fail to boot.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-01*

## Self-Check: PASSED

All created/modified files (app/services/blogger_bot.py, tests/test_blogger_bot.py, app/main.py, this SUMMARY.md) and task commits (e7e7dc1, 2423f82, 2aebc2e, 37d07fa) verified present on disk / in git log.
