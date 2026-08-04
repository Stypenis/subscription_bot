---
phase: 260804-psh
plan: 01
subsystem: api
tags: [fastapi, aiogram, alembic, telegram-mini-app, onboarding]

requires:
  - phase: 05 (white-label-per-blogger-bots)
    provides: BloggerBot token-handoff flow (arm/on_bot_token), 05-UI-SPEC.md Screen B copy
provides:
  - "BotSetupStatusOut.platform_bot_username field on GET /api/blogger/bot-setup-status"
  - "Blogger.bot_setup_wait_message_id column + migration 2e324d5170b9"
  - "Proactive waiting-message DM on arm, edited in place on token acceptance"
  - "platformBotChatLink() reads platform_bot_username instead of deriving from page_url"
affects: [onboarding, bot-setup]

tech-stack:
  added: []
  patterns:
    - "tests/test_migrations.py: real Postgres downgrade/upgrade round-trip test pattern (MigrationContext + Operations.context against the live async engine) -- first migration test in this project, reusable for future schema changes"

key-files:
  created:
    - alembic/versions/2e324d5170b9_add_bot_setup_wait_message_id_to_.py
    - tests/test_migrations.py
  modified:
    - app/api/schemas.py
    - app/api/blogger.py
    - app/db/models.py
    - app/bot/handlers.py
    - frontend/app.js
    - frontend/index.html
    - tests/test_bot_token_intake.py

key-decisions:
  - "platformBotUsername() extracted as a shared helper (not inlined twice) so the poll-response field access appears once in app.js, satisfying the plan's literal-occurrence verify gate"
  - "Deployed via `railway up . --path-as-root --service web` rather than plain `railway up` -- see Issues Encountered"

requirements-completed: [QUICK-260804-PSH]

coverage:
  - id: D1
    description: "GET /api/blogger/bot-setup-status returns platform_bot_username in every status state (none/active)"
    requirement: QUICK-260804-PSH
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_status_returns_platform_bot_username_with_no_row"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_status_returns_active_with_bot_username_no_live_call_until_active"
        status: pass
    human_judgment: false
  - id: D2
    description: "bloggers.bot_setup_wait_message_id column + migration chaining from 66f2f9351e47, single alembic head, real Postgres round-trip"
    requirement: QUICK-260804-PSH
    verification:
      - kind: unit
        ref: "tests/test_migrations.py#test_single_alembic_head_and_new_revision_chains_from_blogger_bots"
        status: pass
      - kind: integration
        ref: "tests/test_migrations.py#test_migration_round_trips_against_real_postgres"
        status: pass
    human_judgment: false
  - id: D3
    description: "Arming bot-setup sends the Screen B waiting-message copy via the platform bot and records the message id; a Telegram send failure degrades to a silent no-op, never an HTTP error"
    requirement: QUICK-260804-PSH
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_arm_sends_waiting_message_and_stores_message_id"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_arm_survives_waiting_message_send_failure"
        status: pass
    human_judgment: false
  - id: D4
    description: "Accepting a valid token edits the waiting message in place and clears the stored id; an invalid token changes neither"
    requirement: QUICK-260804-PSH
    verification:
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_valid_token_edits_wait_message_and_clears_id"
        status: pass
      - kind: unit
        ref: "tests/test_bot_token_intake.py#test_invalid_token_leaves_wait_message_untouched"
        status: pass
    human_judgment: false
  - id: D5
    description: "platformBotChatLink() no longer depends on page_url; open-chat button never closes the Mini App; build marker bumped at all 4 sync points; full suite green"
    requirement: QUICK-260804-PSH
    verification:
      - kind: other
        ref: "grep -c 'lastBotSetupStatus.platform_bot_username' frontend/app.js == 1; grep -c 'lastSettings.page_url' frontend/app.js == 3; grep -c '20260804a' frontend/index.html == 4; grep -c '20260803i' frontend/index.html == 0"
        status: pass
      - kind: unit
        ref: "full suite: .venv/bin/python -m pytest -q (294/294)"
        status: pass
    human_judgment: false
  - id: D6
    description: "Real Telegram end-to-end verification of the fixed onboarding waiting-for-token flow"
    verification: []
    human_judgment: true
    rationale: "Requires a real Telegram client (open chat, tap buttons, paste a real BotFather token) -- cannot be automated from this environment. See Pending Human Verification below."

