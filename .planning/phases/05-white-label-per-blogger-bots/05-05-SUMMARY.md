---
phase: 05-white-label-per-blogger-bots
plan: 05
subsystem: bot
tags: [aiogram, telegram-bot-api, buffered-input-file, multi-tenant-messaging]

# Dependency graph
requires:
  - phase: 05-02
    provides: "app/services/blogger_bot.py: get_blogger_bot (cached per-blogger Bot resolver), BloggerBotNotConfiguredError, CorruptTokenError"
  - phase: 05-03
    provides: "app/bot/handlers.py: bot_token_router, existing receipt-intake/review-queue handlers this plan modifies in place"
provides:
  - "app/bot/handlers.py::_send_review_dm -- bot-less, file_id-less signature (chat_id, file_bytes, content_type, kind, caption, reply_markup); always sends via the platform bot singleton, re-uploads receipt bytes as a fresh BufferedInputFile instead of reusing a bot-scoped file_id"
  - "app/bot/handlers.py::_handle_review_action -- subscriber confirm/reject outcome DM now resolves and sends via the blogger's OWN bot (get_blogger_bot), commission branch and callback answers unchanged on the platform bot"
affects: [05-06]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Two-bot audience-correctness fix at a call site: audit by message RECIPIENT (subscriber vs blogger), not by which bot/router the triggering event arrived on -- the callback tap and its outcome DM can legitimately go out on two different Bot instances"
    - "Defensive get_blogger_bot resolution mirrored from Plan 04's sweep helpers: catch (BloggerBotNotConfiguredError, CorruptTokenError), log+skip the DM, never raise uncaught, never roll back an already-committed state mutation"

key-files:
  created: []
  modified:
    - app/bot/handlers.py
    - app/services/billing_service.py
    - tests/test_review_queue.py

key-decisions:
  - "app/services/billing_service.py's submit_commission_receipt (a caller of _send_review_dm outside this plan's named files) was updated in the same commit as Task 1's GREEN -- its signature change was a direct, mechanical consequence of _send_review_dm's new signature (Rule 1: a call site this task's own change broke), not a scope expansion. Its `bot: Bot` parameter is now unused inside the function body but was left in place since removing it would ripple into 3 unrelated test call sites and the handlers.py caller, which is out of this plan's scope."
  - "The unused `from aiogram.types import BufferedInputFile` import in billing_service.py was removed as part of the same fix (dead import after the call site stopped pre-building its own media object)."
  - "_handle_review_action's defensive except clause catches exactly (BloggerBotNotConfiguredError, CorruptTokenError) -- mirrors the established pattern in app/services/subscription_service.py's sweep helpers (Plan 04) verbatim, rather than a broad except Exception, so a genuinely unexpected bug still surfaces."
  - "Added a new test (test_commission_confirm_dm_stays_on_platform_bot) directly in tests/test_review_queue.py per the plan's acceptance criteria, even though tests/test_billing.py already independently covers the commission branch staying on the platform bot -- the plan named tests/test_review_queue.py explicitly as the file to update."

requirements-completed: [D-01, D-10, D-11]

coverage:
  - id: D1
    description: "_send_review_dm sends the blogger's review-queue DM via the platform bot regardless of which bot the receipt arrived on, re-uploading the receipt bytes as a BufferedInputFile (screenshot -> send_photo, pdf -> send_document) instead of reusing a bot-scoped file_id"
    requirement: "D-11"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py::test_send_review_dm_screenshot_uses_send_photo"
        status: pass
      - kind: unit
        ref: "tests/test_review_queue.py::test_send_review_dm_pdf_uses_send_document"
        status: pass
    human_judgment: false
  - id: D2
    description: "On TelegramAPIError from the media send, _send_review_dm still falls back to a text-only send_message via the platform bot"
    requirement: "D-11"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py::test_send_review_dm_falls_back_to_text_on_media_send_failure"
        status: pass
    human_judgment: false
  - id: D3
    description: "The subscriber confirm/reject outcome DM is sent via the blogger's OWN bot (resolved by payment.blogger_id), not the platform bot the review callback was tapped in, and is idempotent (repeated callback delivery sends the DM exactly once)"
    requirement: "D-10"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py::test_reject_callback_twice_sends_subscriber_dm_only_once"
        status: pass
      - kind: unit
        ref: "tests/test_review_queue.py::test_confirm_callback_twice_sends_subscriber_dm_only_once"
        status: pass
    human_judgment: false
  - id: D4
    description: "The commission-branch DM to the paying blogger stays on the platform bot, unaffected by the D-10 fix"
    requirement: "D-11"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py::test_commission_confirm_dm_stays_on_platform_bot"
        status: pass
      - kind: unit
        ref: "tests/test_billing.py::test_commission_review_confirm_reject_ownership_and_copy"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-08-02
status: complete
---

# Phase 05 Plan 05: White-Label Per-Blogger Bots -- Review-Queue Audience-Correctness Fixes Summary

