---
phase: 260810-mmy
plan: 01
subsystem: acquisition-tracking
tags: [telegram-bot, alembic-migration, blogger-onboarding]
dependency-graph:
  requires: []
  provides:
    - "Blogger.acquisition_source column"
    - "AcquisitionTouch model + acquisition_touches table"
    - "app/services/acquisition_service.py (normalize_source/record_touch/consume_touch)"
  affects:
    - "app/bot/handlers.py::on_start"
    - "app/services/blogger_service.py::get_or_create_blogger"
tech-stack:
  added: []
  patterns:
    - "on_conflict_do_nothing(...).returning(...) as a race-free 'did this call create the row' signal"
    - "DELETE ... RETURNING for atomic claim-and-delete of a staging row"
key-files:
  created:
    - alembic/versions/b9d3dc8ae09f_add_acquisition_source_and_acquisition_touches.py
    - app/services/acquisition_service.py
    - tests/test_acquisition_source.py
  modified:
    - app/db/models.py
    - app/bot/handlers.py
    - app/services/blogger_service.py
decisions:
  - "First-touch-wins via unique constraint + on_conflict_do_nothing (D-mmy-03), not app-layer read-then-write"
  - "Postgres staging table (acquisition_touches), not an in-process dict (D-mmy-02) -- unbounded tap-to-open window + process restarts on deploy"
  - "Allowlist [A-Za-z0-9_-]{1,64}, reject-not-repair, no delimiter (D-mmy-04)"
  - "Transfer gated on webhook_blogger_id is None, not blogger is None (D-mmy-07) -- keeps white-label non-interference structural"
metrics:
  duration: 10min
  completed: 2026-08-10
status: complete
---

# Phase 260810-mmy Plan 01: Portal Deep-Link Acquisition Tracking Summary

Tracks which tagged Portal deep link (`t.me/<PortalBot>?start=<label>`) first brought a brand-new blogger to the bot, using a two-step park-then-transfer flow keyed by `telegram_user_id` and a Postgres staging table (`acquisition_touches`) to bridge the unbounded gap between the deep-link tap and the blogger's first Mini App open.

## What Was Built

**Task 1 — Schema.** Added `Blogger.acquisition_source` (nullable `String(64)`) and a new `AcquisitionTouch` model (`acquisition_touches` table: `telegram_user_id` unique, `source`, `created_at`). New Alembic revision `b9d3dc8ae09f`, chaining from the previous single head `2e324d5170b9`. Verified: single head after the new revision, upgrade/downgrade round-trips cleanly against real Postgres, `tests/test_migrations.py` passes unmodified.

