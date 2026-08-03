---
phase: quick-260803-ng7
plan: 01
subsystem: onboarding
tags: [backend, frontend, vanilla-js, telegram-mini-app, fastapi, white-label-bot, routing]

# Dependency graph
requires:
  - phase: phase-05-white-label-per-blogger-bots
    provides: per-blogger BloggerBot rows + blogger_bot_service.get_blogger_bot resolver, ALLOWED_UPDATES my_chat_member delivery, channel_service.is_still_admin
provides:
  - Onboarding sequence reordered so a blogger connects their OWN subscriber-facing bot (Шаг 1-3) BEFORE channel connection (Шаг 4), so they only ever grant channel-admin rights to ONE bot, never Portal
  - channel_preview / _live_bot_is_admin / _refresh_channel_cache repointed from the platform bot singleton to the blogger's own resolved Bot
  - New onboarding-phase admin gate (_live_bot_is_admin_of_any_promoted_channel) that answers Шаг 3's "is the bot now a channel admin" question before any channel is linked, with inverted fail-CLOSED polarity
  - Screen C (bot-setup-admin) channel-free copy variant for onboarding, add-admin instructions alert repointed at the blogger's own bot
affects: [phase-05-white-label-per-blogger-bots, future onboarding/Settings frontend work touching resolveNonBloggerEntry/showScreen/goBack/renderBotSetupAdminScreen]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "botSetupEntry provenance flag (mirrors previewEntry/cabinetEntry): nullable-string-like module-level var recording HOW the current bot-setup screen was entered ('settings' | 'onboarding'), read by showScreen() (step-subtitle blanking + back-button visibility), goBack() (navigation target), and the Screen D CTA (forward-advance vs. return-to-settings) -- lets one screen set serve two entry points with zero duplicated markup"
    - "Inverted fail-safe polarity for an onboarding ADVANCE gate: _live_bot_is_admin_of_any_promoted_channel fails CLOSED (False) on every error/ambiguity, the opposite of this file's other two live-admin-recheck helpers (_live_bot_is_admin, _live_bot_is_channel_admin), which fail OPEN (True) because they gate a post-hoc removal banner, not an irreversible onboarding step"

key-files:
  created: []
  modified:
    - app/api/blogger.py
    - tests/test_onboarding_details.py
    - tests/test_settings_and_gate.py
    - frontend/app.js
    - frontend/index.html

key-decisions:
  - "D-01 (locked, CONTEXT.md): no fallback-to-platform-bot branch added at any of the three repointed call sites -- an active BloggerBot row is assumed to exist by the time channel_preview/_live_bot_is_admin/_refresh_channel_cache run, since bot setup now always precedes channel connection"
  - "D-02 (locked): sequential 1-7 step numbering across the WHOLE onboarding, one SCREEN_META table (not forked) with a showScreen() guard blanking the subtitle for the Settings re-entry case"
  - "D-03 (locked): mandatory, no skip/opt-out/stay-on-Portal branch anywhere in the reordered flow. The one fail-open path (resolveNonBloggerEntry's bot-setup-status probe failure falling through to the channels screen) is NOT an opt-out -- it is the plan's own explicit fail-open requirement so a broken status probe can never trap a blogger behind a screen, and it still leaves the blogger needing to connect their own bot before a channel shows any admin-recheck signal"
  - "_live_bot_is_admin_of_any_promoted_channel's error polarity is deliberately inverted relative to the file's other two live-admin helpers -- documented inline with the reasoning (spurious True walks a blogger past an incomplete step; spurious False only costs one more 2.5s poll)"
  - "Existing test_status_returns_active_with_bot_username_no_live_call_until_active (tests/test_bot_token_intake.py) required no changes -- it seeds zero BotChannelMembership rows, so the new zero-candidates cheap path (False, no Telegram call) produces byte-identical assertions to before this task"

requirements-completed: [QUICK-260803-ng7]

