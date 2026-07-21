---
quick_id: 260721-vam
slug: start-command-banner-photo
type: quick
autonomous: true
baseline_tests: 183
build_marker_change: false   # bot-side Python only — no frontend cache-busting concept applies
wave: 1
files_modified:
  - app/bot/handlers.py
  - app/assets/start_banner.jpg   # binary asset, already on disk, git add in commit
  - tests/test_start_command.py
must_haves:
  truths:
    - "/start reply arrives as a photo (branded banner) with the welcome text as its caption, not a plain text message"
    - "The same inline 'Открыть' WebApp button keyboard is attached, exactly as before"
    - "_WELCOME_TEXT content is byte-for-byte unchanged"
  artifacts:
    - app/assets/start_banner.jpg (tracked in git)
    - app/bot/handlers.py (on_start sends answer_photo)
    - tests/test_start_command.py (asserts answer_photo call shape)
  key_links:
    - "banner path resolves relative to __file__ (works in Railway container, not a hardcoded absolute path)"
    - "BufferedInputFile is the established local-file-to-Telegram convention (mirrors billing_service.py)"
---

# Quick Task 260721-vam: /start reply as branded banner photo + caption

## Context

Today's session set the bot's Telegram **profile** photo/description/name via one-off Bot API
calls (`setMyProfilePhoto`/`setMyDescription`/`setMyName`) — that work is done and is NOT code.
This task is the remaining **code** change: the `/start` command's own reply message should lead
with a branded image (like the Tribute reference bot the user compared against), sending the banner
as a photo with the welcome text as its caption, instead of a text-only message.

