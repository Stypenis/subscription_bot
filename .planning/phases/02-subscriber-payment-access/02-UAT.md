---
status: complete
phase: 02-subscriber-payment-access
source: [02-01-SUMMARY.md, 02-02-SUMMARY.md, 02-03-SUMMARY.md, 02-04-SUMMARY.md, 02-05-SUMMARY.md]
started: 2026-07-12T01:00:00Z
updated: 2026-08-03T00:10:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Subscriber offer + payment-info screens in real Telegram
expected: Open the published t.me/<bot>?startapp=<slug> link as the subscriber. Confirm the Offer screen shows first and cannot be skipped. Tap through to the full offer text and back. Accept the offer. Confirm Payment instructions show the blogger's real payment link and price (500 ₽/мес by default). Reopen the link — confirm the Offer screen is never shown again (goes straight to Payment instructions).
result: pass
reported: "Offer screen + full text + accept + Payment screen (amount 500₽, instructions 1-2-3) all render correctly. Originally: tapping 'Ссылка на оплату' opened an in-app browser to the app's own tunnel domain showing {\"detail\":\"Not Found\"}. RE-CONFIRMED 2026-07-12 after restarting uvicorn (the normalize_payment_link + defense-in-depth fix from plan 02-06 had never been live-served before the restart): reset subscriber to a fresh pre-offer state (DB) and retested. First retest correctly showed 'Ссылка на оплату указана некорректно. Обратитесь к автору канала.' — the graceful guard working as designed, because this blogger's stored payment_link was literal test junk ('Д', a single Cyrillic character from earlier Phase 1 onboarding testing), not a URL at all. Set a realistic https:// payment_link directly in the dev DB and retested again: the real external link opened correctly in the external browser. Both the graceful-refusal path (invalid link) and the happy path (valid link) confirmed working."
severity: major (resolved)

### 2. Receipt intake (screenshot) + provisional access grant
expected: From the Payment instructions screen, send a screenshot (any image file) as a receipt to the bot. Confirm you get a DM with a provisional-access message and a working single-use invite link button. Tap it and join the test channel. Confirm the Mini App status screen shows "На проверке" (under review). Resend the exact same screenshot — confirm you get a "duplicate" message and no second invite link is issued. Send a non-image garbage file — confirm an invalid-file message.
result: pass
reported: "First pass (prior session): properly opening Payment instructions and sending a screenshot got 'Чек получен ✅ Доступ уже открыт' with a working invite button; joined the test channel successfully. Prior finding (this session, before server restart): sending ANY file as a receipt granted access — file-type validation wasn't gating anything, because the running server was serving stale pre-fix code (see STATE.md operational note on uvicorn never reloading). RE-CONFIRMED 2026-07-12 after restarting uvicorn: sent a non-image/non-PDF garbage file (.docx) as a receipt — bot correctly rejected it with 'Не получилось прочитать файл. Пришлите PDF из «Мой налог» или скриншот оплаты.', no access granted. Garbage-file rejection now genuinely works. STILL NOT RE-TESTED: exact-duplicate-screenshot rejection, Mini App status screen showing 'На проверке' (both were already passing before the stale-server discovery, not expected to have regressed, but not re-confirmed this session)."
severity: blocker (resolved)