coverage:
  - id: D1
    description: "GET /api/blogger/bot-setup-status returns bot_is_channel_admin=true for an active own bot with no channel linked yet, when a live is_still_admin check on a channel this user promoted it into succeeds"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py::test_bot_setup_status_true_when_no_channel_linked_but_live_admin_of_promoted_channel"
        status: pass
    human_judgment: false
  - id: D2
    description: "Same gate fails CLOSED (false), not the fail-safe true used elsewhere, when the live admin check errors"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py::test_bot_setup_status_false_when_no_channel_linked_and_live_check_errors"
        status: pass
    human_judgment: false
  - id: D3
    description: "Zero BotChannelMembership administrator rows -> false, and makes NO Telegram call at all (cheap path)"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py::test_bot_setup_status_false_and_no_telegram_call_with_zero_administrator_rows"
        status: pass
    human_judgment: false
  - id: D4
    description: "channel_preview, the settings channel-cache refresh, and the settings live bot-admin recheck all route through the blogger's own bot, never the platform bot singleton, for channel operations"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: unit
        ref: "tests/test_onboarding_details.py + tests/test_settings_and_gate.py (repointed get_blogger_bot mocks, all existing assertions preserved)"
        status: pass
      - kind: other
        ref: "grep -c get_blogger_bot app/api/blogger.py -> 8 (non-zero)"
        status: pass
    human_judgment: false
  - id: D5
    description: "Onboarding sequence reorder, 1-7 renumbering, Screen C channel-free variant, add-admin alert repoint, and build marker bump are all code-shape-verified"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: other
        ref: "node --check frontend/app.js; grep -c 'из 7' -> 7; build marker 20260803h x4, 20260803g x0, 'Шаг 1 из 4' x0, platformBotUsername x0"
        status: pass
    human_judgment: false
  - id: D6
    description: "The end-to-end own-bot discovery chain, the Шаг 4 channel picker showing the promoted channel with the correct add-admin alert, and the Шаг 6 preview card actually work live in real Telegram"
    requirement: "QUICK-260803-ng7"
    verification:
      - kind: manual_procedural
        ref: "Pending Human Verification section below (plan's <verification> human-check block, copied verbatim)"
        status: unknown
    human_judgment: true
    rationale: "This chain (my_chat_member webhook delivery, upsert_membership, the live is_still_admin gate, and three repointed Telegram API call sites) was verified in code during planning but has never once been exercised live end-to-end with a blogger's own bot. No automated test in this repo can prove real Telegram delivery."

# Metrics
duration: ~55min
completed: 2026-08-03
status: complete
---

# Phase quick-260803-ng7: Reorder Onboarding — Connect Own Bot Before Channel Connection Summary

**Blogger onboarding reordered so connecting the blogger's own subscriber-facing bot (Шаг 1-3) happens BEFORE channel connection (Шаг 4) — three backend Telegram call sites repointed from the platform bot to the blogger's own bot, plus a new onboarding-phase admin gate with intentionally inverted fail-safe polarity**

## Performance

- **Duration:** ~55 min
- **Completed:** 2026-08-03T13:24:21Z
- **Tasks:** 3
- **Files modified:** 5 (app/api/blogger.py, tests/test_onboarding_details.py, tests/test_settings_and_gate.py, frontend/app.js, frontend/index.html) + 1 created (this SUMMARY.md)

## Accomplishments

**Task 1 (backend):**
- `channel_preview`, `_live_bot_is_admin`, and `_refresh_channel_cache` in `app/api/blogger.py` now resolve the blogger's own Bot via `blogger_bot_service.get_blogger_bot` instead of the platform bot singleton — under the reordered onboarding Portal is never a member of the channel at all
- New `_live_bot_is_admin_of_any_promoted_channel` helper, wired into `get_bot_setup_status` for the no-channel-linked branch: answers "is this blogger's own bot a live administrator of ANY channel this Telegram user promoted it in", making the Шаг 3 poll advance work when `blogger.channel_chat_id` is still NULL
- Error polarity for that new helper is deliberately INVERTED relative to the file's other two live-admin-recheck helpers — documented inline
- No fallback-to-platform-bot branch added anywhere (D-01); the two legitimate platform-bot uses (compliance-incomplete DM, blogger support forward) are untouched, with a short "do not repoint" comment added at each
- Repointed `tests/test_onboarding_details.py` and `tests/test_settings_and_gate.py` to also monkeypatch `get_blogger_bot` (pattern from `tests/test_dashboard.py:77`) wherever they mock `bot.get_chat`/`get_file`/`download_file`/`channel_service.is_still_admin`, and added 3 new tests for the new gate's true/false/zero-rows-cheap-path behaviors

