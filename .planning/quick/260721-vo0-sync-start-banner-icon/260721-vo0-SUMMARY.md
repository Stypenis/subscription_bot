---
quick_id: 260721-vo0
slug: sync-start-banner-icon
status: complete
one-liner: "Committed the already-replaced app/assets/start_banner.jpg (updated badge icon glyph, shield -> rounded-square-with-keyhole) to match the bot's just-updated Telegram profile photo, then deployed — no code changes."
tech-stack:
  added: []
  patterns: []
key-files:
  created: []
  modified: []
  tracked:
    - app/assets/start_banner.jpg
decisions: []
metrics:
  duration: "~10 min"
  completed: "2026-07-21"
---

# Quick Task 260721-vo0: sync /start banner badge icon with updated profile photo Summary

## What changed

**`app/assets/start_banner.jpg`** — pure binary asset swap, no code touched. The file was already
replaced on disk before this task started (orchestrator-level designer asset swap): same 640x640
blue-gradient design, same "Portal" wordmark and "Подписки на Telegram-каналы" tagline, only the
badge icon glyph changed from a shield-with-keyhole to a rounded-square-with-keyhole — matching the
bot's Telegram profile photo, which was updated separately this session via a one-off
`setMyProfilePhoto` Bot API call (not a code change).

`app/bot/handlers.py` was read (lines 71 `_START_BANNER_PATH` and 87 `.read_bytes()`) and confirmed
unchanged — it already loads the banner by path, so replacing the file's bytes was sufficient. No
Python/frontend source was touched. `tests/test_start_command.py` was not touched either (it only
asserts the shape of the `/start` send — a photo sent, correct caption, correct keyboard — never
pixel content).

## Deviations from Plan

None — plan executed exactly as written.

## Verification

- `git diff --stat app/assets/start_banner.jpg` before commit: `41364 -> 41117 bytes` (matches the
  plan's already-verified fact).
- `PYTHONPATH=. .venv/bin/pytest -q` baseline (before commit): 189 passed, 0 failed.
- `git add app/assets/start_banner.jpg` + commit `88ffe09` (`chore(assets): update /start banner
  badge icon to match new profile photo`) — asset committed alone, no other files swept in.
- `git status --short app/assets/start_banner.jpg` after commit: empty (clean).
- `PYTHONPATH=. .venv/bin/pytest -q` after commit: 189 passed, 0 failed — identical to baseline, no
  test edits made, confirming the byte swap of an untested-for-content asset did not change any test
  outcome.

## Deploy & confirm

Deployed via `railway up --service web`. `railway logs --service web` after the deploy showed a
clean `Starting Container` -> `Application startup complete` -> `Uvicorn running on
http://0.0.0.0:8080`, with the scheduler's 3 jobs (`_run_renewals`, `_run_billing`,
`_run_resubmissions`) registered as expected and no `FileNotFoundError`/path error on
`app/assets/start_banner.jpg`. The log tail also showed a live webhook update being handled in
810ms shortly after startup, consistent with a `/start` (photo-send) request going through cleanly
in production.

(Optional manual step from the plan — sending `/start` in Telegram to visually confirm the new
rounded-square-with-keyhole badge — was not performed this session; the deploy-log confirmation
above is the automated verification the task required.)

## Self-Check: PASSED

- `app/assets/start_banner.jpg` exists on disk, tracked in git, 41117 bytes (confirmed via
  `git diff --stat` and `git status --short` both before and after commit).
- Commit `88ffe09` exists in `git log`.
- `app/bot/handlers.py` unchanged — confirmed via direct read of lines 71/87, matching the plan's
  already-verified facts.
