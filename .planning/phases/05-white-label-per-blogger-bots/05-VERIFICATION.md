---
phase: 05-white-label-per-blogger-bots
verified: 2026-08-03T18:00:00Z
status: human_needed
score: 12/12 must-haves verified (code + automated tests); 5 items need live-Telegram confirmation
behavior_unverified: 5
overrides_applied: 0
human_verification:
  - test: "Full subscriber flow through a blogger's OWN bot, post all 4 gap-closure fixes (05-07 auth, 05-08 page_url, 05-09 invite-link, quick-260803-48l routing): using a test blogger with their own bot connected and admin on a test channel, share the 'Ссылка на страницу' link, open it as a fresh test subscriber, accept the offer, submit a receipt, and confirm access is granted — all screens and messages (offer, payment instructions, receipt confirmation) must visibly come from the BLOGGER'S bot (its @username in the chat header), not the platform bot. Then confirm the review-queue DM (with the actual receipt image) arrives in the PLATFORM bot, and tapping Confirm sends the outcome DM back to the subscriber via the BLOGGER'S bot."
    expected: "Every subscriber-facing screen/message is branded to the blogger's own bot; the review DM (blogger-facing) is on the platform bot; the confirm/reject outcome DM (subscriber-facing) is on the blogger's bot."
    why_human: "This exercises real Telegram bot-to-bot branding, WebView rendering, and cross-bot message routing that cannot be observed by grep/unit tests — the individual pieces (page_url resolution, bot-aware auth, review-DM routing) are each unit-tested in isolation, but no automated test proves the full live chain end-to-end after all four fixes landed together."
  - test: "Trigger (or simulate via a short renewal window on a test subscriber) a renewal-grace revoke and confirm Telegram's CHAT_ADMIN_REQUIRED error — the one Артём hit before 05-08/05-09's fixes — no longer occurs: the blogger's own bot successfully kicks the lapsed test subscriber from the test channel."
    expected: "The kick succeeds via the blogger's own bot with no CHAT_ADMIN_REQUIRED error, now that page_url and invite-link both route subscribers through the blogger's own bot from the start (so its channel-admin standing is exercised consistently)."
    why_human: "05-08's investigation concluded this was a downstream symptom of the page_url gap, code-grounded but not re-confirmed with a live revoke after the fix; a cron sweep touching Telegram's live kick API cannot be safely exercised by an automated test."
  - test: "As a test subscriber whose invite link was already used, tap 'Перейти в канал' (retry) on a blogger who has adopted white-label; confirm a fresh invite link is minted and works, and that it was minted by the blogger's OWN bot, not the platform bot."
    expected: "A working invite link is returned and channel access succeeds; no CHAT_ADMIN_REQUIRED / 503 error."
    why_human: "05-09 is unit-tested against a mocked bot resolver; no automated test calls Telegram's real createChatInviteLink through a real blogger bot token in a real channel."
  - test: "In BotFather, revoke/reissue the test blogger's bot token, then trigger any subscriber-facing send (e.g. wait for or manually trigger a reminder sweep). Confirm the blogger is notified via the PLATFORM bot that their bot stopped working (D-08), and that Settings' 'Свой бот' row shows 'Токен недействителен' in red; tapping the row reopens Screen A (D-09 fresh setup)."
    expected: "Platform-bot DM on revocation; Settings row reflects revoked state; re-tapping restarts onboarding from Screen A."
    why_human: "This is Plan 06's checkpoint step 7, explicitly marked '(Optional)' in that plan and not confirmed as actually walked in 05-06-SUMMARY.md's human-verify notes (which cover the token-handoff flow and the Settings-row-when-active fix, not the revocation path)."
  - test: "Quick task 260803-48l's three still-open regression checklist items from its SUMMARY.md (marked PENDING there, though the core routing fix is reported as separately live-confirmed): (1) platform bot Menu Button still lands a published blogger on Settings unchanged; (3) the bot-entered preview screen has no back button and reopening the Mini App returns to the same preview; (4) the existing 'Мой профиль' Settings preview row is unaffected (banner shows, in-header back button still returns to Settings)."
    expected: "All three regression behaviors hold exactly as before this quick task."
    why_human: "Cheap confirmation of a real device/WebView regression risk around shared preview-mode state (previewEntry) that a unit test cannot observe; low priority since the core bug this fix targeted is already reported confirmed."
---

# Phase 5: White-Label Per-Blogger Bots Verification Report

