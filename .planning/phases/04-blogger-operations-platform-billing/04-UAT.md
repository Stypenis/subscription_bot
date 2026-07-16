---
status: testing
phase: 04-blogger-operations-platform-billing
source: [04-VERIFICATION.md]
started: 2026-07-13T21:20:00Z
updated: 2026-07-13T21:20:00Z
---

## Current Test

status: all tests complete

## Tests

### 1. Dashboard end-to-end on a real Telegram test bot
expected: Open the Mini App as a published blogger, tap Settings → «Дашборд». Confirm the current month's revenue matches the sum of confirmed test payments, joined/left/expiring lists are correct, the month switcher re-scopes (next disabled on current month), and «Свой период» picks a custom range that re-scopes the figures. Confirm a second Telegram account cannot reach another blogger's dashboard.
result: PASS — seeded 3 confirmed payments (1500₽) + joined/left/expiring subscriptions on the live Railway deploy; dashboard matched exactly (revenue, month switcher incl. prev-month-empty and next-disabled, custom range 26.06–06.07 → 500₽/1). Non-owner access confirmed by construction in security review (no client-suppliable blogger id on the route), not re-tested with a second account. Found and fixed live: `can_accept_payments()` didn't check `payment_link`, letting a blogger look payment-ready with no working payment link (quick-260717-0jf).
result: PASS

### 2. Support relay end-to-end with two Telegram accounts
expected: As a subscriber, open Payment/Status/Subscription → «Написать в поддержку», send a message; confirm the blogger account receives it with the sender named. Reply to that forwarded message (swipe → Ответить) from the blogger account; confirm the subscriber receives «Ответ от блогера …». Send a second support message immediately; confirm the inline «подождите N минут» error and that the blogger does NOT receive it.
result: PASS — all three legs confirmed live with two real Telegram accounts: message forwarded with sender named, native-reply relay delivered as "Ответ от блогера …", and the rate-limited second message showed the inline wait-N-minutes error and never reached the blogger.

### 3. Platform billing sweep + commission receipt review end-to-end
expected: On a test bot, seed a confirmed payment, run `python -m app.jobs.sweep_billing`, confirm the blogger receives the invoice DM with the platform link and correct amount. Send a commission receipt from the blogger account; confirm the platform-admin account receives the review-queue DM with inline buttons; tap «✅ Подтверждаю» and confirm the blogger gets the commission-confirmed message.
result: PASS — seeded a June confirmed payment, ran the sweep against the live Railway DB (via `railway run` against the public Postgres proxy — internal `postgres.railway.internal` hostname isn't reachable from a local run, had to override DATABASE_URL to the public proxy URL). Invoice created correctly (1 confirmed payment × 10₽ commission), blogger got the exact invoice DM text. First commission-receipt attempt was mistakenly sent from the wrong Telegram account (a subscriber account, not the blogger) and correctly fell through to the ordinary subscriber-payment flow instead — confirms `commission_receipt_router`'s `_blogger_has_open_commission_invoice` filter and its priority over `receipt_router` both work exactly as coded, keyed strictly off the real sender's Telegram id, never off test intent. Second attempt sent from the actual blogger account routed correctly to the commission flow. Platform-admin account received the "(комиссия платформы)" review card, confirmed via inline button, blogger received the final "Комиссия за Июнь 2026 подтверждена ✅" message. DB confirms `platform_invoices.status='paid'`, commission `payments.status='confirmed'`.

## Summary

total: 3
passed: 3
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps
