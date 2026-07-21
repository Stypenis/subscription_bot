---
quick_id: 260721-vtz
slug: sync-start-caption-text
type: quick
date: 2026-07-21
autonomous: true
files_modified:
  - app/bot/handlers.py
  - tests/test_start_command.py
---

<objective>
Unify the `/start` photo caption with the bot's new Telegram profile `description`.

Today the profile `description` (set live via `setMyDescription`, 454 chars, confirmed
via `getMyDescription`) was rewritten to a richer Tribute-style copy naming "Portal" and
listing what the bot does. But `_WELCOME_TEXT` in `app/bot/handlers.py` — sent as the
`/start` photo caption (per quick task 260721-vam, `on_start` uses
`message.answer_photo(..., caption=_WELCOME_TEXT, ...)`) — is still the old short generic
greeting. The user saw the mismatch live and found it confusing: the pre-start "Что умеет
этот бот?" profile card shows the new detailed copy, the actual `/start` message shows old
different shorter text. Fix: bring `_WELCOME_TEXT` in line with the new description's
content and tone while keeping it readable as a chat greeting with a clear CTA.

Purpose: consistent branding between the profile card and the first in-chat message.
Output: updated `_WELCOME_TEXT`, updated tests, deployed to Railway.
</objective>

<context>
Re-verified current state (line numbers confirmed live, not assumed):

`app/bot/handlers.py` lines 64-69 — current `_WELCOME_TEXT`:
```
Добро пожаловать! 👋

Этот бот — доступ к закрытым Telegram-каналам по подписке: оплата, доступ и продление в одном месте.

Нажмите «Открыть», чтобы продолжить.
```

`app/bot/handlers.py` line 89 — `message.answer_photo(photo=banner, caption=_WELCOME_TEXT, reply_markup=keyboard)`.

`tests/test_start_command.py` lines 32 and 58 — both assert `caption == handlers._WELCOME_TEXT`
(reference the constant, NOT a hardcoded old string) and lines 33/59 assert `len(caption) <= 1024`.
Because the tests compare against the constant itself, they do NOT hardcode the old text and
will keep passing after the constant changes — no test edit is strictly required for them to
pass. Re-verify this during execution; only touch the test file if a hardcoded old-string
assertion is found on re-read.

Live profile `description` (source of truth for tone/content, 454 chars):
```
Portal берёт на себя оплату и вход в закрытый канал, пока вы его ведёте.

Он помогает:
💳 Принимать оплату подписки напрямую по вашей ссылке — деньги не проходят через бота
🔓 Открывать доступ к каналу сразу после оплаты и закрывать при отмене или просрочке
🔁 Напоминать подписчикам, когда пора продлить
📊 Показывать подписчиков, выручку и историю оплат в одном месте

Проверка чеков — вручную или автоматически. Оплата и доступ всегда под вашим контролем.
```
</context>

<tasks>

<task type="auto">
  <name>Task 1: Sync _WELCOME_TEXT with the new profile description</name>
  <files>app/bot/handlers.py, tests/test_start_command.py</files>
  <action>
Baseline first: run `PYTHONPATH=. .venv/bin/pytest -q` and confirm the live count
(expected 189 — verify, do not assume).

Re-read lines 64-69 of `app/bot/handlers.py` (numbers may shift) and replace the
`_WELCOME_TEXT` string literal with the CHOSEN text below (409 chars, verified under the
1024 caption limit). Keep the same Python tuple-of-string-literals assignment style already
in the file (concatenated `"..."` lines with explicit `\n`), and keep emoji as `\U0001f...`
escapes matching the existing `\U0001f44b` convention for the 👋.

CHOSEN text (Option A — greeting + condensed description bullets + CTA; wording kept close
to the live profile description per the "pick the option closer to the existing description"
instruction):

    Добро пожаловать в Portal! 👋

    Portal берёт на себя оплату и вход в закрытый канал, пока вы его ведёте:
    💳 оплата подписки идёт напрямую по вашей ссылке — деньги не проходят через бота
    🔓 доступ к каналу открывается сразу после оплаты и закрывается при отмене или просрочке
    🔁 подписчикам приходят напоминания о продлении
    📊 подписчики, выручка и история оплат — в одном месте

    Нажмите «Открыть», чтобы продолжить.

Rationale / judgment call (per plan instructions, note both options):
- Option A (CHOSEN): condenses the description's 4 bullets into a greeting, names "Portal",
  preserves the core value prop (bot takes over payment + access to a closed channel, money
  does not pass through the bot), and keeps the old text's explicit "Нажмите «Открыть»" CTA
  which the profile description lacks (the profile has its own separate UI Start button).
- Option B (NOT chosen): a shorter 3-line greeting with no bullets. Rejected because it
  would re-introduce the same "profile card is detailed, /start is generic" mismatch the
  user complained about. Option A is closer to the existing description's wording, which the
  instruction says to prefer when unsure.

Do NOT copy the profile description verbatim — it opens as a feature statement, not a
greeting; the caption keeps a "Добро пожаловать" opener and the CTA line.

Then re-read `tests/test_start_command.py` lines ~32 and ~58. They assert
`caption == handlers._WELCOME_TEXT` and `len(caption) <= 1024`. Since they reference the
constant, no change is needed and the `<= 1024` bound still holds (409 chars). Only if a
hardcoded old-string assertion is actually present on re-read, update it to match the new
text. Do not add unnecessary edits.
  </action>
  <verify>
    <automated>PYTHONPATH=. .venv/bin/pytest -q tests/test_start_command.py</automated>
  </verify>
  <done>
`_WELCOME_TEXT` contains the new Portal copy (names "Portal", includes payment/access value
prop, ends with the «Открыть» CTA); `len(_WELCOME_TEXT) <= 1024` (409 chars);
`tests/test_start_command.py` passes; full suite `PYTHONPATH=. .venv/bin/pytest -q` still
green at the re-verified baseline count.
  </done>
</task>

</tasks>

<verification>
- `PYTHONPATH=. .venv/bin/pytest -q` passes at the re-verified baseline (expected 189) both
  before and after the change.
- `grep -n "Portal" app/bot/handlers.py` shows the name present in `_WELCOME_TEXT`.
- No build-marker bump (bot-side Python, not frontend).
</verification>

<success_criteria>
- `/start` caption text is consistent in content and tone with the live profile description
  (names Portal, same core value prop, no contradictions/omissions), while remaining a
  readable chat greeting with an explicit «Открыть» CTA.
- Caption stays within Telegram's 1024-char photo-caption limit.
- Full test suite green.
- Deployed via `railway up --service web`; `railway logs` shows a clean startup with no
  tracebacks.
</success_criteria>

<deployment>
1. `railway up --service web`
2. `railway logs` — confirm clean startup (no exceptions), bot polling/webhook up.
3. Optionally re-check the live `/start` message in Telegram to confirm the new caption renders.
</deployment>

<output>
Standard quick-task conventions: atomic commit, write SUMMARY.md in this directory, update
STATE.md. Commit message e.g. `fix(bot): sync /start caption with new Portal profile description`.
</output>
