---
phase: 02-subscriber-payment-access
plan: 02
subsystem: payments
tags: [pdfplumber, pillow, hashlib, aiogram, sqlalchemy, alembic, vanilla-js]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: "Plan 01: Subscriber model, subscriber_service (get_or_create_subscriber, accept_offer, get_subscriber_state), subscriber API routes, Offer + Payment-instructions Mini App screens"
provides:
  - Payment model (receipt bytes + dedup keys + status) and extended Subscription (subscriber identity, status, invite_link, joined_at)
  - app/services/channel_access.py (is_member/grant/revoke/re_grant Bot-API wrappers, ACCESS-01/02/03)
  - app/services/receipt_verification.py (check_pdf/check_screenshot, pure PAY-03 checks)
  - app/services/receipt_service.py (submit_receipt orchestration -- verify, unconditional queue, provisional grant)
  - app/bot/handlers.py::receipt_router (F.document/F.photo receipt intake)
  - Subscriber Mini App Screen 3 -- Provisional state variant
  - Subscriber.active_blogger_id (last-viewed-blogger tracking for bot-chat receipt resolution)
affects: [02-03, 02-04, subscriber-cabinet-phase-3]

# Tech tracking
tech-stack:
  added: [pdfplumber==0.11.10, pillow==12.3.0]
  patterns:
    - "Bot chat message as the entry point for a subscriber-facing capability, not a Mini App HTTP route (receipt intake has no query params, so the target blogger is resolved via a persisted 'last active blogger' pointer set at Mini App payment-info load time)"
    - "DB-level uniqueness (nullable dedup columns) as the real dedup guard, with an app-layer pre-check for a friendly outcome and an IntegrityError catch as the race backstop"
    - "Provisional-grant-then-unconditional-queue: access is granted on a clean auto-check BEFORE the payment row's review outcome is known, never the other way around"
    - "Service module wraps every Bot API channel-membership call once (channel_access.py), reused identically by every future grant/revoke call site (review-queue confirm, scheduler)"

key-files:
  created:
    - app/services/channel_access.py
    - app/services/receipt_verification.py
    - app/services/receipt_service.py
    - tests/test_receipt_flow.py
    - alembic/versions/ebd9f3cf2bd8_add_payments_table_and_extend_.py
  modified:
    - app/db/models.py
    - app/bot/handlers.py
    - app/main.py
    - app/api/subscriber.py
    - app/api/schemas.py
    - app/services/subscriber_service.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css
    - requirements.txt

key-decisions:
  - "Subscriber.active_blogger_id added (Rule 2 deviation, not in the plan's declared files_modified list): a receipt arrives as a bare Telegram chat message with no query params, so receipt-intake has no other way to resolve which blogger a given receipt is for. Set every time the subscriber successfully loads GET /api/subscriber/payment-info for a blogger -- a best-effort 'last blogger this subscriber was about to pay' signal, not a full multi-blogger in-flight-payment tracker. Acceptable for MVP's linear Offer -> Payment -> receipt flow; revisit if a subscriber genuinely needs to pay two bloggers in quick succession."
  - "receipt_service.submit_receipt's blogger_slug_or_id parameter accepts either a slug (string, Mini App context) or a raw blogger id (int, bot chat context via active_blogger_id) -- explains the plan's own 'slug_or_id' naming."
  - "receipt_verification.check_pdf's PDF text extraction is isolated into a private _extract_text_from_pdf helper specifically so tests can monkeypatch just that step and feed a fixture string through the real regex (D-03) -- no real 'Мой налог' PDF sample was needed to test the extraction logic."
  - "A duplicate/race-losing Payment row is still inserted, but with chek_number/file_hash left NULL -- the DB unique constraint only ever holds a dedup key once, on the legitimate first submission, so 'always insert a Payment row even on a violation' and 'DB-level uniqueness is the real dedup guard' can both be true simultaneously."
  - "get_subscriber_state extended to return 'status' (Screen 3) only when a provisional Subscription row exists for the (subscriber, blogger) pair -- a submitted receipt that hit an auto-check violation (no grant, no Subscription row) keeps the subscriber on the Payment screen for now, since this plan builds no UI variant for that case yet (explicitly Plan 03 scope per the plan's own Screen 3 scoping note)."
  - "ACCESS-02's 'already a member' outcome and ACCESS-03's 'grant failed' outcome both reuse the same provisional-grant DM copy but omit the inline invite-link button (no link exists in either case) -- UI-SPEC has no dedicated copy variant for these edges, and reusing the base message avoids inventing unreviewed copy."