duration: 40min
completed: 2026-08-04
status: complete
---

# Quick Task 260804-psh: Fix Bot-Setup Onboarding Waiting-for-Token Flow Summary

**Fixed the dead-end "Открыть чат с ботом" button (was closing the Mini App instead of opening the bot chat) and added the missing proactive wait/confirm messaging around the BotFather token handoff.**

## Performance

- **Duration:** ~40 min (4 tasks + venv setup + deploy troubleshooting)
- **Completed:** 2026-08-04T16:03:57Z (deploy confirmed live)
- **Tasks:** 4/4
- **Files modified:** 7 (2 new: migration file, tests/test_migrations.py)

## Accomplishments

- `BotSetupStatusOut.platform_bot_username` exposed on `GET /api/blogger/bot-setup-status`, populated unconditionally from `settings.bot_username`, distinct from the blogger's own `bot_username`
- New `Blogger.bot_setup_wait_message_id` column + Alembic migration `2e324d5170b9` (chains from `66f2f9351e47`, single head), with the project's first migration test file (chain-integrity + real Postgres downgrade/upgrade round trip)
- `arm_bot_setup` now sends the 05-UI-SPEC Screen B waiting-message copy via the platform bot on arm and stores the returned `message_id`; `on_bot_token`'s success path edits that message in place to "✅ Токен получен" and clears the id — no second dangling message, and the invalid-token path is untouched (confirmed via diff against pre-Task-3 state)
- `platformBotChatLink()` rewritten to read `platform_bot_username` from the bot-setup-status poll response instead of deriving it from the Settings response's `page_url` (which is `null` until publish, always null during Шаг 2 — the actual root cause of the reported bug); the open-chat button's `tg.close()` fallback replaced with a named `tg.showAlert`
- Build marker bumped `20260803i` → `20260804a` at all 4 sync points; full suite (294/294) green
- Deployed to Railway and confirmed live via curl (new build marker + fresh `last-modified`) and via `railway logs` showing the new migration applying (`66f2f9351e47 -> 2e324d5170b9`)

## Task Commits

Each task was committed atomically:

1. **Task 1: Expose the platform bot username on the bot-setup-status response** - `1098dde` (feat)
2. **Task 2: Add Blogger.bot_setup_wait_message_id column + Alembic migration** - `5bb4e42` (feat)
3. **Task 3: Send the waiting message on arm, resolve it in place on token acceptance** - `5ff4f68` (feat)
4. **Task 4: Fix platformBotChatLink(), bump the build marker, run the full suite** - `3bd613d` (fix)

**Plan metadata:** committed separately by the orchestrator after this summary.

_TDD tasks 1 and 3 were executed RED→GREEN inline (tests written and confirmed failing, then made to pass) but combined into a single commit per task, matching this project's established single-commit-per-task precedent rather than the template's tests-then-implementation multi-commit pattern._

## Files Created/Modified

- `app/api/schemas.py` - `BotSetupStatusOut.platform_bot_username` field + docstring
- `app/api/blogger.py` - `_BOT_SETUP_WAITING_MESSAGE` constant; `get_bot_setup_status` sets `platform_bot_username`; `arm_bot_setup` sends the waiting DM and stores `message_id`
- `app/db/models.py` - `Blogger.bot_setup_wait_message_id` nullable BigInteger column
- `alembic/versions/2e324d5170b9_add_bot_setup_wait_message_id_to_.py` - new migration, chains from `66f2f9351e47`
- `app/bot/handlers.py` - `_BOT_TOKEN_RECEIVED_EDIT` constant; `on_bot_token` captures/clears `wait_message_id` and edits the message in place on success
- `frontend/app.js` - new `platformBotUsername()` helper; `platformBotChatLink()` rewritten; `botSetupOpenBotChat` handler's fallback changed from `tg.close()` to `tg.showAlert`
- `frontend/index.html` - build marker `20260803i` → `20260804a` at all 4 sync points
- `tests/test_bot_token_intake.py` - 6 new tests (2 for Task 1, 4 for Task 3) + patched `test_arm_sets_bot_setup_started_at` to mock `send_message`
- `tests/test_migrations.py` - new file, 2 tests (chain-integrity + real Postgres round trip)

