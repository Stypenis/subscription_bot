---
phase: 02-subscriber-payment-access
plan: 08
subsystem: payments
tags: [aiogram, telegram-bot-api, receipt-review, idempotency]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: blogger manual-review queue (D-01, Plan 03) and the receipt-intake router (Plan 02) this plan closes gaps in
provides:
  - Blogger review-queue DM now attaches the actual receipt file (photo/document) instead of a text-only message
  - Idempotent review callback -- a repeated confirm/reject tap or Telegram webhook retry no longer double-processes a payment or double-DMs the subscriber
  - Inline review keyboard is removed from the message after a decision so it can't be re-tapped
affects: [02-uat-followup, phase-3-renewal-scheduler]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Media-DM-with-text-fallback: send_photo/send_document wrapped in try/except TelegramAPIError, falling back to send_message so a bad/expired file_id never leaves the recipient with nothing."
    - "Status-guard idempotency: re-check payment.status immediately after the ownership re-check and before any mutation/notification, so a repeated client-supplied callback becomes a safe no-op instead of reprocessing."

key-files:
  created: []
  modified:
    - app/bot/handlers.py
    - tests/test_review_queue.py
    - .planning/phases/02-subscriber-payment-access/02-UI-SPEC.md

key-decisions:
  - "Idempotency guard placed strictly after the existing IDOR ownership check (T-02-03-01), never before, so it cannot weaken authorization -- a foreign clicker is still rejected first."
  - "Keyboard removal (edit_reply_markup) tolerates a None query.message and any TelegramAPIError, since Bot API may not always return an editable message reference and editing can fail harmlessly (message too old/already edited)."

patterns-established:
  - "Pattern: Own-session-per-callback handlers that mutate payment state must guard on the row's current status before mutating, not just on client-supplied ownership fields, whenever the callback can be client-retried."

requirements-completed: [PAY-05, PAY-06]

coverage:
  - id: D1
    description: "Blogger's review-queue DM attaches the actual receipt file (photo for screenshots, document for PDFs) with caption and review buttons on that media message, reusing the uploaded file_id"
    requirement: "PAY-05"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_send_review_dm_screenshot_uses_send_photo"
        status: pass
      - kind: unit
        ref: "tests/test_review_queue.py#test_send_review_dm_pdf_uses_send_document"
        status: pass
      - kind: unit
        ref: "tests/test_review_queue.py#test_send_review_dm_falls_back_to_text_on_media_send_failure"
        status: pass
    human_judgment: false
  - id: D2
    description: "A repeated confirm/reject callback (double-tap or webhook retry) for the same payment processes exactly once -- one subscriber DM, one status mutation, no re-mutation on the second delivery"
    requirement: "PAY-06"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_reject_callback_twice_sends_subscriber_dm_only_once"
        status: pass
      - kind: unit
        ref: "tests/test_review_queue.py#test_confirm_callback_twice_sends_subscriber_dm_only_once"
        status: pass
    human_judgment: false
  - id: D3
    description: "Review message's inline keyboard is removed after a successful first decision so the buttons cannot be re-tapped"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_reject_callback_twice_sends_subscriber_dm_only_once (edit_reply_markup assertion)"
        status: pass
    human_judgment: false
  - id: D4
    description: "02-UI-SPEC.md's Bot Message Components table records the receipt attachment as part of the review-queue-item design contract"
    verification: []
    human_judgment: true
    rationale: "Documentation-accuracy check against a design-contract table -- not something a unit test can assert; needs a human read of the updated row."

# Metrics
duration: ~10min
completed: 2026-07-12
status: complete
---

# Phase 2 Plan 08: Blogger Review-DM Attachment + Idempotent Review Callback Summary

**Blogger review-queue DM now carries the actual receipt file (send_photo/send_document with text fallback), and the confirm/reject callback is idempotent via a payment.status guard plus post-decision keyboard removal.**

## Performance

- **Duration:** ~10 min
- **Completed:** 2026-07-12
- **Tasks:** 2 completed
- **Files modified:** 3

