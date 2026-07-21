---
quick_id: 260721-lsr
description: Add a blogger<->admin reply-relay on top of the ONE-WAY blogger support contact shipped by 260721-kxc (live at build 20260721b). Today a blogger types a message in Settings -> "Написать в поддержку", it forwards via DM to settings.platform_admin_telegram_id and persists as a BloggerSupportMessage row with NO reply path. Live testing (the user is BOTH the test blogger AND the platform admin in dev) found this insufficient — they swipe-replied to the forwarded message expecting a relay, mirroring the EXISTING subscriber<->blogger relay (support_service.get_by_forwarded_message_id + handlers.on_support_reply). Add the SAME one-shot request/response relay ONE level up the chain: admin swipe-replies to the forwarded blogger message -> relays to that blogger's own chat with the bot. If the blogger needs to say more they submit a NEW message via the Mini App (NOT a continuous thread — same as the subscriber flow). Mirrors the subscriber<->blogger relay SHAPE, not line-for-line. Bundle two confirmed extras: (4) add the blogger's Telegram @username to the forwarded-to-admin message (auth.username already available, handle None gracefully), and (5) swap the Settings support-row icon from the current headset glyph to a speech-bubble/chat glyph. New Alembic migration (2 nullable columns), bump all 4 build markers 20260721b -> 20260721c (icon is frontend-visible), deploy via railway up --service web, curl-confirm marker live.
date: 2026-07-21
---

# Quick Task 260721-lsr: Blogger <-> admin support reply-relay (+ username in forward, chat icon)

## Context

Direct follow-up to `260721-kxc` (blogger -> platform-admin one-way support contact, already deployed, live at build `20260721b`). That task deliberately scoped OUT any reply-relay. Live testing today revealed the gap: the operator (who is simultaneously the test blogger and the platform admin in this dev environment) instinctively swipe-replied to the forwarded blogger message expecting it to reach the blogger, exactly as the already-working subscriber<->blogger relay does. Confirmed with the user: add the same one-shot request/response relay one level up the chain (admin -> blogger). NOT a continuous thread — a new blogger message is a new Mini App submission, identical to how the subscriber flow already works.

### Confirmed live facts (re-verified against the current files this session, not guessed)

**The subscriber<->blogger relay precedent to copy the SHAPE of:**
- `app/services/support_service.py::submit_support_message` (line 124) captures the forwarded DM's `sent.message_id` into `SupportMessage.forwarded_message_id` at lines 167-172 (`if sent is not None: support_msg.forwarded_message_id = sent.message_id; commit; refresh`).
- `app/services/support_service.py::get_by_forwarded_message_id` (line 177) looks the row back up, scoping by `Blogger.telegram_user_id == blogger_telegram_id` via a JOIN (lines 190-199) because Telegram `message_id` is only unique per-chat.
- `app/bot/handlers.py::on_support_reply` (registered at line 386 on `support_reply_router`, filter `@support_reply_router.message(F.reply_to_message)`) does the relay: own-session-per-event via `async_session_maker()`, lookup by `message.reply_to_message.message_id`, silent no-op if `support_msg is None OR support_msg.blogger.telegram_user_id != message.from_user.id`, `reply_text = message.text or message.caption` (no-op if None), format `REPLY_RELAY_TEMPLATE`, `bot.send_message(subscriber.telegram_user_id, text)`, stamp `replied_at`, commit.

**The already-shipped blogger side (from 260721-kxc), to be EXTENDED here:**
- `app/services/support_service.py::submit_blogger_support_message` (line 202) — persist-then-notify, resolves the blogger by `_resolve_blogger_by_telegram_id`, commits the `BloggerSupportMessage` row FIRST, then `if settings.platform_admin_telegram_id is not None:` sends the DM. It currently does NOT capture the sent message_id (the return value of `_send_with_retry_once` is discarded at lines 240-242). Current DM template `BLOGGER_SUPPORT_DM_TEMPLATE` (lines 51-54):
  ```
  Сообщение в поддержку от блогера {channel_name} (telegram_user_id={blogger_telegram_id}):

  {message_text}
  ```
  (re-verified verbatim — the `.format()` at lines 235-239 passes `channel_name`, `blogger_telegram_id`, `message_text`; there is NO `username` key today.)
