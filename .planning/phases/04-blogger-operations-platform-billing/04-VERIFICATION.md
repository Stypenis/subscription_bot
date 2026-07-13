---
phase: 04-blogger-operations-platform-billing
verified: 2026-07-13T21:15:00Z
status: human_needed
score: 9/9 must-haves verified
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Open the Mini App as a published blogger, tap Settings -> Дашборд. Confirm the current month's revenue matches the sum of confirmed test payments, joined/left/expiring lists are correct, the month switcher re-scopes (next disabled on current month), and 'Свой период' picks a custom range that re-scopes the figures. Confirm a second Telegram account cannot reach another blogger's dashboard."
    expected: "Dashboard renders real numbers matching seeded payments/subscriptions; period controls re-scope every figure; a non-owner account gets no access."
    why_human: "Visual rendering, month-switcher interaction, and live cross-account access denial require a real Telegram client session; not observable via static code/test inspection (04-01-PLAN.md Task 3 human-check)."
  - test: "With two Telegram accounts on a test bot: as a subscriber open Payment/Status/Subscription -> 'Написать в поддержку', send a message; confirm the blogger account receives it with the sender named. Reply to that forwarded message (swipe -> Ответить) from the blogger account; confirm the subscriber receives 'Ответ от блогера ...'. Send a second support message immediately; confirm the inline 'подождите N минут' error and that the blogger does NOT receive it."
    expected: "Forward reaches blogger chat with sender identified; native reply relays back to the correct subscriber; second immediate message is blocked client-side with inline error and never forwarded."
    why_human: "Requires two real Telegram accounts exchanging live messages and a native swipe-to-reply gesture; not automatable in the backend test environment (04-02-PLAN.md Task 3 human-check)."
  - test: "On a test bot: seed a confirmed payment, run `python -m app.jobs.sweep_billing`, confirm the blogger receives the invoice DM with the platform link and correct amount. Send a commission receipt from the blogger account; confirm the platform-admin account receives the review-queue DM with inline buttons; tap 'Подтверждаю' and confirm the blogger gets the commission-confirmed message."
    expected: "Invoice DM delivered with correct amount/link; commission receipt review DM reaches ONLY the platform admin; confirm tap notifies the blogger with commission-specific copy."
    why_human: "Requires a live Telegram bot/chat exchange across two real accounts (blogger + platform admin) and an inline-button tap; not automatable in this backend-only test environment (04-03-PLAN.md Task 3 human-check)."
---

# Phase 4: Blogger Operations & Platform Billing Verification Report

