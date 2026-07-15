---
phase: quick-260715-lmk
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/api/blogger.py
  - tests/test_publish.py
autonomous: false
requirements: [COMP-01]
must_haves:
  truths:
    - After a publish() where the blogger's ИНН/attestation is still incomplete, the blogger receives a bot DM telling them subscribers cannot pay yet.
    - After a publish() where compliance is complete (can_accept_payments True), NO warning DM is sent.
    - A DM send failure never turns a successful publish into an HTTP error — the 200 PublishOut is always returned.
  artifacts:
    - app/api/blogger.py POST /publish handler emitting the conditional DM
    - tests/test_publish.py new tests covering DM-sent / DM-not-sent / send-failure-swallowed
  key_links:
    - blogger_service.can_accept_payments(blogger) gates the DM (single source of truth, D-03)
    - bot.send_message(auth.telegram_user_id, ...) targets the authenticated blogger only
---

<objective>
Proactively warn a blogger, via bot DM, immediately after they publish their
subscription page while their self-employment compliance is still incomplete
(can_accept_payments is False) — because in that state the server withholds
the payment_link from every subscriber (D-03), so subscribers literally cannot
pay and the blogger otherwise has zero signal until they happen to reopen
Settings.

Purpose: close the confirmed product gap where publish() never blocks on
compliance (D-09) and leaves the blogger unaware their page is unmonetizable.
Output: a conditional, non-blocking DM from the existing `bot` singleton in the
POST /publish handler, plus backend tests proving the send/not-send/failure
behaviors.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@app/api/blogger.py
@app/services/blogger_service.py
@app/bot/handlers.py
@tests/test_publish.py
@tests/test_billing.py
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Send proactive compliance-warning DM after publish</name>
  <files>app/api/blogger.py</files>
  <behavior>
    - When publish() succeeds and blogger_service.can_accept_payments(blogger) is False, bot.send_message is awaited exactly once with the first positional arg equal to auth.telegram_user_id.
    - When publish() succeeds and can_accept_payments(blogger) is True, bot.send_message is NOT called.
    - When bot.send_message raises aiogram.exceptions.TelegramAPIError, the handler still returns a 200 PublishOut (the DB publish already committed).
  </behavior>
  <action>
    In the POST /publish handler (app/api/blogger.py, currently lines ~110-137),
    after `blogger_service.publish(...)` returns successfully and before
    `return PublishOut(...)`, check `blogger_service.can_accept_payments(blogger)`.
    The `blogger` object is already refreshed post-commit inside publish()
    (session.refresh at blogger_service.py line 310), so its inn/self_employed_attested
    reflect this publish call — do NOT re-query.

    If can_accept_payments returns False, `await bot.send_message(auth.telegram_user_id, TEXT)`
    using the already-imported `bot` singleton at line 24 (currently unused in
    this file). Wrap the send in try/except catching aiogram's TelegramAPIError
    (add `from aiogram.exceptions import TelegramAPIError` to the imports — same
    import already used in app/bot/handlers.py) so a DM failure is swallowed and
    never breaks the publish HTTP response; the publish is already committed to
    the DB. Do NOT catch bare Exception — scope to TelegramAPIError, matching the
    handlers.py precedent.

    Draft clear, non-alarmist RU copy matching the existing bot tone in
    app/bot/handlers.py (e.g. the "Оплата подтверждена ✅ Подписка активна." /
    "Чек получен ✅ Доступ уже открыт …" register — a checkmark or neutral lead,
    plain sentences, no scare words). The message must convey: the page is
    published, but subscribers cannot pay yet because self-employment data
    (ИНН + подтверждение самозанятости) is not complete, and the fix is to open
    Настройки in the Mini App and finish that step — after which payments turn on
    automatically. Define the copy as a module-level string constant near the top
    of app/api/blogger.py (not an inline literal), following the _MESSAGE-constant
    convention in handlers.py. Suggested draft to refine:
    "Ваша страница опубликована ✅ Но подписчики пока не смогут оплатить подписку: не заполнены данные самозанятости (ИНН и подтверждение). Откройте Настройки в приложении и завершите этот шаг — после этого приём оплат включится автоматически."

    No "already warned" tracking — firing on every publish where compliance is
    still incomplete is acceptable (republishing is rare, per the task constraint).
    This is a backend-only change; do not touch any frontend/UI file.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot &amp;&amp; source .venv/bin/activate &amp;&amp; python -c "import ast,sys; t=ast.parse(open('app/api/blogger.py').read()); sys.exit(0 if 'TelegramAPIError' in open('app/api/blogger.py').read() and 'can_accept_payments' in open('app/api/blogger.py').read() else 1)"</automated>
  </verify>
  <done>POST /publish awaits bot.send_message(auth.telegram_user_id, ...) only when can_accept_payments(blogger) is False; the send is wrapped in try/except TelegramAPIError; the RU copy lives in a module-level constant; publish still returns 200 on send failure. No frontend files changed.</done>
</task>