requirements-completed: [PAY-02, PAY-03, PAY-04, ACCESS-01, ACCESS-02, ACCESS-03]

coverage:
  - id: D1
    description: "A never-seen screenshot receipt creates a Payment row (pending_review) and immediately grants provisional channel access via a single-use invite link (PAY-04/ACCESS-01)"
    requirement: "PAY-04"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_screenshot_receipt_grants_provisional_access_and_queues_payment"
        status: pass
    human_judgment: false
  - id: D2
    description: "Resubmitting the exact same screenshot bytes for the same blogger returns outcome=duplicate and never mints a second invite link (PAY-03 dedup, D-02 exact-hash only)"
    requirement: "PAY-03"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_duplicate_screenshot_receipt_never_grants_twice"
        status: pass
    human_judgment: false
  - id: D3
    description: "A PDF whose extracted amount differs from the blogger's price returns amount_mismatch, and one whose extracted seller identity doesn't match the blogger's ИНН returns recipient_mismatch -- neither grants access (PAY-03 PDF checks, D-03 best-guess regex fed via a monkeypatched extraction step)"
    requirement: "PAY-03"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_pdf_amount_mismatch_and_recipient_mismatch_never_grant"
        status: pass
    human_judgment: false
  - id: D4
    description: "A subscriber already an active channel member never receives a second invite link, but the Payment row is still recorded (ACCESS-02 idempotent grant)"
    requirement: "ACCESS-02"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_already_a_member_never_gets_a_second_invite_link"
        status: pass
    human_judgment: false
  - id: D5
    description: "A Bot API failure while creating the invite link is caught and DMs the blogger instead of failing silently (ACCESS-03)"
    requirement: "ACCESS-03"
    verification:
      - kind: unit
        ref: "tests/test_receipt_flow.py#test_grant_failure_notifies_blogger_instead_of_failing_silently"
        status: pass
    human_judgment: false
  - id: D6
    description: "Receipt-intake bot router (F.document/F.photo) is registered and wired to receipt_service.submit_receipt; the provisional-grant DM carries a single-use invite button; violation/invalid-file messages match the UI-SPEC copy; Subscriber Mini App Screen 3 (Provisional variant) renders from server state via GET /api/subscriber/state"
    requirement: "PAY-02"
    verification:
      - kind: automated_ui
        ref: "node --check frontend/app.js && grep gates for receipt_intake, F.document, F.photo, receipt_router, На проверке (all pass, see Task 3 verify block); tests/ full suite 32/32"
        status: pass
      - kind: manual_procedural
        ref: "Throwaway test-bot + channel walkthrough: send a screenshot receipt, confirm the provisional-grant DM + working invite button, join, confirm the Mini App status screen shows На проверке; resend the same screenshot -> duplicate message, no second link; send a garbage file -> invalid-file message"
        status: unknown
    human_judgment: true
    rationale: "No real Telegram client / Mini App runtime available in this environment -- the plan's own <human-check> for Task 3 requires visually confirming the DM, invite-link join, and status-screen rendering in an actual Telegram session, matching 02-01's identical precedent."

# Metrics
duration: 45min
completed: 2026-07-11
status: complete
---

# Phase 2 Plan 2: Receipt Intake + Auto-Verify + Provisional Access Summary

**Receipt-to-access pipeline: a subscriber's PDF or screenshot receipt sent as a bot chat message runs through pdfplumber/Pillow-based auto-checks (recipient/amount for PDFs, sha256 dedup for screenshots) and, when clean, immediately mints a single-use Telegram invite link while unconditionally queuing the payment for the blogger's later review.**

## Performance

- **Duration:** ~45 min (commit span 17:56–18:07, plus context-gathering/reading)
- **Started:** 2026-07-11T17:50:00Z (approx.)
- **Completed:** 2026-07-11T18:07:00Z (approx.)
- **Tasks:** 3
- **Files modified:** 15 (5 created, 10 modified)

