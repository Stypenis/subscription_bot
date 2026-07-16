---
phase: quick-260716-rtl
plan: 01
subsystem: api
tags: [fastapi, aiogram, telegram-bot-api, settings, channel-cache, alembic]

requires:
  - phase: quick-260716-r7d
    provides: "refresh_channel_cache() — always-fetch (no cache-once) sibling of fetch_and_cache_channel, wired into GET /settings via a fail-safe wrapper"
provides:
  - "Blogger.channel_photo_file_unique_id column + Alembic migration (down_revision 0d6b01f0aa8d)"
  - "refresh_channel_cache() gated on Telegram's stable ChatPhoto.big_file_unique_id — skips get_file/download_file when the photo is unchanged"
affects: [blogger-settings, channel-onboarding]

tech-stack:
  added: []
  patterns:
    - "Stable-id gating: compare a Telegram-authoritative stable identifier (big_file_unique_id) before an expensive network fetch, persisting the id alongside the fetched bytes so cache and id never drift apart"

key-files:
  created:
    - alembic/versions/e15c7896161f_add_channel_photo_file_unique_id_to_.py
  modified:
    - app/db/models.py
    - app/services/blogger_service.py
    - tests/test_settings_and_gate.py

key-decisions:
  - "Migration generated via `alembic revision` (not hand-written) using throwaway env vars (BOT_TOKEN/BOT_USERNAME/WEBHOOK_SECRET/DATABASE_URL) since this worktree has no .env — plain `alembic revision` without --autogenerate never opens a DB connection, so dummy values were safe purely to satisfy pydantic-settings import-time validation"
  - "Single photo_changed boolean drives both the get_file/download_file gate AND which fields get written on commit, rather than separate title/photo diff branches — matches the plan's explicit 5-step algorithm and keeps the no-op-commit guard (T-r7d style) intact for the title-only-unchanged case"
  - "photo_changed is computed as new_uid != blogger.channel_photo_file_unique_id, which naturally covers all four transitions (same-photo skip, changed-photo re-download, added, removed) without special-casing any of them"

patterns-established:
  - "Persist a network-authoritative stable id alongside cached blob bytes; gate re-fetch on that id rather than a timestamp or full content diff"

requirements-completed: [QUICK-260716-rtl]

coverage:
  - id: D1
    description: "Opening Settings when the channel photo is UNCHANGED no longer calls bot.get_file()/bot.download_file()"
    requirement: QUICK-260716-rtl
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_skips_photo_download_when_unique_id_unchanged"
        status: pass
    human_judgment: false
  - id: D2
    description: "When the channel photo actually changes on Telegram, the new bytes are downloaded and persisted (channel_photo + content_type + channel_photo_file_unique_id)"
    requirement: QUICK-260716-rtl
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_downloads_and_persists_when_unique_id_changed"
        status: pass
    human_judgment: false
  - id: D3
    description: "The channel title still re-syncs from get_chat on every Settings load"
    requirement: QUICK-260716-rtl
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_refreshes_channel_title_on_load"
        status: pass
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_skips_photo_download_when_unique_id_unchanged"
        status: pass
    human_judgment: false
  - id: D4
    description: "A mid-fetch Telegram failure/timeout still leaves the cached title/photo/uid intact and never 500s Settings (T-r7d-02 preserved)"
    requirement: QUICK-260716-rtl
    verification:
      - kind: integration
        ref: "tests/test_settings_and_gate.py#test_settings_refresh_failsafe_serves_cached_on_error"
        status: pass
    human_judgment: false
  - id: D5
    description: "New nullable column + Alembic migration present and correctly chained to head (0d6b01f0aa8d); fetch_and_cache_channel and app/api/blogger.py remain unmodified"
    requirement: QUICK-260716-rtl
    verification:
      - kind: other
        ref: "git diff 9b59986..HEAD -- app/api/blogger.py frontend/app.js frontend/index.html (empty) and grep for fetch_and_cache_channel in the blogger_service.py diff (no matches)"
        status: pass
    human_judgment: false
  - id: D6
    description: "Live confirmation: migration applied to the dev DB (alembic upgrade head) and a real Settings reopen in Telegram shows no photo-download latency for an unchanged channel photo"
    verification: []
    human_judgment: true
    rationale: "Constraints explicitly scope this task to generating the migration correctly, not applying it against a live DB, and there is no live-Telegram checkpoint in this plan (unlike sibling quick-260716-r7d). Left as a pending operational step for the user before/at next deploy."