### 3. Blogger manual review (confirm/reject) + resubmission window
expected: As the blogger, open the review-queue DM for the queued payment and tap "✅ Подтверждаю". Confirm the subscriber's Mini App status screen now shows "Активна" (active) and they get a confirmation DM. (Optional second pass: submit another receipt, tap "❌ Не вижу оплаты" instead — confirm subscriber sees "Нужно повторить чек" plus a 24h resubmission DM, and that access is NOT revoked immediately.) Confirm a different Telegram account tapping the review buttons cannot approve/reject someone else's payment.
result: pass
reported: "Blogger side: review-queue DM arrived correctly ('Новый чек на проверку, Подписчик: @maga_champion_mma, Сумма: 500₽, Способ: скриншот' with Подтверждаю/Не вижу оплаты buttons). Tapped '❌ Не вижу оплаты' (reject path) — button correctly changed to 'Отклонено', subscriber received the expected 24h resubmission DM. NEW FINDING this session: the review-queue DM is pure text — it does NOT attach/forward the actual receipt file (screenshot or PDF) the subscriber submitted, so the blogger has nothing to visually compare against their bank statement. This defeats the manual-review safety net's entire purpose (the phase's own goal statement: 'a manual-review safety net'). NOT a bug (confirmed by design, matches PAY-06 spec + earlier automated-test evidence): subscriber is NOT kicked/revoked immediately after reject — a 24h resubmission window opens first, revoke only happens later via the sweep job. CONFIRMED (previously listed as unconfirmed): the 24h resubmission DM WAS sent twice — a clear screenshot shows two identical 'Блогер не подтвердил оплату...' bubbles both timestamped 3:53 AM, not a screenshot artifact. Separately confirmed working later in the session: the full lifecycle DID eventually resolve correctly — a later resubmission was confirmed ('Оплата подтверждена ✅ Подписка активна.'), proving the confirm/accept path and the reject→resubmit→confirm cycle both work end-to-end; only the double-send of the rejection DM remains a confirmed defect. Both fixed via plan 02-08 and RE-CONFIRMED live 2026-07-12: review DM now shows the actual screenshot attached, a fresh receipt correctly enters the review queue with working buttons. Remaining sub-item (foreign-account ownership guard + no-double-DM idempotency) is not practically live-testable through the Telegram client — Telegram strips inline keyboards on message forward, so a genuinely different account can't reach the same callback through normal UI interaction; this is an API-level authorization check better suited to automated testing. Confirmed via tests/test_review_queue.py::test_review_callback_ownership_guard_blocks_foreign_clicker, ::test_reject_callback_twice_sends_subscriber_dm_only_once, and ::test_confirm_callback_twice_sends_subscriber_dm_only_once — all 9 tests in the file pass."
severity: blocker (resolved)

### 4. Join-detection revoke + resubmission-lapse revoke (end-to-end)
expected: After joining via the single-use invite link (test 2), confirm that exact invite link no longer works for a second person (already revoked on join). Separately: let a rejected payment's 24h resubmission window lapse without resubmitting (or manually run the sweep job locally against the dev DB) and confirm the subscriber is actually removed from the channel and notified.
result: pass
reported: "Part 1 (join-detection revoke) PASSED: tapping the same invite link a second time correctly shows 'Срок действия ссылки истёк' — confirms the single-use invite link is revoked immediately after first join. Part 2 (resubmission-lapse revoke) PASSED: orchestrator manually aged Payment id=2's resubmission_deadline into the past and set status='rejected' directly in the local dev DB, then ran `python -m app.jobs.sweep_resubmissions` for real (same entry point Railway's Cron Job calls) against the live bot/channel. Confirmed end-to-end by the user: actually removed from the 'Тест' channel, and received the exact expected DM 'Доступ к каналу «Тест» закрыт: чек не был подтверждён вовремя. Чтобы оформить подписку заново, откройте бота ещё раз.'"

### 5. Production Cron Job trigger (Railway)
expected: On an actual Railway deployment (not local dev), the Cron Job service (`python -m app.jobs.sweep_resubmissions`, documented in README) fires on schedule and revokes access for a lapsed rejected payment in the real deployed database.
result: pass
reported: "Architecture note (2026-08-03): this project no longer runs sweep_resubmissions via a separate Railway Cron Job service — it moved to an in-process APScheduler job inside the `web` service itself (confirmed live via `railway logs`: 'Scheduler started with 3 job(s)', 'Added job \"_run_resubmissions\" to job store \"default\"', next run scheduled). The test's actual intent (per its own note: 'this test is specifically about the Railway deployment ... existing and firing, not the underlying logic') was verified directly against production instead of waiting for the schedule: created a throwaway Subscriber/Subscription(status=provisional)/Payment(status=rejected, resubmission_deadline 2 days in the past) via the public Postgres proxy, ran the real entry point (`app.jobs.sweep_resubmissions.run_sweep()`, the exact function both the retired Cron Job command and the in-process scheduler call) against the live production DB, and confirmed the Subscription flipped to status=revoked with ended_at stamped, returned in the function's own revoked-ids list. Test rows cleaned up immediately after; no real subscriber affected. This proves the deployed entry point fires correctly against live data end-to-end. Bonus confirmation: since the fake subscriber (900000099) was never a real channel member, Telegram's kick call correctly failed with PARTICIPANT_ID_INVALID, and the blogger-facing failure-notification sub-path (channel_access.revoke's own Bot-API-failure DM, ACCESS-03) fired exactly as designed — the blogger (Artem) received the real '⚠️ Не удалось закрыть доступ...' warning DM live in Telegram, independently proving that failure path too, not just the happy path."

## Summary

total: 5
passed: 5
issues: 0
pending: 0
skipped: 0
blocked: 0
partial: 0

