---
phase: quick-260715-lgf
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/api/schemas.py
  - app/api/blogger.py
  - tests/test_settings_and_gate.py
  - frontend/index.html
  - frontend/app.js
autonomous: false
requirements: [QUICK-260715-lgf]

must_haves:
  truths:
    - "GET /api/blogger/settings returns channel_bot_is_admin=false when the bot is no longer admin of the linked channel, and true otherwise"
    - "A transient Telegram API error/timeout during the live check resolves to channel_bot_is_admin=true (fail-safe) and never 500s the settings endpoint"
    - "When no channel is linked (channel_chat_id is None), no live Telegram call is made and channel_bot_is_admin defaults to true"
    - "Settings shows a distinct warning banner (separate from #compliance-banner) whenever channel_bot_is_admin is false, toggled on every settings load"
  artifacts:
    - "channel_bot_is_admin field on SettingsOut (app/api/schemas.py)"
    - "Fail-safe live-check wiring in GET /api/blogger/settings (app/api/blogger.py)"
    - "Backend tests for the new field + fail-safe behavior (tests/test_settings_and_gate.py)"
    - "#channel-admin-banner element in #settings-section (frontend/index.html) + toggle in loadSettings (frontend/app.js)"
  key_links:
    - "GET /settings route -> channel_service.is_still_admin(bot, chat_id) -> SettingsOut.channel_bot_is_admin -> loadSettings() banner toggle"
---

<objective>
Surface a live bot-admin-status warning in the blogger Settings screen. Once a channel is
linked/published, Settings currently never re-checks whether the bot is still admin there — it
reads cached title/photo forever. This plan adds a live `is_still_admin()` check to the GET
/settings path and a distinct warn-only banner in the frontend.

Purpose: warn the blogger the moment the bot loses admin rights on their channel (which silently
breaks access grant/revoke) so they can restore it. Warn-only — no disconnect/relink/unlink flow.

Output: `channel_bot_is_admin` boolean on SettingsOut computed live (fail-safe to true on any
Telegram API error/timeout), plus a new `#channel-admin-banner` in Settings toggled on every load.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.planning/quick/260715-lgf-add-a-live-bot-admin-status-warning-bann/260715-lgf-CONTEXT.md

@app/services/channel_service.py
@app/api/blogger.py
@app/api/schemas.py
@app/services/blogger_service.py
@tests/test_settings_and_gate.py
@tests/conftest.py
@frontend/index.html
@frontend/app.js

Key facts from the read-in code:
- `channel_service.is_still_admin(bot, chat_id)` is an existing async helper that returns
  True if the bot is ChatMemberAdministrator/ChatMemberOwner. It does NOT catch exceptions —
  a Telegram API failure propagates.
- GET /settings currently does `return SettingsOut(**blogger_service.get_settings(blogger))`.
  `get_settings()` is a SYNC dict-builder with no access to `bot`; it must stay that way.
  PATCH /price and PATCH /compliance ALSO return `SettingsOut(**blogger_service.get_settings(...))`
  — so the new field MUST have a schema default so those two routes keep working unchanged.
- `app/api/blogger.py` already imports `from app.bot.bot import bot`. Add
  `channel_service` to the existing `from app.services import ...` import.
- The route call site to mock in tests is `channel_service.is_still_admin` as accessed through
  `app.services.channel_service` (attribute is resolved at call time). `blogger.channel_chat_id`
  is NOT set by publish() — it is set by fetch_and_cache_channel(); tests must seed it directly.
- conftest.py has a `mock_bot_admin` fixture that patches `bot.get_chat_member`, but this plan's
  tests mock `is_still_admin` directly per the task constraints.