## Accomplishments
- `Payment` model (receipt bytes + dedup keys + status) and extended `Subscription` (subscriber identity, status, invite_link, joined_at), migration applied cleanly against the local Postgres container
- `channel_access.py`: `is_member`/`grant`/`revoke`/`re_grant` Bot-API wrappers -- `grant()` checks membership before minting a link (ACCESS-02), and any Bot API failure DMs the blogger instead of failing silently (ACCESS-03)
- `receipt_verification.py`: pure `check_pdf`/`check_screenshot` functions returning an explicit `VerificationResult` outcome (`ok`/`recipient_mismatch`/`amount_mismatch`/`duplicate`/`unreadable`) -- PDF text extraction isolated behind `_extract_text_from_pdf` so the D-03 best-guess regex is testable without a real "Мой налог" sample
- `receipt_service.submit_receipt()`: orchestrates verify -> unconditional Payment insert -> grant-on-clean-check (Pattern 5, the phase's core "access is never made to wait for the blogger" trust model), with an `IntegrityError` catch as the DB-uniqueness race backstop
- `receipt_router` (`app/bot/handlers.py`): `F.document`/`F.photo` handlers resolving the target blogger via a new `Subscriber.active_blogger_id` pointer, mapping outcomes to the exact UI-SPEC subscriber-facing copy including the "Перейти в канал →" invite-link button
- Subscriber Mini App Screen 3 (Access & Review status), Provisional variant only -- reuses the existing `.success-hero` structure, adds a Warning status badge and an invite-link CTA wired through `Telegram.WebApp.openLink()`
- Full suite: 32/32 tests passing (27 Phase 1 + Plan 01, 5 new)

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for receipt → auto-verify → provisional grant + access edges** - `9eece61` (test)
2. **Task 2: Data model, channel access service, and receipt verification/orchestration** - `82dceec` (feat)
3. **Task 3: Receipt-intake bot router + provisional-status Mini App screen** - `7724723` (feat)

_TDD tasks 1-2 form a RED -> GREEN pair (no refactor commit needed -- code was written directly to the pattern-matched shape)._

## Files Created/Modified
- `app/db/models.py` - added `Payment`; extended `Subscription` (subscriber_id, status, invite_link, joined_at); added `Subscriber.active_blogger_id` (deviation, see Decisions)
- `alembic/versions/ebd9f3cf2bd8_add_payments_table_and_extend_.py` - migration, explicit constraint names, applied
- `app/services/channel_access.py` - `is_member`, `grant`, `revoke`, `re_grant`
- `app/services/receipt_verification.py` - `VerificationResult`, `check_pdf`, `check_screenshot`, D-03 regex constants
- `app/services/receipt_service.py` - `submit_receipt`, `SubmitOutcome`, typed exceptions
- `app/services/subscriber_service.py` - `SubscriberState` dataclass, `set_active_blogger`, extended `get_subscriber_state`
- `app/api/schemas.py` - extended `SubscriberStateOut` (status, invite_link)
- `app/api/subscriber.py` - `/state` returns the richer state; `/payment-info` calls `set_active_blogger`
- `app/bot/handlers.py` - `receipt_router` (F.document/F.photo), outcome-to-copy mapping
- `app/main.py` - registered `receipt_router`
- `tests/test_receipt_flow.py` - Tests A-E covering the happy path, duplicate dedup, PDF mismatches, ACCESS-02, ACCESS-03
- `frontend/index.html` - Screen 3 (status-section), Provisional variant
- `frontend/app.js` - status-screen rendering, invite-link CTA, routing extended for screen=status
- `frontend/styles.css` - `.status-badge`, `.status-badge--warning`, `.status-body`
- `requirements.txt` - `pdfplumber==0.11.10`, `pillow==12.3.0`

## Decisions Made
- `Subscriber.active_blogger_id` (deviation) resolves which blogger a bare bot-chat receipt belongs to -- see key-decisions above for full rationale.
- `blogger_slug_or_id` accepts a slug or a raw id, matching the plan's own parameter naming.
- PDF text extraction isolated behind `_extract_text_from_pdf` for monkeypatch-based testing without a real PDF sample.
- A duplicate/race-losing Payment row keeps `chek_number`/`file_hash` NULL so "always insert" and "DB uniqueness is the real guard" coexist without contradiction.
- `get_subscriber_state` only returns `screen=status` once a provisional Subscription exists; a violated-but-ungranted receipt leaves the subscriber on the Payment screen (Plan 03 scope for the Rejected variant).
- ACCESS-02/ACCESS-03 both reuse the base provisional-grant DM copy without an invite-link button (no UI-SPEC copy variant exists for either edge).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical Functionality] Added `Subscriber.active_blogger_id` + `subscriber_service.set_active_blogger` + extended `get_subscriber_state`/`/api/subscriber/state`/`/payment-info`**
- **Found during:** Task 3 (receipt-intake bot router)
- **Issue:** `receipt_service.submit_receipt()`'s signature (specified by the plan itself) takes a `blogger_slug_or_id` parameter, but a receipt arrives as a bare Telegram chat message with no query params or other context linking it to a specific blogger. Without some persisted "which blogger is this subscriber currently paying" signal, the bot handler has no way to resolve the target blogger for any receipt, making PAY-02 (receipt intake) impossible to implement as specified. None of `app/db/models.py::Subscriber`, `app/services/subscriber_service.py`, `app/api/subscriber.py`, or `app/api/schemas.py` were in this plan's declared `files_modified`/Task 3 `<files>` list, but the plan's own Task 3 `<action>` text explicitly instructs extending `get_subscriber_state` to also report Subscription/Payment status -- confirming these files needed to change regardless.
- **Fix:** Added `Subscriber.active_blogger_id` (nullable FK to `bloggers.id`), set via a new `subscriber_service.set_active_blogger()` called from `GET /api/subscriber/payment-info` (the point where a subscriber commits to paying a specific blogger). The receipt-intake handler resolves the target blogger via this pointer and passes it to `submit_receipt(blogger_slug_or_id=<int>)`. Also extended `get_subscriber_state`/`SubscriberStateOut`/`GET /api/subscriber/state` to return `status`/`invite_link` so Screen 3 can render (required by the same Task 3 action text).
- **Files modified:** app/db/models.py, app/services/subscriber_service.py, app/api/subscriber.py, app/api/schemas.py
- **Verification:** tests/test_receipt_flow.py exercises `submit_receipt` directly via slug (unit-level, per the plan's own Task 1 instruction), so this path isn't covered by an automated test in this plan -- it is covered by Task 3's grep gates (`receipt_intake`, `F.document`, `F.photo` present and wired) plus the full suite staying green (existing Plan 01 tests for `/state`/`/payment-info` still pass with the additive schema fields). The end-to-end "does a real chat-message receipt reach the right blogger" path is part of the deferred manual Telegram-client walkthrough (see coverage D6).
- **Committed in:** `7724723` (Task 3 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical functionality)
**Impact on plan:** Necessary for PAY-02 (receipt intake) to function at all as specified by the plan's own `submit_receipt` signature; no scope creep beyond what completing Task 3's own action text required.

## Issues Encountered
None - all tests passed on first implementation attempt; migration applied cleanly against the local Postgres container on the first try; pdfplumber/pillow installed without incident.

## User Setup Required

None - no external service configuration required. Uses the existing local Postgres container (`subscription_bot_pg`) and `.venv`.

## Next Phase Readiness

- `Payment`, extended `Subscription`, `channel_access`, `receipt_verification`, `receipt_service`, and the receipt-intake bot router are all in place for Plan 03 (manual review inline UI, PAY-05/06) to build on -- `channel_access.grant/revoke/re_grant` and the `Payment.status`/`resubmission_deadline` columns are already shaped for the confirm/reject flow.
- Screen 3's Provisional variant establishes the pattern (badge + body + CTA driven by `GET /api/subscriber/state`'s `status`/`invite_link` fields) that Plan 03 extends with the Confirmed/Rejected/Revoked variants -- follow this shape, don't re-derive.
- **Not yet done:** the plan's Task 3 `<human-check>` (real Telegram-client walkthrough: send receipt -> provisional DM -> join -> status screen; duplicate -> no second link; garbage file -> invalid-file message) has not been performed -- no Telegram runtime available in this environment, matching 02-01's identical precedent. Automated verification (pytest, `node --check`, grep gates) all pass; this is deferred to the end-of-phase manual verification the plan itself schedules, not a blocker for continuing to Plan 03.
- The `chat_member` webhook `allowed_updates` fix and join-detection revoke-on-join handler (RESEARCH.md Hard Problem 2/Pitfall 1) are explicitly out of this plan's scope per the phase's own threat register (T-02-02-03: "revoke-on-join lands in Plan 04") -- not a gap in this plan, a deferred follow-up.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-11*

## Self-Check: PASSED

All 15 created/modified files confirmed present on disk; all 3 task commit hashes (9eece61, 82dceec, 7724723) confirmed in git log.
