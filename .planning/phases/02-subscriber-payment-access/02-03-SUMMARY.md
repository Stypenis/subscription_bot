---
phase: 02-subscriber-payment-access
plan: 03
subsystem: payments
tags: [aiogram-callbackdata, sqlalchemy-relationship, vanilla-js]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: "Plan 02: Payment model, receipt intake, receipt_service.submit_receipt (verify -> queue -> provisional grant), channel_access.grant/revoke, Subscriber Mini App Screen 3 Provisional variant"
provides:
  - app/services/subscription_service.py (get_payment, confirm_payment, reject_payment)
  - app/bot/handlers.py::review_router (D-01 inline-button blogger review, IDOR-guarded)
  - Payment.blogger / Payment.subscriber SQLAlchemy relationships (lazy="selectin")
  - Extended subscriber_service.get_subscriber_state (provisional/confirmed/rejected routing)
  - Subscriber Mini App Screen 3 -- Confirmed and Rejected(resubmission) state variants
affects: [02-04, subscriber-cabinet-phase-3]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "CallbackData factory + mandatory ownership re-check (CallbackQuery.from_user.id == payment.blogger.telegram_user_id) before any state mutation on a review-queue callback -- same IDOR-prevention shape as Phase 1's channel-preview ownership check, applied to Telegram callback data instead of initData"
    - "A single narrow SQLAlchemy relationship() (lazy='selectin') added as an explicit, documented exception to the codebase's otherwise-universal explicit-select() convention, specifically because the ownership re-check needs eager-loaded owner data without an async lazy-load hazard"
    - "Reject opens a grace window (status+deadline only), never calls the revoke wrapper directly -- the timed sweep that acts on a lapsed deadline is deliberately deferred to the next plan"
    - "Client-side status variant table (STATUS_VARIANTS in app.js) driven entirely by one server-returned `status` string -- the client still never decides which screen/variant to show on its own, only how to render the one the server named"

key-files:
  created:
    - tests/test_review_queue.py
  modified:
    - app/db/models.py
    - app/services/subscription_service.py
    - app/services/subscriber_service.py
    - app/bot/handlers.py
    - app/main.py
    - app/api/schemas.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "Payment.blogger/Payment.subscriber added as SQLAlchemy relationship(lazy='selectin') -- the only ORM relationships in this codebase (every other join is an explicit select()). Justified narrowly: the review callback's mandatory ownership re-check (T-02-03-01) needs payment.blogger.telegram_user_id without a hand-rolled second query at every call site, and lazy='selectin' issues that second SELECT as part of the original async query (safe under AsyncSession, unlike a deferred lazy-load)."
  - "The review-queue DM is sent from app/bot/handlers.py's existing _handle_incoming_receipt (not from receipt_service.py) -- avoids a circular import (handlers.py already imports receipt_service; build_review_keyboard/ReviewCallback live in handlers.py per the plan's own artifact list) and matches Task 2's declared files_modified, which does not include receipt_service.py."
  - "Confirm/reject outcome DM copy drops the UI-SPEC's '{expiry_date}' placeholder -- Phase 2 tracks no renewal/expiry data at all (Phase 3 scope), so the copy uses a generic 'Подписка активна.' line instead of fabricating a date, mirroring the identical decision 02-02-SUMMARY.md already made for Screen 3's body copy."
  - "get_subscriber_state's 'rejected' routing covers TWO distinct backend states with one status string: (a) a blogger's manual reject (Payment.status=='rejected', set by subscription_service.reject_payment) while the linked Subscription is still 'provisional', and (b) an auto-check violation (recipient/amount/duplicate mismatch) where channel_access.grant() was never attempted and no Subscription row exists at all, inferred from 'a Payment exists but no Subscription row does' -- Payment itself has no persisted 'auto-check outcome' column, only the review status enum, so this is the only signal available without a schema change. This satisfies 02-UI-SPEC.md Open Item #2's stated default (auto-violations reuse the Rejected UI) without touching receipt_service.py/models.py's Payment.status vocabulary or the migration set, and without regressing Plan 02's existing test_receipt_flow.py assertions (which still expect status=='pending_review' for those violation outcomes)."
  - "Rejected screen/DM body copy is one generic line ('Оплата не подтверждена...'), not UI-SPEC's three distinct violation-reason variants -- the inference above cannot recover WHICH violation (recipient/amount/duplicate) triggered a given auto-routed 'rejected' status, only that one occurred, since that detail isn't persisted on the Payment row. Documented discretion call (CONTEXT.md explicitly scopes 'exact provisional-access UX copy' as Claude's discretion), not a silent gap -- upgrading this requires a Payment.outcome column, out of this plan's scope."
  - "Known MVP edge case (documented, not silently accepted): a subscriber whose receipt cleanly passed auto-check (outcome=='ok') but hit ACCESS-02 (already a channel member from outside the bot) or ACCESS-03 (invite-link creation failed) on their FIRST-EVER payment for a blogger produces no Subscription row -- get_subscriber_state's 'no Subscription row + a Payment exists' heuristic would show them the Rejected UI even though nothing was actually wrong with their receipt. Rare (requires no prior successful grant for that pair) and, for the ACCESS-03 case, the blogger is already separately notified by channel_access.py's own ACCESS-03 DM -- acceptable MVP UX degradation, not a security or data-loss issue."