duration: 6min
completed: 2026-07-16
status: complete
---

# Quick Task 260716-rtl: Gate channel-photo re-download on Telegram's stable big_file_unique_id Summary

**`refresh_channel_cache()` now skips `bot.get_file()`/`bot.download_file()` entirely when the channel photo is unchanged, by comparing Telegram's stable `ChatPhoto.big_file_unique_id` against a newly persisted `Blogger.channel_photo_file_unique_id` column — removing the per-Settings-load photo-download latency introduced by quick-260716-r7d while keeping title refresh and the mid-fetch fail-safe intact.**

## Performance

- **Duration:** ~6 min
- **Started:** 2026-07-16T20:14:00+03:00
- **Completed:** 2026-07-16T20:16:44+03:00
- **Tasks:** 3/3 completed
- **Files modified:** 4 (1 created, 3 modified)

## Accomplishments

- Added `Blogger.channel_photo_file_unique_id` (nullable String) with an Alembic migration (`e15c7896161f`, `down_revision = 0d6b01f0aa8d`) generated via the real `alembic revision` CLI, so the revision id and chain are alembic-authoritative rather than hand-forged.
- `refresh_channel_cache()` now computes `photo_changed = new_uid != blogger.channel_photo_file_unique_id` right after the cheap `get_chat()` call, and only calls `get_file`/`download_file` when `photo_changed` is true — covering same-photo (skip), changed-photo (re-download), photo-added, and photo-removed transitions with one comparison.
- Title refresh (`title_changed`) stays independent of the photo gate: the function still re-syncs `channel_title` from `get_chat` on every Settings load exactly as before (quick-260716-r7d behavior preserved), and a title-only change still commits without touching the photo fields.
- All network I/O (`get_chat`, and `get_file`/`download_file` only when the photo changed) still completes into locals before any DB write — T-r7d-02's fail-safe invariant is preserved unchanged.
- `fetch_and_cache_channel` (onboarding cache-once path) and `app/api/blogger.py` are byte-for-byte untouched, confirmed by diff against the base commit.
- Two new regression tests added: one proves the download is skipped when the unique id matches (the core fix), the other proves a changed unique id still triggers download + persists the new bytes and id. Full suite: 109/109 passing (18/18 in `test_settings_and_gate.py`), no regressions.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add channel_photo_file_unique_id column to Blogger model + Alembic migration** - `8cabfaa` (feat)
2. **Task 2: Gate refresh_channel_cache on big_file_unique_id before downloading** - `02c4201` (feat)
3. **Task 3: Tests — photo-unchanged skips download, photo-changed downloads + persists uid** - `225b909` (test)

_Plan metadata commit (SUMMARY.md/STATE.md/etc.) made separately by the orchestrator — not committed by this executor per task instructions._

## Files Created/Modified

