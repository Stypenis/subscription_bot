---
phase: 04-blogger-operations-platform-billing
fixed_at: 2026-07-13T17:49:35Z
review_path: .planning/phases/04-blogger-operations-platform-billing/04-REVIEW.md
iteration: 1
findings_in_scope: 7
fixed: 7
skipped: 0
status: all_fixed
---

# Phase 04: Code Review Fix Report

**Fixed at:** 2026-07-13T17:49:35Z
**Source review:** .planning/phases/04-blogger-operations-platform-billing/04-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 7 (critical_warning scope: CR-01, CR-02, WR-01..WR-05; IN-01/IN-02 excluded by scope)
- Fixed: 7
- Skipped: 0

## Fixed Issues

### CR-01: Support reply relay resolves the wrong (or a colliding) SupportMessage row

**Files modified:** `app/services/support_service.py`, `app/bot/handlers.py`
**Commit:** c50a897
**Applied fix:** `get_by_forwarded_message_id` now takes `blogger_telegram_id`, joins `Blogger`, filters on `Blogger.telegram_user_id`, and uses `.order_by(created_at.desc()).scalars().first()` instead of `scalar_one_or_none()` so a `message_id` collision across two bloggers' private chats can no longer raise `MultipleResultsFound` or silently resolve the wrong row. Updated the call site in `on_support_reply` to pass `message.from_user.id`.

### CR-02: Dashboard revenue/confirmed_count includes the blogger's own confirmed platform-commission payments

**Files modified:** `app/services/dashboard_service.py`
**Commit:** 870ae3b
**Applied fix:** Added `Payment.platform_invoice_id.is_(None)` to the revenue/confirmed-count query in `get_dashboard`, matching the same filter already used by `billing_service.sweep_monthly_commission`. A blogger's own commission payment no longer inflates their displayed "Выручка"/confirmed-payment count.

### WR-01: Blogger's non-text reply relays the literal string "None" to the subscriber

**Files modified:** `app/bot/handlers.py`
**Commit:** a703335
**Applied fix:** `on_support_reply` now falls back to `message.caption` when `message.text` is `None`, and returns early (silent no-op) if neither is present, instead of formatting `reply_text=None` into the relay template.

### WR-02: Commission-receipt dedup shares the same dedup bucket as subscriber-facing payments

**Files modified:** `app/services/receipt_service.py`, `app/services/billing_service.py`
**Commit:** a5d2816
**Applied fix:** Added a `commission: bool = False` keyword parameter to `existing_chek_numbers`/`existing_file_hashes`, filtering on `Payment.platform_invoice_id` (`IS NULL` for the subscriber-facing dedup namespace, `IS NOT NULL` for the commission dedup namespace). `billing_service.submit_commission_receipt` now passes `commission=True`; `receipt_service.submit_receipt`'s subscriber-facing call keeps the default. A subscriber's receipt and this blogger's own commission receipt can no longer collide on the same `chek_number`/`file_hash` dedup key.

### WR-03: `_resolve_period` silently discards a partially-specified custom range

**Files modified:** `app/api/blogger.py`
**Commit:** f83a74f
**Applied fix:** `GET /api/blogger/dashboard` now rejects a partially-specified `period_start`/`period_end` pair with `422 Unprocessable Entity` before calling `dashboard_service.get_dashboard`, instead of silently falling back to the current calendar month.

### WR-04: Dead/tautological assertion in `test_submit_commission_receipt_routes_review_dm_to_platform_admin`

**Files modified:** `tests/test_billing.py`
**Commit:** a06ae74
**Applied fix:** Replaced `assert call.args[0] != settings.platform_admin_telegram_id or True` (always true) with `assert call.args[0] != blogger_tid`, which actually asserts the stated intent (no stray DM to the blogger). Verified: test still passes.

### WR-05: `billing_service` reaches into `receipt_service`'s underscore-prefixed "private" helpers

**Files modified:** `app/services/receipt_service.py`, `app/services/billing_service.py`
**Commit:** ccf689c
**Applied fix:** Dropped the leading underscore on `_validate_file`/`_existing_chek_numbers`/`_existing_file_hashes` (now `validate_file`/`existing_chek_numbers`/`existing_file_hashes`) to mark them as an intentional shared/public surface, and updated all call sites in both modules. While applying the rename inside `receipt_service.submit_receipt`, caught and fixed a local-variable-shadows-function-name bug the rename would otherwise have introduced (`existing_chek_numbers = await existing_chek_numbers(...)` would raise `UnboundLocalError`); renamed the local variable to `chek_numbers` to avoid the collision.

## Skipped Issues

None -- all in-scope findings were fixed.

---

_Fixed: 2026-07-13T17:49:35Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
