---
phase: 01-blogger-onboarding-subscription-page
plan: 01
subsystem: infra
tags: [aiogram, fastapi, sqlalchemy, asyncpg, alembic, postgres, telegram-mini-app, initdata-auth, pytest-asyncio]

# Dependency graph
requires: []
provides:
  - Runnable, deployable single-process app skeleton (FastAPI + aiogram webhook + Postgres, one Uvicorn worker)
  - initData-authenticated FastAPI dependency (app/api/deps.py) — the only auth mechanism for all future Mini App API routes
  - my_chat_member event pipeline persisting bot admin status to bot_channel_memberships (D-04)
  - Blogger + BotChannelMembership SQLAlchemy models and first Alembic migration
  - Channel picker Mini App screen (Screen 1) with empty-state fallback (D-05)
  - README documenting reproducible local run + Railway deploy
affects: [01-02, 01-03, 01-04, phase-2, phase-3, phase-4]

# Tech tracking
tech-stack:
  added: [aiogram==3.29.1, fastapi==0.139.0, "uvicorn[standard]==0.51.0", sqlalchemy==2.0.51, greenlet==3.5.3, asyncpg==0.31.0, alembic==1.18.5, pydantic==2.13.4, pydantic-settings==2.14.2, python-dotenv==1.2.2, jinja2==3.1.6, httpx==0.28.1, pytest==9.1.1, pytest-asyncio==1.4.0]
  patterns:
    - "aiogram webhook fed from a FastAPI POST route in the same process (dp.feed_update), single Uvicorn worker"
    - "my_chat_member handlers registered unconditionally at startup, independent of onboarding state (RESEARCH.md Pattern 1)"
    - "Every Mini App API route requires get_current_blogger (initData HMAC via aiogram.utils.web_app.safe_parse_webapp_init_data), never initDataUnsafe"
    - "Postgres upsert (INSERT ... ON CONFLICT) for idempotent membership/blogger writes, keyed on explicit unique constraints"
    - "Raw membership tracking (bot_channel_memberships) kept separate from future ownership-linking step; chat_id deliberately not globally unique here (Pitfall 2)"

key-files:
  created:
    - app/config.py
    - app/db/base.py
    - app/db/session.py
    - app/db/models.py
    - app/api/deps.py
    - app/api/blogger.py
    - app/bot/bot.py
    - app/bot/handlers.py
    - app/services/channel_service.py
    - app/main.py
    - alembic/env.py
    - alembic/versions/3428ab6581a4_add_blogger_and_bot_channel_membership_.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css
    - tests/conftest.py
    - tests/test_channel_discovery.py
    - README.md
    - requirements.txt
    - .env.example
    - pytest.ini
  modified:
    - .gitignore

key-decisions:
  - "Header name for Mini App auth: X-Telegram-Init-Data (not explicitly specified by RESEARCH/UI-SPEC; chosen since Authorization: tma is a newer, undocumented-in-this-project convention)"
  - "BotChannelMembership uniqueness keyed on (chat_id, added_by_user_id), not chat_id alone — matches Pitfall 2's instruction that raw event tracking must not assume single ownership"
  - "Local dev/test Postgres run via Docker (postgres:16), three databases: subbot_dev, subbot_test, (subbot as the container default) — keeps test runs disposable and separate from manual dev exploration"
  - "Python 3.12 obtained via Homebrew (brew install python@3.12) since no pyenv was present and system Python was 3.14 — matches SKELETON.md's explicit 'avoid being an early adopter on 3.14' constraint"

patterns-established:
  - "Pattern: FastAPI dependency get_current_blogger returns a small AuthenticatedBlogger dataclass (telegram_user_id, start_param) — future blogger-only routes depend on this, never re-parse initData themselves"
  - "Pattern: service-layer functions (channel_service) take an AsyncSession explicitly and commit themselves — handlers/routes don't manage transactions directly"
  - "Pattern: tests sign a real Telegram WebApp initData string (HMAC-SHA256, WebAppData-keyed) via a conftest helper rather than mocking the auth layer — exercises the real validation path end-to-end"

requirements-completed: [ONBD-01]

coverage:
  - id: D1
    description: "Blogger who added the bot as channel admin sees that channel in the Mini App list, authenticated via validated initData"
    requirement: "ONBD-01"
    verification:
      - kind: unit
        ref: "tests/test_channel_discovery.py#test_valid_init_data_returns_200_and_channel_list"
        status: pass
      - kind: unit
        ref: "tests/test_channel_discovery.py#test_promoted_membership_appears_in_channel_list"
        status: pass
      - kind: e2e
        ref: "manual curl against a running uvicorn instance: signed initData -> GET /api/blogger/channels -> 200 []"
        status: pass
    human_judgment: false
  - id: D2
    description: "Request with missing/tampered initData is rejected 401 and never writes to the DB"
    requirement: "ONBD-01"
    verification:
      - kind: unit
        ref: "tests/test_channel_discovery.py#test_missing_or_tampered_init_data_returns_401_and_never_touches_db"
        status: pass
    human_judgment: false
  - id: D3
    description: "Empty admin-channel list renders add-admin instructions in the Mini App, never a blank list (D-05)"
    requirement: "ONBD-01"
    verification:
      - kind: unit
        ref: "tests/test_channel_discovery.py#test_no_admin_memberships_returns_empty_list"
        status: pass
      - kind: automated_ui
        ref: "grep -q 'Каналов пока нет' frontend/index.html frontend/app.js (Task 3 verify command, WIRED_OK)"
        status: pass
    human_judgment: false
  - id: D4
    description: "The Mini App loads inside Telegram (real client), channel appears/disappears live as bot admin status changes, and the empty state renders correctly in situ"
    verification: []
    human_judgment: true
    rationale: "Requires a real Telegram bot token, a live HTTPS tunnel, and manual interaction inside a Telegram client (add/remove bot as channel admin) — none of which are available in this non-interactive execution environment. Task 3's automated verify (WIRED_OK) and the manual curl end-to-end check cover everything short of the real Telegram client render; the plan's own <human-check> block flags this as a manual step for the user."

# Metrics
duration: 15min
completed: 2026-07-11
status: complete
---

# Phase 1 Plan 01: Walking Skeleton — Blogger Onboarding Summary

**Single-process FastAPI + aiogram webhook app with initData-authenticated channel discovery: my_chat_member events persist to Postgres, an authenticated API reads them back, and a vanilla-JS Mini App renders the channel picker (or add-admin instructions when empty).**

## Performance

- **Duration:** ~15 min (environment setup — Python 3.12 via Homebrew, Docker Postgres — plus implementation)
- **Started:** 2026-07-11T03:37Z (plan committed)
- **Completed:** 2026-07-11T03:50Z (Task 3 committed)
- **Tasks:** 3/3
- **Files modified:** 24 (20 new app/test/doc files, 1 .gitignore edit, 3 alembic scaffold files)

## Accomplishments
- RED->GREEN TDD cycle: four failing tests (ModuleNotFoundError) driven to passing against a real Postgres-backed FastAPI app
- Telegram Mini App `initData` HMAC authentication wired end-to-end (`aiogram.utils.web_app.safe_parse_webapp_init_data`), verified to 401 on missing/tampered headers and never touch the DB
- `my_chat_member` event pipeline (promotion + demotion/removal) persisting to `bot_channel_memberships`, registered unconditionally at startup per Pitfall 1
- Channel picker Mini App screen matching 01-UI-SPEC.md design tokens, with the D-05 empty-state fallback (no blank list ever rendered)
- Alembic migration reviewed and applied cleanly to an empty Postgres 16 instance
- README documents a reproducible full-stack local run (Docker Postgres, HTTPS tunnel, `setWebhook`) and the Railway deploy shape

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing end-to-end test for channel discovery + auth** - `2d8fc33` (test)
2. **Task 2: Backend spine — scaffold, config, DB, initData auth, bot webhook, channel discovery API** - `3397828` (feat)
3. **Task 3: Mini App channel picker (Screen 1) + dev deployment** - `bf808de` (feat)

**Plan metadata:** (this SUMMARY commit, separate — see below)

