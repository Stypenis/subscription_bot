---
phase: 260804-psh
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/api/schemas.py
  - app/api/blogger.py
  - app/db/models.py
  - alembic/versions/{new_revision}_add_bot_setup_wait_message_id_to_bloggers.py
  - app/bot/handlers.py
  - frontend/app.js
  - frontend/index.html
  - tests/test_bot_token_intake.py
  - tests/test_migrations.py
autonomous: true
requirements: [QUICK-260804-PSH]

must_haves:
  truths:
    - "During onboarding Шаг 2 (Screen B, `botSetupWaiting`), tapping «Открыть чат с ботом» opens the platform bot's Telegram chat instead of closing the Mini App."
    - "The moment the blogger taps «Готово, я скопировал токен» (arm), a message arrives in the platform bot chat telling them to send the token there."
    - "When a valid token is accepted, that waiting message is edited in place to a received-confirmation — no second dangling 'we are waiting' message is left in the chat."
    - "An invalid token submission leaves the waiting message untouched and still shows the existing invalid-token error copy."
    - "A Telegram send/edit failure never turns arm or token intake into an error for the blogger."
  artifacts:
    - "app/api/schemas.py — BotSetupStatusOut.platform_bot_username"
    - "alembic/versions/*_add_bot_setup_wait_message_id_to_bloggers.py"
    - "app/db/models.py — Blogger.bot_setup_wait_message_id"
    - "tests/test_migrations.py"
  key_links:
    - "GET /api/blogger/bot-setup-status -> BotSetupStatusOut.platform_bot_username -> lastBotSetupStatus -> platformBotChatLink() -> tg.openTelegramLink"
    - "POST /api/blogger/bot-setup/arm -> platform bot send_message -> Blogger.bot_setup_wait_message_id -> on_bot_token -> platform_bot.edit_message_text"
---

<objective>
Close three defects in the white-label bot-setup onboarding "waiting for token" step (Screen B, 05-UI-SPEC.md):

1. «Открыть чат с ботом» closes the Mini App instead of opening the bot chat, because `platformBotChatLink()` derives the username from the Settings `page_url`, which is `null` during onboarding (a slug only exists after `publish()`).
2. Arming the flow never messages the blogger, so nothing in the chat tells them where to paste the BotFather token.
3. Consequently there is no waiting message to resolve when the token is accepted.

Purpose: the blogger currently arrives at Screen B, taps the only affordance on it, and the Mini App shuts — a dead end on the mandatory onboarding path.
Output: a new `platform_bot_username` field on the bot-setup-status response, a new `Blogger.bot_setup_wait_message_id` column + migration, a proactive wait-message on arm, an in-place edit of that message on token acceptance, and a corrected frontend link builder.

**Out of scope — already correct, do not touch** (verified by direct code reading before planning):
- Token message deletion on both success and failure paths (`message.delete()`).
- `_TOKEN_INVALID_MESSAGE` and both branches that send it.
- `_BOT_TOKEN_ACCEPTED_MESSAGE` (the Screen C next-step instruction that doubles as the success confirmation).
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.claude/CLAUDE.md

@app/api/schemas.py
@app/api/blogger.py
@app/bot/handlers.py
@app/db/models.py
@frontend/app.js
@tests/test_bot_token_intake.py
@tests/conftest.py
</context>

<interface_context>
Facts confirmed by reading the code — build against these, do not re-derive:

