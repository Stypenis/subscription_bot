---
phase: quick-260716-rgz
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/api/blogger.py
  - tests/test_settings_and_gate.py
autonomous: true
requirements: [QUICK-260716-rgz]

must_haves:
  truths:
    - "When the bot is fully removed/kicked from the linked channel, GET /api/blogger/settings returns channel_bot_is_admin=false (the warning banner shows), because Telegram authoritatively reports the bot cannot resolve its own membership in that chat"
    - "A genuinely transient/ambiguous failure (asyncio.TimeoutError from wait_for, network error, Telegram 5xx, flood/RetryAfter) still resolves to channel_bot_is_admin=true (fail-safe, no false alarm) and never 500s the settings endpoint"
    - "channel_service.is_still_admin keeps its (bot, chat_id) -> bool signature and behavior unchanged; the transient-vs-definitive distinction lives entirely in the _live_bot_is_admin wrapper"
  artifacts:
    - "Exception-type-based branching in _live_bot_is_admin (app/api/blogger.py) distinguishing definitive 'bot not in chat' errors from transient ones"
    - "Backend tests for definitive-removal (-> false) and transient-error/timeout (-> true) paths (tests/test_settings_and_gate.py)"
  key_links:
    - "get_chat_member raises TelegramForbiddenError/TelegramNotFound/TelegramBadRequest -> _live_bot_is_admin returns False -> SettingsOut.channel_bot_is_admin=false -> loadSettings() shows #channel-admin-banner"
---

<objective>
Fix the fail-safe in `_live_bot_is_admin` (app/api/blogger.py, added in Quick Task 260715-lgf)
so it stops swallowing the one case the banner exists for. Today the wrapper catches EVERYTHING
with `except Exception: return True`. That conflates two different situations:

(a) transient/ambiguous failure (wait_for's own timeout, network blip, Telegram 5xx, flood) —
    fail-safe-to-true is correct, avoids a false "bot removed" alarm; and
(b) Telegram authoritatively reporting the bot is no longer in the chat at all (fully
    removed/kicked, not merely demoted). Confirmed live: when the bot was fully removed from the
    test channel, `bot.get_chat_member(...)` raised an aiogram Telegram*Error, the blanket except
    caught it, fail-safed to True, and the `#channel-admin-banner` never appeared even though the
    bot was permanently gone.

Fix: in case (b) return False (banner shows); keep the True fail-safe only for case (a).

Purpose: make the warn-only banner from 260715-lgf actually fire on the exact condition it was
built for — a bot permanently removed from the channel — while preserving the deliberate
no-false-alarm behavior on transient errors.

Output: type-based exception branching in `_live_bot_is_admin`, plus backend tests proving the
definitive-removal path returns False and the transient/timeout path still returns True. No
change to `is_still_admin`'s signature/return type. No frontend changes (the banner toggle in
loadSettings is already correct and unconditional).
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@.planning/quick/260715-lgf-add-a-live-bot-admin-status-warning-bann/260715-lgf-SUMMARY.md

@app/api/blogger.py
@app/services/channel_service.py
@tests/test_settings_and_gate.py
@tests/conftest.py
</context>

<verified_findings>
Verified directly against the installed aiogram 3.x in `.venv/` and this repo's own tests — the
plan's exception matching is based on these facts, not assumptions:

- **aiogram exception hierarchy** (`.venv/.../aiogram/exceptions.py`): `TelegramBadRequest`,
  `TelegramNotFound`, `TelegramForbiddenError`, `TelegramServerError`, `TelegramNetworkError`,
  `TelegramRetryAfter` all subclass `TelegramAPIError` DIRECTLY. `TelegramNotFound` is NOT a
  subclass of `TelegramBadRequest`, and `TelegramForbiddenError` is NOT a subclass of either —
  so all three definitive types must be listed explicitly in one `except (...)` tuple.
- **aiogram status->exception mapping** (`.venv/.../aiogram/client/session/base.py` lines
  120-135): HTTP 400 -> `TelegramBadRequest`; 404 -> `TelegramNotFound`; 403 ->
  `TelegramForbiddenError`; 5xx -> `TelegramServerError`. `TelegramForbiddenError`'s own docstring:
  "Exception raised when bot is kicked from chat or etc."
- **Why match on TYPE, not message substring:** The exact HTTP status Telegram returns when the
  bot is fully removed from a *channel* (400 "member list is inaccessible" / 400 "user not found"
  vs 403 "bot is not a member of the channel chat" vs 404) is NOT verifiable offline and is not
  pinned down by any existing test. Matching a message substring risks a match string that never
  fires (explicitly warned against in the task brief). Instead match the exception TYPE SET
  `{TelegramForbiddenError, TelegramNotFound, TelegramBadRequest}`, which covers all three
  possible statuses. For `is_still_admin`'s single well-formed call
  `get_chat_member(chat_id=<valid int>, user_id=bot.id)`, a 400/403/404 is deterministic (not
  transient) and can only mean Telegram cannot resolve the bot's membership in that chat = the bot
  is definitively not admin. So the whole type set safely maps to "not admin -> False".
- **Transient set stays fail-safe->True:** `asyncio.TimeoutError` (raised by the wrapper's own
  `asyncio.wait_for`, NOT an aiogram type), `TelegramServerError` (5xx), `TelegramNetworkError`,
  `TelegramRetryAfter`, and any unexpected error fall through to the existing generic
  `except Exception: return True`.