requirements-completed: [PAY-05, PAY-06]

coverage:
  - id: D1
    description: "The blogger's 'Подтверждаю' action (confirm_payment) marks the payment confirmed and activates the linked Subscription (PAY-05)"
    requirement: "PAY-05"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_confirm_payment_activates_subscription"
        status: pass
    human_judgment: false
  - id: D2
    description: "The blogger's 'Не вижу оплаты' action (reject_payment) opens a 24h resubmission window (status=rejected + deadline) and never calls the channel-access revoke wrapper -- access is not pulled immediately (PAY-06)"
    requirement: "PAY-06"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_reject_payment_opens_resubmission_window_without_revoking"
        status: pass
    human_judgment: false
  - id: D3
    description: "The review-queue callback handler re-verifies CallbackQuery.from_user.id against payment.blogger.telegram_user_id before any mutation -- a foreign Telegram user's click is rejected with no state change; the real owner's click succeeds (T-02-03-01 IDOR guard)"
    requirement: "PAY-05"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_review_callback_ownership_guard_blocks_foreign_clicker"
        status: pass
    human_judgment: false
  - id: D4
    description: "A valid receipt resubmitted before the resubmission deadline re-enters receipt_service.submit_receipt's normal flow and produces a fresh pending_review Payment, which the review queue can then move to confirmed (PAY-06 resubmission path)"
    requirement: "PAY-06"
    verification:
      - kind: unit
        ref: "tests/test_review_queue.py#test_resubmission_within_window_reenters_review_queue"
        status: pass
    human_judgment: false
  - id: D5
    description: "review_router (ReviewCallback/ReviewAction/build_review_keyboard) is registered and wired into receipt intake (every queued payment DMs the blogger the review-queue message with the exact D-01 button labels); GET /api/subscriber/state reports provisional/confirmed/rejected; Screen 3 renders all three variants with the correct badge/hero/CTA per 02-UI-SPEC.md"
    requirement: "PAY-05"
    verification:
      - kind: automated_ui
        ref: "node --check frontend/app.js && grep gates for payment_review, ReviewCallback, Подтверждаю, Не вижу оплаты (handlers.py), review_router (main.py), Активна/Нужно повторить чек/Отправить чек ещё раз (index.html+app.js) -- all pass; tests/ full suite 36/36"
        status: pass
      - kind: manual_procedural
        ref: "Throwaway test-bot + channel walkthrough: after a provisional grant, tap «✅ Подтверждаю» as the blogger -> subscriber sees Активна + gets the confirm DM; repeat with «❌ Не вижу оплаты» -> subscriber sees Нужно повторить чек + the 24h DM, resend a valid receipt -> moves back toward confirmed; confirm a foreign Telegram user cannot approve someone else's payment"
        status: unknown
    human_judgment: true
    rationale: "No real Telegram client / Mini App runtime available in this environment -- the plan's own <human-check> for Task 3 requires visually confirming the review-queue DM, button taps, and Screen 3 variant rendering in an actual Telegram session, matching 02-01/02-02's identical precedent."

# Metrics
duration: 25min
completed: 2026-07-11
status: complete
---

# Phase 2 Plan 3: Blogger Review Queue + Resubmission Window Summary

**D-01 inline-button blogger review (Подтверждаю/Не вижу оплаты) with a mandatory CallbackQuery ownership re-check, a 24h non-revoking resubmission window on reject, and Screen 3's Confirmed/Rejected Mini App variants driven by an extended `get_subscriber_state`.**

## Performance

- **Duration:** ~25 min (commit span 21:49–21:55, plus context-gathering/reading)
- **Started:** 2026-07-11T21:44:00Z (approx.)
- **Completed:** 2026-07-11T21:55:02Z
- **Tasks:** 3
- **Files modified:** 10 (1 created, 9 modified)