- `app/db/models.py::BloggerSupportMessage` (lines 412-434): columns `id`, `blogger_id` (FK bloggers.id), `message_text`, `created_at`. NO `forwarded_message_id`, NO `replied_at`, NO `blogger` relationship. Its docstring (lines 413-423) currently explicitly states "no reply-relay concept (no forwarded_message_id, no replied_at, no subscriber_id)" and "Never read back for a reply -- this is a write-once log, not an inbox" — this is now WRONG for `forwarded_message_id`/`replied_at` and MUST be corrected (the `no subscriber_id` part stays true).
- `app/api/blogger.py::post_blogger_support_message` (line 376) calls the service with `blogger_telegram_id=auth.telegram_user_id, message_text=payload.message_text`. `auth` is an `AuthenticatedBlogger`.
- `app/api/deps.py::AuthenticatedBlogger` (line 24) already carries `username: str | None = None` (line 36), populated from `init_data.user.username` at line 68 — NO new capture/schema needed, `auth.username` is already available in the endpoint.
- Settings support-row icon: `frontend/index.html:208`, `<span class="list-row__icon list-row__icon--support">` currently a headset glyph `<path d="M12 2a9 9 0 0 0-9 9v6.5..."/>`. Sibling icon convention (re-verified from `#settings-profile-preview-row`, line 203): `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="..."/></svg>`. The `--color-tile-support-bg: #8E8E93` gray background stays (only the glyph changes).

**Config / send helper (verified):** `settings.platform_admin_telegram_id` (`app/config.py`, `int | None`), `subscription_service._send_with_retry_once(bot, telegram_user_id, text) -> Message | None` (`app/services/subscription_service.py:302`) — returns the sent `Message` (has `.message_id`) or `None` on failure, never raises out.

**Migration head (verified):** `898f57600069` (`alembic heads` -> `898f57600069 (head)`), which is `add_blogger_support_messages_table`. The new migration's `down_revision` MUST be `898f57600069`.

**Build markers (verified):** current value `20260721b` at `frontend/index.html` lines **6** (`app-build` meta), **12** (`styles.css?v=`), **559** (`build 20260721b` marker div), **562** (`app.js?v=`). Bump all four to `20260721c`.

**Existing test coverage (verified):** `tests/test_support.py` already has: `test_reply_to_forwarded_message_relays_to_correct_subscriber` (line 251, calls `on_support_reply` directly with a fake reply message and asserts the relayed text + `replied_at`); `test_submit_blogger_support_message_persists_and_notifies_admin` (404); the None-admin guard (449); unknown-blogger raises (482); `test_post_blogger_support_route_returns_200_and_404` (503). Helpers to reuse: `_seed_blogger`, `_seed_subscriber`, `_mock_send_message`, `_reply_message(reply_to_message_id, from_user_id, text)`, `_bot()`. Mirror these exactly.

---

## ROUTER / FILTER DISAMBIGUATION — investigation result (source-verified, aiogram 3.29.1)

This is the part most likely to hide a subtle bug. I verified aiogram's propagation semantics directly from the installed source (`aiogram/dispatcher/event/telegram.py::TelegramEventObserver.trigger` and `aiogram/dispatcher/router.py::Router._propagate_event`), not from memory:

1. `TelegramEventObserver.trigger` iterates a router's handlers in registration order. The FIRST handler whose filters pass is called and its return value is returned immediately — propagation STOPS. **A handler that returns `None` (an early no-op `return`) is NOT `UNHANDLED`, so it still STOPS propagation.** The ONLY way to continue to the next handler is `raise SkipHandler` (caught by `except SkipHandler: continue`).
2. `Router._propagate_event`: after its own observer triggers, `if response is not UNHANDLED: return response` — it does NOT fall through to sub-routers/sibling routers once any handler was invoked.

