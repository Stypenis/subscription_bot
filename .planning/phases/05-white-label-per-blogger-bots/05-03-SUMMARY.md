---
phase: 05-white-label-per-blogger-bots
plan: 03
subsystem: bot
tags: [aiogram, fastapi, telegram-bot-api, webhook, fernet]

# Dependency graph
requires:
  - phase: 05-02
    provides: "app/services/blogger_bot.py: encrypt/decrypt, create_or_replace_blogger_bot (D-09), get_by_webhook_secret, get_row, get_blogger_bot (cached resolver), register_webhook, 401-detection middleware"
provides:
  - "app/bot/handlers.py: bot_token_router (_blogger_awaiting_bot_token TTL filter + on_bot_token handler) -- validates an armed blogger's candidate token via getMe, stores it encrypted, deletes it from chat history on both success/failure, registers webhook+menu button, advances to the admin-rights step"
  - "app/main.py: POST /webhook/telegram/blogger/{webhook_secret} -- resolves an active BloggerBot row by secret and feeds the shared Dispatcher through the blogger's own Bot instance"
  - "app/api/blogger.py: POST /bot-setup/arm (arms Blogger.bot_setup_started_at), GET /bot-setup-status (BloggerBot.status + bot_username + fail-safe live admin recheck on the blogger's own bot)"
affects: [05-04, 05-05, 05-06]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Short-TTL, explicit arm-flag state machine for a one-shot chat-message intake flow (Blogger.bot_setup_started_at), mirroring the codebase's existing DB-row-as-state-machine convention rather than introducing aiogram FSM"
    - "Throwaway Bot(token=candidate) constructed purely to call getMe() as the authoritative token-validation step, closed immediately after (session.close()) regardless of outcome -- shape-matching (regex pre-filter) is only a cheap gate, never treated as proof"

key-files:
  created:
    - tests/test_bot_token_intake.py
    - tests/test_blogger_webhook.py
  modified:
    - app/bot/handlers.py
    - app/main.py
    - app/api/blogger.py
    - app/api/schemas.py

key-decisions:
  - "Combined all three tasks' RED test coverage into one commit (tests/test_bot_token_intake.py + tests/test_blogger_webhook.py), same precedent as Plan 02's SUMMARY -- each task's <behavior>/<acceptance_criteria> was fully specified upfront, so writing the full test surface once avoided re-editing the same files three times with no behavioral difference. The RED-then-GREEN gate sequence itself is still intact and verifiable in git log (one test(...) commit, three feat(...) commits after)."
  - "The chat confirmation reply after a valid token is accepted reuses 05-UI-SPEC.md's Screen C body copy verbatim (with bot_username/channel_name substituted) rather than inventing new prose, per the plan's explicit instruction not to invent copy beyond what UI-SPEC specifies."
  - "register_webhook is monkeypatched as a whole (AsyncMock) in the valid-token test rather than mocking bot_instance.set_webhook/set_chat_menu_button individually -- the acceptance criteria only requires asserting register_webhook was called with the right arguments, and Plan 02's own test suite already covers register_webhook's internal Telegram-call shape in isolation."

requirements-completed: [D-03, D-04, D-05, D-06, D-07, D-09]

coverage:
  - id: D1
    description: "_blogger_awaiting_bot_token filter is True only for a Blogger whose bot_setup_started_at is set and within the 30-minute TTL; False for a never-armed blogger, an expired arm, or an unrelated Telegram user with no Blogger row at all"
    requirement: "D-04"
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_filter_true_when_armed_and_within_ttl"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_filter_false_when_never_armed"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_filter_false_when_arm_expired"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_filter_false_for_unrelated_message"
        status: pass
    human_judgment: false
  - id: D2
    description: "A valid token (getMe mocked success) creates an active BloggerBot row, deletes the token message from chat history, clears the arm flag, and registers the webhook+menu button"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_valid_token_creates_active_row_deletes_message_registers_webhook"
        status: pass
    human_judgment: false
  - id: D3
    description: "An invalid token (getMe mocked to raise TelegramUnauthorizedError) still deletes the message from chat history, replies with the error copy, leaves the flow armed, and creates no BloggerBot row; a shape-garbage candidate never even calls getMe"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_invalid_token_deletes_message_replies_error_no_row_stays_armed"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_garbage_shaped_text_never_calls_get_me"
        status: pass
    human_judgment: false
  - id: D4
    description: "A resubmission after an existing (e.g. revoked) BloggerBot row replaces it with a fresh row (new webhook_secret, new bot_username, active status) rather than patching in place"
    requirement: "D-09"
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_resubmission_after_existing_row_replaces_it"
        status: pass
    human_judgment: false
  - id: D5
    description: "POST /webhook/telegram/blogger/{webhook_secret} resolves the correct per-blogger Bot for an active secret and feeds the shared Dispatcher; an unknown or not-yet-active secret is rejected with 403"
    requirement: "D-06"
    verification:
      - kind: unit
        ref: "tests/test_blogger_webhook.py::test_blogger_webhook_valid_active_secret_feeds_dispatcher"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_webhook.py::test_blogger_webhook_rejects_unknown_secret"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_webhook.py::test_blogger_webhook_rejects_pending_not_yet_active_secret"
        status: pass
    human_judgment: false
  - id: D6
    description: "POST /bot-setup/arm sets Blogger.bot_setup_started_at for the owner-resolved blogger; GET /bot-setup-status returns 'none' with no row, and 'active' + bot_username once a row is active, without a live Telegram call until status is active; both endpoints reject a non-owner request"
    requirement: "D-04"
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_arm_sets_bot_setup_started_at"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_status_returns_none_with_no_row"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_status_returns_active_with_bot_username_no_live_call_until_active"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py::test_status_endpoint_rejects_non_owner"
        status: pass
    human_judgment: false