## Accomplishments
- `subscription_service.py`: `get_payment` (eager-loads the owning Blogger via a new relationship), `confirm_payment` (activates the linked Subscription -- access was already granted provisionally in Plan 02, this never re-grants), `reject_payment` (opens a 24h resubmission window, deliberately never calls `channel_access.revoke`)
- `review_router` (`app/bot/handlers.py`): `ReviewCallback`/`ReviewAction` `CallbackData` factory, `build_review_keyboard()` with the exact D-01 button labels, and confirm/reject handlers that re-verify `CallbackQuery.from_user.id == payment.blogger.telegram_user_id` **before** calling either service function -- a mismatched clicker gets a `show_alert=True` denial and zero state mutation (T-02-03-01, the Phase 1 IDOR lesson applied a second time to a different auth surface)
- Receipt intake (`_handle_incoming_receipt`) now DMs the blogger the review-queue message + inline keyboard for every queued payment, regardless of auto-check outcome
- `get_subscriber_state` extended to route to `confirmed` (Subscription active), `provisional` (unchanged from Plan 02), or `rejected` -- the latter unifies a blogger's manual reject and an auto-check violation that never reached `channel_access.grant()`, per 02-UI-SPEC.md's Open Item #2 default
- Subscriber Mini App Screen 3: Confirmed (Success badge "Активна", green CTA) and Rejected (plain header, Warning badge "Нужно повторить чек", "Отправить чек ещё раз" CTA that closes the Mini App back to the bot chat) variants, driven by a single `STATUS_VARIANTS` table in `app.js`
- Full suite: 36/36 tests passing (32 prior + 4 new)

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing tests for confirm/reject + IDOR + resubmission window** - `5936370` (test)
2. **Task 2: subscription_service + IDOR-guarded review-queue router** - `05eae32` (feat)
3. **Task 3: Screen 3 Confirmed + Rejected(resubmission) variants** - `3738dff` (feat)

_TDD tasks 1-2 form a RED -> GREEN pair (no refactor commit needed -- code was written directly to the pattern-matched shape)._

## Files Created/Modified
- `app/db/models.py` - `Payment.blogger`/`Payment.subscriber` relationships (`lazy="selectin"`), the only ORM relationships in this codebase (see Decisions)
- `app/services/subscription_service.py` - `get_payment`, `confirm_payment`, `reject_payment`
- `app/services/subscriber_service.py` - `get_subscriber_state` extended with confirmed/rejected routing
- `app/bot/handlers.py` - `review_router`, `ReviewCallback`, `ReviewAction`, `build_review_keyboard()`, `on_review_confirm`/`on_review_reject` (IDOR-guarded); `_handle_incoming_receipt` now sends the blogger the review-queue DM
- `app/main.py` - registered `review_router`
- `app/api/schemas.py` - `SubscriberStateOut` docstring updated for the new status vocabulary
- `tests/test_review_queue.py` - Tests A-D covering confirm, reject (no revoke), IDOR guard, resubmission
- `frontend/index.html` - Screen 3 markup extended with `#status-check` id for hero-visibility toggling
- `frontend/app.js` - `STATUS_VARIANTS` table + rewritten `renderStatusScreen`/CTA click handler
- `frontend/styles.css` - `.status-badge--success`, `.cta-button.green`

## Decisions Made
- Added `Payment.blogger`/`Payment.subscriber` as the codebase's only SQLAlchemy `relationship()`s (everything else uses explicit `select()`) -- narrowly justified by the ownership re-check's need for eager-loaded owner data; see key-decisions above for the full rationale.
- Review-queue DM sent from `handlers.py`, not `receipt_service.py`, to avoid a circular import and match Task 2's declared file scope.
- Confirm/reject DM copy omits the UI-SPEC `{expiry_date}` placeholder (no renewal data exists yet, Phase 3 scope) -- same discretion call as Plan 02.
- `get_subscriber_state`'s `rejected` status is inferred from "a Payment exists but no Subscription row does" for the auto-violation case, since `Payment` has no persisted auto-check-outcome column -- deliberately avoids a schema change and avoids regressing Plan 02's existing tests. Full rationale, including the resulting generic (non-reason-specific) Rejected copy and a documented ACCESS-02/03 edge case, is in key-decisions above.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical Functionality] Added `Payment.blogger`/`Payment.subscriber` SQLAlchemy relationships**
- **Found during:** Task 2 (subscription_service + review router)
- **Issue:** The plan's own Task 2 `<read_first>` and RESEARCH.md Pattern 6's code example both write `payment.blogger.telegram_user_id` directly for the ownership check, but `app/db/models.py` has zero ORM `relationship()` declarations anywhere (every join in this codebase is an explicit `select()`) -- without one, `payment.blogger` simply doesn't exist as an attribute, making the mandatory ownership re-check (T-02-03-01, explicitly flagged as security-critical in this plan's threat model) impossible to implement as specified.
- **Fix:** Added `Payment.blogger`/`Payment.subscriber` as `relationship(..., lazy="selectin", viewonly=True)` -- `selectin` loading issues the extra SELECT as part of the original async query (safe under `AsyncSession`, unlike a deferred lazy-load that would raise); `viewonly=True` documents that these are read paths only, never a write-back surface.
- **Files modified:** app/db/models.py
- **Verification:** tests/test_review_queue.py Test C (IDOR guard) directly exercises `payment.blogger.telegram_user_id`; full suite green (36/36), no regression to Plan 01/02's models.py-dependent tests.
- **Committed in:** `05eae32` (Task 2 commit)