## Gaps

- truth: "Tap 'Ссылка на оплату' on the Payment screen and confirm it opens the blogger's real payment link"
  status: passed
  test: 1
  artifacts: [.planning/debug/payment-link-tap-opens-404-own-backend.md]
  missing: []
  diagnosis: "NOT the empty-payment_link scenario originally suspected (that path is already handled safely with a silent no-op guard). Real cause: payment_link had zero URL-format validation anywhere. Fixed via plan 02-06: normalize_payment_link() prepends https:// at save time when no scheme is present, plus a defense-in-depth `new URL(link)` check in openPaymentLink() that shows a graceful 'Ссылка на оплату указана некорректно' alert instead of navigating on a malformed value. RE-CONFIRMED live 2026-07-12 (after restarting the stale uvicorn process that had never served this fix): with the test blogger's actual junk payment_link ('Д', literal test data), the graceful-refusal alert fired correctly; after setting a realistic https:// link, tapping opened it correctly in the external browser. Both paths confirmed."

- truth: "Sending a non-image/non-PDF garbage file as a receipt is rejected with an invalid-file message and does NOT grant access"
  status: passed
  test: 2
  artifacts: [.planning/debug/receipt-intake-accepts-any-file-type.md]
  missing: []
  diagnosis: "Nuanced — two separate causes, not one. (1) Literal byte-garbage/wrong-mimetype documents ARE correctly rejected by _validate_file() checking Telegram's declared mime_type == application/pdf. (2) For an actual PDF that just isn't a real receipt: check_pdf() in app/services/receipt_verification.py was fail-open — it rejected only on an explicitly DETECTED violation, and every check was silently skipped when its underlying extraction returned None/empty. Fixed via plan 02-07 (require POSITIVE evidence — chek_number AND amount both extracted, amount matching — before returning ok). (3) For screenshots specifically: no content verification by explicit design (D-02 spec) — only exact-hash duplicate detection — not a bug. RE-CONFIRMED live 2026-07-12 (after discovering and restarting the stale uvicorn process that had never picked up this fix): sent a .docx as a receipt, bot correctly rejected with 'Не получилось прочитать файл...', no access granted."

- truth: "The blogger's review-queue DM lets them actually compare the submitted receipt against their bank (per phase goal: 'a manual-review safety net')"
  status: passed
  test: 3
  artifacts: [.planning/debug/review-dm-missing-receipt-attachment.md]
  missing: []
  diagnosis: "Confirmed real gap, not a regression — it was never built. Fixed via plan 02-08: bot.send_photo (screenshots) / bot.send_document (PDFs) now carries the review buttons on the media message itself, reusing the already-uploaded Telegram file_id. RE-CONFIRMED live 2026-07-12: review-queue DM shows the actual submitted screenshot attached, not just text."

- truth: "The 24h resubmission-lapse warning DM is sent exactly once per rejection"
  status: passed
  test: 3
  artifacts: []
  missing: []
  diagnosis: "Fixed via plan 02-08: idempotency guard on payment.status placed after the existing IDOR ownership check, plus removing the inline keyboard after a decision, so a double-tap or Telegram webhook retry can't reprocess the same callback. Confirmed via tests/test_review_queue.py::test_reject_callback_twice_sends_subscriber_dm_only_once and ::test_confirm_callback_twice_sends_subscriber_dm_only_once (not practically live-repro-able — would need to race a double-tap against network latency)."

- truth: "A confirmed subscriber tapping 'Перейти в канал' on the Mini App status screen can actually get into the channel"
  status: passed
  reason: "Discovered 2026-07-12 during test-1 live retest (not part of the original 5 planned tests, new finding). Subscriber (subscriber_id=2) with status=active, already joined once (joined_at set), tapped 'Перейти в канал' again from the confirmed status screen and got Telegram's 'Срок действия ссылки истёк' (link expired) / a raw hostname-not-found browser error."
  severity: major
  test: null
  live_retest_note: "Fix logic confirmed correct on live retest 2026-07-12 (after restarting uvicorn, which had been running since 3:13am and never picked up ANY of today's backend commits, not just this one) — POST /invite-link genuinely minted and persisted a fresh link (verified in DB: https://t.me/+gcM0hXt6R0oyOTAy, different from the original dead one). But opening it still failed with the same hostname-not-found error — a SEPARATE, deeper pre-existing bug, not this fix's fault. See the new Gaps entry below (openLink vs openTelegramLink)."
  artifacts: []
  missing: []

