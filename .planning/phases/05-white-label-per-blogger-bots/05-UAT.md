---
status: testing
phase: 05-white-label-per-blogger-bots
source: [05-VERIFICATION.md]
started: 2026-08-03T00:30:00Z
updated: 2026-08-03T00:30:00Z
---

## Current Test

number: 1
name: Full subscriber flow through a blogger's own bot
expected: |
  Using a test blogger with their own bot connected and admin on a test channel: share the "Ссылка на страницу" link, open it as a fresh test subscriber, accept the offer, submit a receipt. Every subscriber-facing screen/message (offer, payment instructions, receipt confirmation) visibly comes from the blogger's own bot (check its @username in the chat header), not the platform bot. The review-queue DM (with the actual receipt image) arrives in the platform bot, and tapping Confirm sends the outcome DM back to the subscriber via the blogger's bot.
awaiting: user response

## Tests

### 1. Full subscriber flow through a blogger's own bot
expected: Share "Ссылка на страницу", open as a fresh subscriber, accept offer, submit receipt. All subscriber-facing messages come from the blogger's own bot; review-queue DM arrives in the platform bot with the receipt image; Confirm outcome DM comes back via the blogger's bot.
result: [pending]

### 2. CHAT_ADMIN_REQUIRED fix confirmed
expected: Trigger a renewal-grace revoke for a lapsed test subscriber. Blogger's own bot successfully kicks them with no CHAT_ADMIN_REQUIRED error.
result: [pending]

### 3. Invite-link retry-tap via blogger's own bot
expected: As a subscriber whose invite link was already used, tap "Перейти в канал". A fresh working invite link is minted by the blogger's own bot, not the platform bot, not a 503.
result: [pending]

### 4. Revoked-token blogger notification (D-08)
expected: Revoke the test blogger's bot token in BotFather, trigger any subscriber-facing send. Blogger gets a DM via the platform bot saying their bot stopped working; Settings "Свой бот" row shows "Токен недействителен" in red; tapping it reopens token-setup instructions.
result: [pending]

### 5. Quick regression check
expected: (a) Platform bot Menu Button still opens a published blogger straight to Settings. (b) Blogger-bot-entered subscriber preview has no back button; close/reopen returns to the same preview. (c) "Мой профиль" preview row in Settings still works as before.
result: [pending]

## Summary

total: 5
passed: 0
issues: 0
pending: 5
skipped: 0

## Gaps

[none yet]
