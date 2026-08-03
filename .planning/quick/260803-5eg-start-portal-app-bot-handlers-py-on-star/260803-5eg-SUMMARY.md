---
phase: quick-260803-5eg
plan: 01
subsystem: bot
tags: [aiogram, telegram-bot, white-label, dispatcher, html-escape]

# Dependency graph
requires:
  - phase: 05
    provides: per-blogger BloggerBot rows, get_blogger_bot/get_active_row resolvers, blogger_bot_mini_app_url() (Quick Task 260803-48l)
provides:
  - "webhook_blogger_id threaded from the per-blogger webhook route into aiogram Dispatcher handler data"
  - "_blogger_welcome_text(blogger) pure caption builder for a blogger's own /start greeting"
  - "on_start personalizes for a blogger's own bot, unchanged for the platform bot"
  - "sync_profile_photo(session, blogger, photo_bytes) fail-safe wrapper around Bot.set_my_profile_photo"
  - "sync_profile_photo hooked into fetch_and_cache_channel, refresh_channel_cache, and on_bot_token"
affects: [white-label-per-blogger-bots, bot-onboarding, settings-screen]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "First stdlib html.escape() call in app/ -- required wherever blogger-authored free text is interpolated into an HTML-parse-mode Telegram message"
    - "Dispatcher handler data threaded via feed_update(**kwargs) to distinguish platform vs per-blogger-bot traffic, without a second identity mechanism"

key-files:
  created: []
  modified:
    - app/main.py
    - app/bot/handlers.py
    - app/services/blogger_bot.py
    - app/services/blogger_service.py
    - app/api/blogger.py
    - tests/test_blogger_webhook.py
    - tests/test_start_command.py
    - tests/test_blogger_bot.py

key-decisions:
  - "webhook_blogger_id kwarg name chosen over bare blogger_id to record provenance (webhook secret lookup, never the update payload)"
  - "Unmatched webhook_blogger_id falls back to the platform greeting rather than raising -- a subscriber must always get some reply"
  - "sync_profile_photo never deletes an existing profile photo when a channel loses its photo -- deferred, recorded as a deliberate omission"
  - "Settings-load asyncio.wait_for timeout widened 3.0s -> 6.0s to budget the extra profile-photo upload, wrapper's fail-safe fall-back-to-cache shape unchanged"

patterns-established:
  - "Pattern: a blogger-controlled free-text field crossing into an HTML-parse-mode Telegram message MUST go through html.escape() before interpolation"
  - "Pattern: a fail-safe Telegram API wrapper (try/except TelegramAPIError + friends, logger.exception, never re-raise) mirroring register_webhook's shape"

requirements-completed: [QUICK-260803-5EG]

coverage:
  - id: D1
    description: "Per-blogger webhook route threads webhook_blogger_id into Dispatcher handler data; platform route dispatches without it"
    requirement: "QUICK-260803-5EG"
    verification:
      - kind: unit
        ref: "tests/test_blogger_webhook.py#test_blogger_webhook_valid_active_secret_feeds_dispatcher"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_webhook.py#test_platform_webhook_dispatch_carries_no_webhook_blogger_id"
        status: pass
    human_judgment: false
  - id: D2
    description: "/start in a blogger's own bot shows that blogger's channel photo, title, price, and About text; empty About produces no placeholder"
    requirement: "QUICK-260803-5EG"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_personalizes_for_fully_populated_blogger"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_omits_about_block_when_about_is_none"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_omits_about_block_when_about_is_whitespace"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_omits_price_line_when_price_is_none"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_escapes_html_in_channel_title"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_sends_plain_answer_when_no_channel_photo"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_falls_back_to_platform_greeting_for_unmatched_blogger_id"
        status: pass
    human_judgment: true
    rationale: "Visual banner/caption rendering inside a real Telegram client cannot be verified by an automated agent with no Telegram account access -- listed as pending human confirmation below."
  - id: D3
    description: "Platform bot's /start output (text, banner, button URL) is byte-for-byte unchanged"
    requirement: "QUICK-260803-5EG"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_replies_with_web_app_button_when_base_url_configured"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_replies_with_no_button_when_base_url_unset"
        status: pass
    human_judgment: true
    rationale: "The regression tests prove byte-identical caption/button code paths, but final visual confirmation in a real Telegram client is a human-only check -- listed as pending human confirmation below."
  - id: D4
    description: "sync_profile_photo exists as a fail-safe wrapper and is called from both channel-photo write paths and from token intake"
    requirement: "QUICK-260803-5EG"
    verification:
      - kind: unit
        ref: "tests/test_blogger_bot.py#test_sync_profile_photo_calls_set_my_profile_photo_for_active_bot"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py#test_sync_profile_photo_swallows_telegram_api_error"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py#test_refresh_channel_cache_invokes_sync_when_photo_changed"
        status: pass
      - kind: unit
        ref: "tests/test_blogger_bot.py#test_refresh_channel_cache_skips_sync_when_unique_id_unchanged"
        status: pass
    human_judgment: true
    rationale: "Whether a real Telegram bot's profile picture visibly updates after a channel-photo change can only be confirmed by opening the actual chat in a Telegram client -- listed as pending human confirmation below."

# Metrics
duration: 9min
completed: 2026-08-03
status: complete
---

# Quick Task 260803-5eg: Personalized per-blogger /start + profile photo sync Summary

**A blogger's own subscriber-facing bot now greets with that blogger's channel identity (title, photo, price, About) instead of Portal's generic copy, and the bot's Telegram profile photo follows the channel photo on every change plus at token intake.**

## Performance

- **Duration:** ~9 min (task commits 04:03:15 -> 04:11:30 local)
- **Started:** 2026-08-03T00:03:15Z
- **Completed:** 2026-08-03T00:11:30Z
- **Tasks:** 3/3 completed
- **Files modified:** 8

## Accomplishments

- `app/main.py::blogger_telegram_webhook` threads `webhook_blogger_id=row.blogger_id` into `dp.feed_update(...)` -- identity comes solely from the DB row the path secret already resolved, never from the update payload; the platform route is untouched (its dispatch carries no such kwarg, which is precisely what marks it as platform traffic).
- `app/bot/handlers.py::on_start` gained a `webhook_blogger_id: int | None = None` parameter. `None` (platform bot) runs the exact pre-existing code path. A resolved id loads the `Blogger` row (single `select` query, no other blogger's data ever in scope) and builds the greeting via the new `_blogger_welcome_text(blogger)` -- a pure, side-effect-free caption builder assembling identity/about/price/closing blocks, HTML-escaping `channel_title`/`about`, omitting an empty About with no placeholder paragraph, and clamping to Telegram's 1024-character caption limit. Banner is the blogger's own channel photo when present; falls back to a plain `answer()` (deliberately not the platform banner) when there is none. The inline button uses `blogger_bot_service.blogger_bot_mini_app_url()` so a tap routes into the subscriber-facing Mini App flow (Quick Task 260803-48l's marker), not the blogger admin screen. An unmatched `webhook_blogger_id` (deleted blogger, still-live bot) logs a warning and falls back to the platform greeting rather than raising.
- `app/services/blogger_bot.py::sync_profile_photo(session, blogger, photo_bytes)` -- a fail-safe wrapper around `Bot.set_my_profile_photo`, mirroring `register_webhook`'s try/except/`logger.exception`/never-re-raise shape. No-ops on falsy bytes (photo deletion is out of scope, recorded as a deliberate deferral) or a non-active `BloggerBot` row (reuses `get_active_row`'s discipline). Swallows `TelegramAPIError`, `BloggerBotNotConfiguredError`, and `CorruptTokenError` -- a 401 still reaches `_revocation_detecting_middleware` first and flips the row to revoked before the error is swallowed here.
- Hooked into both channel-photo write paths in `app/services/blogger_service.py`: `refresh_channel_cache` (called before the DB write, inside the pre-existing "network I/O completes into locals before any DB write" phase, so a cancelled upload retries on the next Settings load rather than stranding the bot on its old photo) and `fetch_and_cache_channel` (channel-switch path). Also hooked into `app/bot/handlers.py::on_bot_token` after the row flips to `active`, so the very first connect also syncs the photo, not only later changes.
- `app/api/blogger.py::_refresh_channel_cache`'s `asyncio.wait_for` timeout widened from 3.0s to 6.0s to budget the occasional extra photo upload; the wrapper's fail-back-to-cache behavior on timeout/error is otherwise unchanged.

## Task Commits

Each task was committed atomically:

1. **Task 1: Thread the resolved blogger id from the per-blogger webhook into Dispatcher handler data** - `66ec53d` (feat)
2. **Task 2: Personalize /start for a blogger's own bot, keep the platform greeting unchanged** - `778df3f` (feat)
3. **Task 3: Sync the blogger bot's own profile photo to the channel photo on every change** - `a3d0a95` (feat)

**Plan metadata:** committed separately by the orchestrator after this SUMMARY

## Files Created/Modified

- `app/main.py` - `blogger_telegram_webhook` passes `webhook_blogger_id=row.blogger_id` to `dp.feed_update`; docstring records the security property
- `app/bot/handlers.py` - `_blogger_welcome_text` caption builder; `on_start` gains the `webhook_blogger_id` param and the two-branch split; `on_bot_token` calls `sync_profile_photo` after activation
- `app/services/blogger_bot.py` - new `sync_profile_photo` function; imports `BufferedInputFile`/`InputProfilePhotoStatic`
- `app/services/blogger_service.py` - `sync_profile_photo` calls added to `fetch_and_cache_channel` and `refresh_channel_cache`
- `app/api/blogger.py` - `_refresh_channel_cache`'s timeout widened 3.0s -> 6.0s
- `tests/test_blogger_webhook.py` - `_seed_blogger_bot` now returns `(webhook_secret, blogger_id)`; new assertion on `webhook_blogger_id`; new platform-route no-kwarg test
- `tests/test_start_command.py` - 7 new personalization tests (full data, empty/whitespace About, missing price, HTML escaping, no-photo, unmatched id)
- `tests/test_blogger_bot.py` - 6 new `sync_profile_photo` unit tests + 2 `refresh_channel_cache` integration tests

## Decisions Made

- `webhook_blogger_id` chosen as the kwarg name (not a bare `blogger_id`) to make its provenance self-documenting and collision-proof against any other handler parameter.
- Unmatched `webhook_blogger_id` falls back to the platform greeting rather than raising an exception -- a subscriber must always get some reply.
- `sync_profile_photo` deliberately does not delete an existing profile photo when a channel loses its photo -- recorded in the docstring as a deliberate deferral (rare transition, cosmetic failure mode), matching the plan's `<deferred>` section.
- `_refresh_channel_cache`'s timeout widened to 6.0s rather than making the profile-photo sync itself independently timeout-guarded -- keeps the existing fail-safe wrapper as the single point of timeout discipline.

## Deviations from Plan

None - plan executed exactly as written, with one scope-preserving adjustment: the plan's Task 3 test bullet for `refresh_channel_cache` said "Tests in tests/test_blogger_bot.py ... drive get_chat/get_file/download_file with the module's existing bot doubles." Rather than going through the HTTP `GET /api/blogger/settings` client fixture (which would have required touching `tests/test_settings_and_gate.py`, not in this plan's `files_modified` list), the two `refresh_channel_cache` sync tests call `blogger_service.refresh_channel_cache` directly with a `types.SimpleNamespace` fake bot, keeping `tests/test_blogger_bot.py` as the sole test file touched for Task 3 and the final `git diff --stat` matching the plan's declared 8-file list exactly.

## Issues Encountered

- This worktree had no `.venv/`. Verification commands (`.venv/bin/python -m pytest ...`) were run via a temporary local symlink to the main repo's `.venv` (`ln -s /Users/tema/Desktop/subscription_bot/.venv .venv`), removed again before the final commit -- no trace left in git history or the working tree.
- The plan's `<verify>` for `import app.main` requires the same env vars `tests/conftest.py` sets before any `app.*` import; the worktree has no `.env`. Ran the bare-import check with those env vars passed inline on the command line instead of via a file -- confirmed clean (no import cycle from the new `blogger_service` -> `blogger_bot` edge).

## User Setup Required

None - no external service configuration required.

## Human Verification Still Pending

The plan's Task 3 `<human-check>` items require a real Telegram client and cannot be executed by this agent. **Not marked as passed** -- pending user confirmation:

1. Open the PLATFORM bot, send /start: confirm the Portal banner/text/button are unchanged.
2. Open a blogger's OWN connected bot, send /start: confirm the banner is that blogger's channel photo, and the caption shows the channel name, price in ₽, and About text.
3. Clear the About field in Settings, send /start again to the blogger bot: confirm no gap/placeholder where About used to be.
4. Change the channel's photo in Telegram, open the Mini App Settings screen once (triggers the refresh), then check the blogger bot's profile picture in the chat list: confirm it matches the new channel photo.
5. Confirm no subscriber-facing screen anywhere in the blogger's bot still says "Portal".

## Next Phase Readiness

- All automated verification (271/271 tests, `import app.main` clean) passes; ready for deploy once the human-verification items above are confirmed live.
- No blockers for future work. The `<deferred>` items from the plan (photo-deletion sync, `fetch_and_cache_channel`'s missing `channel_photo_file_unique_id` maintenance, remaining platform-neutral copy in other bot messages) remain open, unscoped follow-ups as recorded in the plan.

---
*Phase: quick-260803-5eg*
*Completed: 2026-08-03*

## Self-Check: PASSED

All 8 modified files present on disk; all 3 task commits (`66ec53d`, `778df3f`, `a3d0a95`) found in git log. Full pytest suite: 271/271 passed. `import app.main`: clean, no cycle.