- `app/api/schemas.py:365` `BotSetupStatusOut` currently has `status: str`, `bot_username: str | None = None`, `bot_is_channel_admin: bool = False`. `bot_username` is the **blogger's own** bot. The field being added is the **platform** bot — keep the two clearly distinguished in the docstring.
- `app/api/schemas.py:157` `SettingsOut.platform_bot_username: str | None = None` is the field to mirror.
- `app/api/blogger.py:428` fills `payload["platform_bot_username"] = settings.bot_username` unconditionally at the route layer. `settings` is already imported in `app/api/blogger.py` (`from app.config import settings`).
- `app/api/blogger.py:187` is the existing precedent for a non-blocking proactive DM from the API layer: `await bot.send_message(auth.telegram_user_id, ...)` wrapped in `try/except TelegramAPIError: pass`, deliberately on the PLATFORM bot (`from app.bot.bot import bot`), already imported. `TelegramAPIError` is already imported in this module and `TelegramNetworkError` subclasses it, so network failures are covered by the same except clause.
- `app/bot/handlers.py:42` already imports the platform bot as `platform_bot`; `TelegramAPIError` is imported at line 19.
- `app/bot/handlers.py:1043` is the existing `blogger.bot_setup_started_at = None` reset, inside the `async with async_session_maker()` block, before the first `commit()` at 1045. `message.delete()` is at 1049-1052. `_BOT_TOKEN_ACCEPTED_MESSAGE` is sent at 1074, **outside** the session block.
- `app/db/models.py:83-85` is `bot_setup_started_at`; `BigInteger` is already imported in that module.
- Current alembic head is `66f2f9351e47` (`add blogger_bots table and bloggers.bot_setup_started_at`) — nothing lists it as `down_revision`.
- `frontend/app.js:230` `var lastBotSetupStatus = null;`. It is populated at line 3497 **before** `showScreen("botSetupInstructions")` on the onboarding entry path, and again on every poll (line 1383) — so it is non-null by the time Screen B renders.
- `frontend/app.js:1503-1526` the arm button handler; `frontend/app.js:1528-1538` the «Открыть чат с ботом» handler whose `tg.close()` fallback is the observed symptom.
- Build marker is currently `20260803i` with exactly **4** sync points, all in `frontend/index.html`: `<meta name="app-build">` (line 6), `styles.css?v=` (line 12), `#build-marker` text (line 736), `app.js?v=` (line 739).
- Tests: `pytest.ini` sets `asyncio_mode = strict`; run as `.venv/bin/python -m pytest`. A local Postgres `subbot_test` database must be reachable (see README "Local development"). `tests/conftest.py` sets `BOT_USERNAME=test_subscription_bot` and session-scoped `_prepare_schema` builds the schema from `Base.metadata`, not from alembic.
- Monkeypatching a bound method on the shared aiogram `Bot` singleton is the established test idiom (`conftest.py` `mock_bot_admin` does `monkeypatch.setattr(bot_instance, "get_chat_member", mock)`).