duration: ~15min
completed: 2026-08-02
status: complete
---

# Phase 05 Plan 03: White-Label Per-Blogger Bots -- Token-Handoff Onboarding Backend Summary

**A new aiogram router validates an armed blogger's BotFather token via `getMe`, stores it Fernet-encrypted, deletes it from chat history on every path, and registers the blogger's own webhook + Mini App menu button; a second FastAPI webhook route resolves per-blogger Bots by secret; two owner-gated API endpoints back the Mini App's arm/poll flow -- all covered by 15 passing tests.**

## Performance

- **Duration:** ~15 min
- **Started:** 2026-08-02T00:12:00Z (approx, context gathering)
- **Completed:** 2026-08-02T00:17:38Z
- **Tasks:** 3 (Tasks 1-2 `tdd="true"`, RED test coverage combined into one commit; Task 3 `type="auto"`)
- **Files modified:** 2 created (tests/test_bot_token_intake.py, tests/test_blogger_webhook.py), 4 modified (app/bot/handlers.py, app/main.py, app/api/blogger.py, app/api/schemas.py)

## Accomplishments
- Built `bot_token_router` in `app/bot/handlers.py`: `_blogger_awaiting_bot_token` (30-minute TTL armed-filter, identity strictly bound to `message.from_user.id`) and `on_bot_token` (regex pre-filter → throwaway `Bot(token=candidate).get_me()` as the authoritative validation → `create_or_replace_blogger_bot` (D-09 replace-not-patch) → `message.delete()` on both success/failure paths (D-05) → `register_webhook` + status flip to `"active"` (D-06) → chat reply advancing to the admin-rights step, reusing UI-SPEC's Screen C copy verbatim, targeting the blogger's OWN bot (D-03))
- Registered `bot_token_router` in `app/main.py` ahead of `commission_receipt_router`/`receipt_router` so an armed blogger's next message is always claimed here first
- Added the second webhook route `POST /webhook/telegram/blogger/{webhook_secret}` in `app/main.py`: looks up an active `BloggerBot` row by secret (403 on unknown/inactive), resolves the per-blogger `Bot` via `get_blogger_bot`, feeds `dp.feed_update` with `context={"bot": bot_instance}` (mirrors RESEARCH.md Pattern 2's aiogram-recommended shape)
- Added two owner-gated endpoints to `app/api/blogger.py`: `POST /bot-setup/arm` (arms `Blogger.bot_setup_started_at`) and `GET /bot-setup-status` (`status`/`bot_username` from `BloggerBot`, plus `bot_is_channel_admin` via a new `_live_bot_is_channel_admin` helper mirroring `_live_bot_is_admin`'s exact fail-safe bucket shape but pointed at the blogger's own resolved bot -- skipped entirely until status is `"active"` and a channel is linked, so no live Telegram round-trip happens before then)
- Added `BotSetupArmOut`/`BotSetupStatusOut` response schemas to `app/api/schemas.py`
- 15 new tests across `tests/test_bot_token_intake.py` and `tests/test_blogger_webhook.py`; full suite (227 tests) green; `python -c "from app.main import app"` imports cleanly

## Task Commits

Each task followed the plan's `tdd="true"`/`auto` flow:

1. **RED (all three tasks' test coverage, combined into one commit):** `409cdd4` (test)
2. **Task 1: Token-intake router (GREEN)** - `bc5ab53` (feat)
3. **Task 2: Per-blogger webhook route (GREEN)** - `780f124` (feat)
4. **Task 3: Owner-gated arm + bot-setup-status API endpoints (GREEN)** - `8358168` (feat)

## Files Created/Modified
- `tests/test_bot_token_intake.py` - 12 tests: filter (armed/expired/unrelated), handler (valid/invalid/garbage-shaped/resubmission), arm + status endpoints (including ownership rejection)
- `tests/test_blogger_webhook.py` - 3 tests: valid active secret feeds the resolved blogger bot, unknown secret 403, pending (not-yet-active) secret 403
- `app/bot/handlers.py` - `bot_token_router` (`_blogger_awaiting_bot_token`, `on_bot_token`), new imports (`re`, `timedelta`, `TelegramUnauthorizedError`, `BloggerBot`, `blogger_bot_service`)
- `app/main.py` - `bot_token_router` import + registration (before `commission_receipt_router`), new `blogger_telegram_webhook` route, `async_session_maker` import
- `app/api/blogger.py` - `arm_bot_setup`, `_live_bot_is_channel_admin`, `get_bot_setup_status`; new imports (`timezone`, `BotSetupArmOut`, `BotSetupStatusOut`, `blogger_bot_service`)
- `app/api/schemas.py` - `BotSetupArmOut`, `BotSetupStatusOut`

## Decisions Made
- Combined all three tasks' RED test coverage into a single commit (same precedent as Plan 02) -- each task's behavior was fully specified in the plan upfront, so writing the complete test surface once avoided redundant re-edits. The RED→GREEN gate sequence remains verifiable in git log (one `test(...)` commit followed by three `feat(...)` commits).
- The post-acceptance chat reply reuses 05-UI-SPEC.md's Screen C body copy verbatim (`"Добавьте @{bot_username} администратором канала «{channel_name}», чтобы подписчики могли получать доступ."`) rather than inventing a separate "token accepted" sentence, per the plan's explicit instruction against inventing new prose beyond what UI-SPEC specifies.
- `register_webhook` is mocked wholesale (`AsyncMock`) in the valid-token test rather than mocking its internal `set_webhook`/`set_chat_menu_button` calls individually -- Plan 02's own test suite (`tests/test_blogger_bot.py::test_register_webhook_sets_secret_in_path_and_menu_button`) already proves `register_webhook`'s internal shape in isolation; this plan's test only needs to prove `on_bot_token` calls it with the right bot instance + secret.
- `_live_bot_is_channel_admin` is a near-duplicate of `_live_bot_is_admin` (same fail-safe exception-bucket shape) rather than a generalized/parameterized single function, matching the plan's explicit instruction to mirror the existing pattern rather than refactor it -- the two functions differ only in which Bot instance and which blogger they resolve against.

## Deviations from Plan

None - plan executed exactly as written. All three tasks' `<action>`/`<behavior>` specs were implemented as specified; no bugs, missing critical functionality, or blocking issues were discovered during implementation that required a Rule 1-4 auto-fix.

## Issues Encountered
None.

## User Setup Required

None new for this plan. Per Plan 01/02's summaries, `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` must still be set on Railway's `web` service before this code path can run in production — this remains an open blocker carried forward, unrelated to this plan's changes.

## Next Phase Readiness
- The full server-side token-handoff sequence is wired end-to-end: arm (Mini App) → send token in chat → validate/store/delete/register (this plan) → poll status (Mini App) → advance to admin-rights step. Plans 04/05/06 (subscriber-facing call-site migrations to the per-blogger bot) can now build on a live, tested onboarding path rather than a stub.
- The Mini App frontend itself (Screens A-D's actual UI, wiring `POST /bot-setup/arm` and polling `GET /bot-setup-status`) is NOT part of this plan's scope (backend-only per the plan's objective) — confirm which upcoming plan owns the frontend build-out for 05-UI-SPEC.md's Screens A-D.
- Blocker carried forward from Plan 01/02, still open: `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` must be set on Railway's `web` service before any Plan 02+ code (including this plan's token-intake path) is deployed.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-02*

## Self-Check: PASSED

All created/modified files (tests/test_bot_token_intake.py, tests/test_blogger_webhook.py, app/bot/handlers.py, app/main.py, app/api/blogger.py, app/api/schemas.py, this SUMMARY.md) and task commits (409cdd4, bc5ab53, 780f124, 8358168) verified present on disk / in git log.
