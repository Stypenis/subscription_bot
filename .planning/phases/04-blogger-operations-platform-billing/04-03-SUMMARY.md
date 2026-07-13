---
phase: 04-blogger-operations-platform-billing
plan: 03
subsystem: billing
tags: [fastapi, sqlalchemy, alembic, aiogram, telegram-bot-chat]

requires:
  - phase: 02-subscriber-payment-access
    provides: receipt_service.submit_receipt's verify -> persist -> route-to-review orchestration + receipt_verification.check_pdf/check_screenshot, reused verbatim (D-02); the review-queue DM/inline-button machinery (_send_review_dm, build_review_keyboard, ReviewCallback, _handle_review_action) retargeted to the platform admin
  - phase: 03-subscription-lifecycle-cabinet
    provides: subscription_service._send_with_retry_once (Telegram flood-control retry-once-then-swallow helper), reused verbatim for the monthly invoice DM
provides:
  - PlatformInvoice model (blogger_id, period_start/end, confirmed_count, commission_amount, status, unique (blogger_id, period_start)) + Payment.platform_invoice_id column + Alembic migration
  - app/config.py::platform_payment_link, platform_admin_telegram_id (platform_commission already existed)
  - app/services/billing_service.py: sweep_monthly_commission() (BILL-01/02, idempotent monthly invoicing), submit_commission_receipt() (D-02, reuses Phase 2 verification + review-queue retargeted to the platform admin), decide_commission_payment()
  - app/jobs/sweep_billing.py (monthly Railway Cron entry point) + wiring test
  - app/bot/handlers.py::commission_receipt_router (filtered on open-invoice blogger, registered before receipt_router) + commission branch in _handle_review_action (platform-admin-only reviewer authorization, commission confirm/reject copy)
affects: [phase-05-and-beyond (billing is the last Phase 4 plan; any future phase touching Payment/PlatformInvoice should read this SUMMARY first)]

tech-stack:
  added: []
  patterns:
    - "billing_service.submit_commission_receipt reuses receipt_verification.check_pdf/check_screenshot verbatim (D-02) against a _PlatformSellerStub (a `.inn = None` stand-in for a real Blogger row) -- there is no platform-INN config value in this MVP's schema, so seller-identity matching always degrades to 'not disprovable', same accepted residual as a subscriber's screenshot (T-04-03-02)"
    - "A commission Payment satisfies the mandatory Payment.subscriber_id FK by reusing subscriber_service.get_or_create_subscriber for the PAYING BLOGGER's own telegram_user_id -- this Subscriber row is never subscriber-facing, it exists only so the exact same Payment-shaped dedup/verification code path (D-02) runs unchanged for a blogger-as-payer"
    - "_handle_review_action's ownership check is now a PARALLEL branch, not a replacement: `payment.platform_invoice_id is not None` selects platform-admin-only authorization for a commission payment; every other Payment still goes through the original blogger-ownership check unchanged"
    - "billing_service.submit_commission_receipt imports _send_review_dm/build_review_keyboard from app.bot.handlers via a LAZY (inside-function-body) import to avoid a handlers<->billing_service circular import, since handlers.py imports billing_service at module load time to register commission_receipt_router"

key-files:
  created:
    - app/services/billing_service.py
    - app/jobs/sweep_billing.py
    - alembic/versions/0d6b01f0aa8d_add_platform_invoices_table_and_payment_.py
    - tests/test_billing.py
  modified:
    - app/db/models.py
    - app/config.py
    - app/bot/handlers.py
    - app/main.py
    - tests/conftest.py
    - README.md