- `app/db/models.py` - Added `channel_photo_file_unique_id: Mapped[str | None]` directly after `channel_photo_content_type`, with a comment explaining its role.
- `alembic/versions/e15c7896161f_add_channel_photo_file_unique_id_to_.py` - New migration, `down_revision = '0d6b01f0aa8d'` (confirmed as the actual pre-execution head via `alembic heads`), single `op.add_column`/`op.drop_column` pair matching the established single-column pattern.
- `app/services/blogger_service.py` - Rewrote only the body of `refresh_channel_cache` (signature unchanged): added the `new_uid`/`photo_changed` gate before the `get_file`/`download_file` call, split the "what changed" check into `title_changed`/`photo_changed`, and made the DB write conditionally update photo fields only when `photo_changed`. `fetch_and_cache_channel` was not touched.
- `tests/test_settings_and_gate.py` - Extended `_seed_channel_cache` with optional `photo_bytes`/`content_type`/`file_unique_id` kwargs (default `None`, so all 4 existing callers are unaffected); added `test_settings_skips_photo_download_when_unique_id_unchanged` and `test_settings_downloads_and_persists_when_unique_id_changed`.

## Decisions Made

- Generated the Alembic migration via the real CLI (`alembic revision -m "..."`) rather than hand-writing it, using throwaway env var values (`BOT_TOKEN=dummy` etc.) purely to satisfy `app.config.Settings()`'s import-time pydantic validation inside `alembic/env.py` — plain `alembic revision` without `--autogenerate` never opens a DB connection, so this was safe and produced an alembic-authoritative revision id (`e15c7896161f`) and correctly chained `down_revision`.
- Kept `photo_changed` as a single source of truth for both "should we download" and "should we persist photo fields", per the plan's explicit 5-step algorithm — avoids two separate branches that could drift out of sync.
- Did not add a live-Telegram checkpoint task (unlike sibling quick-260716-r7d) since the plan itself defined none; live confirmation is deferred to the user as an operational step (see Next Phase Readiness).

## Deviations from Plan

None - plan executed exactly as written for all three tasks.

## Issues Encountered

- This worktree has no `.env` file (it's gitignored and lives only in the main checkout), so running `alembic revision` and standalone `python -c "import app.db.models"` verification commands required exporting dummy `BOT_TOKEN`/`BOT_USERNAME`/`WEBHOOK_SECRET`/`DATABASE_URL` env vars inline for those specific commands (no code change). `pytest` itself is unaffected since `tests/conftest.py` sets its own test env vars before importing `app.*`, and the real test suite connects to the local `subbot_test` Postgres database, which was available and used for all 109 passing tests.

## User Setup Required

**The migration has not been applied to any database.** Per this task's explicit constraints, only correct generation was required. Before this fix takes effect anywhere:

1. Run `.venv/bin/alembic upgrade head` against the target database (local dev DB and/or Railway Postgres at deploy time) to apply `e15c7896161f`.
2. Restart uvicorn afterward (backend Python change, no `--reload` per STATE.md's standing operational note).
3. Rows cached before this migration will have `channel_photo_file_unique_id = NULL`, so each blogger's *first* Settings load after deploy will re-download once to backfill the uid (one-time cost, as noted in the plan), then skip on every subsequent unchanged load.

No new external service configuration needed beyond the above.

## Next Phase Readiness

Code-complete, tested (109/109 passing, no regressions), and fully committed. Remaining before this can be considered fully closed:
- Apply the migration to the dev DB (`alembic upgrade head`) and restart uvicorn.
- Optionally confirm live in Telegram that reopening Settings for a channel with an unchanged photo no longer shows the download-latency delay that quick-260716-r7d introduced (no automated live-Telegram checkpoint was defined in this plan, unlike its r7d sibling).
- This joins the existing list of outstanding live-verification items already tracked in STATE.md.

---
*Quick Task: 260716-rtl*
*Completed: 2026-07-16*

## Self-Check: PASSED

- FOUND: app/db/models.py
- FOUND: alembic/versions/e15c7896161f_add_channel_photo_file_unique_id_to_.py
- FOUND: app/services/blogger_service.py
- FOUND: tests/test_settings_and_gate.py
- FOUND: .planning/quick/260716-rtl-refresh-channel-cache-app-services-blogg/260716-rtl-SUMMARY.md
- FOUND commit: 8cabfaa (Task 1)
- FOUND commit: 02c4201 (Task 2)
- FOUND commit: 225b909 (Task 3)