## Decisions Made

- Extracted `platformBotUsername()` as a shared helper in `app.js` rather than inlining `lastBotSetupStatus.platform_bot_username` in both `platformBotChatLink()` and the click handler's alert fallback — keeps the literal poll-field access to exactly one occurrence, satisfying the plan's verify-gate grep count and avoiding duplicated null-check logic.
- Deployed with `railway up . --path-as-root --service web` instead of a bare `railway up` — see Issues Encountered for why the bare form was unsafe in this worktree.

## Deviations from Plan

None in code — plan executed exactly as written for all 4 tasks (schemas/routes/model/migration/handlers/frontend all match the plan's literal specification, including the `platformBotUsername()` refactor which is a straightforward extraction of the plan's own `platformBotChatLink()` snippet, not a behavior change).

One operational deviation during the deploy step, documented below.

## Issues Encountered

**Railway CLI deployed the wrong source tree on the first attempt.** This worktree (`.claude/worktrees/agent-a4448b2f9b221b586/`) is a subdirectory of the main repo (`/Users/tema/Desktop/subscription_bot`), which is the only project Railway's global CLI config (`~/.railway/config.json`) has linked. Running a bare `railway up --service web` from inside the worktree uploaded the **main repo's** working tree (which does not have any of this task's commits — they live only on this worktree's branch) rather than the worktree's own files. This was caught by comparing the deployed `index.html`'s `Last-Modified` header (still `Mon, 03 Aug`) against the local file's real edit time (`Aug 4 18:49`), and confirmed by directly grepping the main repo's `frontend/index.html` for the old build marker (still present, 4 occurrences). No harm was done to production — the main repo's committed state doesn't include the new migration file either, so `alembic upgrade head` was a no-op on that first deploy, and the running app was functionally unchanged from before. Re-ran as `railway up . --path-as-root --service web` (explicitly forcing the current directory as the upload root) — this correctly picked up the worktree's files, and the second deploy's logs confirmed the real migration applying (`66f2f9351e47 -> 2e324d5170b9`) and the new build marker serving live.

**Local `.venv` was not present in the worktree** (gitignored, not carried into `git worktree add`). Created a fresh venv with Homebrew's `python3.12` (matching the project's intended Python version; system `python3` was 3.14, which risked wheel-compatibility issues with the pinned dependency versions) and installed `requirements.txt` into it. Confirmed connectivity to the same local `subbot_test` Postgres database the main checkout uses before running any tests.

## User Setup Required

None - no external service configuration required.

## Pending Human Verification

Per the plan's `<verification>` section, the following cannot be automated and must be checked live in Telegram:

1. Шаг 2 (Screen B, `botSetupWaiting`): after tapping «Готово, я скопировал токен», a message from the platform bot arrives in its own chat with the waiting-for-token copy.
2. Tapping «Открыть чат с ботом» opens that chat (via `tg.openTelegramLink`) instead of closing the Mini App.
3. Pasting a real BotFather token edits that waiting message in place to "✅ Токен получен" and the flow advances to Шаг 3 (admin-rights screen).
4. Pasting garbage/invalid text leaves the waiting message untouched and shows the existing `_TOKEN_INVALID_MESSAGE` error copy (unchanged behavior, verified only by code diff in this session, not live).

## Next Phase Readiness

- Deployed and confirmed live (build `20260804a`, migration `2e324d5170b9` applied to production Postgres).
- No blockers. The four pending-human-verification items above are the only remaining gap before this fix can be considered fully closed.

---
*Phase: 260804-psh*
*Completed: 2026-08-04*

## Self-Check: PASSED

All 10 claimed files confirmed present on disk; all 4 task commit hashes (`1098dde`, `5bb4e42`, `5ff4f68`, `3bd613d`) confirmed present in `git log`.