key-decisions:
  - "The review-queue DM's media attach re-uploads the raw receipt bytes via aiogram's BufferedInputFile rather than reusing an already-uploaded Telegram file_id (Phase 2's optimization for subscriber receipts) -- the plan's own submit_commission_receipt signature takes only raw file_bytes/content_type, not a live telegram_file object, so there is no file_id available to forward. _send_review_dm itself is reused verbatim (its `file_id` parameter is just handed to send_photo/send_document, so a BufferedInputFile works identically)."
  - "The commission review-item copy drops the '@{blogger_username}' segment from 04-UI-SPEC.md's literal template -- the Blogger model stores no Telegram username anywhere (only channel_title), mirroring 04-01/04-02-SUMMARY.md's established 'no stored display name' precedent for subscribers. The DM instead identifies the blogger by channel_title (falls back to \"канал\")."
  - "The blogger-facing acknowledgement after submitting a commission receipt (\"Чек получен ✅ Проверку проведёт администратор платформы в течение 24 часов.\") is Claude's discretion -- 04-UI-SPEC.md specifies the review-item/confirmed/rejected copy but not this intake ack; it mirrors the subscriber-side _PROVISIONAL_GRANT_TEMPLATE's acknowledging tone minus any invite-link language, since a commission payment grants no channel access."
  - "Commission-receipt routing precedence: commission_receipt_router is registered before receipt_router (mirrors support_reply_router's precedent) -- a blogger with an open (unpaid) PlatformInvoice always has their document/photo claimed as a commission receipt first, even in the rare edge case where they are simultaneously mid-payment as a subscriber elsewhere. Documented in the router's own docstring, not a silent gap."

requirements-completed: [BILL-01, BILL-02]

coverage:
  - id: D1
    description: "Once a month, sweep_monthly_commission tallies each blogger's confirmed subscriber payments for the prior calendar month and issues one PlatformInvoice per blogger with commission_amount = confirmed_count x settings.platform_commission (a configurable env var, never a literal); a blogger with zero confirmed payments in the period is never invoiced (BILL-01)"
    requirement: "BILL-01"
    verification:
      - kind: unit
        ref: "tests/test_billing.py#test_sweep_invoices_each_blogger_by_confirmed_count_and_configured_rate"
        status: pass
      - kind: unit
        ref: "tests/test_billing.py#test_commission_amount_scales_with_configured_rate_not_hardcoded"
        status: pass
    human_judgment: false
  - id: D2
    description: "A re-run of the sweep for the same prior period never double-invoices or re-DMs an already-invoiced blogger (BILL-02 idempotency, enforced at the DB level via a UNIQUE (blogger_id, period_start) constraint)"
    requirement: "BILL-02"
    verification:
      - kind: unit
        ref: "tests/test_billing.py#test_sweep_rerun_for_same_period_does_not_double_invoice"
        status: pass
    human_judgment: false
  - id: D3
    description: "A blogger's commission receipt runs through the exact Phase 2 verification (check_pdf/check_screenshot) and review-queue machinery (inline confirm/reject buttons, media attach), but the review DM goes to the platform admin instead of a blogger -- only the reviewer changes (D-02)"
    requirement: "BILL-02"
    verification:
      - kind: unit
        ref: "tests/test_billing.py#test_submit_commission_receipt_routes_review_dm_to_platform_admin"
        status: pass
    human_judgment: false
  - id: D4
    description: "The platform admin confirming/rejecting a commission receipt marks the linked PlatformInvoice paid/rejected and DMs the paying blogger commission-specific copy using the exact Phase 2 confirm/reject buttons; the ownership re-check accepts ONLY the platform admin for a commission payment and refuses the paying blogger's own tap on their own review buttons"
    requirement: "BILL-02"
    verification:
      - kind: unit
        ref: "tests/test_billing.py#test_commission_review_confirm_reject_ownership_and_copy"
        status: pass
    human_judgment: false
  - id: D5
    description: "The monthly Railway Cron entry point (app/jobs/sweep_billing.py) opens one session, invokes billing_service.sweep_monthly_commission with a live AsyncSession + the shared bot, closes the bot session, and exits cleanly"
    requirement: "BILL-02"
    verification:
      - kind: unit
        ref: "tests/test_billing.py#test_run_sweep_invokes_sweep_monthly_commission_with_live_session_and_bot"
        status: pass
      - kind: unit
        ref: "tests/test_billing.py#test_main_runs_the_billing_sweep_coroutine_to_completion_and_exits_cleanly"
        status: pass
    human_judgment: false
  - id: D6
    description: "On a real Telegram test bot: a seeded confirmed payment yields an invoice DM to the blogger with the correct amount and platform payment link; a blogger's commission receipt reaches the platform admin's review queue as an inline-button DM (never the blogger); tapping confirm notifies the blogger with the commission-confirmed copy"
    verification: []
    human_judgment: true
    rationale: "Requires a real Telegram bot/chat exchange (invoice DM delivery, review-queue DM to a second real account, inline-button tap) -- not automatable in this backend-only test environment. Deferred to phase-level human UAT per the plan's own human-check note, same precedent as 04-01/04-02-SUMMARY.md's deferrals."