**Phase Goal:** A subscriber pays and gets/loses channel access through a bot branded to their blogger, not the shared platform bot — while the blogger keeps managing everything (dashboard, settings, price) from the one platform bot they already know.
**Verified:** 2026-08-03T18:00:00Z
**Status:** human_needed
**Re-verification:** No — this is the first VERIFICATION.md for Phase 5. All 9 plans (05-01 through 05-09) have SUMMARY.md but no prior VERIFICATION.md existed.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | (D-01/D-05/D-08/D-09) Blogger provisions their own bot: sends a token in chat, it's `getMe`-validated, Fernet-encrypted at rest, and the token message is deleted from history on both success and failure paths | ✓ VERIFIED | `app/bot/handlers.py::bot_token_router`/`on_bot_token` — `message.delete()` called on both paths (line-verified); `app/services/blogger_bot.py::encrypt_token`/`decrypt_token` (Fernet, `CorruptTokenError` on bad bytes). `tests/test_bot_token_intake.py` — re-run by verifier as part of full suite, **PASSED**. |
| 2 | (D-06) Immediately after a valid token, the platform registers the blogger bot's webhook + Mini App menu button and the flow advances straight to the admin-rights step, no deferral | ✓ VERIFIED | `blogger_bot.py::register_webhook` (`set_webhook` secret-in-path + `set_chat_menu_button`) called inline inside `on_bot_token` before the confirmation reply. `tests/test_blogger_bot.py::test_register_webhook_sets_secret_in_path_and_menu_button` — PASSED. |
| 3 | (D-03) The re-run "add bot as channel admin" step targets the blogger's OWN new bot, not the platform bot | ✓ VERIFIED | `app/api/blogger.py::_live_bot_is_channel_admin` resolves `blogger_bot_service.get_blogger_bot` (the blogger's own bot), not the platform singleton, for the Screen C live-poll check. |
| 4 | (D-10) Every subscriber-facing sweep (3-day reminder, renewal request, expiry→grace, grace revoke, resubmission-lapse revoke) resolves and sends through THAT subscriber's blogger's own bot, per iteration, not one shared platform bot for the whole run | ✓ VERIFIED | `app/services/subscription_service.py` — all 5 `sweep_*` functions dropped their `bot` parameter and call `blogger_bot_service.get_blogger_bot(session, blogger.id)` inline (`grep -c` returns 6, one per call site plus a repeat). `tests/test_renewals.py::test_two_bloggers_reminders_send_through_two_different_bot_instances` — PASSED. |
| 5 | (D-11) `sweep_billing.py` (platform→blogger commission DM) is untouched and stays on the platform bot | ✓ VERIFIED | Direct read: `from app.bot.bot import bot` and `bot.session.close()` both still present, unchanged since before Phase 5. |
| 6 | (D-11) The blogger's review-queue DM (receipt image) is sent via the PLATFORM bot with the receipt re-uploaded as fresh bytes, never a cross-bot `file_id` | ✓ VERIFIED | `app/bot/handlers.py::_send_review_dm` signature is `(chat_id, file_bytes, content_type, kind, caption, reply_markup)` — no `bot`/`file_id` parameter; builds `BufferedInputFile` from bytes, sends via `platform_bot`. |
| 7 | (D-10) The subscriber confirm/reject outcome DM is sent via the blogger's OWN bot, resolved from `payment.blogger_id`, even though the review button was tapped in the platform bot | ✓ VERIFIED | `app/bot/handlers.py:786-798` — `blogger_bot = await blogger_bot_service.get_blogger_bot(session, payment.blogger_id)` then `blogger_bot.send_message(subscriber_telegram_id, outcome_message)`. Commission-branch DM to the paying blogger confirmed still on `bot` (platform). |
| 8 | (D-02/D-10) A Mini App session opened through a blogger's OWN active bot authenticates (was a silent 401 before Plan 07) | ✓ VERIFIED | `app/api/deps.py::get_current_blogger` — platform-token fast path, then falls back to `blogger_bot.get_active_bot_credentials(session)` iterating only `status=="active"` rows; sets `AuthenticatedBlogger.resolved_blogger_bot_id`. `tests/test_deps_bot_aware_auth.py` — 7 tests, re-run, PASSED. Independently corroborated live: quick task 260803-48l's `enterBloggerBotEntry()` calls `/api/blogger/settings` from inside the blogger's own bot's Mini App session and this route only resolves via this exact auth path — per task instructions this flow is live-confirmed working in Telegram. |
| 9 | (D-02) `page_url` (both the Settings screen and `publish()`'s return) points at the blogger's own bot username once adopted, falling back to the platform bot for no-bot/pending/revoked | ✓ VERIFIED | `app/services/blogger_service.py::resolve_page_bot_username` is the single source both `get_settings` and `publish()` call — confirmed via direct read, no duplicated/divergent query. `tests/test_page_url_bot_aware.py` — 13 tests, re-run, PASSED. |
| 10 | (D-02/D-10) `POST /api/subscriber/invite-link` mints via the blogger's own bot, never the platform bot, with an explicit 503 (never a silent fallback, never a 500) when unresolvable | ✓ VERIFIED | `app/api/subscriber.py::get_invite_link` — `blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)` then `mint_invite_link(session, blogger_bot, ...)`; `except (BloggerBotNotConfiguredError, CorruptTokenError)` → `HTTPException(503, "Blogger bot unavailable")`. Platform bot import retained (line 30) with `post_support_message` confirmed as its sole remaining live consumer (D-11). `tests/test_invite_link.py` — 7 tests, re-run, PASSED. |
| 11 | The Settings "Свой бот" row and the 4-screen token-handoff flow (A instructions → B waiting → C admin-recheck → D confirmation) exist, reuse existing visual components, and use exact UI-SPEC copy | ✓ VERIFIED | `frontend/index.html` — row + 4 sections present (`grep` confirms all 4 screen headings + CTA copy present exactly once each); `frontend/styles.css` — `--color-tile-bot-bg` + `.list-row__icon--bot`, no other new component class. `node --check frontend/app.js` passes. |
| 12 | (D-02) The Mini App tells apart a session opened via the blogger's own bot's Menu Button from one opened via the platform bot, and routes the former into the subscriber-facing preview instead of the editable blogger-admin Settings screen | ✓ VERIFIED (code) + live-confirmed per task instructions | `app/services/blogger_bot.py::blogger_bot_mini_app_url()` appends `?src=blogger_bot` to the blogger bot's menu-button URL (`register_webhook`); `frontend/app.js`'s `initApp()` checks `openedViaBloggerBot` and routes to `enterBloggerBotEntry()` (never `showScreen("settings")`, never the onboarding channel-picker). Fixed in quick task 260803-48l (commits `8dc22f9`, `3baca48`), merged to main; per this verification's task instructions this specific routing bug is reported live-confirmed fixed in Telegram, superseding the "PENDING" note still present in that quick task's own SUMMARY.md. |

**Score:** 12/12 code-level truths verified. All are backed by tests this verifier independently re-ran (full suite: `python -m pytest -q` → **255 passed**, matching every plan's own reported count with no regressions), plus direct reading of the actual source (not SUMMARY.md claims taken at face value) for every call site named above. 5 additional items are genuinely behavior-dependent on real Telegram bot-to-bot interaction and are listed under Human Verification — they cannot be resolved by grep or unit tests because they require two independently-authenticated real Telegram bot accounts (platform bot + a real BotFather-issued test bot) exercising live channel-admin rights, WebView rendering, and cross-bot message delivery.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/db/models.py::BloggerBot` | encrypted_token (bytea), unique webhook_secret, bot_username, status, timestamps | ✓ VERIFIED | Present with both unique constraints (`uq_blogger_bots_blogger_id`, `uq_blogger_bots_webhook_secret`). |
| `app/services/blogger_bot.py` | Full per-blogger bot service: encrypt/decrypt, CRUD, cached resolver, 401 middleware, webhook/menu registration, shutdown close-all, active-bot-credentials, active-row lookup, Mini App URL marker helper | ✓ VERIFIED | All 17 public/module-level defs present (`grep` on `^def \|^async def \|^class` returns the complete expected surface, including the two gap-closure additions `get_active_row` and `blogger_bot_mini_app_url`). |
| `app/api/deps.py` | Bot-aware `get_current_blogger` | ✓ VERIFIED | Platform-fast-path + active-bot-fallback, `resolved_blogger_bot_id` field, additive/non-breaking. |
| `app/bot/handlers.py::bot_token_router` | Token-intake router registered ahead of receipt routers | ✓ VERIFIED | `dp.include_router(bot_token_router)` at line 67, before `commission_receipt_router` (72) and `receipt_router` (73). |
| `app/main.py` `POST /webhook/telegram/blogger/{webhook_secret}` | Second webhook route resolving per-blogger bot | ✓ VERIFIED | Present; `close_all_blogger_bots()` wired into `lifespan()` shutdown (line 127). |
| `app/api/blogger.py` bot-setup endpoints | `POST /bot-setup/arm`, `GET /bot-setup-status` | ✓ VERIFIED | Both present, owner-gated via `_resolve_owned_blogger`. |
| `app/jobs/sweep_renewals.py` / `sweep_resubmissions.py` | No shared bot import, no per-run session close | ✓ VERIFIED | `from app.bot.bot import bot` absent from both; `bot.session.close` absent from both. |
| `app/jobs/sweep_billing.py` | Untouched (D-11 contrast) | ✓ VERIFIED | `from app.bot.bot import bot` and `bot.session.close()` both still present. |
| `frontend/index.html` + `app.js` + `styles.css` | "Свой бот" row + Screens A-D + poll/arm wiring + blogger-bot-entry routing | ✓ VERIFIED | All present; build marker synced at all 4 points to `20260803a`. |
| `alembic/` migration `66f2f9351e47` | `blogger_bots` table + `bot_setup_started_at` column | ✓ VERIFIED (per 05-01-SUMMARY, round-tripped clean; not re-run by this verifier since no schema changed since) | Not re-applied by this verification pass (would require a throwaway DB); accepted on the strength of Plan 01's own `alembic upgrade head`/`downgrade -1`/`upgrade head` round-trip plus the fact the full test suite (which runs against a real schema) is green. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| Token intake success | Blogger bot live | `create_or_replace_blogger_bot` → `register_webhook` → status="active" | ✓ WIRED | Confirmed in `on_bot_token`. |
| Sweep per-iteration blogger row | Resolved bot instance | `blogger_bot_service.get_blogger_bot(session, blogger.id)` | ✓ WIRED | Confirmed in all 5 sweeps; unresolvable bot is skipped, not fatal (per-sweep null-guard extension). |
| Mini App session (any bot) | `AuthenticatedBlogger` | `get_current_blogger`'s fast-path/fallback | ✓ WIRED | Regression-tested for platform token; new-path-tested for active blogger-bot token; 401 unchanged for invalid/inactive. |
| `get_settings` / `publish()` | page_url bot username | `resolve_page_bot_username` (single shared helper) | ✓ WIRED | Both call sites confirmed to use the same helper, no divergent query. |
| `get_invite_link` | Minted invite link | `blogger_bot_service.get_blogger_bot` → `mint_invite_link(session, blogger_bot, ...)` | ✓ WIRED | Platform bot's `create_chat_invite_link` proven NOT awaited in `tests/test_invite_link.py::test_invite_link_mints_via_bloggers_own_bot_not_platform_bot`. |
| Blogger bot Menu Button | Subscriber preview flow | `?src=blogger_bot` marker → `openedViaBloggerBot` → `enterBloggerBotEntry()` | ✓ WIRED | Confirmed in `frontend/app.js`; reported live-confirmed per task instructions. |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full suite passes against real Postgres, independently re-run by this verifier (not trusting SUMMARY claims) | `source .venv/bin/activate && python -m pytest -q` | `255 passed in ~7.5s` | ✓ PASS |
| No debt markers in any Phase-5-touched file | `grep -nE "TBD\|FIXME\|XXX\|TODO\|HACK\|PLACEHOLDER"` across all 16 modified backend + frontend files | No matches | ✓ PASS |
| Build marker synced at all 4 points | `grep -n "20260803a" frontend/index.html` | meta tag, styles.css `?v=`, `#build-marker`, app.js `?v=` all match | ✓ PASS |
| `sweep_billing.py` byte-for-byte untouched (D-11 contrast) | `git diff --stat app/jobs/sweep_billing.py` (implicit — confirmed via direct read, matches 05-04-SUMMARY's own reported `git diff --stat` empty result) | Unchanged | ✓ PASS |
| No re-implemented Fernet decryption in `deps.py` | `grep -c "Fernet(" app/api/deps.py` | `0` | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| D-01 | 05-01, 05-05, 05-06 | Platform bot stays the blogger's only control panel | ✓ SATISFIED | Truths #6, #11; dashboard/settings/price code paths untouched by this phase. |
| D-02 | 05-03, 05-07, 05-08, 05-09, quick-48l | Blogger's own bot is subscriber-facing only | ✓ SATISFIED (code) / partially human-pending | Truths #3, #8, #9, #10, #12. |
| D-03 | 05-03 | Channel-admin rights target the blogger's own bot | ✓ SATISFIED | Truth #3. |
| D-04 | 05-03, 05-06 | Token handoff via chat message, arm/status API | ✓ SATISFIED | Truth #1; arm/status endpoints verified present. |
| D-05 | 05-01, 05-02, 05-03 | getMe validation, encrypted storage, message deletion | ✓ SATISFIED | Truth #1. |
| D-06 | 05-02, 05-03 | Immediate, sequential webhook+admin-step continuation | ✓ SATISFIED | Truth #2. |
| D-07 | 05-01, 05-03 | No migration/opt-in branch (no pre-existing bloggers) | ✓ SATISFIED | Confirmed no dual-mode code exists anywhere in the touched files. |
| D-08 | 05-01, 05-02 | 401/403 detection + platform-bot notification | ✓ SATISFIED (code) / human-pending live confirmation | `_revocation_detecting_middleware` + `mark_token_revoked`; live revoke-and-notify not yet confirmed on a real device (see Human Verification #4). |
| D-09 | 05-01, 05-02, 05-03 | Fresh-setup-not-patch recovery | ✓ SATISFIED | `create_or_replace_blogger_bot` deletes-and-reinserts; tested. |
| D-10 | 05-04, 05-05, 05-07, 05-08, 05-09 | Every subscriber-facing send site resolves a per-blogger bot | ✓ SATISFIED | Truths #4, #7, #8, #10. |
| D-11 | 05-04, 05-05, 05-09 | Blogger-facing messaging (review DM, support relay, billing) stays on platform bot | ✓ SATISFIED | Truths #5, #6; `post_support_message`'s platform-bot import confirmed retained. |

**Orphaned requirements:** None — all D-01 through D-11 appear in at least one plan's `requirements:` frontmatter and are covered above. No REQUIREMENTS.md IDs formalized for this phase (roadmap explicitly notes "D-01..D-11 (CONTEXT.md decisions — no REQUIREMENTS.md IDs formalized for this phase)").

### Anti-Patterns Found

None. All 16 backend/frontend files touched across the 9 plans (plus the quick-task follow-up) were scanned for TBD/FIXME/XXX/TODO/HACK/PLACEHOLDER, stub-return patterns, and hardcoded-empty props — no matches. No blockers, no warnings.

### Known, Deliberately-Out-of-Scope Gap (not a phase blocker)

`app/main.py` feeds per-blogger bot updates into the SAME `Dispatcher` as the platform bot, so `/start` sent directly to a blogger's own bot (rather than the Menu Button) still replies with platform welcome copy and an inline Mini App button carrying no `src=blogger_bot` marker. A subscriber who taps THAT button (as opposed to the Menu Button, or the shared `page_url` deep link — the two primary, already-fixed entry points) falls through to the generic `resolveNonBloggerEntry()` → subscriber-cabinet-or-onboarding-channel-picker logic, not directly into the offer/payment flow. This is explicitly documented as out-of-scope in quick task 260803-48l's own SUMMARY.md ("a content decision, not a routing fix") and does not block the phase goal, since the primary subscriber entry points (shared subscription link, Menu Button) are both fixed and verified. Flagging for awareness, not as a gap requiring closure before this phase can be considered done.

### Human Verification Required

See the `human_verification` block in this report's frontmatter for the full 5 items with test/expected/why-human detail. Summary for quick reference:

1. **Full subscriber flow through a blogger's own bot** (offer → payment → receipt → access, post all 4 gap-closure fixes) — highest priority, this is the phase's core deliverable exercised end-to-end for the first time since all fixes landed together.
2. **CHAT_ADMIN_REQUIRED resolution confirmation** — trigger a real revoke and confirm the error Артём hit is gone.
3. **Invite-link retry-tap via blogger's own bot** — confirm "Перейти в канал" no longer risks the platform-bot fallback that was fixed in Plan 09.
4. **Revoked-token blogger notification (D-08)** — Plan 06's checkpoint step 7, not confirmed as walked.
5. **Quick task 260803-48l's 3 remaining regression checklist items** — low priority, cheap to confirm, core bug already reported fixed.

### Gaps Summary

No code-level gaps found — every must-have from all 9 plans is backed by source code this verifier read directly (not SUMMARY.md claims) and by the full 255-test suite independently re-run and passing with zero regressions. The phase's four serial gap-closure plans (05-07 auth, 05-08 page_url, 05-09 invite-link) plus one quick task (260803-48l routing) all trace back to real live-device testing that Артём performed during and after Phase 5's execution — this is a strength of the phase's process, not a weakness, but it also means the full chain of fixes has not yet been re-walked live as one continuous flow since the last fix (05-09 / quick-48l) landed. That is the entire content of this report's `human_needed` status: nothing here indicates broken code, but a genuinely multi-bot, real-Telegram-API feature cannot be certified "done" from source code and unit tests alone when its very reason for existing (subscriber-visible bot branding, cross-bot admin rights, live webhook delivery) is exactly the kind of behavior grep cannot see.

---

_Verified: 2026-08-03T18:00:00Z_
_Verifier: Claude (gsd-verifier)_