## Files Created/Modified
- `requirements.txt` - pinned dependency versions (CLAUDE.md table + greenlet, needed transitively by SQLAlchemy async)
- `.env.example` - every required env var name, no secret values
- `pytest.ini` - session-scoped asyncio loop (see Deviations)
- `alembic.ini`, `alembic/env.py`, `alembic/versions/3428ab6581a4_*.py` - migration environment wired to `app.config.settings` + `Base.metadata`; first migration (bloggers, bot_channel_memberships)
- `app/config.py` - `Settings` (pydantic-settings): bot_token, bot_username, webhook_secret, database_url, platform_commission
- `app/db/base.py`, `app/db/session.py`, `app/db/models.py` - declarative Base, async engine/session, `Blogger` + `BotChannelMembership` models
- `app/bot/bot.py`, `app/bot/handlers.py` - aiogram Bot/Dispatcher, `my_chat_member` promotion/demotion handlers
- `app/services/channel_service.py` - `upsert_membership` (Postgres upsert), `is_still_admin` defensive re-check
- `app/api/deps.py` - `get_current_blogger` initData auth dependency
- `app/api/blogger.py` - `GET /api/blogger/channels`
- `app/main.py` - FastAPI app, `POST /webhook/telegram/{secret}`, static mount at `/`
- `frontend/index.html`, `frontend/app.js`, `frontend/styles.css` - channel picker Mini App screen
- `tests/conftest.py`, `tests/test_channel_discovery.py` - initData signing helper, disposable-DB fixtures, mocked aiogram Bot API, four tests
- `README.md` - local run + Railway deploy docs
- `.gitignore` - added `.venv/`, `__pycache__/`, `.env` (Python tooling now present in the repo)

## Decisions Made
- Chose `X-Telegram-Init-Data` as the auth header name (not specified by RESEARCH/UI-SPEC) — both `app/api/deps.py` and `frontend/app.js` use this same name.
- Keyed `BotChannelMembership` uniqueness on `(chat_id, added_by_user_id)` rather than `chat_id` alone, per Pitfall 2's instruction not to assume single ownership at the raw-tracking stage.
- Installed Python 3.12 via Homebrew (`brew install python@3.12`) since neither pyenv nor an existing 3.12 install was present, and system default was 3.14 — matches SKELETON.md's explicit constraint.
- Ran a local Docker `postgres:16` container with three databases (`subbot`, `subbot_dev`, `subbot_test`) for reproducible local dev/testing without touching Railway.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Installed `greenlet`, missing from the pinned dependency list**
- **Found during:** Task 2 (running the test suite against the new async engine)
- **Issue:** SQLAlchemy's async engine requires `greenlet` for the sync-to-async bridge; it isn't in `.claude/CLAUDE.md`'s stack table and wasn't installed as a direct dependency, causing `ValueError: the greenlet library is required to use this function.`
- **Fix:** `pip install greenlet` (latest, 3.5.3) and pinned it in `requirements.txt` next to `sqlalchemy`.
- **Files modified:** requirements.txt
- **Verification:** `python -m pytest tests/` passes.
- **Committed in:** `3397828` (Task 2 commit)