**Phase Goal:** A blogger can see how their subscription business is performing and reach support, while the platform collects its own commission using the same trusted payment pipeline.
**Verified:** 2026-07-13T21:15:00Z
**Status:** human_needed
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Dashboard revenue = SUM(confirmed Payment.price_snapshot) in period, never count × price (DASH-01) | VERIFIED | `app/services/dashboard_service.py:105-115` filters `status=="confirmed"` AND `platform_invoice_id.is_(None)` (CR-02 fix applied in commit `870ae3b`); `tests/test_dashboard.py::test_revenue_sums_only_confirmed_payments_in_period` passes |
| 2 | Period-scoped joined/left lists + forward-looking expiring-soon list (DASH-02, DASH-03) | VERIFIED | `dashboard_service.get_dashboard` builds joined/left/expiring_soon from real Subscription rows; `Subscription.ended_at` stamped on both revoke transitions (`subscription_service.py`); 4 dedicated tests pass |
| 3 | Period selectable via month switcher and custom date range, re-scoping every figure (D-01) | VERIFIED | `GET /api/blogger/dashboard` accepts `period_start`/`period_end`; WR-03 fix rejects a partial pair with 422 (`app/api/blogger.py:225-229`, commit `f83a74f`); frontend `loadDashboard()`/month-switcher/date-range wiring present in `frontend/app.js` and `frontend/index.html` |
| 4 | Dashboard silently inaccessible to anyone but the owning blogger (DASH-04) | VERIFIED | Route resolves `_resolve_owned_blogger` BEFORE calling the service (`app/api/blogger.py:230`); `tests/test_dashboard.py::test_dashboard_route_refuses_non_owner_like_settings_does` passes |
| 5 | A subscriber sends one support message that is forwarded to the blogger with the sender identified, never revealing raw contact (SUPP-01, D-04) | VERIFIED | `support_service.submit_support_message` persists + forwards via `_send_with_retry_once`, storing `forwarded_message_id`; `tests/test_support.py::test_submit_support_message_forwards_and_stores_message_id` passes |
| 6 | Blogger's native reply relays back only to the correct subscriber; untracked/wrong-owner replies are a silent no-op (D-04 safety) | VERIFIED | `on_support_reply` re-checks `support_msg.blogger.telegram_user_id != message.from_user.id`; CR-01 fix scopes `get_by_forwarded_message_id` by `blogger_telegram_id` via a JOIN + `order_by().first()` instead of `scalar_one_or_none()`, eliminating the cross-blogger `message_id` collision crash/misroute risk (commit `c50a897`); `tests/test_support.py::test_reply_to_forwarded_message_relays_to_correct_subscriber` and `test_reply_no_leak_untracked_and_wrong_owner` pass. Note: no automated test exercises the actual two-blogger-same-message_id collision scenario the fix targets — see Anti-Patterns/Info note below |
| 7 | New subscriber support messages rate-limited to 1/10min server-side; cannot be bypassed via direct API call; blogger replies never rate-limited (SUPP-02, D-05) | VERIFIED | Rate-limit check runs before persist/forward inside `submit_support_message` (`app/services/support_service.py:100-115`); `POST /api/subscriber/support` returns 429; reply path never calls `submit_support_message`. Tests B, E pass |
| 8 | Monthly sweep tallies confirmed payments per blogger and bills commission = confirmed_count × configurable rate, never hardcoded (BILL-01) | VERIFIED | `commission_amount = int(confirmed_count * settings.platform_commission)` (`app/services/billing_service.py:210`); `settings.platform_commission` is a config field (`app/config.py:16`); `tests/test_billing.py::test_commission_amount_scales_with_configured_rate_not_hardcoded` passes |
| 9 | Invoice delivered via bot chat with platform payment link + receipt instructions; commission receipt runs through Phase 2 verification/review-queue retargeted to the platform admin; confirm/reject notifies the blogger with commission copy; sweep is idempotent (BILL-02) | VERIFIED | `INVOICE_TEMPLATE` includes `{platform_payment_link}` + receipt instructions; `submit_commission_receipt` reuses `check_pdf`/`check_screenshot` + `_send_review_dm`/`build_review_keyboard` retargeted to `settings.platform_admin_telegram_id`; `_handle_review_action`'s commission branch authorizes only the platform admin; `PlatformInvoice` has `UNIQUE(blogger_id, period_start)`; 5 dedicated tests (idempotency, retargeted review, confirm/reject ownership+copy, Cron wiring) pass |