- **Existing test construction pattern** (`tests/test_receipt_flow.py:83`,
  `tests/test_review_queue.py:408-414`): aiogram errors are built in tests as
  `TelegramBadRequest(method=object(), message="...")` — same `method=` / `message=` kwargs work
  for `TelegramForbiddenError` and `TelegramNotFound`.
- **Existing test seam** (`tests/test_settings_and_gate.py:258-281`): the fail-safe path is tested
  by monkeypatching `channel_service.is_still_admin` with an `AsyncMock(side_effect=...)` and
  asserting the `/api/blogger/settings` JSON `channel_bot_is_admin`. New tests reuse this exact seam.
- **Sole caller:** `is_still_admin` is called ONLY by `_live_bot_is_admin`
  (`grep` across `app/`), so putting the distinction in the wrapper leaves `is_still_admin`
  untouched and cannot affect any other code path.
</verified_findings>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Distinguish definitive bot-removal from transient errors in _live_bot_is_admin</name>
  <files>app/api/blogger.py, tests/test_settings_and_gate.py</files>
  <behavior>
    New backend tests in tests/test_settings_and_gate.py (mirror the existing
    test_settings_bot_admin_failsafe_true_on_api_error seam: seed a channel_chat_id, monkeypatch
    channel_service.is_still_admin with an AsyncMock(side_effect=<exception>), GET
    /api/blogger/settings, assert status 200 and the channel_bot_is_admin value):
    - is_still_admin raises TelegramForbiddenError(method=object(), message="Forbidden: bot is not a member of the channel chat") -> channel_bot_is_admin is False
    - is_still_admin raises TelegramBadRequest(method=object(), message="Bad Request: member list is inaccessible") -> channel_bot_is_admin is False
    - is_still_admin raises TelegramNotFound(method=object(), message="Not Found: chat not found") -> channel_bot_is_admin is False
    - is_still_admin raises asyncio.TimeoutError() (transient) -> channel_bot_is_admin is True (fail-safe preserved)
    - keep the existing generic-Exception->True test passing (transient/ambiguous fail-safe)
  </behavior>
  <action>
    In app/api/blogger.py, extend the existing aiogram.exceptions import (currently
    `from aiogram.exceptions import TelegramAPIError`) to also import TelegramBadRequest,
    TelegramForbiddenError, and TelegramNotFound.

    In `_live_bot_is_admin`, insert a NEW specific except clause BEFORE the existing
    `except Exception: return True`, catching the tuple (TelegramForbiddenError, TelegramNotFound,
    TelegramBadRequest) and returning False. Clause ordering is load-bearing: the specific tuple
    must precede the generic Exception handler or it never runs. Rationale (mirror in a short code
    comment): these three types are Telegram authoritatively reporting the bot cannot resolve its
    own membership in this chat (removed/kicked/not a member) — a definitive "not admin", so show
    the banner. The generic `except Exception: return True` stays as-is and now covers only the
    transient/ambiguous set — asyncio.wait_for's own TimeoutError, TelegramNetworkError,
    TelegramServerError (5xx), TelegramRetryAfter (flood), and anything unexpected — where
    fail-safe-to-still-admin avoids a false alarm. Update the function docstring to note the
    two-bucket behavior (definitive removal -> False; transient -> True). Match on exception TYPE,
    not on message text — the exact Telegram message/status for channel removal is not verifiable
    offline, and the type set covers all of HTTP 400/403/404 (see <verified_findings>). Do NOT
    change channel_service.is_still_admin (keep its bool signature/behavior) and do NOT touch any
    frontend file.

    In tests/test_settings_and_gate.py, add the tests described in <behavior>, importing
    TelegramForbiddenError, TelegramBadRequest, TelegramNotFound from aiogram.exceptions and
    constructing them with `method=object(), message="..."` (same pattern as
    tests/test_receipt_flow.py:83). Reuse the _seed_channel_chat_id helper and the AsyncMock
    side_effect seam already used by test_settings_bot_admin_failsafe_true_on_api_error.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot &amp;&amp; .venv/bin/python -m pytest tests/test_settings_and_gate.py -q</automated>
  </verify>
  <done>
    Definitive-removal errors (TelegramForbiddenError / TelegramBadRequest / TelegramNotFound
    raised by is_still_admin) make GET /api/blogger/settings return channel_bot_is_admin=false;
    transient asyncio.TimeoutError and the existing generic-Exception case still return
    channel_bot_is_admin=true with HTTP 200. channel_service.is_still_admin is unchanged. Full
    suite (`.venv/bin/python -m pytest -q`) stays green.
  </done>
</task>

</tasks>

<verification>
- `cd /Users/tema/Desktop/subscription_bot && .venv/bin/python -m pytest -q` — full suite green (was 100/100 per STATE.md), with the new definitive-removal + transient-timeout tests added.
- Manual/live (already covered by 260715-lgf's outstanding checkpoint, now expected to pass): remove the bot entirely from the test channel, restart uvicorn (backend change — no --reload), reopen Settings → `#channel-admin-banner` "Бот больше не администратор канала" now appears (previously did not).
</verification>

<success_criteria>
- `_live_bot_is_admin` returns False when `is_still_admin` raises TelegramForbiddenError,
  TelegramNotFound, or TelegramBadRequest, and True for asyncio.TimeoutError / generic errors.
- No change to `channel_service.is_still_admin` signature or return type.
- No frontend files modified.
- New tests assert both the definitive-removal (False) and transient (True) paths; full pytest
  suite passes.
</success_criteria>

<output>
Create `.planning/quick/260716-rgz-live-bot-is-admin-in-app-api-blogger-py-/260716-rgz-SUMMARY.md` when done.
</output>