**2. [Rule 3 - Blocking] Added `pytest.ini` for session-scoped asyncio loop**
- **Found during:** Task 2 (first pytest run after wiring the async DB engine)
- **Issue:** pytest-asyncio's default per-test event loop scope tore down the module-level async engine's connection pool across tests (`RuntimeError: ... attached to a different loop`), since `app/db/session.py`'s `engine` is created once at import time.
- **Fix:** Added `pytest.ini` with `asyncio_default_fixture_loop_scope = session` and `asyncio_default_test_loop_scope = session`, so the whole test session shares one event loop.
- **Files modified:** pytest.ini (new file, not in the plan's original `files_modified` list)
- **Verification:** All four tests pass reliably across repeated runs.
- **Committed in:** `3397828` (Task 2 commit)

**3. [Rule 2/3 - Infra] Added empty `__init__.py` to each `app/` subpackage**
- **Found during:** Task 2 (scaffold setup)
- **Issue:** The plan's `files_modified` list only names `app/__init__.py`; relying on implicit namespace packages for `app/db`, `app/bot`, `app/api`, `app/services` works in Python 3.12 but adds avoidable import-resolution risk for a project just standing up its packaging conventions.
- **Fix:** Added trivial empty `__init__.py` files to all four subpackages.
- **Files modified:** app/db/__init__.py, app/bot/__init__.py, app/api/__init__.py, app/services/__init__.py
- **Verification:** All imports resolve; test suite green.
- **Committed in:** `3397828` (Task 2 commit)

**4. [Rule 2 - Missing Critical] Extended `.gitignore` for Python tooling**
- **Found during:** Task 1 (before first commit)
- **Issue:** `.gitignore` only excluded `.planning/research/.cache/`; without an update the new `.venv/`, `__pycache__/`, and `.env` (secrets) would be committed.
- **Fix:** Added `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`, `.env`, `.env.local` entries.
- **Files modified:** .gitignore
- **Verification:** `git status --short` confirms none of these paths are tracked.
- **Committed in:** `2d8fc33` (Task 1 commit)

---

**Total deviations:** 4 auto-fixed (3 blocking/infra, 1 missing-critical). None required architectural changes (Rule 4) or user input.
**Impact on plan:** All auto-fixes were necessary to make the TDD cycle and local dev environment actually work; no scope creep beyond what Task 2/1 already required.

## Issues Encountered
- No local Python 3.12 or Postgres server was pre-installed in this environment. Resolved by installing Python 3.12 via Homebrew and running Postgres 16 in Docker (both already-available tools per RESEARCH.md's Environment Availability table, which explicitly names Docker as the local-Postgres fallback).
- Docker Desktop's daemon was not running at task start; started it (`open -a Docker`) and waited for it to become ready before running any container commands.

## User Setup Required

**External services require manual configuration before this skeleton can be exercised against real Telegram.** Per the plan's `user_setup` frontmatter and README.md:
- Create/obtain a real bot via BotFather: `BOT_TOKEN`, `BOT_USERNAME`.
- Generate `WEBHOOK_SECRET` locally (`python -c "import secrets;print(secrets.token_urlsafe(32))"`).
- Provision `DATABASE_URL` (Railway Postgres plugin, or the local Docker instance documented in README.md).
- One-time BotFather dashboard step: configure the Mini App Menu Button to point at the deployed base URL.
- Register the Telegram webhook via the documented `setWebhook` curl command once deployed/tunneled.

None of this was performed in this session (no real bot token available in the execution environment) — see Task 3's `<human-check>` note below.

## Manual Verification Still Needed (Task 3 human-check)

Task 3's automated verification (`WIRED_OK`) passed, and the full request/response contract was verified end-to-end against a real running `uvicorn` instance with a correctly-signed `initData` header (200, expected JSON shape). The plan's additional `<human-check>` step — opening the Mini App inside a real Telegram client via a tunnel, adding/removing the bot as channel admin, and visually confirming the list updates and the empty state renders — requires a real bot token and Telegram client access that are not available in this non-interactive execution environment. This is flagged as `human_judgment: true` (coverage id D4) for the user to confirm once `user_setup` is complete.

## Known Stubs

None. Every screen state (populated list, empty state) is wired to real backend data with no hardcoded/mocked UI values.

## Next Phase Readiness
- Plan 02 can build directly on `app/db/models.py`, `app/api/blogger.py`, and the established initData-auth/service-layer patterns without renegotiating architecture.
- The local dev stack (Docker Postgres, `.venv` with Python 3.12, pinned `requirements.txt`) is reusable as-is for Plans 02-04.
- Blocker for real-world use (not for continuing Plan 02-04 development): a real Telegram bot token and one-time BotFather Mini App configuration, per "User Setup Required" above.

---
*Phase: 01-blogger-onboarding-subscription-page*
*Completed: 2026-07-11*

## Self-Check: PASSED

- All 23 files listed in "Files Created/Modified" verified present on disk.
- All 3 task commit hashes (`2d8fc33`, `3397828`, `bf808de`) verified present in `git log`.
- `python -m pytest tests/ -v` re-run clean: 4/4 passed.
- `alembic current` confirms migration `3428ab6581a4` applied.