**Task 2 (frontend reorder + renumbering):**
- New `botSetupEntry` module-level flag (`"settings"` | `"onboarding"`), mirroring the `previewEntry`/`cabinetEntry` idiom exactly
- `SCREEN_META` renumbered to the sequential 1-7 scheme (D-02): bot-setup screens Шаг 1-3, channels Шаг 4, about Шаг 5, price Шаг 6, compliance Шаг 7
- `showScreen()` blanks the step subtitle for the four bot-setup screens when not in the current onboarding run (Settings re-entry keeps its blank subtitle exactly as before)
- `resolveNonBloggerEntry()` now fetches `GET /api/blogger/bot-setup-status` BEFORE the channels fetch: a first-time blogger (own bot not yet `"active"`) lands on the instructions screen (Шаг 1); an active blogger falls through to today's channels path unchanged; a probe failure fails OPEN to the channels path (D-03: never trap a blogger behind a broken probe)
- Custom back button gains a `botSetupInstructionsBackVisible` exception (mirrors `cabinetLinkBackVisible`) so the Settings-row re-entry keeps a working back button even though `botSetupInstructions` is now in `NO_BACK_SCREENS`
- `goBack()`'s bot-setup branch routes back to the instructions screen (not Settings) during onboarding
- Screen D's CTA (`botSetupDoneButton`) advances FORWARD to the channel picker during onboarding (flash-free fetch→render→show, mirrors `goBack()`'s established pattern) and returns to Settings otherwise; its label switches between "Продолжить"/"Готово" accordingly
- `initApp()`'s `start_param`-owner branch left byte-for-byte unchanged, with a comment recording why

**Task 3 (Screen C channel-free variant + Portal-naming fix + build marker):**
- `#bot-setup-admin-section` now has two `.hidden`-toggled copy variants: the existing channel-specific paragraph/card/deep-link (Settings re-entry, channel linked) and a new generic bot-only paragraph (onboarding, no channel data exists yet) — one section, no duplicated markup
- `renderBotSetupAdminScreen()` branches on `botSetupEntry === "onboarding"` (defensively also on a missing `channel_chat_id`); `botSetupOpenChannel`'s click handler gets a matching no-op guard
- `openAddAdminInstructions()` (reached from the channel-picker screen and its empty state, now Шаг 4) repointed at the blogger's own bot username from `lastBotSetupStatus`, never the platform bot's — the now-orphaned `platformBotUsername` variable and its `initApp()` assignment deleted; the backend's `platform_bot_username` field left alone for other clients
- Empty-state copy corrected (no more "no BotFather needed" claim) and the pre-JS first-paint `<title>`/header defaults updated to name Шаг 1 of the new order
- Build marker bumped to `20260803h` at all 4 sync points
- Comment added above `renderSetupChecklist()` recording that its Settings-only "n из 4" widget is deliberately NOT part of the 1-7 onboarding renumbering

## Task Commits

Each task was committed atomically:

1. **Task 1: Repoint channel-facing Telegram calls at the blogger's own bot, and make the bot-admin gate work before a channel is linked** - `5f7d568` (feat)
2. **Task 2: Reorder the onboarding sequence and renumber every step to the 1-7 scheme** - `72cf58d` (feat)
3. **Task 3: Make Screen C channel-free during onboarding, stop naming Portal in the add-admin instructions, and bump the build marker** - `82475a8` (feat)

**Plan metadata:** committed by orchestrator (docs: complete plan) — per this executor's instructions, docs artifacts (SUMMARY.md, STATE.md, PLAN.md, CONTEXT.md) are NOT committed by this agent.

## Files Created/Modified

- `app/api/blogger.py` — `channel_preview`/`_live_bot_is_admin`/`_refresh_channel_cache` repointed at `get_blogger_bot`; new `_live_bot_is_admin_of_any_promoted_channel` helper; `get_bot_setup_status` branches on `channel_chat_id is not None`; short "leave alone" comments at the two legitimate platform-bot call sites
- `tests/test_onboarding_details.py` — `_install_mock_get_chat` also monkeypatches `get_blogger_bot`; one same-chat-id cache-hit test updated to install that mock too
- `tests/test_settings_and_gate.py` — new `_mock_get_blogger_bot` helper applied to 10 existing tests; 2 new seeding helpers (`_seed_active_blogger_bot`, `_seed_promoted_channel_membership`) plus 3 new tests for the onboarding-phase gate
- `frontend/app.js` — `botSetupEntry` flag; `SCREEN_META` renumbering; `showScreen()`/`goBack()`/custom-back-button/Screen-D-CTA branching; `resolveNonBloggerEntry()` bot-setup-status probe; `renderBotSetupAdminScreen()` two-variant branching; `openAddAdminInstructions()` repoint; `platformBotUsername` removed
- `frontend/index.html` — Screen C's two copy variants + new element ids; empty-state copy fix; first-paint title/header defaults; build marker → `20260803h` (4 spots)

## Decisions Made

(see `key-decisions` in frontmatter above — repeated here for the human-readable body)