No new packages are installed by this plan, so no package-legitimacy checkpoint applies.
</interface_context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Expose the platform bot username on the bot-setup-status response</name>
  <files>app/api/schemas.py, app/api/blogger.py, tests/test_bot_token_intake.py</files>
  <behavior>
    - `GET /api/blogger/bot-setup-status` returns `platform_bot_username` equal to `settings.bot_username` when no BloggerBot row exists (status `"none"`) — this is the state Screen B is polled in, so the field must be present before any bot exists.
    - The same field is present and equal to `settings.bot_username` when status is `"active"`.
    - `bot_username` (blogger's own bot) is unchanged in both cases.
  </behavior>
  <action>
Add `platform_bot_username: str | None = None` to `BotSetupStatusOut` in `app/api/schemas.py:365`, placed after `bot_is_channel_admin`, mirroring `SettingsOut.platform_bot_username` at line 157. Extend the class docstring with one sentence stating that this is the PLATFORM bot's own username (global static config from `settings.bot_username`), populated unconditionally and independent of `status`, and that it is distinct from `bot_username`, which is the blogger's OWN bot — the Mini App needs the platform username to link back to the chat it is running inside, at a point in onboarding where the blogger has no bot of their own yet.

In `app/api/blogger.py::get_bot_setup_status` (line 371-402), pass `platform_bot_username=settings.bot_username` in the `BotSetupStatusOut(...)` construction at line 398. Unconditional — there is no blogger state under which the platform's own username is unknown. Mirror the reasoning comment style used at line 422-427.

Write the two tests FIRST and confirm they fail against the current response shape (RED), then make them pass. Add them to `tests/test_bot_token_intake.py` in the existing "Task 3: owner-gated arm + bot-setup-status endpoints" section, following that file's `client`/`valid_init_data` fixture style:
- `test_status_returns_platform_bot_username_with_no_row` — new blogger, no BloggerBot row; assert `body["status"] == "none"` and `body["platform_bot_username"] == settings.bot_username` (import `settings` from `app.config`).
- Extend the existing `test_status_returns_active_with_bot_username_no_live_call_until_active` with an assertion that `body["platform_bot_username"] == settings.bot_username` alongside the existing `bot_username == "status_bot"` assertion, proving the two fields coexist and are not confused.
  </action>
  <verify>
    <automated>.venv/bin/python -m pytest tests/test_bot_token_intake.py -q -k "platform_bot_username or active_with_bot_username"</automated>
  </verify>
  <done>Both tests pass; `GET /api/blogger/bot-setup-status` carries `platform_bot_username` regardless of status; `bot_username` semantics unchanged.</done>
</task>

<task type="auto">
  <name>Task 2: Add Blogger.bot_setup_wait_message_id column + Alembic migration</name>
  <files>app/db/models.py, alembic/versions/{new_revision}_add_bot_setup_wait_message_id_to_bloggers.py, tests/test_migrations.py</files>
  <action>
In `app/db/models.py`, add directly after `bot_setup_started_at` (line 83-85):

`bot_setup_wait_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)`

`BigInteger` is already imported in this module; use it for consistency with the other Telegram-id columns. Add a short comment above it explaining: the `message_id` of the proactive "waiting for your token" message the platform bot sends when the bot-setup flow is armed, so `on_bot_token` can resolve that exact message in place on success rather than appending a second message. Nullable — unset until the flow is armed, and cleared alongside `bot_setup_started_at` once consumed.

Generate the migration with `.venv/bin/alembic revision -m "add bot_setup_wait_message_id to bloggers"` (NOT `--autogenerate`, which would require the local database to already sit at head). Confirm the generated file's `down_revision` is `'66f2f9351e47'` — fix it by hand if alembic resolves a different head. Fill in the bodies, mirroring `66f2f9351e47_add_blogger_bots_table_and_bloggers_bot_.py`:
- `upgrade()`: `op.add_column('bloggers', sa.Column('bot_setup_wait_message_id', sa.BigInteger(), nullable=True))`
- `downgrade()`: `op.drop_column('bloggers', 'bot_setup_wait_message_id')`

Create `tests/test_migrations.py` — a new file, this project has no migration test precedent. Two tests:

1. `test_single_alembic_head_and_new_revision_chains_from_blogger_bots` — build `Config` from an absolute path (`Path(__file__).resolve().parents[1] / "alembic.ini"`) so the test does not depend on cwd, then `ScriptDirectory.from_config(cfg)`. Assert `len(script.get_heads()) == 1` (guards against an accidentally branched chain), and that `script.get_revision(NEW_REVISION).down_revision == "66f2f9351e47"`, where `NEW_REVISION` is a module-level constant holding the generated revision id. Locating the revision by its own id rather than by "whatever is currently head" keeps this assertion true after future migrations are added.

2. `test_migration_round_trips_against_real_postgres` — proves the migration actually applies, not just that the file parses. The session-scoped `_prepare_schema` fixture has already created the column from the models, so run the cycle in the restoring direction: assert the column is present, run the revision module's `downgrade()`, assert it is gone, run `upgrade()`, assert it is back. Wrap everything after the first `downgrade()` in `try/finally` with the `upgrade()` in the `finally`, so a mid-test failure cannot leave the shared session schema broken for later tests.

   Execute the migration functions against the live async test engine like this:

   - `from app.db.session import engine`
   - `module = script.get_revision(NEW_REVISION).module`
   - helper: a plain function taking a sync connection, doing `ctx = MigrationContext.configure(sync_conn)` then `with Operations.context(ctx): getattr(module, fn_name)()` — imports are `from alembic.migration import MigrationContext` and `from alembic.operations import Operations`
   - drive it with `async with engine.begin() as conn: await conn.run_sync(helper, "downgrade")` (and `"upgrade"`), since `run_sync` forwards extra positional args
   - check presence with a `SELECT 1 FROM information_schema.columns WHERE table_name = 'bloggers' AND column_name = 'bot_setup_wait_message_id'` query against the same connection

Mark both tests `@pytest.mark.asyncio` where they await.
  </action>
  <verify>
    <automated>.venv/bin/python -m pytest tests/test_migrations.py -q</automated>
  </verify>
  <done>Both migration tests pass; the alembic chain has exactly one head; `bloggers.bot_setup_wait_message_id` survives a real downgrade/upgrade cycle against Postgres and the schema is left intact.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Send the waiting message on arm, resolve it in place on token acceptance</name>
  <files>app/api/blogger.py, app/bot/handlers.py, tests/test_bot_token_intake.py</files>
  <behavior>
    - `POST /api/blogger/bot-setup/arm` sends exactly one platform-bot message to `auth.telegram_user_id` with the 05-UI-SPEC Screen B body copy, and stores the returned `message_id` on the caller's own `Blogger` row.
    - If that send raises `TelegramAPIError`, arm still returns 200 with `armed: true` and `bot_setup_wait_message_id` stays `None`.
    - `on_bot_token` on the success path edits the stored message to the received-confirmation and clears `bot_setup_wait_message_id` to `None` alongside `bot_setup_started_at`.
    - If the edit raises `TelegramAPIError` (e.g. the blogger deleted the message), the rest of the success path still completes.
    - `on_bot_token` on the invalid-token path performs no edit and leaves `bot_setup_wait_message_id` set.
  </behavior>
  <action>
**`app/api/blogger.py`** — add a module-level constant next to the other message constants, using the 05-UI-SPEC.md Screen B body copy verbatim (do not paraphrase, do not invent new wording):

`_BOT_SETUP_WAITING_MESSAGE = "Откройте чат с этим ботом и отправьте туда токен из BotFather. Мы продолжим автоматически, как только получим его."`

In `arm_bot_setup` (line 337-350), after the existing `await session.commit()`: send the message with the platform bot (`bot`, already imported) to `auth.telegram_user_id` — never a client-supplied id, ownership is already resolved above by `_resolve_owned_blogger`. Wrap in `try/except TelegramAPIError` and fall back to `None`, exactly like the publish DM at line 179-191: the arm is already committed, so a Telegram-side failure must never turn this into an HTTP error. When the send succeeded, assign `blogger.bot_setup_wait_message_id = sent.message_id`, `session.add(blogger)`, and commit again. Return `BotSetupArmOut(armed=True)` unchanged in both cases. Add a comment noting this is deliberately the PLATFORM bot — a control-panel DM to the blogger, mirroring the existing 260803-ng7 note at line 183-185 — and that at this point in onboarding the blogger has no bot of their own yet, so no other bot could deliver it.

**`app/bot/handlers.py`** — add a constant next to `_BOT_TOKEN_ACCEPTED_MESSAGE` (line 972):

`_BOT_TOKEN_RECEIVED_EDIT = "✅ Токен получен"`

In `on_bot_token`'s success branch, inside the `async with async_session_maker()` block: at line 1043 where `bot_setup_started_at` is reset, first capture the id into a local (`wait_message_id = blogger.bot_setup_wait_message_id`), then set `blogger.bot_setup_wait_message_id = None` on the same lines as the existing `bot_setup_started_at = None` reset, before the commit at 1045.

After the `message.delete()` block (line 1049-1052) and before the webhook registration at 1054, edit the stored message in place when `wait_message_id is not None`:
`await platform_bot.edit_message_text(chat_id=message.from_user.id, message_id=wait_message_id, text=_BOT_TOKEN_RECEIVED_EDIT)` wrapped in `try/except TelegramAPIError: pass` — matching the fail-safe idiom used throughout this file, so a message the blogger already deleted cannot break token intake. Edit rather than delete-and-resend: the blogger should not end up with two consecutive bot messages, and there is no second variant of this behavior to implement.

`chat_id` must be `message.from_user.id` — the same user the id was recorded for — never a value read from anywhere else.

Do NOT touch the invalid-token branches at lines 1006-1010 and 1015-1024: their error copy is already correct, and leaving the waiting message in place there is intentional, because the blogger still has to resend a token.

Write the tests FIRST (RED), then implement. Add to `tests/test_bot_token_intake.py`:
- `test_arm_sends_waiting_message_and_stores_message_id` — `monkeypatch.setattr(platform_bot, "send_message", AsyncMock(return_value=SimpleNamespace(message_id=555)))`; POST arm; assert 200, the mock awaited once with the exact `_BOT_SETUP_WAITING_MESSAGE` text and the caller's telegram id, and the persisted `Blogger.bot_setup_wait_message_id == 555`.
- `test_arm_survives_waiting_message_send_failure` — `send_message` raises `TelegramAPIError`; assert 200 with `armed is True`, `bot_setup_started_at` still set, and `bot_setup_wait_message_id is None`.
- `test_valid_token_edits_wait_message_and_clears_id` — extend `_seed_armed_blogger` (or seed inline) to also set `bot_setup_wait_message_id = 777`; mock `Bot.get_me`, `blogger_bot_service.register_webhook`, and `handlers.platform_bot.edit_message_text`; run `on_bot_token`; assert the edit awaited once with `message_id=777` and `text=handlers._BOT_TOKEN_RECEIVED_EDIT`, and the persisted `bot_setup_wait_message_id is None`.
- `test_invalid_token_leaves_wait_message_untouched` — seed with `bot_setup_wait_message_id = 888`; `Bot.get_me` raises `TelegramUnauthorizedError`; assert `edit_message_text` not awaited and the persisted id is still `888`.

Also patch the EXISTING `test_arm_sets_bot_setup_started_at` to monkeypatch `platform_bot.send_message` — without it that test would attempt a real Telegram HTTP call. Check the whole suite for any other test that POSTs to `/bot-setup/arm` and reaches the send (the non-owner test in this file short-circuits at 403/404 before the send, so it needs no change) and patch those the same way.
  </action>
  <verify>
    <automated>.venv/bin/python -m pytest tests/test_bot_token_intake.py -q</automated>
  </verify>
  <done>All tests in `tests/test_bot_token_intake.py` pass, including the four new cases; arm sends and records the waiting message; token acceptance edits it and clears the id; the invalid-token path is byte-for-byte unchanged in behavior.</done>
</task>

<task type="auto">
  <name>Task 4: Fix platformBotChatLink(), bump the build marker, run the full suite</name>
  <files>frontend/app.js, frontend/index.html</files>
  <action>
**`frontend/app.js`** — rewrite `platformBotChatLink()` (line 1344-1350) to read the username straight off the bot-setup-status poll response:

```
var username = lastBotSetupStatus && lastBotSetupStatus.platform_bot_username;
return username ? "https://t.me/" + username : null;
```

`lastBotSetupStatus` is already populated before Screen A/B ever renders (set at line 3497 on the onboarding entry path, before `showScreen("botSetupInstructions")`, and again on every poll at line 1383), so this is available the first time the button can be tapped.

Replace the stale comment block above it (lines 1340-1343), which describes the removed page_url derivation. The new comment must record WHY the old approach was wrong: the Settings response is only fetched from the Settings screen, and its page URL is `null` until a slug exists, which only happens at publish — the final onboarding step — so during Шаг 2 the link was always null and the button fell through to closing the Mini App.

<!-- planner-discipline-allow: lastSettings.page_url -->
**Comment wording constraint:** the new comment must NOT contain the literal token `lastSettings.page_url` — refer to it as "the Settings response's page URL" in prose. The verify gate below counts remaining occurrences of that exact token in the file and expects the three legitimate ones in the copy-link handler (around lines 1697-1708), which this task does not touch.

In the `botSetupOpenBotChat` click handler (line 1528-1538), replace the `tg.close()` fallback with `tg.showAlert` naming the platform bot (e.g. `"Откройте чат с @" + username + " в списке чатов Telegram."` when the username is known, or a generic instruction when it is not) — mirroring the `botSetupOpenChannel` handler's alert fallback directly below it. Closing the Mini App is never a sensible outcome for an "open chat" affordance, and that fallback is the exact symptom the blogger reported.

**`frontend/index.html`** — bump the build marker from `20260803i` to `20260804a` at all **4** sync points: the `<meta name="app-build">` tag (line 6), the `styles.css?v=` query (line 12), the `#build-marker` visible text (line 736), and the `app.js?v=` query (line 739). Grep the old value first and confirm you found and replaced every occurrence — a partial bump serves stale cached JS.

Then run the FULL pytest suite (not just the touched files) per this project's convention.

**Deploy follow-up (executor should perform if the deploy path is available, matching prior quick-task precedent in STATE.md):** `railway up --service web`, then confirm the new marker is live with `curl -s <deployed-url>/index.html | grep -o 20260804a`. This does NOT include live Telegram verification — opening the Mini App, tapping «Открыть чат с ботом», arming the flow, and pasting a real BotFather token must stay a human step and belongs in the SUMMARY's pending-human-verification list.
  </action>
  <verify>
    <automated>grep -c 'lastBotSetupStatus\.platform_bot_username' frontend/app.js | grep -qx '1' && [ "$(grep -c 'lastSettings\.page_url' frontend/app.js)" = "3" ] && [ "$(grep -c '20260804a' frontend/index.html)" = "4" ] && [ "$(grep -c '20260803i' frontend/index.html)" = "0" ] && .venv/bin/python -m pytest -q</automated>
  </verify>
  <done>`platformBotChatLink()` reads `platform_bot_username` from the poll response; no page-URL derivation remains in it; the open-chat handler no longer closes the Mini App as a fallback; the build marker reads `20260804a` at all 4 sync points; the full pytest suite passes.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Mini App client → `/api/blogger/*` | Untrusted `X-Telegram-Init-Data` crosses here; identity comes only from the verified initData, never a request body field. |
| Backend → Telegram Bot API | Outbound message send/edit targeting a chat id derived from server-side state. |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-psh-01 | Information disclosure | `BotSetupStatusOut.platform_bot_username` | low | accept | The platform bot's @username is already public to every Telegram user and is a global static config value (`settings.bot_username`), carrying no per-blogger data. Same exposure `SettingsOut` has shipped with since 260803-9td. |
| T-psh-02 | Spoofing / IDOR | `arm_bot_setup` proactive send | medium | mitigate | `_resolve_owned_blogger` runs first (unchanged); the send target is `auth.telegram_user_id` from verified initData and the `message_id` is written to that same owner-resolved `Blogger` row. No client-supplied id is ever read on this path. |
| T-psh-03 | Tampering | `on_bot_token` `edit_message_text` | medium | mitigate | `chat_id` is always `message.from_user.id` — the same user the id was recorded for — so a stored id can only ever address a message in that user's own chat with the platform bot. The id is cleared to `None` after use, so a stale value cannot be replayed against a later message. |
| T-psh-04 | Denial of service | Arm endpoint now makes an outbound Telegram call | low | accept | One send per arm, an already owner-gated endpoint; failures are swallowed by `except TelegramAPIError` (which covers `TelegramNetworkError`) and never propagate to the caller. |
| T-psh-SC | Tampering | npm/pip installs | n/a | accept | No new packages are added by this plan — no install step exists, so the package-legitimacy gate does not apply. |
</threat_model>

<verification>
1. `.venv/bin/python -m pytest -q` — full suite green (287 existing + the new cases), local `subbot_test` Postgres required.
2. `grep -c '20260804a' frontend/index.html` returns `4`; `grep -c '20260803i' frontend/index.html` returns `0`.
3. `.venv/bin/alembic heads` reports a single head, and it is the new revision.
4. The invalid-token branch of `on_bot_token` is unchanged — confirm by diffing that lines 1006-1010 and 1015-1024 carry no edits.

**Pending human verification (must be listed in the SUMMARY, cannot be automated):** in real Telegram — Шаг 2 shows the waiting message in the platform bot chat right after «Готово, я скопировал токен»; «Открыть чат с ботом» opens that chat instead of closing the Mini App; pasting a real BotFather token edits the waiting message to «✅ Токен получен» and the flow advances to Шаг 3; pasting garbage leaves the waiting message untouched and shows the existing error copy.
</verification>

<success_criteria>
- `GET /api/blogger/bot-setup-status` returns `platform_bot_username` in every status state.
- `bloggers.bot_setup_wait_message_id` exists in both the models and a migration chaining from `66f2f9351e47`, with a test proving it applies against real Postgres.
- Arming the bot-setup flow delivers the 05-UI-SPEC Screen B copy verbatim to the blogger and records the message id; a Telegram failure degrades to a silent no-op, never an HTTP error.
- Accepting a valid token edits that message in place and clears the id; rejecting an invalid one changes neither.
- `platformBotChatLink()` no longer depends on `page_url`, and the open-chat button never closes the Mini App.
- Build marker `20260804a` at all 4 sync points; full pytest suite passes.
</success_criteria>

<output>
Create `.planning/quick/260804-psh-fix-bot-setup-onboarding-waiting-for-tok/260804-psh-SUMMARY.md` when done, including the pending-human-verification list from `<verification>` above and the deploy confirmation (or the reason deploy was skipped).
</output>