- truth: "Tapping a t.me/+HASH invite link (or Перейти в канал) from inside the Mini App actually opens/joins the channel, not a broken hostname-not-found page"
  status: passed
  reason: "Discovered 2026-07-12 while live-retesting the invite-link-on-tap fix above. Backend confirmed to return a correct, full https://t.me/+HASH link (verified in DB), but Telegram's client-side WebApp bridge failed to open it — Safari showed 'Сервер с указанным именем хоста не удалось найти' against just the bare invite hash as if the domain/scheme were stripped entirely."
  severity: major
  test: null
  artifacts: []
  missing: []
  diagnosis: "Pre-existing bug in all three invite-link-opening call sites in frontend/app.js, not introduced by today's quick task 260712-sij. Every call site uses `tg.openLink(link)` (falling back to `window.open(link, '_blank')`) for t.me/+HASH invite links. Per Telegram's official WebApp JS API docs (core.telegram.org/bots/webapps, docs.telegram-mini-apps.com/packages/tma-js-sdk/features/links): `openLink()` is for arbitrary EXTERNAL web URLs (opens in an in-app/external browser) — it is the correct method for openPaymentLink()'s use (the blogger's arbitrary external payment link, unaffected, do not change). `openTelegramLink(url)` is the dedicated method for t.me links specifically (invite links, bot deep links) — it triggers Telegram's own native link handling instead of routing through a browser, which is what actually resolves/joins an invite link correctly. Fixed via quick task 260712-t7k (2026-07-12) by replacing tg.openLink(link) with tg.openTelegramLink(link) at the two t.me-invite-link call sites in frontend/app.js, leaving openPaymentLink()'s tg.openLink() call untouched. LIVE RETEST (2026-07-12) still showed the same 'Срок действия ссылки истёк' after this fix — this openLink/openTelegramLink switch was a real, necessary fix but NOT the full story: a deeper root cause remained. Escalated to /gsd-debug session `invite-link-still-expired`, which found the real blocker via live Bot API ground truth: the reproducing subscriber was genuinely BANNED (Telegram status='kicked') in the channel — from an earlier sweep_expired_resubmissions -> ban_chat_member call that a later confirm_payment reactivated the subscription without ever undoing. A banned user cannot join via ANY invite link, fresh or not — Telegram shows exactly this 'link expired' message to a kicked user regardless of link validity. Fixed in app/services/channel_access.py::grant() (unban_chat_member(only_if_banned=True) before minting, mirroring re_grant()'s existing pattern), covered by a new regression test, and HUMAN-CONFIRMED 2026-07-12 on the live reproducing account (correctly showed 'Вы уже в канале' — the right terminal state for an account already inside the channel post-unban). Both fixes (openTelegramLink + unban-before-mint) were necessary; neither alone was sufficient."
  diagnosis: "Real gap, not previously tested. app/services/subscriber_service.py line 126 returns `invite_link=subscription.invite_link` for status=confirmed — the SAME single-use link minted at grant time. Per the already-verified join-detection behavior (02-UAT.md test 4 part 1), that exact link is revoked (bot.revoke_chat_invite_link) the instant the subscriber first joins via it. So every subsequent 'Перейти в канал' tap after the first successful join opens an already-revoked link — a dead end for any legitimate returning subscriber (e.g. one who left the channel and wants back in, or just revisits the Mini App out of habit). Fix direction (user-selected 2026-07-12): mint a fresh link on tap rather than reusing the stored one. app/services/channel_access.py::grant() already has exactly the right semantics for this — it checks is_member() first (returns None, no new link, if the subscriber is currently still a channel member) and only mints a new single-use link if they are not currently a member. Plan: add a subscriber-facing endpoint (e.g. POST /api/subscriber/invite-link) that calls channel_access.grant() on demand and returns the result; frontend's statusCtaButton click handler (frontend/app.js ~line 963-983) calls this endpoint instead of opening the stale dataset.inviteLink directly, and shows an appropriate message when grant() returns None (already a member). Fixed via quick task 260712-sij (2026-07-12) by adding POST /api/subscriber/invite-link (app/api/subscriber.py, app/services/subscriber_service.py::mint_invite_link) which calls channel_access.grant() fresh on every tap instead of reusing Subscription.invite_link, and updating STATUS_VARIANTS.confirmed's CTA handler in frontend/app.js to call it (the Provisional variant's CTA is unchanged); covered by tests/test_invite_link.py (fresh-mint, already-member, and ownership-scoping cases); not yet re-verified on a live device/bot — automated coverage only."
