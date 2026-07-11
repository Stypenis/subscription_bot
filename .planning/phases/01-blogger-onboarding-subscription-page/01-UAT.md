---
status: testing
phase: 01-blogger-onboarding-subscription-page
source: [01-VERIFICATION.md]
started: 2026-07-11T01:30:42Z
updated: 2026-07-11T01:30:42Z
---

## Current Test

number: 1
name: Channel picker live behavior in real Telegram
expected: |
  Channel list updates live as bot admin status changes in situ; empty state never shows a blank list.
awaiting: user response

## Tests

### 1. Channel picker live behavior in real Telegram
expected: Open the Mini App inside a real Telegram client (via tunnel + configured Menu Button). Add the bot as admin to a test channel, reopen the Mini App, confirm the channel appears with a checkmark. Remove the bot as admin, reopen, confirm it disappears. Open with no admin channels, confirm the add-admin instructions show instead of an empty list.
result: [pending]

### 2. About/price/preview screens in real Telegram
expected: Pick a channel, advance to the about screen, type past 300 chars and confirm the counter/limit blocks it. Advance to the price screen, confirm 500 ₽ default and a preview card with the real channel name/photo. Change the price and confirm the field updates.
result: [pending]

### 3. Publish + deep link real-world round trip
expected: Advance to Screen 3.5, leave all fields empty, tap "Опубликовать", confirm it still publishes. Redo with ИНН + checkbox + payment link filled. On Screen 4 confirm the link is a real `t.me/<bot>?startapp=<slug>`, tap copy, paste elsewhere, and open the pasted link to confirm it launches the Mini App.
result: [pending]

### 4. Settings/compliance banner in real Telegram
expected: Open settings, confirm price/about/link rows show current values. If compliance is incomplete, confirm the "Приём оплат не подключён" banner shows and leads to the fields; complete them and confirm the banner disappears. Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price.
result: [pending]

## Summary

total: 4
passed: 0
issues: 0
pending: 4
skipped: 0
blocked: 0

## Gaps
