---
phase: 02-subscriber-payment-access
verified: 2026-07-11T22:20:00Z
status: gaps_found
score: 7/8 must-haves verified
behavior_unverified: 0
overrides_applied: 0
gaps:
  - truth: "A rejected payment whose 24-hour resubmission window lapses with no valid resubmission actually results in the subscriber's access being revoked in the running system (ROADMAP Phase 2 Success Criterion 4, second half; PAY-06's «...только потом доступ закрывается»)."
    status: failed
    reason: "subscription_service.sweep_expired_resubmissions() is correctly implemented and passes a real unit test (tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched), but it is never invoked anywhere in the running application outside that test. grep across app/ and README.md confirms zero production call sites: no cron endpoint, no admin command, no FastAPI route, no startup/lifespan hook, no APScheduler registration. README.md explicitly states 'Railway Cron Jobs (daily renewal checks etc.) are added in later phases' with no mention of a bootstrap/manual path for this specific sweep. In the deployed system today, a rejected subscriber who never resubmits keeps channel access indefinitely — the state machine and the actor exist, but nothing ever pulls the trigger. This is a materially different situation from the join-detection handler or the receipt-intake handler, both of which ARE registered on the live dispatcher/router."
    artifacts:
      - path: "app/services/subscription_service.py"
        issue: "sweep_expired_resubmissions (lines 93-179) is a correct, tested pure function with zero production call sites — dead code from the running system's perspective."
    missing:
      - "A trigger mechanism that actually invokes sweep_expired_resubmissions on a recurring cadence: a Railway Cron Job hitting a small authenticated endpoint, a minimal in-process scheduler, or at minimum a documented manual-invocation path (admin script/command) the blogger or operator can run today."
      - "Alternatively, an explicit user-approved override deferring PAY-06's automatic-revoke enforcement to Phase 3 — note that REQUIREMENTS.md's traceability table and this phase's own 02-CONTEXT.md assign PAY-06 fully to Phase 2, and Phase 3's requirement list (RENEW-01/02/03, CAB-01..05) contains no requirement that clearly re-covers this specific sweep-invocation gap (Phase 3 SC5's grace period is for the renewal flow, not the initial-payment resubmission window)."
---

# Phase 2: Subscriber Payment & Access Verification Report