## Accomplishments
- Closed 02-UAT.md Gaps §3 (blocker): the blogger's review DM was text-only, defeating the manual-review safety net -- it now attaches the subscriber's actual receipt (photo or document), reusing the already-uploaded Telegram file_id, with a text-fallback if the media send fails.
- Closed 02-UAT.md Gaps §4 (minor): the reject outcome DM was confirmed sent twice per rejection due to a double-tap/webhook-retry reprocessing the callback -- the callback path now guards on `payment.status` before mutating or DMing, and removes the inline keyboard after the first decision.
- Updated 02-UI-SPEC.md's Review-queue-item (D-01) row so the design contract documents the attachment and fallback behavior, matching the implementation.

## Task Commits

Each task was executed as a RED/GREEN TDD pair, committed atomically:

1. **Task 1: Attach the receipt file to the blogger's review-queue DM**
   - `38914fa` test(02-08): add failing tests for review-DM receipt attachment (RED)
   - `abb2bf8` feat(02-08): attach receipt file to blogger review-queue DM (GREEN)
2. **Task 2: Make the review callback idempotent (stop the double-send)**
   - `95790b0` test(02-08): add failing tests for idempotent review callback (RED)
   - `65d39ec` feat(02-08): make the review callback idempotent (GREEN)

**Plan metadata:** (this commit)

## Files Created/Modified
- `app/bot/handlers.py` - Added `_send_review_dm` helper (send_photo/send_document with send_message fallback on TelegramAPIError); `_handle_incoming_receipt` now calls it with `telegram_file.file_id` instead of a plain `bot.send_message`. Added `_ALREADY_PROCESSED_ALERT` constant and an idempotency guard in `_handle_review_action` (checks `payment.status != "pending_review"` after the ownership re-check, before any mutation/DM) plus a post-decision `query.message.edit_reply_markup(reply_markup=None)` call (guarded against `None` message and `TelegramAPIError`).
- `tests/test_review_queue.py` - Added `_mock_send_photo`, `_mock_send_document`, `_query_with_mocked_message` test helpers; three new tests exercising `_send_review_dm` directly (screenshot→send_photo, pdf→send_document, media-failure→text fallback); two new tests proving a repeated reject/confirm callback sends the subscriber DM exactly once and mutates status exactly once.
- `.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md` - Updated the Review-queue item (D-01) row in the Bot Message Components table to document the receipt-file attachment and its text-fallback behavior.

## Decisions Made
- Idempotency guard runs strictly after the existing IDOR ownership check (T-02-08-02 threat register entry), never before, preserving the established authorization order.
- `edit_reply_markup` failures (including a `None` `query.message`, which the Bot API can legitimately return for an inaccessible/old message) are swallowed rather than raised, so a UI-only side effect never breaks the underlying confirm/reject flow.
- No changes to `app/services/subscription_service.py` -- `confirm_payment`/`reject_payment` remain the single source of state mutation; the guard lives entirely in the handler layer per the plan's explicit constraint.

## Deviations from Plan

None - plan executed exactly as written. The plan's TDD execution flow was followed literally: each task's tests were verified to fail (ImportError for Task 1's `_send_review_dm`; assertion failures on double-DM for Task 2) before the corresponding implementation was added, then re-verified to pass.

## Issues Encountered
- A pre-existing test (`test_review_callback_ownership_guard_blocks_foreign_clicker`, from Plan 03) constructs a `CallbackQuery` without a `message` field, so it is `None` by default. Task 2's new keyboard-removal call initially raised `AttributeError` against that test. Fixed by guarding the `edit_reply_markup` call with `if query.message is not None:` in addition to the `TelegramAPIError` catch -- both a missing message and an API failure are equally non-fatal to the underlying confirm/reject outcome. Full suite (47 tests) passes after the fix.

## Next Phase Readiness
- Both 02-UAT.md-flagged gaps (Gaps §3 blocker, Gaps §4 minor) in the blogger review flow are closed and regression-tested.
- `app/services/subscription_service.py` (`confirm_payment`/`reject_payment`) is untouched, so no downstream Plan 04 (resubmission sweep) behavior is affected.
- No new blockers for Phase 2 sign-off from this plan; remaining Phase 2 UAT items (if any) are tracked separately in 02-UAT.md.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-12*

## Self-Check: PASSED

All created/modified file paths and all four task commit hashes (38914fa, abb2bf8, 95790b0, 65d39ec) verified present on disk / in `git log`.