- Frontend: `loadSettings()` (app.js ~804) resolves `.then(data => …)` on EVERY fetch and toggles
  `complianceBanner` there unconditionally — the new banner follows the exact same pattern and must
  NOT be gated by the `if (!lastSettings)` caching guard (that guard only covers the price/about/link
  text placeholders and the catch-fallback).
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Add channel_bot_is_admin to SettingsOut + fail-safe live check in GET /settings</name>
  <files>app/api/schemas.py, app/api/blogger.py</files>
  <behavior>
    - GET /settings with a linked channel where the bot IS admin → channel_bot_is_admin true
    - GET /settings with a linked channel where the bot is NOT admin → channel_bot_is_admin false
    - is_still_admin raises (Telegram API error/timeout) → channel_bot_is_admin true (fail-safe), 200 not 500
    - blogger.channel_chat_id is None → no Telegram call made, channel_bot_is_admin true
    - PATCH /price and PATCH /compliance still return a valid SettingsOut (field defaults to true there)
  </behavior>
  <action>
    In app/api/schemas.py, add `channel_bot_is_admin: bool = True` to the `SettingsOut` model
    (place it after `channel_chat_id`). It MUST carry the `= True` default so PATCH /price and
    PATCH /compliance — which build SettingsOut from `blogger_service.get_settings()` (a dict that
    does NOT include this key) — keep returning a valid response without change. Extend the model
    docstring to note the field is the live Settings-only bot-admin re-check, fail-safe to true.

    In app/api/blogger.py: add `channel_service` to the existing
    `from app.services import blogger_service, dashboard_service` import, and add `import asyncio`.
    Add a module-level async helper `_live_bot_is_admin(chat_id: int) -> bool` that wraps the live
    check with both a timeout and a blanket fail-safe: await `channel_service.is_still_admin(bot, chat_id)`
    inside `asyncio.wait_for(..., timeout=3.0)`, and wrap the whole thing in `try/except Exception`
    returning True on ANY exception (including asyncio.TimeoutError). Per the locked CONTEXT decision a
    transient Telegram hiccup must NEVER raise a false warning nor 500 the settings endpoint — resolve
    to "still admin = true".

    Rewrite the body of `get_settings` (the GET route handler, not the service function) to build the
    payload dict from `blogger_service.get_settings(blogger)`, then set
    `payload["channel_bot_is_admin"] = await _live_bot_is_admin(blogger.channel_chat_id)` ONLY when
    `blogger.channel_chat_id is not None` (skip the Telegram round-trip entirely — leaving the schema
    default True — when no channel is linked, since there is nothing to warn about), then
    `return SettingsOut(**payload)`. Do NOT touch the PATCH /price or PATCH /compliance handlers, and
    do NOT add the live check to the dashboard route (CONTEXT: Settings screen only).
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && source .venv/bin/activate && python -c "from app.api.schemas import SettingsOut; assert 'channel_bot_is_admin' in SettingsOut.model_fields; assert SettingsOut.model_fields['channel_bot_is_admin'].default is True" && python -c "import ast,sys; ast.parse(open('app/api/blogger.py').read())"</automated>
  </verify>
  <done>SettingsOut has channel_bot_is_admin defaulting to True; GET /settings computes it live via a fail-safe _live_bot_is_admin wrapper (timeout + except→True), only when a channel is linked; PATCH routes untouched and dashboard route untouched.</done>
</task>

<task type="auto">
  <name>Task 2: Backend tests for channel_bot_is_admin field and fail-safe behavior</name>
  <files>tests/test_settings_and_gate.py</files>
  <action>
    Add three async tests to tests/test_settings_and_gate.py exercising the new field on GET
    /settings. For each, establish the blogger row (GET /api/blogger/channels with valid init_data),
    then seed `blogger.channel_chat_id` directly via `async_session_maker()` (publish() does NOT set
    channel_chat_id — mirror the direct-seed pattern already used in Test B). Mock the live helper by
    monkeypatching `app.services.channel_service.is_still_admin` (an AsyncMock), since the route
    resolves that attribute at call time:

    - test_settings_reports_bot_admin_true_when_still_admin: is_still_admin AsyncMock returns True →
      GET /settings 200 and json()["channel_bot_is_admin"] is True.
    - test_settings_reports_bot_admin_false_when_not_admin: is_still_admin AsyncMock returns False →
      GET /settings 200 and channel_bot_is_admin is False.
    - test_settings_bot_admin_failsafe_true_on_api_error: is_still_admin AsyncMock with
      side_effect=Exception("telegram down") (or asyncio.TimeoutError) → GET /settings returns 200
      (NOT 500) and channel_bot_is_admin is True (fail-safe per locked decision).

    Add a fourth test test_settings_no_channel_skips_admin_check: a blogger with channel_chat_id
    still None → GET /settings 200, channel_bot_is_admin is True, and the is_still_admin mock was
    never awaited (assert mock.await_count == 0 / assert_not_awaited). Use `monkeypatch` and
    `unittest.mock.AsyncMock` (AsyncMock is already imported in conftest; import it locally in the
    test module). Do not weaken or alter the existing five tests in this file.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && source .venv/bin/activate && python -m pytest tests/test_settings_and_gate.py -q</automated>
  </verify>
  <done>Four new tests pass covering true, false, fail-safe-on-exception, and no-channel-skip; all pre-existing settings tests still pass.</done>
</task>

