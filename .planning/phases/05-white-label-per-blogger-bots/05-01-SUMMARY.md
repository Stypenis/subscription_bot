---
phase: 05-white-label-per-blogger-bots
plan: 01
subsystem: database
tags: [cryptography, fernet, sqlalchemy, alembic, pydantic-settings]

# Dependency graph
requires: []
provides:
  - "cryptography==50.0.0 dependency, verified importable"
  - "Settings.blogger_bot_token_encryption_key required config setting (no default)"
  - "BloggerBot ORM model (encrypted_token, webhook_secret, bot_username, status, timestamps)"
  - "Blogger.bot_setup_started_at nullable arm-flag column"
  - "alembic migration 66f2f9351e47 (blogger_bots table + bot_setup_started_at column)"
  - "tests/conftest.py sets a valid Fernet key so the suite boots"
  - "corrected single-bot constraint wording in .claude/CLAUDE.md and .planning/PROJECT.md"
affects: [05-02-blogger-bot-service, 05-03-webhook-routing, 05-onboarding]

# Tech tracking
tech-stack:
  added: ["cryptography==50.0.0 (Fernet symmetric encryption, PyCA)"]
  patterns:
    - "Required (no-default) pydantic-settings secret for a value the app cannot safely boot without, mirroring bot_token"
    - "String state-machine status column (no Enum type), consistent with Payment/Subscription/PlatformInvoice"
    - "bytea-in-Postgres storage for encrypted secrets, consistent with channel_photo/background_image"

key-files:
  created:
    - alembic/versions/66f2f9351e47_add_blogger_bots_table_and_bloggers_bot_.py
  modified:
    - requirements.txt
    - app/config.py
    - tests/conftest.py
    - app/db/models.py
    - .claude/CLAUDE.md
    - .planning/PROJECT.md

key-decisions:
  - "Package-legitimacy checkpoint for cryptography==50.0.0 approved by user after review (PyPI SUS flag assessed as a metadata-completeness false positive for the well-known PyCA library) -- installed as pinned exact version"
  - "blogger_bot_token_encryption_key has no default, matching bot_token's required-secret discipline, so the app cannot boot without it once Plan 02 constructs Fernet(key) at import"
  - "Single-bot constraint line in CLAUDE.md/PROJECT.md reworded to reflect the two-bot direction (platform bot as control panel + per-blogger subscriber-facing bot) rather than deleted outright"

patterns-established:
  - "New required secrets follow bot_token's no-default Settings field convention, not the optional-with-docstring convention used for platform_payment_link/platform_admin_telegram_id"

requirements-completed: [D-05, D-07, D-08, D-09]

coverage:
  - id: D1
    description: "cryptography package installed and importable (Fernet available)"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "python -c \"import cryptography; from cryptography.fernet import Fernet\""
        status: pass
    human_judgment: false
  - id: D2
    description: "blogger_bot_token_encryption_key required setting present in app/config.py, no default"
    requirement: "D-05"
    verification:
      - kind: unit
        ref: "python -c \"from app.config import Settings\" with BLOGGER_BOT_TOKEN_ENCRYPTION_KEY set"
        status: pass
    human_judgment: false
  - id: D3
    description: "BloggerBot table exists with encrypted_token (bytea), webhook_secret (unique), bot_username, status, timestamps, one row per blogger"
    requirement: "D-07"
    verification:
      - kind: unit
        ref: "python -c \"from app.db.models import BloggerBot; assert hasattr(BloggerBot,'encrypted_token') ...\""
        status: pass
      - kind: integration
        ref: "alembic upgrade head && alembic downgrade -1 && alembic upgrade head && alembic heads (single head)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Blogger.bot_setup_started_at nullable arm-flag column added"
    requirement: "D-09"
    verification:
      - kind: unit
        ref: "python -c \"from app.db.models import Blogger; assert hasattr(Blogger,'bot_setup_started_at')\""
        status: pass
    human_judgment: false
  - id: D5
    description: "Stale 'один общий бот' constraint line corrected in CLAUDE.md and PROJECT.md to reflect the two-bot direction"
    requirement: "D-08"
    verification:
      - kind: unit
        ref: "grep -c 'один общий бот' .claude/CLAUDE.md .planning/PROJECT.md -> 0"
        status: pass
    human_judgment: false

duration: 8min
completed: 2026-08-01
status: complete
---

# Phase 05 Plan 01: White-Label Per-Blogger Bots -- Schema Foundation Summary

**Fernet-encrypted BloggerBot table (bytea token + unique webhook_secret + lifecycle status), required encryption-key config, and Blogger.bot_setup_started_at arm-flag column, laid as the DB/config foundation for per-blogger subscriber-facing bots.**

## Performance