**Fixed the two handlers.py call sites 05-RESEARCH.md flagged as the most easily-missed audience mismatches once a second bot exists: `_send_review_dm` now always sends the blogger's review-queue DM via the platform bot with the receipt re-uploaded from bytes as a `BufferedInputFile` (no cross-bot file_id reuse), and `_handle_review_action`'s subscriber confirm/reject outcome DM now resolves and sends through the blogger's OWN bot (D-10) while the commission-branch DM and callback answers stay on the platform bot (D-11) -- 13 tests in tests/test_review_queue.py, full suite (232 tests) green.**

## Performance

- **Duration:** 8 min
- **Started:** 2026-08-02T00:38:38+04:00 (first RED commit)
- **Completed:** 2026-08-02T00:44:43+04:00 (Task 2 GREEN commit)
- **Tasks:** 2 (both `tdd="true"`, each with its own RED-then-GREEN commit pair)
- **Files modified:** 3 (app/bot/handlers.py, app/services/billing_service.py, tests/test_review_queue.py) -- no new files

## Accomplishments

- **Task 1:** Changed `_send_review_dm`'s signature from `(bot, chat_id, file_id, kind, caption, reply_markup)` to `(chat_id, file_bytes, content_type, kind, caption, reply_markup)` -- it now imports and always uses the platform bot singleton (`from app.bot.bot import bot as platform_bot`) internally, and builds a fresh `BufferedInputFile` from the already-downloaded receipt bytes (`file_bytes` was already in scope in `_handle_incoming_receipt` from the existing `bot.download()` call) rather than reusing the Telegram `file_id` the receipt arrived with -- a file_id is bot-scoped and would be silently invalid once the receipt is received on a different (blogger's own) bot, previously masked by the existing text-only `TelegramAPIError` fallback. The single in-module caller (`_handle_incoming_receipt`) was updated to pass `file_bytes`/`content_type` instead of `telegram_file.file_id`/no bot argument.
- Fixed the one other call site this signature change broke: `app/services/billing_service.py::submit_commission_receipt`'s commission-review DM call, which previously pre-built its own `BufferedInputFile` and passed it through the old `file_id` slot -- updated to pass its own `file_bytes`/`content_type` straight through to the new signature (D-11 unchanged: still lands on the platform bot). Removed the now-unused `BufferedInputFile` import from that file.
- **Task 2:** In `_handle_review_action`'s subscriber branch (the `else:` when `payment.platform_invoice_id` is `None`), added a `blogger_bot_service.get_blogger_bot(session, payment.blogger_id)` resolution before sending the `_CONFIRM_OUTCOME_MESSAGE`/`_REJECT_OUTCOME_MESSAGE` outcome DM, and changed that send from the DI-injected platform `bot` to the resolved `blogger_bot`. Wrapped the resolution in the same defensive `except (BloggerBotNotConfiguredError, CorruptTokenError)` pattern already established in `subscription_service.py`'s sweep helpers (Plan 04) -- logs a warning and skips the DM rather than raising uncaught; the already-committed `confirm_payment`/`reject_payment` state mutation is never rolled back. The commission branch (`paying_blogger_telegram_id`), `bot.answer_callback_query` (the toast to whoever tapped the button), and the `query.message.edit_reply_markup` cleanup are completely untouched -- still on the platform bot.
- Added `import logging` + a module-level `logger` to `app/bot/handlers.py` (it had none previously) to support the new warning log, matching `subscription_service.py`'s existing convention.
- Updated 5 existing tests in `tests/test_review_queue.py` (3 for `_send_review_dm`'s new signature, 2 for the subscriber-DM routing change) and added 1 new test (`test_commission_confirm_dm_stays_on_platform_bot`) proving the commission branch is unaffected. Full suite: 232/232 pass.

## Task Commits

Each task followed the plan's `tdd="true"` RED-then-GREEN flow, one commit pair per task:

1. **Task 1 RED:** `0520f69` (test) -- `_send_review_dm` tests updated to the new bot-less, bytes-based signature; confirmed failing against the pre-existing implementation.
2. **Task 1 GREEN:** `b18bc96` (feat) -- `_send_review_dm` reimplemented per the plan; `billing_service.py`'s call site fixed as a direct consequence.
3. **Task 2 RED:** `b2bda07` (test) -- subscriber-DM routing tests updated to assert the resolved blogger bot mock received the outcome DM, plus a new commission-branch regression test; confirmed failing.
4. **Task 2 GREEN:** `0d6c0ac` (feat) -- `_handle_review_action`'s subscriber branch resolves and sends via `get_blogger_bot`, with the defensive except clause.

## Files Created/Modified

- `app/bot/handlers.py` -- `_send_review_dm` new signature + platform-bot-internal implementation; `_handle_incoming_receipt` caller updated; `_handle_review_action`'s subscriber branch resolves `get_blogger_bot` before the outcome DM; `logging`/`logger` added; `from app.bot.bot import bot as platform_bot` module-level import added
- `app/services/billing_service.py` -- `submit_commission_receipt`'s `_send_review_dm` call updated to the new signature (passes `file_bytes`/`content_type` instead of a pre-built `BufferedInputFile`); unused `BufferedInputFile` import removed
- `tests/test_review_queue.py` -- 3 `_send_review_dm` tests rewritten for the new signature; 2 subscriber-DM tests updated with a new `_mock_get_blogger_bot` helper; 1 new commission-branch regression test added

## Decisions Made

- Fixed `app/services/billing_service.py`'s call site in the same GREEN commit as Task 1 (Rule 1 -- a bug this task's own signature change directly caused, not a new scope item). Chose to pass the raw `file_bytes`/`content_type` straight through to the shared `_send_review_dm` rather than preserving that call site's previous custom filename (`commission_receipt.{extension}` vs. the shared function's `receipt.{jpg,pdf}`) -- a cosmetic filename difference only visible if the blogger downloads the attached document, not a functional regression, and keeping one shared filename convention is simpler than threading a filename override parameter through for no behavioral gain.
- Left `submit_commission_receipt`'s `bot: Bot` parameter in place even though it's now unused inside the function body -- removing it would ripple into 3 test call sites (`tests/test_billing.py`) and the `app/bot/handlers.py` commission-receipt-router caller, none of which are in this plan's scope (`app/bot/handlers.py`, `tests/test_review_queue.py`).
- The defensive except clause in `_handle_review_action` catches exactly `(BloggerBotNotConfiguredError, CorruptTokenError)`, mirroring `subscription_service.py`'s established sweep-helper pattern verbatim, rather than a broader `except Exception` -- keeps the same "known, expected failure modes only" discipline the rest of the codebase already uses for this resolver.
- Added a dedicated commission-branch test directly in `tests/test_review_queue.py` (`test_commission_confirm_dm_stays_on_platform_bot`) even though `tests/test_billing.py::test_commission_review_confirm_reject_ownership_and_copy` already independently proves this unchanged behavior -- the plan's acceptance criteria explicitly named `tests/test_review_queue.py` as the file to hold this assertion.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `app/services/billing_service.py::submit_commission_receipt`'s `_send_review_dm` call broken by Task 1's signature change**
- **Found during:** Task 1 verification (full-suite run after the GREEN commit revealed `tests/test_billing.py::test_submit_commission_receipt_routes_review_dm_to_platform_admin` failing with `AssertionError: assert <aiogram.client.bot.Bot object ...> == 900000001`)
- **Issue:** This call site pre-built its own `BufferedInputFile` and passed it through the old `file_id` positional slot, plus passed its own `bot` argument -- both now invalid against `_send_review_dm`'s new `(chat_id, file_bytes, content_type, kind, caption, reply_markup)` signature.
- **Fix:** Updated the call to pass `settings.platform_admin_telegram_id`, `file_bytes`, `content_type`, `kind`, `caption`, `build_review_keyboard(payment.id)` directly -- `_send_review_dm` now builds its own `BufferedInputFile` internally. Removed the now-dead `BufferedInputFile` import.
- **Files modified:** app/services/billing_service.py
- **Verification:** `python -m pytest tests/ -q` -- 232/232 pass (was failing on 1 test before this fix).
- **Committed in:** `b18bc96` (part of Task 1's GREEN commit)

---

**Total deviations:** 1 auto-fixed (Rule 1 -- a call site outside this plan's named files, but broken as a direct, mechanical consequence of Task 1's signature change; not a scope expansion).
**Impact on plan:** No impact on the plan's own two named artifacts (`_send_review_dm`, `_handle_review_action`) -- both were implemented exactly per the `<action>` spec on the first pass. The one deviation was fixing collateral breakage in a third file that calls the function this plan intentionally changed.

## Issues Encountered

None beyond the one auto-fixed cross-file breakage documented above.

## User Setup Required

None new for this plan. The `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` Railway env var blocker carried forward from Plans 01/02/03/04 remains open and unrelated to this plan's changes -- still must be set on Railway's `web` service before any Phase 5 code is deployed.

## Next Phase Readiness

- Both of 05-RESEARCH.md's flagged "most easily-missed" audience-mismatch call sites are now fixed and tested: the review-queue DM reliably shows the real receipt via the platform bot regardless of which bot it arrived on, and the subscriber confirm/reject outcome DM is correctly blogger-branded (D-10) while the commission/callback-answer paths remain platform-branded (D-11).
- Plan 06 (per the phase's dependency graph) can proceed on top of a `handlers.py` where every review-queue and receipt-intake call site's audience has now been explicitly audited and fixed, not just migrated by inertia.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-02*

## Self-Check: PASSED

All modified files (app/bot/handlers.py, app/services/billing_service.py, tests/test_review_queue.py, this SUMMARY.md) and task commits (0520f69, b18bc96, b2bda07, 0d6c0ac) verified present on disk / in git log.