**Phase Goal:** A subscriber can pay through the blogger's existing payment link and be granted working channel access automatically, with a manual-review safety net.
**Verified:** 2026-07-11T22:20:00Z
**Status:** gaps_found
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | (SC1/OFFER-01/02) A subscriber opening a blogger's startapp link who has never accepted the offer sees the Offer screen first; every other subscriber screen is server-gated behind acceptance; acceptance is remembered and never re-asked | ✓ VERIFIED | `app/api/subscriber.py::get_state` returns `screen` from `subscriber_service.get_subscriber_state`, which returns `"offer"` while `offer_accepted_at is None`. `accept_offer` only sets the timestamp if currently `None` (idempotent). `tests/test_offer_and_payment_info.py::test_offer_state_routing_and_idempotent_accept` — **re-run by verifier, PASSED**: asserts screen transitions offer→payment and a second accept-offer call leaves the row/timestamp unchanged. Frontend (`frontend/app.js::loadSubscriberState`) never decides the screen itself, only renders whatever `screen` the server names. |
| 2 | (SC2/PAY-01/02) After accepting, subscriber sees the blogger's real payment link + numbered instructions to send a receipt to the bot chat, gated on blogger compliance | ✓ VERIFIED | `GET /api/subscriber/payment-info` 403s pre-acceptance (`test_payment_info_requires_offer_acceptance` — **re-run, PASSED**) and returns `payment_link=None` unless `blogger_service.can_accept_payments()` is true (`test_payment_info_reflects_compliance_gate` — **re-run, PASSED**, asserts the non-compliant blogger's real link string never appears in the response body at all). `frontend/index.html`/`app.js` contain "Принимаю", "Перейти к оплате", and "не через Mini App" (receipt-via-bot-chat instruction) — all grep-confirmed present and wired to the three subscriber endpoints; no file-upload widget in the subscriber flow. |
| 3 | (SC3/PAY-02/03/04/ACCESS-01) A subscriber who sends a PDF or screenshot receipt to the bot gets an automatic check (recipient/amount for PDF, exact sha256 reuse for both) and, when no explicit violation is found, an immediate single-use invite link — while the payment is unconditionally queued for the blogger's later review | ✓ VERIFIED | `app/services/receipt_service.py::submit_receipt` always inserts a `Payment` row first, then calls `channel_access.grant()` only when the check outcome is `"ok"`. `app/services/receipt_verification.py::check_pdf`/`check_screenshot` implement the D-03 regex + D-02 exact-hash dedup exactly as specified. `receipt_router` (`F.document`/`F.photo`) is registered on the live dispatcher (`app/main.py: dp.include_router(receipt_router)`). Re-run by verifier: `test_screenshot_receipt_grants_provisional_access_and_queues_payment`, `test_pdf_amount_mismatch_and_recipient_mismatch_never_grant` — both **PASSED** against real Postgres. |
| 4 | (PAY-03) An explicit auto-check violation (recipient mismatch, amount mismatch, or already-used receipt) does NOT grant access and returns the specific violation message | ✓ VERIFIED | `receipt_service.submit_receipt` only calls `channel_access.grant` when `result.outcome == "ok"`; `app/bot/handlers.py::_VIOLATION_MESSAGES` maps each outcome to distinct subscriber-facing copy. `test_duplicate_screenshot_receipt_never_grants_twice`, `test_pdf_amount_mismatch_and_recipient_mismatch_never_grant` — **re-run, PASSED**, explicitly assert `invite_mock.assert_not_awaited()`. |
| 5 | (ACCESS-02) A subscriber already in the channel never gets a second invite link | ✓ VERIFIED | `channel_access.grant()` calls `is_member()` (via `get_chat_member`) before ever calling `create_chat_invite_link`; returns `None` if already active. `test_already_a_member_never_gets_a_second_invite_link` — **re-run, PASSED**. Also integration-confirmed post-join: `test_join_then_grant_never_mints_a_second_link` — **re-run, PASSED**. |
| 6 | (ACCESS-03) Any Telegram Bot API failure while granting access notifies the blogger by DM instead of failing silently | ✓ VERIFIED | `channel_access.grant()`/`revoke()`/`revoke_invite_link()`/`re_grant()` all wrap the Bot API call in `try/except TelegramAPIError` and call `_notify_blogger` — never a bare `except: pass` on the primary action. `test_grant_failure_notifies_blogger_instead_of_failing_silently` — **re-run, PASSED**, asserts `bot.send_message` was awaited with the blogger's telegram id. |
| 7 | (PAY-05) For every queued payment the blogger receives a bot message with «✅ Подтверждаю»/«❌ Не вижу оплаты» inline buttons; a blogger can only affect their own payment (IDOR-safe); confirming activates the subscription | ✓ VERIFIED | `_handle_incoming_receipt` DMs the blogger `build_review_keyboard(payment_id)` for every reachable outcome (a `Payment` row exists in every case that reaches this point). `review_router` handlers re-verify `query.from_user.id == payment.blogger.telegram_user_id` **before** calling `confirm_payment`/`reject_payment`. `test_review_callback_ownership_guard_blocks_foreign_clicker` — **re-run, PASSED**: constructs a real `CallbackQuery` with a foreign `from_user.id`, asserts `payment.status` unchanged, then confirms the real owner's identical click succeeds. `test_confirm_payment_activates_subscription` — **re-run, PASSED**. |
| 8 | (PAY-06, first half) «Не вижу оплаты» opens a 24-hour resubmission window without immediately revoking access, and a valid receipt resubmitted within the window moves the payment back toward confirmed | ✓ VERIFIED | `subscription_service.reject_payment` only sets `status="rejected"` + `resubmission_deadline=now+24h`; never calls `channel_access.revoke`. `test_reject_payment_opens_resubmission_window_without_revoking` — **re-run, PASSED**, explicitly asserts `ban_mock.assert_not_awaited()`. `test_resubmission_within_window_reenters_review_queue` — **re-run, PASSED**: a second receipt within the window produces a fresh `pending_review` Payment that can then be confirmed. |
| 9 | (PAY-06, second half / ROADMAP SC4) A rejected payment whose 24-hour resubmission window lapses with no valid resubmission actually results in access being revoked **in the running system** | ✗ FAILED | `sweep_expired_resubmissions()` is correctly implemented and its own unit test passes, but it has **zero production call sites**. See Gaps below. |
| 10 | The webhook requests `chat_member` updates (fixing the known silent-drop bug) and a joining subscriber's exact invite link is revoked the instant they join | ✓ VERIFIED | `app/main.py::ALLOWED_UPDATES` includes `chat_member` alongside `message`/`my_chat_member`/`callback_query`; `on_subscriber_joined` (`app/bot/handlers.py`, registered on `channel_membership_router`, itself `dp.include_router`-ed in `main.py`) resolves the joining subscriber's `Subscription` and calls `channel_access.revoke_invite_link` with the exact stored link, stamping `joined_at`. `test_join_detection_revokes_the_exact_link_and_stamps_joined_at`, `test_allowed_updates_includes_chat_member_and_prior_update_types` — **re-run, both PASSED**. |

**Score:** 9/10 truths verified (0 present-but-behavior-unverified; 1 failed)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/db/models.py::Subscriber` | identity row, `telegram_user_id` unique, `offer_accepted_at` | ✓ VERIFIED | Present exactly as specified, plus `active_blogger_id` (documented Plan 02 deviation). |
| `app/db/models.py::Payment` | receipt bytes + dedup keys + status | ✓ VERIFIED | Present with `UniqueConstraint(blogger_id, chek_number)` / `(blogger_id, file_hash)`; `Payment.blogger`/`Payment.subscriber` relationships (`lazy="selectin"`) added for the IDOR ownership check. |
| `app/db/models.py::Subscription` (extended) | subscriber_id, status, invite_link, joined_at | ✓ VERIFIED | All fields present, `status` vocabulary `provisional/active/revoked` consistently used. |
| `app/services/subscriber_service.py` | get_or_create_subscriber, accept_offer, get_subscriber_state | ✓ VERIFIED | All present; `get_subscriber_state` routes offer/payment/status(provisional/confirmed/rejected). No `"revoked"` branch (see Gaps Summary — minor, non-blocking, documented). |
| `app/api/subscriber.py` | GET /state, POST /accept-offer, GET /payment-info | ✓ VERIFIED | All three routes present, auth via `get_current_blogger`, server-side gates confirmed by tests. |
| `app/services/channel_access.py` | is_member, grant, revoke, re_grant | ✓ VERIFIED | Present; also `revoke_invite_link` (Plan 04 addition), all wrapped in ACCESS-03 failure-notify. |
| `app/services/receipt_verification.py` | check_pdf, check_screenshot, VerificationResult | ✓ VERIFIED | Present, pure functions, D-02/D-03 exactly as specified. |
| `app/services/receipt_service.py` | submit_receipt orchestration | ✓ VERIFIED | Verify → unconditional Payment insert → grant-if-clean, IntegrityError race backstop. |
| `app/bot/handlers.py::receipt_router` | F.document/F.photo intake | ✓ VERIFIED | Registered in `main.py`; resolves target blogger via `Subscriber.active_blogger_id`. |
| `app/services/subscription_service.py` | get_payment, confirm_payment, reject_payment, sweep_expired_resubmissions | ⚠️ PARTIALLY WIRED | `get_payment`/`confirm_payment`/`reject_payment` fully wired into `review_router`. `sweep_expired_resubmissions` exists, is correct and tested, but is an **orphaned artifact from a production standpoint** — no caller anywhere outside its own test. |
| `app/bot/handlers.py::review_router` | CallbackData review buttons, IDOR re-check | ✓ VERIFIED | Registered in `main.py`; ownership re-check happens before any mutation. |
| `app/bot/handlers.py::on_subscriber_joined` | chat_member join-detection revoke | ✓ VERIFIED | Registered on `channel_membership_router`, itself included in `main.py`. |
| `app/main.py::ALLOWED_UPDATES` + startup hook | explicit allowed_updates incl. chat_member | ✓ VERIFIED | Module-level constant, passed to `bot.set_webhook` from a `lifespan` startup hook (self-healing when `PUBLIC_BASE_URL` set); README's manual curl also updated. |
| Alembic migrations (subscribers, payments, subscription extension) | apply cleanly | ✓ VERIFIED | `alembic current` → `ebd9f3cf2bd8 (head)`, full chain from `3428ab6581a4` verified — **re-run by verifier**. |
| Frontend subscriber screens 1/1a/2/3(all variants) | server-driven routing | ✓ VERIFIED | `node --check frontend/app.js` passes; all UI-SPEC copy grep-confirmed present (`Принимаю`, `Перейти к оплате`, `не через Mini App`, `На проверке`, `Активна`, `Нужно повторить чек`, `Отправить чек ещё раз`); `STATUS_VARIANTS` table has 3 of 4 conceptual states (no `revoked` entry — minor, documented, non-blocking). |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `GET /api/subscriber/payment-info` | `blogger_service.can_accept_payments()` | direct call, same Phase 1 gate | ✓ WIRED | No re-derived compliance check; `payment_link=None` unless eligible. |
| Subscriber routes | `get_current_blogger` (initData) | `Depends(get_current_blogger)` | ✓ WIRED | Identity-agnostic dependency reused as-is; 401 on missing/tampered initData, no DB row written. |
| `receipt_router` (bot message) | `receipt_service.submit_receipt` | direct call from `_handle_incoming_receipt` | ✓ WIRED | Registered on live `dp`; unit-tested end-to-end via the service call the handler wraps. |
| `receipt_service.submit_receipt` | `channel_access.grant` | called only on `outcome == "ok"`, THEN Payment queued unconditionally | ✓ WIRED | Confirmed by test ordering assertions (Payment row exists regardless of outcome; grant only on `"ok"`). |
| `channel_access.grant` | `is_member` (getChatMember) | called before `create_chat_invite_link` | ✓ WIRED | ACCESS-02 idempotency confirmed by test. |
| Review callback (`ReviewCallback`) | `subscription_service.confirm_payment`/`reject_payment` | ownership re-check before call | ✓ WIRED | `payment.blogger.telegram_user_id != query.from_user.id` guard confirmed to block mutation via real `CallbackQuery` objects in test. |
| `chat_member` webhook event | `on_subscriber_joined` → `channel_access.revoke_invite_link` | `ALLOWED_UPDATES` includes `chat_member`; handler registered on live router | ✓ WIRED | Confirmed by test (exact stored `invite_link` passed to the revoke call) and by `ALLOWED_UPDATES` constant test. |
| Lapsed `resubmission_deadline` | `channel_access.revoke` (actual access removal) | `subscription_service.sweep_expired_resubmissions` | ✗ **NOT WIRED IN PRODUCTION** | The function correctly performs this link when called directly (proven by test), but nothing in the running application (no cron, no scheduler, no endpoint, no startup task) ever calls it. This is the phase's one real gap — see Gaps Summary. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|---------------------|--------|
| Screen 2 payment card | `data.price`/`data.payment_link` | `GET /api/subscriber/payment-info` → live `Blogger` row via `can_accept_payments()` | Yes (real DB row, not static) | ✓ FLOWING |
| Screen 3 status | `lastSubscriberState.status`/`invite_link` | `GET /api/subscriber/state` → `get_subscriber_state` → live `Subscription`/`Payment` query | Yes | ✓ FLOWING |
| Blogger review-queue DM | `payment_id`, subscriber handle, price | `_handle_incoming_receipt` reading the just-inserted `Payment` row | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite passes against real Postgres (independently re-run) | `.venv/bin/python -m pytest tests/ -q` | `40 passed in 0.72s` | ✓ PASS |
| All four phase-2 test files individually re-run with verbose output | `.venv/bin/python -m pytest tests/test_offer_and_payment_info.py tests/test_receipt_flow.py tests/test_review_queue.py tests/test_join_detection.py -v` | `17 passed` | ✓ PASS |
| Alembic migrations apply cleanly to head | `.venv/bin/python -m alembic current` | `ebd9f3cf2bd8 (head)` | ✓ PASS |
| `node --check` on frontend | `node --check frontend/app.js` | exit 0 | ✓ PASS |
| No debt markers in phase-2-modified files | `grep -rn -E "TBD\|FIXME\|XXX\|TODO\|HACK\|PLACEHOLDER" app/ frontend/ tests/` | no matches | ✓ PASS |
| `sweep_expired_resubmissions` production call sites | `grep -rn "sweep_expired_resubmissions" app/ README.md` | only its own definition + docstring mentions, zero callers | ✗ **CONFIRMS GAP** |
| Cron/scheduler infrastructure present anywhere in the app | `grep -rn "APScheduler\|BackgroundTasks\|cron\|schedule" app/ requirements.txt` + `find` for scripts/Procfile/Railway config | none found; README explicitly defers cron to "later phases" | ✗ **CONFIRMS GAP** |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| OFFER-01 | Plan 01 | Offer is the first screen, blocks other screens until accepted | ✓ SATISFIED | Truth #1 |
| OFFER-02 | Plan 01 | Acceptance is permanent, never re-asked | ✓ SATISFIED | Truth #1 |
| PAY-01 | Plan 01 | Subscriber gets payment link + instructions | ✓ SATISFIED | Truth #2 |
| PAY-02 | Plan 02 | Subscriber sends PDF/screenshot receipt to bot | ✓ SATISFIED | Truth #3 |
| PAY-03 | Plan 02 | Automatic recipient/amount/dedup check | ✓ SATISFIED | Truths #3, #4 |
| PAY-04 | Plan 02 | Clean check → immediate access + unconditional review queue | ✓ SATISFIED | Truth #3 |
| PAY-05 | Plan 03 | Blogger manually confirms/rejects via inline buttons, IDOR-safe | ✓ SATISFIED | Truth #7 |
| PAY-06 | Plan 03 (window) + Plan 04 (terminal) | 24h resubmission window before revoke | ⚠️ **PARTIALLY SATISFIED** | Window-open half (Truth #8) fully satisfied; terminal revoke half (Truth #9) implemented but **not wired into any production trigger** — see gap. |
| ACCESS-01 | Plan 02/04 | Automatic single-use invite link on confirmed access | ✓ SATISFIED | Truths #3, #10 |
| ACCESS-02 | Plan 02/04 | No duplicate invite link for an existing member | ✓ SATISFIED | Truth #5 |
| ACCESS-03 | Plan 02 | Bot API failure notifies blogger, not silent | ✓ SATISFIED | Truth #6 |

**Orphaned requirements:** None. REQUIREMENTS.md's traceability table maps exactly these 11 IDs (OFFER-01/02, PAY-01..06, ACCESS-01..03) to Phase 2, and all 11 appear in at least one of the four plans' `requirements:` frontmatter fields (union across 02-01/02/03/04-PLAN.md covers all 11 exactly once).

### Anti-Patterns Found

None of the classic stub/placeholder patterns (TBD/FIXME/XXX/TODO/HACK/PLACEHOLDER, empty-return stubs, hardcoded-empty props) were found in any phase-2-modified file. The one real issue found (the unwired sweep) is not a stub or placeholder — it is a fully correct, tested function that is simply never called by the running application, which is a wiring gap rather than a code-quality anti-pattern.

### Human Verification Required

Every plan (01–04) independently and consistently flagged the same deferred category: real-Telegram-client walkthroughs (screen transitions, DM rendering, invite-link joins, button taps) requiring a live bot token, HTTPS tunnel, and Mini App Menu Button, none of which are available in this non-interactive environment. This mirrors Phase 1's identical, honestly-reported gap and does not indicate unbuilt functionality — the automated test suite (40/40, independently re-run against real Postgres) and all grep/`node --check` gates back every one of these flows end-to-end at the code level. These are harvested below per `workflow.human_verify_mode = end-of-phase`, but do **not** change this report's overall status, which is already `gaps_found` due to the sweep-wiring issue above.

1. **Offer → full text → back → accept → Payment screen, non-compliant payment-blocked message** (Plan 01 Task 3) — open a blogger's startapp link as a non-owner in real Telegram, confirm the full offer/payment flow renders and gates correctly.
2. **Receipt → provisional DM → join → status screen; duplicate → no second link; garbage file → invalid-file message** (Plan 02 Task 3) — throwaway test-bot walkthrough.
3. **Confirm/reject blogger walkthrough + resubmission + foreign-user rejection** (Plan 03 Task 3) — real bot/channel confirm/reject flow.
4. **Join via invite link stops working for a second person; lapsed window (or invoked sweep) actually removes the subscriber and notifies them** (Plan 04) — this item in particular should be re-tested once the sweep-wiring gap below is closed, since it currently can only be exercised by manually calling the function, not by simply waiting out the window in a deployed system.

### Gaps Summary

**One material gap blocks full goal achievement:** `subscription_service.sweep_expired_resubmissions()` — the function that actually revokes a rejected subscriber's channel access once their 24-hour resubmission window lapses (PAY-06's terminal clause, and the second half of ROADMAP Phase 2 Success Criterion 4) — is correctly implemented and passes its own real unit test, but has **no production caller anywhere**: not a cron endpoint, not a scheduler, not an admin command, not a startup task. `grep` across `app/` and `README.md` confirms this; README explicitly states cron/scheduler infrastructure is "added in later phases" with no bootstrap path documented for this specific sweep. In the system as it stands today, a subscriber whose payment the blogger rejects — and who never resubmits — keeps channel access forever, which directly contradicts both the literal PAY-06 requirement text ("...только потом доступ закрывается" / "...only then is access closed") and ROADMAP Phase 2's fourth success criterion ("...before access is revoked").

This was a known, explicitly-flagged open question during planning (02-RESEARCH.md "Open Question 1": "Where exactly does the 24h resubmission-deadline sweep (PAY-06) get enforced — a minimal check in this phase, or deferred entirely to Phase 3's scheduler?"), but the question was never resolved with an explicit user/product-owner decision in 02-CONTEXT.md's `<decisions>` section (which covers D-01 through D-04, none of which address this). Plan 04's executor resolved the open question unilaterally in the SUMMARY/PLAN artifacts ("the recurring timer... is deferred to Phase 3"), and REQUIREMENTS.md/02-CONTEXT.md both assign PAY-06 fully to Phase 2, while Phase 3's own requirement list (RENEW-01/02/03, CAB-01..05) contains no requirement that clearly re-covers this specific gap — Phase 3 Success Criterion 5's grace period covers the *renewal* flow (RENEW-03), a related but distinct lifecycle stage from the *initial-payment* resubmission window this gap concerns. Per Step 9b's conservative-deferral rule, this gap is therefore **not** deferred to Phase 3 and is reported here as an actionable gap.

Everything else — the offer gate, the payment-instructions screen, receipt intake and auto-verification, the provisional grant, the manual review queue with its IDOR guard, the resubmission window's non-revoking open state, ACCESS-02 idempotency, ACCESS-03 failure notification, and the join-detection revoke-on-join fix (including the underlying `allowed_updates` webhook bug) — is genuinely built, wired into the live dispatcher/router, and independently re-verified against a real running Postgres-backed test suite (not trusted from any SUMMARY.md claim).

---

_Verified: 2026-07-11T22:20:00Z_
_Verifier: Claude (gsd-verifier)_