- **Duration:** 8 min (this continuation, from checkpoint approval to plan completion; a prior session ran discovery/research/checkpoint setup)
- **Started:** 2026-08-01T13:45:59Z
- **Completed:** 2026-08-01T13:47:51Z
- **Tasks:** 3 (plus the human-verify checkpoint gating Task 1's install)
- **Files modified:** 6 modified, 1 created

## Accomplishments
- Installed and pinned `cryptography==50.0.0` after human approval of the package-legitimacy checkpoint (PyPI metadata-completeness false positive, PyCA library confirmed)
- Added a required (`no default`) `blogger_bot_token_encryption_key` setting to `app/config.py`, mirroring `bot_token`'s boot-blocking discipline, so the app cannot silently run without the Fernet key once Plan 02 ships
- Added `tests/conftest.py` env var with a genuinely valid generated Fernet key (not placeholder text) so the full suite still imports and passes
- Added `BloggerBot` ORM model (`app/db/models.py`) -- `encrypted_token` (bytea), unique `webhook_secret`, `bot_username`, string-state-machine `status` ("pending"|"active"|"revoked"), timestamps, two unique constraints (`uq_blogger_bots_blogger_id`, `uq_blogger_bots_webhook_secret`)
- Added `Blogger.bot_setup_started_at` nullable timestamp (arms the token-intake flow, D-04/D-09)
- Autogenerated + reviewed alembic migration `66f2f9351e47`; round-tripped cleanly (`upgrade head` -> `downgrade -1` -> `upgrade head`), single linear head confirmed
- Corrected the stale "один общий бот на всех блогеров" absolute-requirement wording in both `.claude/CLAUDE.md` and `.planning/PROJECT.md` to reflect the Phase 5 two-bot direction, without deleting surrounding constraints

## Task Commits

Each task was committed atomically:

1. **Task 1: Add cryptography dependency, encryption-key config setting, conftest env var, and correct stale docs** - `3ee82ca` (feat)
2. **Task 2: Add BloggerBot model and Blogger.bot_setup_started_at column** - `ebde72a` (feat)
3. **Task 3: Alembic migration for blogger_bots table and bot_setup_started_at column** - `264da1f` (feat)

_Checkpoint (Task 1's gate): human-verify checkpoint on `cryptography` package legitimacy, approved by the user before Task 1 executed -- no separate commit (gate precedes install, not a code change)._

## Files Created/Modified
- `requirements.txt` - appended `cryptography==50.0.0`
- `app/config.py` - added required `blogger_bot_token_encryption_key: str` setting with docstring
- `tests/conftest.py` - added `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` env var (valid Fernet key) to the pre-import setdefault block
- `app/db/models.py` - added `BloggerBot` class; added `Blogger.bot_setup_started_at` column
- `alembic/versions/66f2f9351e47_add_blogger_bots_table_and_bloggers_bot_.py` - new migration (created)
- `.claude/CLAUDE.md` - corrected the single-bot constraint line
- `.planning/PROJECT.md` - corrected the single-bot constraint line

## Decisions Made
- `cryptography==50.0.0` install approved after the blocking-human package-legitimacy checkpoint (user confirmed PyCA project, tens of millions of weekly downloads, correct PyPI page) -- see Checkpoint History below.
- `blogger_bot_token_encryption_key` given no default (required), matching `bot_token`'s convention rather than the optional-secret pattern used for `platform_payment_link`/`platform_admin_telegram_id` -- the app must not boot without it once Plan 02 constructs `Fernet(key.encode())`.
- Docs correction rewords rather than deletes the single-bot constraint line, preserving the surrounding constraint list structure in both `.claude/CLAUDE.md` and `.planning/PROJECT.md`.

## Deviations from Plan

None - plan executed exactly as written. The autogenerated alembic migration matched the intended schema shape on the first pass (column list, both unique constraints, correct `down_revision`, reverse-order downgrade) with no hand-editing required.

## Checkpoint History

**Checkpoint:** Task 1's `checkpoint:human-verify` gate (`gate="blocking-human"`) -- verify `cryptography` package legitimacy before `pip install cryptography==50.0.0` (05-RESEARCH.md's Package Legitimacy Audit flagged it `SUS` on metadata-completeness signals: recent-looking `publishedAt`, null `weeklyDownloads`, null `repoUrl`).

**Resolution:** User reviewed PyPI (`pypi.org/project/cryptography/`), confirmed the PyCA-maintained, decade-plus-old, tens-of-millions-weekly-downloads project at version 50.0.0, and approved ("подтвердил, продолжай"). Install proceeded; `import cryptography; from cryptography.fernet import Fernet` verified working.

## Issues Encountered
- Running `alembic` commands locally required `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` in the environment (the setting now has no default) -- exported it inline for each `alembic`/verification command rather than writing to `.env` (a secrets file this agent has no read/write access to per the sandbox's permission rules). This does not block the plan: `tests/conftest.py` already supplies the key for the test suite, and Railway's env var is documented as the human's `user_setup` responsibility per the plan frontmatter. Flagging so local `alembic`/dev-server work in a fresh shell remembers to export or add this var to `.env` before running.

## User Setup Required

**External service requires manual configuration.** Per this plan's `user_setup` frontmatter:
- Generate a Fernet key locally: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
- Set it as `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` on Railway's `web` service. Treat it as a critical, back-up-worthy secret in the same tier as `DATABASE_URL` -- if lost, every blogger must re-send their bot token (D-09 recovery path). The app will not boot once `app/services/blogger_bot.py` (Plan 02) ships without this env var set.
- Not yet set on Railway as of this plan's completion -- this must happen before Plan 02 deploys.

## Next Phase Readiness
- Schema/config/dependency foundation is in place: `BloggerBot` table, `blogger_bot_token_encryption_key` setting, and `Blogger.bot_setup_started_at` are all ready for Plan 02 (`app/services/blogger_bot.py`, Fernet encrypt/decrypt of tokens) and Plan 03 (per-blogger webhook routing keyed on `webhook_secret`).
- Blocker before Plan 02 deploys to production: `BLOGGER_BOT_TOKEN_ENCRYPTION_KEY` must be set on Railway's `web` service (see User Setup Required above) or the app will fail to boot.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-01*

## Self-Check: PASSED

All created/modified files and task commits verified present on disk / in git log.