- No fallback-to-platform-bot branch anywhere (D-01, locked)
- Single `SCREEN_META` table with a re-entry subtitle guard, not two forked tables (D-02, locked)
- No skip/opt-out branch; the bot-setup-status probe's failure path falls open to the existing channels screen rather than trapping the blogger, per the plan's own explicit instruction (D-03, locked)
- Inverted fail-CLOSED polarity for the new onboarding-advance gate, documented inline with the reasoning
- `test_status_returns_active_with_bot_username_no_live_call_until_active` needed no changes — its zero-membership-row setup already produces the correct new-code result

## Deviations from Plan

None — plan executed exactly as written, including the three findings the planner surfaced (Screen C deadlock fix with inverted polarity, the third `channel_preview` call site, and the three test files' bot mocks). One test not explicitly named by the plan (`test_reselecting_same_channel_preserves_compliance_data`) also needed the `get_blogger_bot` mock installed, because `channel_preview` now resolves the bot unconditionally before calling `fetch_and_cache_channel`, even on that test's same-chat-id cache-hit path which never actually reaches Telegram. This is squarely within the plan's own "Repair the now-broken existing tests" instruction (Rule 1 — auto-fixed a test broken by this task's own change, not a new behavior).

## Issues Encountered

None. All automated verification gates (pytest, `node --check`, all grep checks) passed after the deviation above was fixed.

## User Setup Required

None — no external service configuration required. Deploy is the existing Railway static-serve pipeline; no new environment variables or migrations.

## Pending Human Verification (NOT proven by automation)

Copied verbatim from the plan's `<verification>` human-check block — do not consider this task done without these:

Three things in this change cannot be proven by any automated test in this repo, because they depend on real Telegram delivery. Do not report success without them.

1. **The discovery chain, end to end (highest risk).** Every link was verified in code during planning but the chain has never once been exercised live with a blogger's OWN bot. On a real test channel with Portal NOT an admin: complete Шаг 1-2, then at Шаг 3 add the newly-created bot as channel administrator via Telegram's «Администраторы → Добавить администратора» flow. Screen C must flip to «Готово» within ~3 seconds and advance itself. **If it hangs:** check whether the `my_chat_member` update arrived at `/webhook/telegram/blogger/{secret}` at all (Railway logs), and whether the promotion produced an `IS_NOT_MEMBER >> ADMINISTRATOR` transition — adding the bot as a plain member first and promoting after produces `MEMBER >> ADMINISTRATOR`, which no registered handler matches. That gap is pre-existing and deliberately not fixed here; it is named so this is a two-minute diagnosis instead of an hour.

2. **Шаг 4 shows the channel.** After Шаг 3 auto-advances, the channel picker must list the channel the blogger just granted their own bot admin on. This is what proves `upsert_membership` fired with the right `added_by_user_id`. Then confirm the «Добавить бота админом» alert names the blogger's own bot, not Portal.

3. **Шаг 6's preview card still renders.** The price screen's channel preview goes through `channel_preview`, whose Telegram call now runs on the blogger's own bot. Confirm the channel title and photo appear. A blank or errored card means the own-bot repoint in Task 1 did not take.

Also worth one pass: open Settings → «Свой бот» as an already-published blogger and confirm the flow still shows the channel card on Screen C, shows no step-number subtitle, and that its back button and «Готово» both return to Settings — the Settings entry point must not have regressed while being relocated.

**Regression risk context:** this touches Phase 5 territory (white-label per-blogger bots) which has only partial live human verification so far this session, and this is a larger, riskier change than the earlier quick tasks in this session (screen reordering, multiple backend call-site changes). Deploy and confirm the on-screen build marker reads `20260803h` before testing anything above — a stale marker means the WebView is still serving the old bundle and any result would be meaningless.

## Next Phase Readiness

- All three tasks' automated gates are complete and committed (280/280 pytest passing, up from the pre-task 277; `node --check` clean; all grep verification checks pass).
- Blocking item before this can be considered fully verified: the human-check list above must be walked through live in Telegram against a deployed build showing marker `20260803h`.
- No architectural follow-ups identified. The pre-existing `MEMBER >> ADMINISTRATOR` handler gap (named in human-check item 1) was deliberately not widened — out of scope for this task, flagged for fast diagnosis if it causes a live hang.

---
*Phase: quick-260803-ng7*
*Completed: 2026-08-03*

## Self-Check: PASSED

- FOUND: app/api/blogger.py
- FOUND: frontend/app.js
- FOUND: frontend/index.html
- FOUND: tests/test_onboarding_details.py
- FOUND: tests/test_settings_and_gate.py
- FOUND: commit 5f7d568 (Task 1)
- FOUND: commit 72cf58d (Task 2)
- FOUND: commit 82475a8 (Task 3)
