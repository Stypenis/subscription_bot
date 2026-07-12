---
status: partial
phase: 02-subscriber-payment-access
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md, 02-03-SUMMARY.md, 02-04-SUMMARY.md, 02-05-SUMMARY.md]
started: 2026-07-12T01:00:00Z
updated: 2026-07-12T02:00:00Z
---

## Current Test

number: 2
name: Receipt intake (screenshot) + provisional access grant
expected: |
  Sending a screenshot receipt grants provisional access via a single-use invite link; resending the same screenshot is rejected as a duplicate; a non-image file is rejected as invalid.
awaiting: user response (resume: still need to test resend-same-screenshot=duplicate, and garbage-file=invalid-file-message; also verify the duplicate "24h resubmission" DM sent twice is not a real bug)

## Tests

### 1. Subscriber offer + payment-info screens in real Telegram
expected: Open the published t.me/<bot>?startapp=<slug> link as the subscriber. Confirm the Offer screen shows first and cannot be skipped. Tap through to the full offer text and back. Accept the offer. Confirm Payment instructions show the blogger's real payment link and price (500 ₽/мес by default). Reopen the link — confirm the Offer screen is never shown again (goes straight to Payment instructions).
result: issue
reported: "Offer screen + full text + accept + Payment screen (amount 500₽, instructions 1-2-3) all render correctly. But tapping 'Ссылка на оплату' (payment link row) opens an in-app browser to the app's own tunnel domain showing {\"detail\":\"Not Found\"} instead of the blogger's real payment link. Reproduced twice. User notes the blogger's payment_link field may have been left empty during publish, but the app should not construct/open a broken URL on its own backend regardless — should either open the real link or show a graceful message if none is set."
severity: major

### 2. Receipt intake (screenshot) + provisional access grant
expected: From the Payment instructions screen, send a screenshot (any image file) as a receipt to the bot. Confirm you get a DM with a provisional-access message and a working single-use invite link button. Tap it and join the test channel. Confirm the Mini App status screen shows "На проверке" (under review). Resend the exact same screenshot — confirm you get a "duplicate" message and no second invite link is issued. Send a non-image garbage file — confirm an invalid-file message.
result: partial
reported: "PARTIALLY TESTED, session paused (token budget) — resume here next session. What worked: first receipt attempt (sent before actually opening the Payment screen properly) correctly got a graceful 'Не нашли, к какой подписке относится этот чек' message instead of silently failing. After properly opening Payment instructions and sending a screenshot, got 'Чек получен ✅ Доступ уже открыт — добро пожаловать в канал «Тест»!' with a working 'Перейти в канал' invite button; tapped it, successfully joined the test channel. NOT YET TESTED: resending the exact same screenshot (duplicate check), sending a non-image garbage file (invalid-file message). Also NOT YET VERIFIED: Mini App status screen showing 'На проверке' after joining (was not explicitly checked)."
severity: n/a (incomplete, not a confirmed defect)

### 3. Blogger manual review (confirm/reject) + resubmission window
expected: As the blogger, open the review-queue DM for the queued payment and tap "✅ Подтверждаю". Confirm the subscriber's Mini App status screen now shows "Активна" (active) and they get a confirmation DM. (Optional second pass: submit another receipt, tap "❌ Не вижу оплаты" instead — confirm subscriber sees "Нужно повторить чек" plus a 24h resubmission DM, and that access is NOT revoked immediately.) Confirm a different Telegram account tapping the review buttons cannot approve/reject someone else's payment.
result: partial
reported: "PARTIALLY TESTED, session paused — resume here next session. Blogger side: review-queue DM arrived correctly ('Новый чек на проверку, Подписчик: @maga_champion_mma, Сумма: 500₽, Способ: скриншот' with Подтверждаю/Не вижу оплаты buttons). Tapped '❌ Не вижу оплаты' (reject path, not confirm) — button correctly changed to 'Отклонено' (rejected), and subscriber received the expected 24h resubmission DM ('Блогер не подтвердил оплату. У вас есть 24 часа...'). POTENTIAL ISSUE (unconfirmed): that resubmission DM appears TWICE in the subscriber's chat with identical timestamp (3:53 AM) — could be a duplicate-send bug, or could just be a screenshot artifact; needs re-verification. NOT YET TESTED: the '✅ Подтверждаю' (confirm/accept) path was never exercised — only reject was tested. NOT YET TESTED: foreign-account ownership guard (different Telegram account tapping review buttons)."
severity: n/a (incomplete; one unconfirmed possible duplicate-DM issue noted above for next session)

### 4. Join-detection revoke + resubmission-lapse revoke (end-to-end)
expected: After joining via the single-use invite link (test 2), confirm that exact invite link no longer works for a second person (already revoked on join). Separately: let a rejected payment's 24h resubmission window lapse without resubmitting (or manually run the sweep job locally against the dev DB) and confirm the subscriber is actually removed from the channel and notified.
result: [pending]

### 5. Production Cron Job trigger (Railway)
expected: On an actual Railway deployment (not local dev), the Cron Job service (`python -m app.jobs.sweep_resubmissions`, documented in README) fires on schedule and revokes access for a lapsed rejected payment in the real deployed database.
result: [pending]

## Summary

total: 5
passed: 0
issues: 1
pending: 3
skipped: 0
blocked: 0
partial: 2

## Gaps

- truth: "Tap 'Ссылка на оплату' on the Payment screen and confirm it opens the blogger's real payment link"
  status: failed
  reason: "User reported: tapping the payment link row opens an in-app browser to the app's own backend domain showing {\"detail\":\"Not Found\"} instead of the blogger's real payment link, reproduced twice"
  severity: major
  test: 1
  artifacts: []
  missing: []
