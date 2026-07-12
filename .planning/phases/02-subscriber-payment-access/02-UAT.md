---
status: testing
phase: 02-subscriber-payment-access
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md, 02-03-SUMMARY.md, 02-04-SUMMARY.md, 02-05-SUMMARY.md]
started: 2026-07-12T01:00:00Z
updated: 2026-07-12T01:00:00Z
---

## Current Test

number: 1
name: Subscriber offer + payment-info screens in real Telegram
expected: |
  Opening the blogger's subscription page as a subscriber shows the Offer screen first (never re-shown once accepted), full offer text is readable, and after accepting, Payment instructions show the blogger's real payment link/price (or a payment-blocked message if the blogger isn't compliance-complete).
awaiting: user response

## Tests

### 1. Subscriber offer + payment-info screens in real Telegram
expected: Open the published t.me/<bot>?startapp=<slug> link as the subscriber. Confirm the Offer screen shows first and cannot be skipped. Tap through to the full offer text and back. Accept the offer. Confirm Payment instructions show the blogger's real payment link and price (500 ₽/мес by default). Reopen the link — confirm the Offer screen is never shown again (goes straight to Payment instructions).
result: issue
reported: "Offer screen + full text + accept + Payment screen (amount 500₽, instructions 1-2-3) all render correctly. But tapping 'Ссылка на оплату' (payment link row) opens an in-app browser to the app's own tunnel domain showing {\"detail\":\"Not Found\"} instead of the blogger's real payment link. Reproduced twice. User notes the blogger's payment_link field may have been left empty during publish, but the app should not construct/open a broken URL on its own backend regardless — should either open the real link or show a graceful message if none is set."
severity: major

### 2. Receipt intake (screenshot) + provisional access grant
expected: From the Payment instructions screen, send a screenshot (any image file) as a receipt to the bot. Confirm you get a DM with a provisional-access message and a working single-use invite link button. Tap it and join the test channel. Confirm the Mini App status screen shows "На проверке" (under review). Resend the exact same screenshot — confirm you get a "duplicate" message and no second invite link is issued. Send a non-image garbage file — confirm an invalid-file message.
result: [pending]

### 3. Blogger manual review (confirm/reject) + resubmission window
expected: As the blogger, open the review-queue DM for the queued payment and tap "✅ Подтверждаю". Confirm the subscriber's Mini App status screen now shows "Активна" (active) and they get a confirmation DM. (Optional second pass: submit another receipt, tap "❌ Не вижу оплаты" instead — confirm subscriber sees "Нужно повторить чек" plus a 24h resubmission DM, and that access is NOT revoked immediately.) Confirm a different Telegram account tapping the review buttons cannot approve/reject someone else's payment.
result: [pending]

### 4. Join-detection revoke + resubmission-lapse revoke (end-to-end)
expected: After joining via the single-use invite link (test 2), confirm that exact invite link no longer works for a second person (already revoked on join). Separately: let a rejected payment's 24h resubmission window lapse without resubmitting (or manually run the sweep job locally against the dev DB) and confirm the subscriber is actually removed from the channel and notified.
result: [pending]

### 5. Production Cron Job trigger (Railway)
expected: On an actual Railway deployment (not local dev), the Cron Job service (`python -m app.jobs.sweep_resubmissions`, documented in README) fires on schedule and revokes access for a lapsed rejected payment in the real deployed database.
result: [pending]

## Summary

total: 5
passed: 0
issues: 0
pending: 5
skipped: 0
blocked: 0

## Gaps

- truth: "Tap 'Ссылка на оплату' on the Payment screen and confirm it opens the blogger's real payment link"
  status: failed
  reason: "User reported: tapping the payment link row opens an in-app browser to the app's own backend domain showing {\"detail\":\"Not Found\"} instead of the blogger's real payment link, reproduced twice"
  severity: major
  test: 1
  artifacts: []
  missing: []