**Score:** 9/9 truths verified (0 present-but-behavior-unverified)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/db/models.py::Subscription.ended_at` | Column + migration | VERIFIED | Present, migration `ec13a7894b5c` applied in chain |
| `app/services/dashboard_service.py` | `get_dashboard()`, `_resolve_period()`, `DASHBOARD_EXPIRING_WINDOW` | VERIFIED | All present; revenue query excludes commission payments (CR-02 fixed) |
| `app/api/blogger.py::GET /api/blogger/dashboard` | Ownership-gated route | VERIFIED | `_resolve_owned_blogger` called before service; 422 guard for partial period params |
| `frontend` Dashboard screen | Month switcher, custom range, revenue card, 3 lists | VERIFIED | `frontend/index.html`/`app.js` contain `dashboard-section`, `loadDashboard()`, month/range controls wired to real fetch |
| `tests/test_dashboard.py` | 6 tests | VERIFIED | All pass |
| `app/db/models.py::SupportMessage` | Model + migration | VERIFIED | Present, migration `cb319b739193` in chain |
| `app/services/support_service.py` | `submit_support_message()`, `get_by_forwarded_message_id()`, `SupportRateLimitedError` | VERIFIED | Present; `get_by_forwarded_message_id` now takes `blogger_telegram_id` (CR-01 fix) |
| `app/api/subscriber.py::POST /api/subscriber/support` | Rate-limited route | VERIFIED | 429/200 tested |
| `app/bot/handlers.py::support_reply_router` + `on_support_reply` | Native-reply relay | VERIFIED | Registered before `receipt_router`; text/caption fallback (WR-01 fix) |
| `frontend` Support screen | Textarea, counter, inline rate-limit error, entry links | VERIFIED | Present in `index.html`/`app.js` |
| `tests/test_support.py` | 6 tests | VERIFIED | All pass |
| `app/db/models.py::PlatformInvoice` + `Payment.platform_invoice_id` | Model + migration | VERIFIED | Present, migration `0d6b01f0aa8d`, `UNIQUE(blogger_id, period_start)` |
| `app/config.py::platform_payment_link, platform_admin_telegram_id` | Config fields | VERIFIED | Present alongside pre-existing `platform_commission` |
| `app/services/billing_service.py` | `sweep_monthly_commission()`, `submit_commission_receipt()`, `_resolve_prior_period()` | VERIFIED | Present; dedup dedup-namespace fix applied (WR-02) |
| `app/jobs/sweep_billing.py` | Monthly Cron entry point | VERIFIED | `run_sweep()`/`main()` present, wiring test passes |
| `app/bot/handlers.py` commission branch | Retargeted review + commission confirm/reject | VERIFIED | Parallel platform-admin-only authorization branch present, does not weaken existing blogger-ownership check |
| `tests/test_billing.py`, `README.md` | 7 tests + docs | VERIFIED | All pass; README documents Cron command + new env vars |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `GET /api/blogger/dashboard` | `dashboard_service.get_dashboard` | `_resolve_owned_blogger` called first, blogger.id passed | WIRED | Confirmed by direct code read + IDOR test |
| `frontend/app.js::loadDashboard` | `GET /api/blogger/dashboard` | `apiFetch` | WIRED | Endpoint string + render logic present |
| `on_support_reply` | `support_service.get_by_forwarded_message_id` | blogger_telegram_id-scoped lookup | WIRED | CR-01 fix confirmed in both files |
| `POST /api/subscriber/support` | `support_service.submit_support_message` | rate-limit check before persist/forward | WIRED | Confirmed server-side enforcement, not client-only |
| `billing_service.sweep_monthly_commission` | Bot DM | `_send_with_retry_once` | WIRED | Reused verbatim per plan |
| `billing_service.submit_commission_receipt` | `_send_review_dm`/`build_review_keyboard` | retargeted to `platform_admin_telegram_id` | WIRED | Confirmed via lazy import + test D |
| `_handle_review_action` commission branch | `PlatformInvoice` mutation | `payment.platform_invoice_id is not None` gate | WIRED | Parallel authorization branch confirmed, existing check untouched |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite | `python -m pytest tests/ -q` | 93 passed | PASS |
| Phase-specific tests | `python -m pytest tests/test_dashboard.py tests/test_support.py tests/test_billing.py -v` | 19/19 passed | PASS |
| Migration chain integrity | inspected `down_revision` chain across `ec13a7894b5c` -> `cb319b739193` -> `0d6b01f0aa8d` | Correctly sequenced, `alembic heads` shows single head `0d6b01f0aa8d` | PASS |
| Local dev DB migration state | `alembic current` against configured DATABASE_URL | Shows `ebd9f3cf2bd8` (pre-Phase-3), behind head `0d6b01f0aa8d` | INFO — see note below |

**Note on dev-DB migration state:** This verification environment's `DATABASE_URL`-targeted Postgres instance is behind the migration head (Phase 3/4 migrations not applied to it), even though SUMMARY.md claims migrations were applied to a local `subbot` dev DB during the execution session. This does not affect the test suite (which manages schema via `Base.metadata`, independent of Alembic) and is judged to be a local-environment/infra discrepancy in this specific verification sandbox, not a code defect — the migration files themselves are present, correctly chained, and syntactically valid. Flagged as informational; a production/dev deploy must run `alembic upgrade head` regardless.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| DASH-01 | 04-01 | Revenue by actual confirmed payments, not count × price | SATISFIED | dashboard_service revenue query + CR-02 fix + test |
| DASH-02 | 04-01 | Joined/left lists for period | SATISFIED | dashboard_service joined/left + ended_at stamping + tests |
| DASH-03 | 04-01 | Expiring-soon list | SATISFIED | dashboard_service expiring_soon (3-day forward window) + test |
| DASH-04 | 04-01 | Dashboard access restricted to owner, silently | SATISFIED | `_resolve_owned_blogger` gate + IDOR test |
| SUPP-01 | 04-02 | Support screen forwards to blogger, sender identified | SATISFIED | support_service.submit_support_message + test |
| SUPP-02 | 04-02 | Rate limit on support messages, server-side | SATISFIED | rate-limit-before-persist + 429 route test |
| BILL-01 | 04-03 | Commission is a configurable parameter | SATISFIED | `settings.platform_commission` read, never hardcoded + test |
| BILL-02 | 04-03 | Monthly sweep bills via payment-link + receipt scheme, idempotent | SATISFIED | sweep_monthly_commission + UNIQUE constraint + retargeted review + tests |

No orphaned requirements — all 8 IDs declared across the three plans match REQUIREMENTS.md's Phase 4 mapping exactly (DASH-01..04, SUPP-01/02, BILL-01/02), and REQUIREMENTS.md marks all 8 as complete.

### Anti-Patterns Found

No debt markers (TBD/FIXME/XXX), TODO/HACK/PLACEHOLDER comments, or stub patterns found in any Phase 4-modified file (`app/db/models.py`, `app/services/subscription_service.py`, `app/services/dashboard_service.py`, `app/services/support_service.py`, `app/services/billing_service.py`, `app/api/blogger.py`, `app/api/subscriber.py`, `app/api/schemas.py`, `app/bot/handlers.py`, `app/main.py`, `app/config.py`, `app/jobs/sweep_billing.py`, `frontend/*`).

Two pre-existing Info-level findings from `04-REVIEW.md` (IN-01: float/int price schema mismatch, IN-02: resubmission path doesn't reset `joined_at`/`ended_at`) were explicitly out of the fix scope per `04-REVIEW-FIX.md` frontmatter and originate from code outside this phase's file list (Phase 1/2). Not treated as Phase 4 gaps.

One test-coverage gap noted: CR-01's fix (cross-blogger `forwarded_message_id` collision) has no dedicated regression test reproducing two bloggers sharing the same Telegram `message_id` — the existing single-blogger tests still pass, and the code fix is directly verified correct by inspection (JOIN on `Blogger.telegram_user_id` + `order_by().first()` instead of `scalar_one_or_none()`), but the exact collision scenario the bug report described is not exercised by any test. Not a blocker (code is present, correct, and wired), noted for completeness.

### Human Verification Required

### 1. Dashboard end-to-end on a real Telegram test bot

**Test:** Open the Mini App as a published blogger, tap Settings → «Дашборд». Confirm the current month's revenue matches the sum of confirmed test payments, joined/left/expiring lists are correct, the month switcher re-scopes (next disabled on current month), and «Свой период» picks a custom range that re-scopes the figures. Confirm a second Telegram account cannot reach another blogger's dashboard.
**Expected:** Dashboard renders real numbers matching seeded payments/subscriptions; period controls re-scope every figure; a non-owner account gets no access.
**Why human:** Visual rendering, month-switcher interaction, and live cross-account access denial require a real Telegram client session.

### 2. Support relay end-to-end with two Telegram accounts

**Test:** As a subscriber, open Payment/Status/Subscription → «Написать в поддержку», send a message; confirm the blogger account receives it with the sender named. Reply to that forwarded message (swipe → Ответить) from the blogger account; confirm the subscriber receives «Ответ от блогера …». Send a second support message immediately; confirm the inline «подождите N минут» error and that the blogger does NOT receive it.
**Expected:** Forward reaches blogger chat with sender identified; native reply relays back to the correct subscriber; second immediate message is blocked client-side and never forwarded.
**Why human:** Requires two real Telegram accounts exchanging live messages and a native swipe-to-reply gesture.

### 3. Platform billing sweep + commission receipt review end-to-end

**Test:** On a test bot, seed a confirmed payment, run `python -m app.jobs.sweep_billing`, confirm the blogger receives the invoice DM with the platform link and correct amount. Send a commission receipt from the blogger account; confirm the platform-admin account receives the review-queue DM with inline buttons; tap «✅ Подтверждаю» and confirm the blogger gets the commission-confirmed message.
**Expected:** Invoice DM delivered with correct amount/link; commission receipt review DM reaches ONLY the platform admin; confirm tap notifies the blogger with commission-specific copy.
**Why human:** Requires a live Telegram bot/chat exchange across two real accounts and an inline-button tap.

### Gaps Summary

No blocking gaps. All 9 derived observable truths (roadmap's 4 success criteria plus plan-level must-haves) are verified in the codebase: both REVIEW-flagged blockers (CR-01 support reply cross-blogger collision, CR-02 dashboard revenue including commission payments) and all 5 warnings were fixed and are confirmed applied by direct code inspection, not just SUMMARY claims. Full test suite (93 tests) passes, including all 19 Phase-4-specific tests. Three human-verification items remain, matching each plan's own deferred `<human-check>` blocks (opening a real Telegram client to confirm visual rendering, live cross-account isolation, and the native-reply/inline-button flows) — none of these are automatable and none indicate a missing implementation; the underlying behavior is proven at the service/route/handler layer by automated tests.

---

_Verified: 2026-07-13T21:15:00Z_
_Verifier: Claude (gsd-verifier)_
