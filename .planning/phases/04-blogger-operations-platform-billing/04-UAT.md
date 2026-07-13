---
status: testing
phase: 04-blogger-operations-platform-billing
source: [04-VERIFICATION.md]
started: 2026-07-13T21:20:00Z
updated: 2026-07-13T21:20:00Z
---

## Current Test

number: 1
name: Dashboard end-to-end on a real Telegram test bot
expected: |
  Dashboard renders real numbers matching seeded payments/subscriptions; period controls re-scope every figure; a non-owner account gets no access.
awaiting: user response

## Tests

### 1. Dashboard end-to-end on a real Telegram test bot
expected: Open the Mini App as a published blogger, tap Settings → «Дашборд». Confirm the current month's revenue matches the sum of confirmed test payments, joined/left/expiring lists are correct, the month switcher re-scopes (next disabled on current month), and «Свой период» picks a custom range that re-scopes the figures. Confirm a second Telegram account cannot reach another blogger's dashboard.
result: [pending]

### 2. Support relay end-to-end with two Telegram accounts
expected: As a subscriber, open Payment/Status/Subscription → «Написать в поддержку», send a message; confirm the blogger account receives it with the sender named. Reply to that forwarded message (swipe → Ответить) from the blogger account; confirm the subscriber receives «Ответ от блогера …». Send a second support message immediately; confirm the inline «подождите N минут» error and that the blogger does NOT receive it.
result: [pending]

### 3. Platform billing sweep + commission receipt review end-to-end
expected: On a test bot, seed a confirmed payment, run `python -m app.jobs.sweep_billing`, confirm the blogger receives the invoice DM with the platform link and correct amount. Send a commission receipt from the blogger account; confirm the platform-admin account receives the review-queue DM with inline buttons; tap «✅ Подтверждаю» and confirm the blogger gets the commission-confirmed message.
result: [pending]

## Summary

total: 3
passed: 0
issues: 0
pending: 3
skipped: 0
blocked: 0

## Gaps