The branded banner (640×640, blue gradient, shield + "Portal" wordmark + "Подписки на
Telegram-каналы" tagline) has already been created and placed at `app/assets/start_banner.jpg`
(41 KB, currently **untracked** — this task `git add`s it). Confirmed NOT gitignored
(`git check-ignore` returns nothing; no `.gitignore` rule excludes `.jpg` or `app/assets/`).

### Re-verified against the live files this session (executor should re-confirm line numbers before editing — several quick tasks landed today and lines may shift again)

**`app/bot/handlers.py`:**
- Lines **62–67** — the `_WELCOME_TEXT` constant (do NOT change its content):
  ```
  _WELCOME_TEXT = (
      "Добро пожаловать! \U0001f44b\n\n"
      "Этот бот — доступ к закрытым Telegram-каналам по подписке: оплата, "
      "доступ и продление в одном месте.\n\n"
      "Нажмите «Открыть», чтобы продолжить."
  )
  ```
- Lines **70–83** — the `on_start` handler. The current send call is line **83**:
  `await message.answer(_WELCOME_TEXT, reply_markup=keyboard)`. The `keyboard` above it
  (lines 72–82) builds the inline "Открыть" `WebAppInfo` button only when
  `settings.public_base_url` is set, else `keyboard = None`.
- Line **16**: `from aiogram.filters import CommandStart`. Lines **26–33**: the `aiogram.types`
  import tuple (`CallbackQuery, ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup,
  Message, WebAppInfo`) — `BufferedInputFile` must be added here. There is currently **no**
  `from pathlib import Path` import in this file — it must be added.

**Caption length check (DONE — do not re-derive, but a defensive assert is included in Task 2):**
`len(_WELCOME_TEXT)` = **159 characters**, comfortably under Telegram's **1024**-char photo-caption
limit (regular text messages allow 4096). Fits with wide margin.

**Established conventions to mirror (do NOT invent new patterns):**
- **Local-file → Telegram:** `app/services/billing_service.py` line **34**
  `from aiogram.types import BufferedInputFile`, line **368**
  `media = BufferedInputFile(file_bytes, filename=f"commission_receipt.{extension}")`. Mirror this:
  `BufferedInputFile(banner_bytes, filename="start_banner.jpg")`.
- **Robust path resolution:** `app/main.py` line **161**
  `FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"`. `handlers.py` lives at
  `app/bot/handlers.py`, so `Path(__file__).resolve().parent.parent` = the `app/` dir. The banner
  is therefore `Path(__file__).resolve().parent.parent / "assets" / "start_banner.jpg"`. Do NOT
  hardcode an absolute path (would break in the Railway container).
- **Test style:** `tests/test_start_command.py` (2 tests) calls `handlers.on_start(message)`
  directly with an `AsyncMock()` message double and asserts `message.answer.assert_awaited_once()`
  plus inspects `call_args` for the text and the `reply_markup` keyboard. Update these to assert the
  new `answer_photo` shape (AsyncMock auto-provides `message.answer_photo` as an awaitable mock).

<files_to_read>
- app/bot/handlers.py (lines 1–85: import block 10–48, `_WELCOME_TEXT` 62–67, `on_start` 70–83)
- app/services/billing_service.py (line 34 import, line ~368 `BufferedInputFile(...)` usage — the exact convention to mirror)
- app/main.py (line 161 — the `Path(__file__).resolve().parent.parent` path-resolution precedent)
- tests/test_start_command.py (both existing tests — update in place, keep the direct-call AsyncMock style)
- .planning/STATE.md (skim recent quick-task entries for the commit/SUMMARY/STATE end convention and the always-run-tests + always-deploy-and-confirm-logs conventions)
</files_to_read>

## Tasks

<tasks>

<task type="auto">
  <name>Task 1: Send the start banner as a photo with the welcome caption</name>
  <files>app/bot/handlers.py</files>
  <action>
1. Add `from pathlib import Path` to the top import block (e.g. next to `from datetime import datetime, timezone` at line 10) if not already present.
2. Add `BufferedInputFile` to the `from aiogram.types import (...)` tuple (lines 26–33), keeping it alphabetically placed with the others.
3. Add a module-level constant near `_WELCOME_TEXT` (~line 68): `_START_BANNER_PATH = Path(__file__).resolve().parent.parent / "assets" / "start_banner.jpg"`. Do NOT hardcode an absolute path.
4. In `on_start`, keep the `keyboard` build logic (lines 72–82) exactly as-is. Replace the final send (line 83) so it reads the banner bytes and sends a photo with the welcome text as caption: read bytes via `_START_BANNER_PATH.read_bytes()`, wrap in `BufferedInputFile(banner_bytes, filename="start_banner.jpg")` (mirroring billing_service.py line 368), and call `await message.answer_photo(photo=<that BufferedInputFile>, caption=_WELCOME_TEXT, reply_markup=keyboard)`. Do NOT keep the old `message.answer(...)` call.
5. Do NOT change `_WELCOME_TEXT`'s content. Do NOT change the keyboard construction. This is delivery-mechanism-only (photo+caption instead of plain text).
  </action>
  <verify>
    <automated>PYTHONPATH=. .venv/bin/python -c "import ast,sys; src=open('app/bot/handlers.py').read(); assert 'answer_photo' in src and 'BufferedInputFile' in src and '_START_BANNER_PATH' in src, 'edit missing'; assert 'message.answer(_WELCOME_TEXT' not in src, 'old plain-text answer still present'; assert ast.parse(src), 'syntax'; print('handler ok')"</automated>
    <automated>PYTHONPATH=. .venv/bin/python -c "from pathlib import Path; from app.bot import handlers as h; p=h._START_BANNER_PATH; assert p.exists() and p.stat().st_size>0, f'banner not resolvable at {p}'; print('banner path ok:', p)"</automated>
  </verify>
  <done>on_start reads app/assets/start_banner.jpg via a __file__-relative path and sends it with message.answer_photo(caption=_WELCOME_TEXT, reply_markup=keyboard); the old plain-text message.answer is gone; _WELCOME_TEXT content unchanged; module imports cleanly.</done>
</task>

<task type="auto">
  <name>Task 2: Update the /start handler tests to assert the photo+caption call shape</name>
  <files>tests/test_start_command.py</files>
  <action>
Update BOTH existing tests to assert the new call shape, keeping the direct-call `AsyncMock()` style (do NOT rewrite into a new testing framework):
- Replace `message.answer.assert_awaited_once()` with `message.answer_photo.assert_awaited_once()` and assert `message.answer` was NOT awaited (`message.answer.assert_not_awaited()`).
- Inspect `message.answer_photo.call_args`: assert `kwargs["caption"] == handlers._WELCOME_TEXT` (import the constant / reference `handlers._WELCOME_TEXT`); assert `caption` length <= 1024 (defensive Telegram-limit guard); assert the `photo` argument is an `aiogram.types.BufferedInputFile` instance.
- In the button test: keep asserting `reply_markup` is an `InlineKeyboardMarkup` whose first button has a non-None `web_app` with `url == "https://example.com"` and `button.url is None` — now read `reply_markup` from `answer_photo`'s kwargs.
- In the no-button test: assert `answer_photo` was awaited once with `reply_markup is None`.
Add `from aiogram.types import BufferedInputFile` to the test imports (alongside the existing `InlineKeyboardMarkup` import).
  </action>
  <verify>
    <automated>PYTHONPATH=. .venv/bin/pytest tests/test_start_command.py -q</automated>
  </verify>
  <done>Both tests pass and assert answer_photo (not answer) is called with caption=_WELCOME_TEXT (<=1024 chars), a BufferedInputFile photo, and the correct keyboard/None reply_markup.</done>
</task>

</tasks>

## Verification (before commit)

1. `PYTHONPATH=. .venv/bin/pytest -q` — expect the baseline **183 passed** with zero failures
   (test count stays 183; the two start-command tests are updated in place, not added — re-measure
   the baseline first if anything else landed since plan time, do NOT assume the stale count).
2. Confirm the banner asset is staged: `git add app/assets/start_banner.jpg` then
   `git status --short app/assets/start_banner.jpg` shows it as added (`A`).

## Deploy & confirm

3. `railway up --service web` (pure backend Python change — no frontend build marker to bump, no
   curl marker check applies).
4. `railway logs` — confirm the new deploy started cleanly with NO crash from the banner file read
   (watch specifically for a `FileNotFoundError` / path error on `app/assets/start_banner.jpg` in
   the container's filesystem layout — the __file__-relative path should resolve, but verify the
   process comes up healthy and the bot is serving).
5. (Optional manual) Send `/start` to the bot in Telegram and confirm the branded banner arrives
   as a photo with the welcome caption and the "Открыть" button attached.

## Success criteria

- `on_start` sends the banner via `message.answer_photo(caption=_WELCOME_TEXT, reply_markup=keyboard)`;
  the old plain-text `message.answer` is removed.
- `_WELCOME_TEXT` content unchanged; same inline "Открыть" WebApp keyboard attached the same way.
- Banner path resolves via `Path(__file__).resolve().parent.parent / "assets" / "start_banner.jpg"`
  (no hardcoded absolute path).
- `app/assets/start_banner.jpg` is tracked in git and included in the commit.
- Full suite green (`PYTHONPATH=. .venv/bin/pytest -q` = 183, zero failures).
- Deployed via `railway up --service web`; `railway logs` confirm a clean start (no banner-read crash).

## Commit & docs

- Commit `app/bot/handlers.py`, `tests/test_start_command.py`, and `app/assets/start_banner.jpg`
  together (standard quick-task atomic commit).
- Create `.planning/quick/260721-vam-start-command-banner-photo/260721-vam-SUMMARY.md` (standard
  quick-task SUMMARY: what changed per file with final line numbers, the caption-length confirmation,
  the deploy/logs confirmation).
- Update `.planning/STATE.md` per this project's quick-task end convention (append the 260721-vam
  entry alongside today's other quick tasks).

<output>
Create `.planning/quick/260721-vam-start-command-banner-photo/260721-vam-SUMMARY.md` when done.
</output>
