---
quick_id: 260721-vtz
slug: sync-start-caption-text
status: complete
one-liner: "Rewrote _WELCOME_TEXT (the /start photo caption) to a Portal-branded copy matching the live Telegram profile description's value prop and tone; no test edits needed since assertions reference the constant."
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified:
    - app/bot/handlers.py
decisions:
  - "Chose Option A (condensed description bullets + greeting + explicit «Открыть» CTA) over a shorter 3-line Option B, to stay closer to the live profile description's wording and avoid re-introducing the profile-vs-/start mismatch the user flagged."
metrics:
  duration: "~15 min"
  completed: "2026-07-21"
---

# Quick Task 260721-vtz: sync /start caption text with new Portal profile description Summary

## What changed

**`app/bot/handlers.py`** (lines 64-70) — `_WELCOME_TEXT`, the string sent as the `/start`
photo caption (`message.answer_photo(..., caption=_WELCOME_TEXT, ...)`), was rewritten from
the old generic greeting to a Portal-branded version matching the bot's live Telegram profile
`description` (set separately via `setMyDescription`): names "Portal", condenses its four value
bullets (payment goes direct via the blogger's link, access opens/closes automatically,
renewal reminders, subscribers/revenue/history in one place), and keeps the old text's explicit
"Нажмите «Открыть», чтобы продолжить." CTA line, which the profile description itself lacks.
New text is 409 chars (verified via direct `len()` call on the live constant), well under
Telegram's 1024-char photo-caption limit. Kept the existing tuple-of-string-literals style with
explicit `\n` and `\U0001f...` emoji escapes matching the file's existing convention.

`tests/test_start_command.py` was re-read (lines 31-33, 57-59) and confirmed both assertions
compare `caption == handlers._WELCOME_TEXT` (referencing the constant itself) plus a
`len(caption) <= 1024` bound — no hardcoded old-string assertion was present, so no test edit
was needed or made.

## Deviations from Plan

None — plan executed exactly as written.

## Verification

- `PYTHONPATH=. .venv/bin/pytest -q` baseline (before change): 189 passed.
- Live `len(handlers._WELCOME_TEXT)` after edit: 409 chars.
- `grep -n "Portal" app/bot/handlers.py` — confirms "Portal" present in `_WELCOME_TEXT`.
- `PYTHONPATH=. .venv/bin/pytest -q` after change: 189 passed — identical to baseline, no
  regressions, confirming `tests/test_start_command.py`'s constant-referencing assertions held
  without any test edit.
- `git status --short` after commit: only `app/bot/handlers.py` touched, no test-file edits.

## Deploy & confirm

Committed as `36384c7` (`fix(260721-vtz): sync /start caption with new Portal profile
description`), no build-marker bump (bot-side Python only, per plan). Deployed via
`railway up --service web`. `railway logs` after the deploy showed a clean `Starting Container`
-> `Application startup complete` -> `Uvicorn running on http://0.0.0.0:8080`, no tracebacks or
exceptions.

(Optional manual step from the plan — visually re-checking the live `/start` message in
Telegram — was not performed this session; the deploy-log clean-startup confirmation above is
the automated verification the task required.)

## Self-Check: PASSED

- `app/bot/handlers.py` exists and contains "Portal" (confirmed via `grep`).
- Commit `36384c7` exists in `git log`.
- Full test suite green at 189 passed both before and after, matching the plan's expected
  baseline count.