<task type="auto">
  <name>Task 3: Add distinct #channel-admin-banner to Settings and toggle it on every load</name>
  <files>frontend/index.html, frontend/app.js</files>
  <action>
    In frontend/index.html #settings-section, add a new banner element directly after the existing
    `#compliance-banner` div (line ~129) and before the `#settings-channel-card`. Give it a DISTINCT
    id `channel-admin-banner` and reuse the existing `compliance-banner` CSS class for visual
    consistency (card-style warning, non-alarmist tone matching the existing banner) plus an extra
    modifier class `channel-admin-banner` for future styling hooks. Start it `hidden`. Copy (non-alarmist):
    label "Бот больше не администратор канала" and body "Доступ подписчикам не выдаётся и не отзывается.
    Верните боту права администратора канала, чтобы восстановить работу." It is a plain informational
    div (no role="button"/tabindex — unlike compliance-banner it is not tappable/actionable).

    In frontend/app.js: declare `var channelAdminBanner = document.getElementById("channel-admin-banner");`
    alongside the other settings element refs (~line 140, next to complianceBanner). In `loadSettings()`,
    inside the existing `.then(function (data) { … })` resolution block (right after the
    complianceBanner toggle at ~line 825), add:
    `channelAdminBanner.classList.toggle("hidden", data.channel_bot_is_admin !== false);`
    This shows the banner ONLY when the field is explicitly false and hides it otherwise (true/undefined).
    It lives in the `.then` block so it runs on EVERY settings fetch resolution — it MUST NOT be placed
    behind the `if (!lastSettings)` caching guard (that guard only covers the price/about/link text
    placeholders and the catch-fallback). Do not touch the `.catch` block. Guard against a null ref the
    same way sibling code does (e.g. `if (channelAdminBanner) channelAdminBanner.classList.toggle(...)`)
    if that matches the surrounding style.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && node --check frontend/app.js && grep -q 'id="channel-admin-banner"' frontend/index.html && grep -q 'channelAdminBanner.classList.toggle' frontend/app.js</automated>
  </verify>
  <done>A distinct #channel-admin-banner exists in #settings-section with the non-alarmist copy; loadSettings toggles it on every fetch resolution based on channel_bot_is_admin === false, outside the lastSettings guard; node --check passes.</done>
</task>

<task type="auto">
  <name>Task 4: Full regression run</name>
  <files>tests/</files>
  <action>
    Run the full backend suite and the JS syntax check to confirm no regressions across the whole
    project (not just the settings tests touched here). Restart of the dev uvicorn is not needed for
    this automated gate, but note per STATE.md that any live/manual verification requires a uvicorn
    restart to pick up the backend change (no --reload).
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && source .venv/bin/activate && python -m pytest -q && node --check frontend/app.js</automated>
  </verify>
  <done>Full pytest suite green and node --check frontend/app.js passes.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <what-built>A live bot-admin-status warning banner in the blogger Settings screen. GET /settings now
  calls channel_service.is_still_admin(bot, channel_chat_id) live (fail-safe to "still admin" on any
  Telegram error/timeout) and returns channel_bot_is_admin; the frontend shows a distinct
  #channel-admin-banner whenever that field is false, re-evaluated on every Settings open.</what-built>
  <how-to-verify>
    Prereq: restart the local uvicorn (backend Python change — no --reload), re-run
    `cloudflared tunnel --url http://localhost:8000`, and re-register the webhook per README step 7
    (the tunnel URL will have changed). Use the throwaway test bot/channel the blogger is already
    linked to.

    1. In Telegram, REMOVE the bot as admin from the connected test channel. Reopen the Mini App
       Settings screen → the new banner "Бот больше не администратор канала" MUST appear.
    2. RE-ADD the bot as admin of the channel. Reopen Settings → the banner MUST disappear.
    3. Put the blogger in a non-compliant state too (so the existing "Приём оплат не подключён"
       compliance banner is showing) AND with the bot removed as admin → BOTH banners must show
       stacked at the top of Settings without visual collision/overlap.
  </how-to-verify>
  <resume-signal>Type "approved" or describe issues (which step failed and what you saw)</resume-signal>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| GET /settings → Telegram Bot API | An authenticated, ownership-checked blogger request triggers an outbound `get_chat_member` call whose latency/failure is outside our control. |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-lgf-01 | Denial of Service | GET /settings live is_still_admin call | medium | mitigate | Wrap the call in asyncio.wait_for(timeout=3.0) + blanket try/except→True so a hung/slow Telegram API can never stall or 500 the settings endpoint (fail-safe per locked CONTEXT decision). |
| T-lgf-02 | Information Disclosure | channel_bot_is_admin boolean | low | accept | Boolean is scoped to the ownership-checked blogger's own linked channel (_resolve_owned_blogger runs first); no channel identity or token leaks. |
| T-lgf-03 | Spoofing | false-warning from transient error | low | mitigate | Fail-safe to true on any exception/timeout means a network hiccup never fabricates a "bot removed" alarm the blogger would act on. |
</threat_model>

<verification>
- `python -c` schema assertion confirms channel_bot_is_admin default True (Task 1).
- `tests/test_settings_and_gate.py` covers true / false / fail-safe-on-exception / no-channel-skip (Task 2).
- Full `pytest -q` green + `node --check frontend/app.js` (Task 4).
- Human-verify: remove-admin → banner shows, re-add → banner hides, both banners coexist (Task 5).
</verification>

<success_criteria>
- GET /api/blogger/settings returns channel_bot_is_admin, computed live only when a channel is linked, fail-safe to true on Telegram error/timeout, never 500.
- PATCH /price and PATCH /compliance remain unchanged and still return a valid SettingsOut.
- Settings shows a distinct #channel-admin-banner (separate id/class/copy from #compliance-banner) toggled on every load, outside the lastSettings caching guard.
- Full test suite green; node --check passes; human-verify checkpoint approved.
</success_criteria>

<output>
Create `.planning/quick/260715-lgf-add-a-live-bot-admin-status-warning-bann/260715-lgf-SUMMARY.md` when done
</output>