<task type="auto">
  <name>Task 2: Backend tests for the conditional publish DM</name>
  <files>tests/test_publish.py</files>
  <action>
    Add tests to tests/test_publish.py following the EXACT established bot-mock
    precedent — do NOT invent a new mocking style. Copy the helper shape from
    tests/test_billing.py lines 58-67:

      def _bot():
          from app.bot.bot import bot as bot_instance
          return bot_instance

      def _mock_send_message(monkeypatch) -> AsyncMock:
          mock = AsyncMock(return_value=None)
          monkeypatch.setattr(_bot(), "send_message", mock)
          return mock

    Import AsyncMock from unittest.mock at the top of the file. Add three async
    tests (reuse the existing `client` + `valid_init_data` fixtures and the
    signed-initData POST pattern already used throughout this file):

    1. DM SENT when compliance incomplete: publish with empty/absent inn and
       attested False; assert response 200 AND the send_message mock was awaited
       exactly once with call.args[0] == the blogger's telegram_user_id (the
       user_id passed to valid_init_data). Assert the DM text mentions the
       compliance gap (e.g. asserts "самозанят" or "ИНН" substring in
       call.args[1]) so a future copy change that guts the message is caught.

    2. DM NOT sent when compliance complete: publish with a valid inn
       ("1234567890") AND attested True; assert response 200 AND
       send_message.await_count == 0.

    3. Send failure swallowed: monkeypatch send_message to an AsyncMock whose
       side_effect raises aiogram.exceptions.TelegramAPIError (construct it the
       way aiogram expects — e.g. TelegramAPIError(method=None, message="boom"),
       or the minimal form the installed aiogram version accepts; verify by
       running the test); publish with incomplete compliance and assert the
       response is still 200 (the DM failure never breaks publish).

    Use distinct user_id / chat_id values not already used elsewhere in the file
    (the existing tests use 222000111..222000888 and chat -1005550001..0008 — pick
    fresh ones like 222000999 / -1005550009 and up) so the per-test table reset
    plus unique-channel-claim guard don't collide.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot &amp;&amp; source .venv/bin/activate &amp;&amp; python -m pytest -q</automated>
  </verify>
  <done>All three new tests pass, and the full existing suite (test_publish.py + every other file) is green under `python -m pytest -q`.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <what-built>The POST /publish handler now sends a proactive bot DM to the blogger whenever, right after publishing, their self-employment compliance (ИНН + attestation) is still incomplete — the exact state where subscribers cannot pay.</what-built>
  <how-to-verify>
    1. Ensure a fresh cloudflared tunnel is up and the webhook is registered
       (README step 7 — the tunnel URL changes each run per STATE.md), and the
       dev uvicorn was restarted AFTER this backend change (it does not run with
       --reload; stale-process gotcha logged in STATE.md decisions).
    2. In the real Mini App, add the bot to a fresh test channel and go through
       onboarding to the Publish step WITHOUT filling ИНН and WITHOUT ticking the
       self-employment attestation checkbox. Publish.
    3. Open your Telegram chat with the bot: confirm the compliance-warning DM
       arrives, is legible RU, non-alarmist, and clearly points you to Настройки
       to finish self-employment data.
    4. (Optional confirmation of the negative case) Complete ИНН + attestation in
       Настройки, republish, and confirm NO second warning DM arrives for the
       now-compliant publish.
  </how-to-verify>
  <resume-signal>Type "approved" once the DM arrived as described, or describe what was wrong (wrong recipient, no DM, bad copy).</resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Mini App client → POST /publish | Request identity comes only from HMAC-validated initData (auth.telegram_user_id); no client-supplied recipient id is trusted for the DM. |
| Backend → Telegram Bot API | Outbound bot.send_message; a failure here must not affect the already-committed publish. |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-lmk-01 | Denial of Service | POST /publish DM send | medium | mitigate | Wrap bot.send_message in try/except TelegramAPIError so a Telegram outage/error can never convert a committed publish into a 500. |
| T-lmk-02 | Information Disclosure | DM recipient targeting | low | mitigate | Recipient is auth.telegram_user_id from validated initData — never a client-supplied id — so the warning cannot be redirected to another user. |
| T-lmk-03 | Spoofing | initData auth on /publish | low | accept | Existing get_current_blogger dependency already validates the HMAC signature; this change adds no new auth surface. |
</threat_model>

<verification>
- `cd /Users/tema/Desktop/subscription_bot && source .venv/bin/activate && python -m pytest -q` is fully green (existing + new tests).
- Manual live-Telegram checkpoint confirms the DM arrives for an incomplete-compliance publish.
</verification>

<success_criteria>
- A publish with incomplete compliance triggers exactly one bot DM to the publishing blogger; a compliant publish triggers none.
- A DM send failure leaves the publish HTTP response at 200.
- Backend-only: no frontend/UI files modified.
</success_criteria>

<output>
Create `.planning/quick/260715-lmk-send-proactive-bot-dm-to-blogger-after-p/260715-lmk-SUMMARY.md` when done.
</output>