**Task 2 — Recording.** New `app/services/acquisition_service.py`:
- `normalize_source(raw)` — validates against Telegram's own deep-link charset/length bound (`[A-Za-z0-9_-]{1,64}`), reject-not-repair (never truncates or strips).
- `record_touch(session, telegram_user_id, raw_source)` — first-touch-wins insert via `on_conflict_do_nothing(constraint="uq_acquisition_touches_telegram_user_id")`, owns its own transaction, logs at INFO.
- `consume_touch(session, telegram_user_id)` — atomic `DELETE ... RETURNING`, does NOT commit (runs inside the caller's transaction).

`app/bot/handlers.py::on_start` gained `command: CommandObject | None = None` (aiogram's `CommandStart()` filter injects this automatically; the default keeps every existing direct-call test working). A new guarded block at the top of the function — `if webhook_blogger_id is None and command is not None and message.from_user is not None` — records the touch, wrapped in `try/except Exception` so analytics can never block the greeting. Greeting text, banner, and keyboard construction are byte-for-byte unchanged; `tests/test_start_command.py` passes with zero edits.

**Task 3 — Transfer.** `app/services/blogger_service.py::get_or_create_blogger` now chains `.returning(Blogger.id)` onto the existing conflict-tolerant insert; a non-`None` result is the race-free "this call created the row" signal (Postgres returns no row on conflict). Only on that signal does it call `acquisition_service.consume_touch` and, if a source was parked, set `Blogger.acquisition_source` and commit. Repeat calls and pre-existing bloggers are never retro-attributed. `resolve_own_blogger` (the Mini App `initData` `start_param` slug-authorization path) received zero new lines — verified both by a `grep -c` structural check and three new regression tests (slug resolves correctly, `NoSuchBloggerError` for an unknown slug, `NotBloggerOwnerError` for a mismatched owner), all run in the presence of a parked touch row for the same Telegram user.

## Verification

- `tests/test_acquisition_source.py`: 21/21 passing (2 migration, 6 recording, 4 transfer, 3 non-interference regression, 6 normalize_source parametrized cases — counted as 1 test function with 7 param sets).
- Full suite: 330/330 passing (baseline was 309/309 before this task — 21 net new tests, zero regressions).
- `tests/test_start_command.py` and `tests/test_migrations.py`: git diff --stat shows zero changes to either file.
- `alembic heads`: exactly one head (`b9d3dc8ae09f`).
- `grep -c "webhook_blogger_id is None and command is not None" app/bot/handlers.py` → 1.
- `grep -c "Blogger.slug == start_param" app/services/blogger_service.py` → 1 (unchanged).

## Deviations from Plan

**1. [Rule 3 - Blocking issue] Local Postgres was not running; started via Docker.**
- **Found during:** initial environment setup, before Task 1.
- **Issue:** No local Postgres process/service existed on the machine (no Homebrew formula, no Postgres.app), and the Docker daemon was not running. The test suite requires a real local `subbot_test` Postgres per `tests/conftest.py` and this project's `CLAUDE.md` (SQLite explicitly rejected for this project).
- **Fix:** Started Docker Desktop, then `docker start subscription_bot_pg` (an existing but stopped container from a prior session, per README's documented `docker run` setup) — the `subbot_test` database already existed inside it. No new containers/images were created beyond what the README already documents; this was purely bringing up already-provisioned local infrastructure.
- **Files modified:** none (environment-only).
- **Commit:** n/a (no code change).

**2. [Rule 3 - Blocking issue] Alembic revision filename adjusted to match the plan's verify-command grep pattern.**
- **Found during:** Task 1, immediately after generating the revision file.
- **Issue:** Alembic's default slug-generation (via `alembic.ini`'s `truncate_slug_length = 40`, hand-applied since autogenerate wasn't used against a DB with a stale `alembic_version`) would have produced a filename ending in `..._add_acquisition_source_and_acquisition_.py`, one word short of the plan's literal verify-command glob `*_add_acquisition_source_and_acquisition_touches.py`.
- **Fix:** Named the file `b9d3dc8ae09f_add_acquisition_source_and_acquisition_touches.py` (full message, no truncation) so the plan's verify command matches exactly.
- **Files modified:** `alembic/versions/b9d3dc8ae09f_add_acquisition_source_and_acquisition_touches.py` (created directly with this name; no rename commit needed).
- **Commit:** e1c6030 (Task 1).

**3. [Rule 3 - Blocking issue] Hand-wrote the Alembic revision rather than using `--autogenerate`.**
- **Found during:** Task 1.
- **Issue:** The local `subbot_test` database's `alembic_version` table pointed at an older revision (`0d6b01f0aa8d`) than the current model-derived schema (created via `_prepare_schema`'s `create_all`, not via running migrations) — running `alembic upgrade head` or `--autogenerate` against this DB would have produced spurious diffs/failed on already-existing objects.
- **Fix:** Per the plan's own explicit fallback instruction ("hand-write the file following `cbdc61cd4165_add_recipient_full_name_to_blogger.py`'s exact template... Either way: ..."), hand-wrote the revision, matching the more recent `66f2f9351e47` migration's `PrimaryKeyConstraint('id')` (unnamed) convention rather than the older `pk_platform_invoices`-named style, since it's the closer/more current precedent.
- **Files modified:** `alembic/versions/b9d3dc8ae09f_add_acquisition_source_and_acquisition_touches.py`.
- **Commit:** e1c6030 (Task 1).

No architectural deviations (Rule 4) were needed — the plan's locked design decisions (D-mmy-01 through D-mmy-07) were followed exactly as specified.

## Authentication Gates

None encountered.

## Known Stubs

None. Every code path added is fully wired: recording happens on every real Portal `/start`, transfer happens on every real first `Blogger` creation, no placeholder/mock data flows to any UI.

## Threat Flags

None beyond what the plan's own threat register (T-mmy-01 through T-mmy-05) already covers — no new endpoints, auth paths, or trust-boundary-crossing schema changes were introduced beyond what the plan specified and threat-modeled.

## Not Yet Done (per plan's own verification section)

The plan's `<verification>` section lists a "Human live check after deploy" block (steps 1-6: restart backend, apply migration on Railway, tap a tagged deep link from a real Telegram account, confirm the greeting/log line/DB state, confirm no regression on an existing blogger's published link). This requires a live Railway deploy and is explicitly the one thing the automated test suite cannot prove — flagged here for the next session, not performed as part of this execution.

## Self-Check: PASSED

- FOUND: app/db/models.py (modified, AcquisitionTouch + Blogger.acquisition_source present)
- FOUND: alembic/versions/b9d3dc8ae09f_add_acquisition_source_and_acquisition_touches.py
- FOUND: app/services/acquisition_service.py
- FOUND: app/bot/handlers.py (modified, on_start signature updated)
- FOUND: app/services/blogger_service.py (modified, get_or_create_blogger transfer logic present)
- FOUND: tests/test_acquisition_source.py (21 tests)
- FOUND commit e1c6030 (Task 1)
- FOUND commit ada035c (Task 2)
- FOUND commit 39c0d22 (Task 3)