**Consequence:** Registering a SECOND handler `on_blogger_support_reply` with the bare `F.reply_to_message` filter (whether on the same router after `on_support_reply`, or on a new router included after `support_reply_router`) does **NOT** work as "both no-op if not found." A reply that misses the subscriber lookup makes `on_support_reply` `return` (None) — which aiogram treats as handled — so the second handler NEVER runs. The first handler silently SHADOWS the second. (Double-firing is impossible in aiogram's model; shadowing is the real risk.)

**Chosen mechanism (safest, lowest-risk, deterministic): single registered entrypoint + in-sequence delegation.**
- Keep exactly ONE aiogram registration: `on_support_reply` stays registered on `support_reply_router` (`F.reply_to_message`).
- Restructure `on_support_reply` so it CLAIMS the message only when the subscriber lookup positively resolves AND ownership matches (relay to subscriber, stamp `replied_at`, `return`). On any miss it does NOT `return` — it delegates by `await on_blogger_support_reply(message, bot)` AFTER its own session block closes.
- Add `on_blogger_support_reply(message, bot)` as a directly-callable function (its own `async_session_maker()` session, mirroring `on_support_reply`'s own-session-per-event convention) — **NOT** separately registered with aiogram. It is independently unit-testable exactly like `on_support_reply` is today.
- The subscriber-found path stays byte-for-byte behavior-identical (the existing `test_reply_to_forwarded_message_relays_to_correct_subscriber` must remain green unchanged).

**Rejected alternative:** two aiogram-registered handlers with `on_support_reply` raising `SkipHandler` on its miss branches. Rejected because it would require editing the already-shipped, already-tested subscriber handler's early-returns into `raise SkipHandler` on EVERY miss branch (lookup miss, ownership mismatch, `reply_text is None`), and missing any one branch silently breaks the fall-through. The delegation approach touches the shipped subscriber path minimally and never depends on `SkipHandler`.

**Merged-identity safety (dev env: same telegram_user_id is BOTH the admin AND a blogger).** `message_id` is unique per-chat. The subscriber lookup (`SupportMessage.forwarded_message_id`, scoped to `Blogger.telegram_user_id == from_user.id`) and the blogger lookup (`BloggerSupportMessage.forwarded_message_id`) key off message_ids in DIFFERENT tables, and in the same chat a given `message_id` maps to exactly one forwarded message. So subscriber-first ordering never mis-claims a blogger-forward reply, even when admin == blogger. The blogger branch additionally requires `from_user.id == settings.platform_admin_telegram_id`, a strictly stronger gate than the subscriber path's JOIN scoping (per the task: a simple config-equality check is sufficient and simpler here — do NOT force the JOIN shape).

---

## Tasks (single wave, run in order)

### Task 1 — Backend: model + migration + service + endpoint + handler + tests

**Files:** `app/db/models.py`, `app/services/support_service.py`, `app/api/blogger.py`, `app/bot/handlers.py`, a new `alembic/versions/*_add_reply_relay_to_blogger_support.py`, `tests/test_support.py`

**Action:**

1. **Model (`app/db/models.py`, `BloggerSupportMessage`, lines 412-434):**
   - Add `forwarded_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)` (match `SupportMessage.forwarded_message_id`'s `BigInteger`/nullable type verbatim, line 403).
   - Add `replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)` (match `SupportMessage.replied_at`, lines 404-406).
   - Add `blogger: Mapped["Blogger"] = relationship("Blogger", lazy="selectin", viewonly=True)` (mirrors `SupportMessage.blogger`, line 400) so the reply handler can read `blogger_support_msg.blogger.telegram_user_id` without a second query. **This is an ORM relationship only — it needs NO migration** (no DB column).
   - Rewrite the docstring (lines 413-423): it currently says there is "no reply-relay concept (no forwarded_message_id, no replied_at...)" and is "a write-once log, not an inbox" — both now false. Describe instead: a blogger -> platform-admin message that IS now part of a one-shot reply-relay (admin's Telegram-native reply is matched back via `forwarded_message_id`, relayed to the blogger's own chat, and `replied_at` stamped), still persisted before the best-effort DM, still has no `subscriber_id` (the recipient is the platform admin, identified by config, not a Blogger row).

2. **Migration:** `.venv/bin/alembic revision --autogenerate -m "add reply-relay to blogger support"`. Review the generated file: it must ONLY `add_column` two nullable columns (`forwarded_message_id BIGINT NULL`, `replied_at TIMESTAMPTZ NULL`) on `blogger_support_messages` — nothing destructive, no changes to other tables (the `blogger` relationship must NOT produce any DDL). Confirm `down_revision = '898f57600069'`. Add a matching `downgrade()` that `drop_column`s both. Follows the additive-nullable precedent of 260721-kxc's own `898f57600069`.

3. **Service (`app/services/support_service.py`):**
   - **Capture the forwarded message_id in `submit_blogger_support_message` (lines 202-244):** change the DM-send block (lines 240-242) to capture the return value — `sent = await subscription_service._send_with_retry_once(bot, settings.platform_admin_telegram_id, text)`; then `if sent is not None: support_msg.forwarded_message_id = sent.message_id; session.add(support_msg); await session.commit(); await session.refresh(support_msg)` (mirrors `submit_support_message` lines 167-172 exactly).
   - **Thread the username into the forward:** add a `username: str | None = None` keyword parameter to `submit_blogger_support_message`. Update `BLOGGER_SUPPORT_DM_TEMPLATE` (lines 51-54) and the `.format()` call (lines 235-239) to include the blogger's `@username` when present. Handle `username is None` gracefully — build the identifier segment conditionally (e.g. compose an identifier string that is `@{username}, telegram_user_id={id}` when username is set, else `telegram_user_id={id}` alone) rather than ever emitting the literal at-None text. Do NOT hardcode the at-sign into a `.format` placeholder that receives `None`. Target forwarded text when username present:
     ```
     Сообщение в поддержку от блогера {channel_name} (@{username}, telegram_user_id={blogger_telegram_id}):

     {message_text}
     ```
     and when username absent, the `(@..., ...)` parenthetical omits the `@username, ` segment cleanly (the current wording, unchanged).
   - **New lookup** `async def get_blogger_support_message_by_forwarded_id(session, forwarded_message_id) -> BloggerSupportMessage | None`: `select(BloggerSupportMessage).where(BloggerSupportMessage.forwarded_message_id == forwarded_message_id).order_by(BloggerSupportMessage.created_at.desc())` then `.scalars().first()`. Mirrors `get_by_forwarded_message_id` (lines 177-199) EXCEPT it does NOT JOIN/scope by a replying blogger's telegram_user_id — there is no replying blogger here; the caller (the handler) enforces `from_user.id == settings.platform_admin_telegram_id` instead, which is stronger. The `blogger` relationship (lazy="selectin") eager-loads so the handler can read `.blogger.telegram_user_id`. Give it a docstring stating this single-admin rationale explicitly.
   - **New template constant** near the other templates: `BLOGGER_SUPPORT_REPLY_TEMPLATE = "Ответ от поддержки: {reply_text}"` (no `blogger_name` interpolation — the admin is a single un-personalized sender, unlike `REPLY_RELAY_TEMPLATE` which needed the replying blogger's name).

4. **Endpoint (`app/api/blogger.py::post_blogger_support_message`, lines 376-400):** pass `username=auth.username` into the `submit_blogger_support_message(...)` call (alongside the existing `blogger_telegram_id` / `message_text`). No other endpoint change.

5. **Handler (`app/bot/handlers.py`):**
   - **Restructure `on_support_reply` (lines 386-418)** so it CLAIMS the message only on a positive subscriber match: inside its `async with async_session_maker() as session:` block, if `support_msg is not None AND support_msg.blogger.telegram_user_id == message.from_user.id` -> do the existing subscriber relay (unchanged: `REPLY_RELAY_TEMPLATE`, `bot.send_message(subscriber.telegram_user_id, ...)`, stamp `replied_at`, commit) and `return`. Otherwise fall out of the session block and `await on_blogger_support_reply(message, bot)`. The subscriber-found path must stay behavior-identical (existing test at line 251 stays green).
   - **New `async def on_blogger_support_reply(message, bot) -> None`** (NOT decorated / NOT aiogram-registered — see disambiguation section). Own `async with async_session_maker() as session:`. Guard order: `if message.from_user.id != settings.platform_admin_telegram_id: return` (cheap, no DB; `settings` already imported at handlers.py:37). Then `blogger_support_msg = await support_service.get_blogger_support_message_by_forwarded_id(session, message.reply_to_message.message_id)`; `if blogger_support_msg is None: return`. Then `reply_text = message.text or message.caption`; `if reply_text is None: return`. Then `text = support_service.BLOGGER_SUPPORT_REPLY_TEMPLATE.format(reply_text=reply_text)`; `await bot.send_message(blogger_support_msg.blogger.telegram_user_id, text)`; stamp `blogger_support_msg.replied_at = datetime.now(timezone.utc)` (`datetime`/`timezone` already imported at handlers.py:10); `session.add(...)`; `await session.commit()`. Docstring must state it is delegated to by `on_support_reply` on subscriber-miss and is intentionally not separately registered (aiogram would shadow it).

6. **Tests (`tests/test_support.py`, mirror existing style + helpers):**
   - `get_blogger_support_message_by_forwarded_id` returns the row for a known `forwarded_message_id` and `None` for an unknown one.
   - `submit_blogger_support_message` now stamps `forwarded_message_id` from the mocked `sent.message_id` (mock returns a message with a known `message_id`; assert the committed row's `forwarded_message_id` equals it) — mirrors the subscriber `forwarded_message_id == 90101` assertion style (lines 157/165).
   - Username-in-template: with `username="somehandle"` the forwarded admin DM text contains `@somehandle`; with `username=None` the text contains neither `@None` nor a dangling `@` (assert `"@None" not in text`) and still contains `telegram_user_id=`.
   - `on_blogger_support_reply`: admin (`from_user_id == platform_admin_telegram_id`, set via monkeypatch on `settings`) replies to a forwarded blogger message -> `bot.send_message` targets the blogger's `telegram_user_id` with text `"Ответ от поддержки: ..."` and the row's `replied_at` is stamped. Use `_reply_message` + a mocked bot like the existing subscriber-relay test (line 251).
   - `on_blogger_support_reply` no-ops: (a) `from_user.id != platform_admin_telegram_id` -> no send; (b) unknown `reply_to_message.message_id` -> no send.
   - Regression: the existing `test_reply_to_forwarded_message_relays_to_correct_subscriber` (line 251) still passes after the `on_support_reply` restructure (subscriber path unchanged) — do NOT edit it.

**Verify:**
- `PYTHONPATH=. .venv/bin/pytest -q` -> all green; report the new total vs the re-verified baseline (expected 146 before this task — confirm by running the suite once BEFORE editing; report `146 + N`).
- Migration round-trip on a FRESH throwaway Postgres DB (NOT `subbot_test` — its `alembic_version` is known stale per 260720-rdt / 260721-kxc): create a throwaway DB, `alembic upgrade head` -> `alembic current` -> `alembic downgrade -1` -> `alembic upgrade head`, all clean, and confirm `blogger_support_messages` now has `forwarded_message_id` + `replied_at` columns. Drop the throwaway DB when done.

**Done when:** the two nullable columns + `blogger` relationship exist and the docstring no longer contradicts them; the migration round-trips cleanly on a fresh DB; the service stamps `forwarded_message_id`, includes `@username` (None-safe), and exposes `get_blogger_support_message_by_forwarded_id` + `BLOGGER_SUPPORT_REPLY_TEMPLATE`; the endpoint threads `auth.username`; `on_blogger_support_reply` exists and is delegated to from `on_support_reply`; new tests cover the lookup, the message_id capture, the username-conditional template, and the admin-reply relay + both no-op branches; full suite green with the subscriber relay unregressed.

---

### Task 2 — Frontend: swap support-row icon to a chat glyph + bump build markers

**Files:** `frontend/index.html`

**Action:**
1. **Icon swap (line 208):** replace the headset `<path d="M12 2a9 9 0 0 0-9 9v6.5...">` inside `<span class="list-row__icon list-row__icon--support">` with a bold, filled speech-bubble/chat glyph in the EXACT sibling convention (`viewBox="0 0 24 24" fill="currentColor"`, single `<path>`). Use a conventional Material-style filled chat bubble, e.g. `M20 2H4c-1.1 0-2 .9-2 2v18l4-4h14c1.1 0 2-.9 2-2V4c0-1.1-.9-2-2-2z` (rounded rectangle bubble with a bottom-left tail). Keep every other attribute of the `<svg>`/`<span>` unchanged. Do NOT touch `--color-tile-support-bg: #8E8E93` — the gray background stays (only the glyph changes).
2. **Build markers:** bump all four `20260721b` -> `20260721c` at `frontend/index.html` lines 6, 12, 559, 562.

**Verify:** `git diff --stat` shows only `frontend/index.html`; `grep -c "20260721c" frontend/index.html` returns exactly 4 and `grep "20260721b" frontend/index.html` returns nothing; the `list-row__icon--support` span still has `viewBox="0 0 24 24" fill="currentColor"` and its `<path>` is the new bubble (no longer the `M12 2a9 9...` headset).

**Done when:** the Settings support row shows a chat/speech-bubble glyph on the same gray tile; all four build markers read `20260721c`.

---

### Task 3 — Verify, deploy, document

**Files:** (no new source edits expected) `.planning/quick/260721-lsr-blogger-support-reply-relay/260721-lsr-SUMMARY.md`, `.planning/STATE.md`

**Action:**
1. **Full suite** once more: `PYTHONPATH=. .venv/bin/pytest -q` — green.
2. **Playwright functional check** (per the 260721-2xi / 260721-3ow functional-check precedent, not just a screenshot): confirm the new speech-bubble icon renders correctly on the Settings support row in BOTH light and dark themes; confirm the row still opens the support screen and submits (the blogger -> admin forward path is unchanged). A live end-to-end Telegram reply relay can't be Playwright-driven — cover that path via the automated handler tests from Task 1 plus the post-deploy manual note below.
3. **Deploy:** `railway up --service web`. The migration auto-applies via `railway.json`'s `alembic upgrade head` start command — confirm `railway logs` show the new `add reply-relay to blogger support` migration applying (the two `ALTER TABLE blogger_support_messages ADD COLUMN` statements) before considering it live. No separate manual production-migration command needed.
4. **Curl-confirm** the new build marker is live: `curl -s https://web-production-ce857.up.railway.app/index.html | grep 20260721c`.
5. **Manual live sanity (post-deploy, the user is both blogger and admin in dev):** from the Mini App submit a blogger support message; confirm the forwarded admin DM now shows the `@username` (or omits it cleanly if the account has none); swipe-reply to it in Telegram; confirm the reply arrives back in the (same, in dev) blogger chat as `"Ответ от поддержки: ..."`. Note the result in the SUMMARY.
6. **Document:** write `260721-lsr-SUMMARY.md` (what shipped: the reply-relay one level up, the router/filter disambiguation decision + WHY the naive two-handler approach shadows, the 2-column migration id, the `@username` None-safe change, the icon swap, the exact test-count delta, deploy/migration-log + curl confirmation, and any Playwright/manual findings). Add a row to the STATE.md "Quick Tasks Completed" table.

**Verify:** suite green; Playwright functional pass in both themes; `railway up` exit 0 + the two ADD COLUMN migration statements seen in deploy logs; curl returns the `20260721c` marker; SUMMARY.md + STATE.md row present; changes committed.

**Done when:** the reply-relay is live on Railway with the migration applied, an admin's swipe-reply to a forwarded blogger message reaches that blogger's chat, the forwarded-to-admin message carries the blogger's `@username` (None-safe), the Settings row shows the chat glyph, and the standard SUMMARY/STATE docs are updated.

## Notes

- **One aiogram registration only.** `on_blogger_support_reply` is delegated to from `on_support_reply`, never separately registered — aiogram stops propagation on the first-invoked handler (an early `return` counts as handled), so a second `F.reply_to_message` handler would be silently shadowed. See the ROUTER / FILTER DISAMBIGUATION section (source-verified from aiogram 3.29.1).
- **Persist-before-notify preserved.** The `BloggerSupportMessage` row still commits before the DM; `forwarded_message_id` is stamped in a second commit only after a successful send (mirrors `submit_support_message`).
- **One-shot, not a thread.** A blogger's follow-up is a NEW Mini App submission, exactly like the subscriber flow — do NOT build continuous-thread state.
- **Username is None-safe.** Never emit `@None`; build the identifier segment conditionally.
- **Do not disturb the subscriber relay.** The `on_support_reply` restructure must leave the subscriber-found path behavior-identical; its existing test stays green unedited.