**2. [Rule 2 - Missing Critical Functionality] Extended `subscriber_service.get_subscriber_state` and `app/api/schemas.py` beyond Task 3's declared `files_modified`**
- **Found during:** Task 3 (Screen 3 Confirmed/Rejected variants)
- **Issue:** Task 3's declared `<files>` list is `app/api/subscriber.py, frontend/index.html, frontend/app.js, frontend/styles.css` -- but the actual routing decision (provisional vs. confirmed vs. rejected) lives in `app/services/subscriber_service.py::get_subscriber_state`, which the plan's own Task 3 `<action>` text explicitly instructs extending ("Extend GET /api/subscriber/state (and get_subscriber_state)..."). `app/api/subscriber.py`'s route itself needed no code change -- it already forwards `state.status` generically -- so the real work landed in the service layer the plan named but didn't list as a file. Mirrors 02-02-SUMMARY.md's identical precedent for Plan 02's Task 3.
- **Fix:** Extended `get_subscriber_state` with the confirmed/rejected routing logic (see key-decisions). Also lightly updated `SubscriberStateOut`'s docstring in `app/api/schemas.py` for accuracy (no field/type changes).
- **Files modified:** app/services/subscriber_service.py, app/api/schemas.py
- **Verification:** grep gates (Активна/Нужно повторить чек/Отправить чек ещё раз) pass across index.html+app.js; full suite green (36/36); `node --check frontend/app.js` passes.
- **Committed in:** `3738dff` (Task 3 commit)

---

**Total deviations:** 2 auto-fixed (2 missing critical functionality)
**Impact on plan:** Both auto-fixes were necessary for the plan's own stated requirements (the security-critical ownership check; the Confirmed/Rejected routing the plan's action text explicitly asked for) to be implementable at all. No scope creep beyond what completing each task's own action text required.

## Issues Encountered
None - all tests passed on first implementation attempt against the existing local Postgres container (`subscription_bot_pg`) and `.venv`; no migration was needed (relationship() additions are ORM-layer only, no schema change).

## User Setup Required

None - no external service configuration required. Uses the existing local Postgres container and `.venv`.

## Next Phase Readiness

- `subscription_service.confirm_payment/reject_payment`, the IDOR-guarded `review_router`, and Screen 3's Confirmed/Rejected variants are all in place for Plan 04 (the resubmission-deadline sweep + terminal Revoked state) to build on.
- `Payment.resubmission_deadline` is populated by `reject_payment` and ready for Plan 04's scheduler to query against; `Payment.blogger`/`Payment.subscriber` relationships are available for the sweep to reuse rather than re-deriving.
- Screen 3's `STATUS_VARIANTS` table in `app.js` is structured so Plan 04 can add a fourth `revoked` entry without restructuring the render function -- follow this shape, don't re-derive.
- **Known, documented gaps carried forward (not blockers):**
  - The Rejected screen/DM copy is one generic line, not UI-SPEC's three reason-specific violation variants -- upgrading this requires persisting the auto-check outcome on `Payment` (a schema change), out of this plan's scope (see key-decisions).
  - The rare ACCESS-02/03-on-first-payment edge case (documented above) can show a subscriber the Rejected UI when their receipt was actually fine -- acceptable MVP degradation, not a data-loss or security issue.
  - The plan's own Task 3 `<human-check>` (real Telegram-client walkthrough of the confirm/reject/resubmission flow) has not been performed -- no Telegram runtime available in this environment, matching every prior plan's identical precedent. Automated verification (pytest, `node --check`, grep gates) all pass; this is deferred to the end-of-phase manual verification the plan itself schedules.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-11*

## Self-Check: PASSED

All 10 created/modified files confirmed present on disk; all 3 task commit hashes (5936370, 05eae32, 3738dff) confirmed in git log.