duration: 20min
completed: 2026-07-13
status: complete
---

# Phase 4 Plan 3: Platform Commission Billing Summary

**Monthly Railway Cron sweep bills each blogger confirmed-subscriber-count x a configurable rate, delivered as a bot-chat invoice with the platform's own payment link; the blogger's commission receipt runs through Phase 2's exact verification + review-queue machinery, only retargeted to the platform admin as reviewer.**

## Performance

- **Duration:** 20 min
- **Started:** 2026-07-13T20:09:00+03:00 (approx., worktree base commit)
- **Completed:** 2026-07-13T20:29:12+03:00
- **Tasks:** 3
- **Files modified:** 10 (4 new files, 6 modified)

## Accomplishments
- `PlatformInvoice` model (`blogger_id`, `period_start`/`period_end`, `confirmed_count`, `commission_amount`, `status`, `UNIQUE(blogger_id, period_start)` for BILL-02's DB-level idempotency guard) + `Payment.platform_invoice_id` nullable FK/relationship + Alembic migration, applied to the local `subbot` (dev) and `subbot_test` Postgres databases
- `app/config.py`: `platform_payment_link` + `platform_admin_telegram_id` (`platform_commission` already existed per Phase 1's forward-looking config)
- `billing_service.sweep_monthly_commission()`: for the PRIOR calendar month, tallies each blogger's CONFIRMED Payment rows (excluding commission Payments themselves via `platform_invoice_id IS NULL`), computes `commission_amount = confirmed_count * settings.platform_commission` (BILL-01 — read from config, never a literal), inserts one `PlatformInvoice` per newly-invoiced blogger, and DMs the verbatim invoice copy via the reused `_send_with_retry_once`; a re-run for an already-invoiced period is a no-op (BILL-02)
- `billing_service.submit_commission_receipt()`: resolves the blogger + their most recent unpaid `PlatformInvoice`, runs the receipt through `receipt_verification.check_pdf`/`check_screenshot` verbatim (D-02), persists a `Payment` linked via `platform_invoice_id` (reusing the exact same dedup-constraint shape), and routes the review-queue DM — inline confirm/reject buttons + the actual receipt file attached — to `settings.platform_admin_telegram_id` via the reused `_send_review_dm`/`build_review_keyboard`. No `channel_access.grant` call: a commission payment has no channel to grant.
- `app/bot/handlers.py`: `commission_receipt_router` (a document/photo from a Blogger with an open unpaid invoice, registered before `receipt_router`) + a parallel commission branch in `_handle_review_action` — authorizes ONLY the platform admin for a commission payment (never weakening the existing subscriber-payment blogger-ownership check), and on confirm/reject marks the linked `PlatformInvoice` paid/rejected and DMs the paying blogger commission-specific copy
- `app/jobs/sweep_billing.py`: monthly Railway Cron entry point (`run_sweep`/`main`), copying `sweep_renewals.py`'s skeleton verbatim
- `tests/test_billing.py`: 7 tests covering BILL-01 sweep correctness + configurable rate, BILL-02 idempotency, D-02 retargeted review + media attach, D-02 confirm/reject copy + platform-admin-only ownership guard, and the Cron entry-point wiring
- README.md: monthly Cron Job entry (`python -m app.jobs.sweep_billing`, `0 7 1 * *`) + `PLATFORM_PAYMENT_LINK`/`PLATFORM_ADMIN_TELEGRAM_ID` in the local-dev env table and the Railway web-service/Cron env var lists

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing tests for the monthly commission sweep and the retargeted receipt review** - `20a9d2d` (test)
2. **Task 2: PlatformInvoice model + config, billing_service, commission review branch** - `77e555d` (feat)
3. **Task 3: Monthly Railway Cron entry point + wiring test + README** - `fbebc15` (feat)

_No REFACTOR commit needed — the GREEN implementation required no cleanup pass._

## Files Created/Modified
- `app/services/billing_service.py` (new) - `_resolve_prior_period()`, `sweep_monthly_commission()`, `submit_commission_receipt()`, `decide_commission_payment()`, `format_month_year()`, copy constants (`INVOICE_TEMPLATE`, `COMMISSION_REVIEW_TEXT_TEMPLATE`, `COMMISSION_CONFIRMED_MESSAGE`, `COMMISSION_REJECTED_MESSAGE`, `COMMISSION_RECEIPT_ACK_MESSAGE`)
- `app/jobs/sweep_billing.py` (new) - `run_sweep()`/`main()`, the monthly Railway Cron entry point
- `alembic/versions/0d6b01f0aa8d_add_platform_invoices_table_and_payment_.py` (new) - `platform_invoices` table + `payments.platform_invoice_id` FK, explicit constraint names
- `app/db/models.py` - `PlatformInvoice` model, `Payment.platform_invoice_id`/`platform_invoice` relationship
- `app/config.py` - `platform_payment_link`, `platform_admin_telegram_id`
- `app/bot/handlers.py` - `commission_receipt_router` + `_blogger_has_open_commission_invoice` filter + `_handle_commission_receipt`, and the commission branch inside `_handle_review_action`
- `app/main.py` - `commission_receipt_router` registration (before `receipt_router`)
- `tests/conftest.py` - `PLATFORM_PAYMENT_LINK`/`PLATFORM_ADMIN_TELEGRAM_ID` test env defaults
- `README.md` - monthly Cron Job entry + the two new env vars
- `tests/test_billing.py` (new) - Tests A-G (RED in Task 1, GREEN after Task 2, wiring tests added in Task 3)

## Decisions Made
- The commission review-queue DM re-uploads the raw receipt bytes via aiogram's `BufferedInputFile` rather than reusing an already-uploaded Telegram `file_id` (Phase 2's subscriber-receipt optimization) — `submit_commission_receipt`'s own signature (per the plan) takes only raw `file_bytes`/`content_type`, with no live `telegram_file` object to forward a `file_id` from. `_send_review_dm` itself is still reused byte-for-byte (D-02) — its `file_id` parameter is passed straight to `send_photo`/`send_document`, so a `BufferedInputFile` works identically.
- The commission review-item copy drops the "@{blogger_username}" segment from 04-UI-SPEC.md's literal template — the `Blogger` model stores no Telegram username anywhere (only `channel_title`), mirroring the established "no stored display name" precedent from 04-01/04-02. The DM identifies the blogger by `channel_title` instead (falls back to "канал").
- The blogger-facing acknowledgement after submitting a commission receipt ("Чек получен ✅ Проверку проведёт администратор платформы в течение 24 часов.") is Claude's discretion — 04-UI-SPEC.md specifies the review-item/confirmed/rejected copy but not this intake ack.
- A commission `Payment`'s mandatory `subscriber_id` FK is satisfied by calling `subscriber_service.get_or_create_subscriber` for the PAYING BLOGGER's own `telegram_user_id` — this `Subscriber` row is never subscriber-facing; it exists purely so the exact same Payment-shaped dedup/verification code path (D-02) runs unchanged when the payer is a blogger rather than a subscriber.
- `receipt_verification.check_pdf`/`check_screenshot` are called against a small `_PlatformSellerStub` (`.inn = None`) instead of a real `Blogger` row for a commission receipt — there is no platform-INN config value in this MVP's schema, so seller-identity matching degrades to "not disprovable" (the same behavior an incomplete blogger profile already gets), leaving the platform admin's mandatory manual review as the real verification (T-04-03-02, threat register, accepted).

## Deviations from Plan

None — plan executed as written. The items above are documented implementation decisions filling gaps the plan explicitly left to discretion (Claude's-discretion copy, the `_PlatformSellerStub` reuse strategy implied but not spelled out verbatim by D-02's "against the platform payment details" phrasing), not deviations from a specified behavior.

## Issues Encountered
- `tests/conftest.py`'s test database (`subbot_test`) had a stale `alembic_version` row (`ec13a7894b5c`, from Plan 04-01) even though its tables already matched Plan 04-02's schema — pytest's own fixture creates/drops tables via `Base.metadata`, not Alembic, so nobody had bumped that bookkeeping row after Plan 04-02 landed. Running `alembic upgrade head` against it hit a `DuplicateTableError` on `support_messages`. Resolved by `alembic stamp cb319b739193` (the actual matching revision) before `alembic upgrade head` — no data risk, `subbot_test` is documented as disposable.
- No `.env` file exists in this worktree (by design — secrets aren't checked in); `alembic revision --autogenerate`/`upgrade` and `python -c "import app.main"` all require the Settings env vars to be set explicitly in the shell invocation. Verified with the same env vars `tests/conftest.py` defaults to; not a regression, this is the project's existing local-dev convention (a real `.env` is expected in normal use).

## User Setup Required

**External services require manual configuration** before this plan's billing sweep can run for real:
- Set `PLATFORM_PAYMENT_LINK` (the platform's own payment link, same scheme as a blogger's) and `PLATFORM_ADMIN_TELEGRAM_ID` (the platform admin's Telegram user id, e.g. via `@userinfobot`) in the Railway web-service environment and the new monthly Cron Job service's environment.
- Add the third Railway Cron Job service per README.md's updated "Railway deployment" step 6: `python -m app.jobs.sweep_billing`, schedule `0 7 1 * *` (once a month).
- Run `alembic upgrade head` against the production Railway Postgres database (the web service's start command already does this automatically on deploy).

## Next Phase Readiness
- Backend fully wired and covered by automated tests (93/93 suite green, no regression from Plans 01/02).
- **Pending human verification** (per the plan's own human-check note, deferred to phase-level UAT, same precedent as 04-01/04-02): on a test bot, seed a confirmed payment, run `python -m app.jobs.sweep_billing`, confirm the blogger receives the invoice DM with the platform link and correct amount; send a commission receipt from the blogger account and confirm the platform-admin account receives the review-queue DM with inline buttons; tap "✅ Подтверждаю" and confirm the blogger gets the commission-confirmed message.
- This is the last plan in Phase 4 (wave 3) — the phase's full BILL-01/BILL-02 platform commission billing goal is now implemented end-to-end (monthly sweep -> invoice DM -> receipt intake -> retargeted review -> confirm/reject notify), reusing Phase 2's receipt/review machinery verbatim per D-02, with no new 115-FZ mitigation needed (D-03, resolved).

---
*Phase: 04-blogger-operations-platform-billing*
*Completed: 2026-07-13*

## Self-Check: PASSED

- FOUND: app/services/billing_service.py
- FOUND: app/jobs/sweep_billing.py
- FOUND: alembic/versions/0d6b01f0aa8d_add_platform_invoices_table_and_payment_.py
- FOUND: tests/test_billing.py
- FOUND: .planning/phases/04-blogger-operations-platform-billing/04-03-SUMMARY.md
- FOUND commit: 20a9d2d (Task 1)
- FOUND commit: 77e555d (Task 2)
- FOUND commit: fbebc15 (Task 3)
