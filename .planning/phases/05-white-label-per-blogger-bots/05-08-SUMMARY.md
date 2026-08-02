---
phase: 05-white-label-per-blogger-bots
plan: 08
subsystem: bot
tags: [sqlalchemy, aiogram, page-url, white-label, gap-closure]

# Dependency graph
requires:
  - phase: 05-02
    provides: "app/services/blogger_bot.py: get_row, BloggerBot status state machine"
  - phase: 05-04
    provides: "sweep_expired_resubmissions/sweep_renewal_grace resolve per-blogger bot via blogger_bot_service.get_blogger_bot before channel_access.revoke"
provides:
  - "app/services/blogger_bot.get_active_row: active-only BloggerBot lookup by blogger_id, reuses get_row"
  - "app/services/blogger_service.resolve_page_bot_username: single source of the page_url bot username for both get_settings and publish"
  - "get_settings(session, blogger) — now async, session-aware"
  - "CHAT_ADMIN_REQUIRED investigation finding (downstream symptom of the page_url gap, plus one newly-found separate bug in app/api/subscriber.py's get_invite_link)"
affects: [05-white-label-per-blogger-bots]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Single-resolution-helper pattern: two call sites that must never diverge (get_settings page_url, publish page_url) both call one shared resolve_page_bot_username helper rather than each querying BloggerBot independently"

key-files:
  created:
    - tests/test_page_url_bot_aware.py
  modified:
    - app/services/blogger_bot.py
    - app/services/blogger_service.py
    - app/api/blogger.py

key-decisions:
  - "get_settings converted from sync def(blogger) to async def(session, blogger) — the fix brief assumed it was already async/session-aware, but it was in fact fully sync with no session; this forced updating all 5 call sites in app/api/blogger.py, not a scope change, a corrected understanding of the starting state"
  - "resolve_page_bot_username falls back to the platform bot for FOUR distinct states (no row, pending, revoked, active-row-with-null-username) rather than a simple None check — an active row with no bot_username on record cannot build a valid t.me link, so it must fall back exactly like the no-bot case"
  - "Task 2's CHAT_ADMIN_REQUIRED investigation is code-grounded (direct grep + read of every grant/revoke/invite call site), not a database-state guess — found the two revoke sweep sites are already correctly blogger-bot-aware, but also found ONE genuinely separate bug on a grant-adjacent path (app/api/subscriber.py's get_invite_link), flagged for its own follow-up plan per the task's explicit instruction not to fix it here"

requirements-completed: [D-02, D-10]

coverage:
  - id: D1
    description: "get_active_row returns a BloggerBot row only when its status == active; None for no-row, pending, or revoked"
    requirement: "D-02"
    verification:
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_get_active_row_returns_row_only_when_active"
        status: pass
    human_judgment: false
  - id: D2
    description: "resolve_page_bot_username returns the blogger's own active bot_username when adopted; falls back to the platform bot_username for no-bot, revoked, pending, and active-row-with-null-username"
    requirement: "D-02"
    verification:
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_resolve_page_bot_username_returns_own_bot_when_active"
        status: pass
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_resolve_page_bot_username_falls_back_when_no_bot_row"
        status: pass
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_resolve_page_bot_username_falls_back_when_revoked"
        status: pass
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_resolve_page_bot_username_falls_back_when_pending"
        status: pass
      - kind: unit
        ref: "tests/test_page_url_bot_aware.py::test_resolve_page_bot_username_falls_back_when_active_row_username_none"
        status: pass
    human_judgment: false
  - id: D3
    description: "GET /api/blogger/settings' page_url reflects the blogger's own active bot when adopted, the platform bot otherwise, and None when slug is None"
    requirement: "D-02"
    verification:
      - kind: integration
        ref: "tests/test_page_url_bot_aware.py::test_get_settings_page_url_uses_own_bot_when_active"
        status: pass
      - kind: integration
        ref: "tests/test_page_url_bot_aware.py::test_get_settings_page_url_uses_platform_bot_when_no_bot"
        status: pass
      - kind: integration
        ref: "tests/test_page_url_bot_aware.py::test_get_settings_page_url_is_none_when_slug_is_none"
        status: pass
    human_judgment: false
  - id: D4
    description: "publish()'s returned page_url reflects the blogger's own active bot when adopted, the platform bot otherwise (regression, matches existing test_publish.py assertion)"
    requirement: "D-02"
    verification:
      - kind: integration
        ref: "tests/test_page_url_bot_aware.py::test_publish_returned_page_url_uses_own_bot_when_active"
        status: pass
      - kind: integration
        ref: "tests/test_page_url_bot_aware.py::test_publish_returned_page_url_uses_platform_bot_when_no_bot"
        status: pass
      - kind: integration
        ref: "tests/test_publish.py::test_publish_with_empty_compliance_fields_succeeds_and_returns_deep_link"
        status: pass
    human_judgment: false
  - id: D5
    description: "Full existing test suite (252 tests) stays green — no route regressed by the async get_settings signature change"
    verification:
      - kind: unit
        ref: "python -m pytest -q (252 passed)"
        status: pass
    human_judgment: false
  - id: D6
    description: "CHAT_ADMIN_REQUIRED revoke-failure question is answered from code, grounded in a grep of every grant/revoke/invite call site"
    requirement: "D-10"
    verification:
      - kind: manual
        ref: "See 'CHAT_ADMIN_REQUIRED investigation' section below"
        status: pass
    human_judgment: true

duration: 20min
completed: 2026-08-02
status: complete
---

# Phase 05 Plan 08: page_url Bot Mismatch + CHAT_ADMIN_REQUIRED Investigation Summary

**Both page_url construction sites (`get_settings`, `publish`) now resolve a blogger's own active white-label bot username via one shared `resolve_page_bot_username` helper instead of hardcoding the platform bot, closing the D-02 gap where a blogger who'd fully set up "Свой бот" still shared a platform-bot deep link with subscribers; a code-grounded investigation found the CHAT_ADMIN_REQUIRED revoke failure is a downstream symptom of that same gap (not a bug in the revoke sweeps), but surfaced one genuinely separate bug on an unrelated subscriber-facing invite-link path.**

## Performance

- **Duration:** ~20 min (investigation + implementation)
- **Completed:** 2026-08-02T01:58:00Z
- **Tasks:** 2 (Task 1 `tdd="true"` RED→GREEN, Task 2 investigation/documentation-only)
- **Files modified:** 1 created (tests/test_page_url_bot_aware.py), 3 modified (app/services/blogger_bot.py, app/services/blogger_service.py, app/api/blogger.py)

## Accomplishments

- Added `get_active_row(session, blogger_id)` to `app/services/blogger_bot.py`: reuses the existing `get_row` query verbatim, returns the row only when `status == "active"`, `None` otherwise (no-row, pending, revoked) — mirrors `get_active_bot_credentials`' active-only discipline (T-05-08-02).
- Added `resolve_page_bot_username(session, blogger)` to `app/services/blogger_service.py`: the single source both page_url sites now call. Returns the blogger's own `bot_username` for an active row with a non-empty username; falls back to `settings.bot_username` for all four other states (no row, pending, revoked, active-row-with-null-username).
- Converted `get_settings` from `def get_settings(blogger) -> dict` (sync, no session) to `async def get_settings(session, blogger) -> dict`, replacing the hardcoded `settings.bot_username` interpolation with the resolved username. Updated all 5 call sites in `app/api/blogger.py` (the `/settings` route, `change_price`, `update_compliance`, `upload_background`, `remove_background`) to `await` the new signature — confirmed via grep that exactly 5 call sites exist project-wide, none missed.
- Updated `publish()`'s returned `page_url` to resolve through the same helper before interpolation, guaranteeing the two sites can never diverge (both call `resolve_page_bot_username`, neither queries `BloggerBot` independently).
- 13 new tests in `tests/test_page_url_bot_aware.py`: unit coverage for `get_active_row` (active/pending/revoked/no-row) and `resolve_page_bot_username` (all 5 states), plus integration coverage for both page_url sites (`GET /api/blogger/settings` and `POST /api/blogger/publish`) across own-active-bot / no-bot / slug-none states. Full suite (252 tests, up from 239) stays green.
- Investigated the CHAT_ADMIN_REQUIRED revoke failure from code (Task 2) — see dedicated section below.

## Task Commits

Task 1 followed the plan's `tdd="true"` RED→GREEN flow:

1. **RED:** `cbbf89d` (test) — 13 failing tests (AttributeError on `get_active_row`/`resolve_page_bot_username`, confirmed genuinely absent, not a test-authoring bug)
2. **GREEN:** `e4c37e7` (feat) — `get_active_row`, `resolve_page_bot_username`, async `get_settings`, updated `publish()`, 5 awaited call sites in `app/api/blogger.py`

Task 2 produced no code changes (investigation + documentation only, per its own `<files>` spec) — its output is this SUMMARY's "CHAT_ADMIN_REQUIRED investigation" section, committed as part of this plan's final docs commit.

## Files Created/Modified

- `tests/test_page_url_bot_aware.py` — 13 tests: `get_active_row` (4), `resolve_page_bot_username` (5), `get_settings` page_url via HTTP (3), `publish()` page_url via HTTP (2)
- `app/services/blogger_bot.py` — new `get_active_row(session, blogger_id)`, reuses `get_row`
- `app/services/blogger_service.py` — new `resolve_page_bot_username(session, blogger)`; `get_settings` converted sync→async with a `session` parameter; `publish()` resolves the same helper before building its returned page_url
- `app/api/blogger.py` — 5 `get_settings` call sites updated to `await blogger_service.get_settings(session, blogger)`

## Decisions Made

- `resolve_page_bot_username` treats "active row but `bot_username` is `None`" as a fifth distinct fallback case, not folded into the no-row case — an active `BloggerBot` row can in principle exist with no username on record (e.g. a Telegram `getMe` response that omitted it), and interpolating `None` into a `t.me/None?startapp=...` link would be worse than falling back to the platform bot.
- The fix brief (plan context) assumed `get_settings` was already `async def get_settings(session, blogger)`. Read directly, it was fully synchronous with no session parameter at all — confirmed this via reading the actual file before touching it, not assumed. This is why Task 1 required a 5-call-site migration in `app/api/blogger.py`, not scope creep, a corrected premise.
- Combined the RED test file into a single commit (13 tests spanning both the unit-level `get_active_row`/`resolve_page_bot_username` coverage and the two integration-level page_url sites) rather than splitting further — the plan's `<behavior>` block fully specified every state upfront, mirroring Plans 02/07's established precedent for this exact situation.

## CHAT_ADMIN_REQUIRED investigation

**Question:** is the `CHAT_ADMIN_REQUIRED` failure Артём hit ("Не удалось закрыть доступ подписчику ... CHAT_ADMIN_REQUIRED") when a sweep tried `channel_access.revoke()` a separate code bug, or a downstream symptom of the page_url gap this plan fixes?

**Method:** grepped every `channel_access.grant(`/`revoke(`/`revoke_invite_link(` call site plus any direct `create_chat_invite_link`/`ban_chat_member`/`unban_chat_member` usage, then read each call site to confirm exactly which `bot` object is passed.

**Findings, call site by call site:**

1. **`app/services/subscription_service.py` lines 316 and 650 (`sweep_expired_resubmissions`, `sweep_renewal_grace`) — the two `channel_access.revoke()` call sites, i.e. the exact code path behind the failure Артём hit.** Both already resolve `blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)` per-iteration and pass that resolved `blogger_bot` into `channel_access.revoke(blogger_bot, ...)`. **Confirmed: these do NOT use the platform bot.** This matches the plan's preliminary finding — no code change needed, no bug here.
2. **`app/services/receipt_service.py` line 326 (`channel_access.grant`)** — `bot` is a parameter of `submit_receipt(session, bot, ...)`. Its only caller is `app/bot/handlers.py::_handle_incoming_receipt`, called from `on_receipt_document`/`on_receipt_photo`, both of which receive `bot` via aiogram's dependency injection from whichever `Bot` instance `app/main.py`'s shared `Dispatcher` (`dp`) was fed via `feed_update(bot=..., update=...)` — the platform route feeds the platform bot, the per-blogger webhook route (`/webhook/telegram/blogger/{webhook_secret}`) feeds the resolved blogger bot. **Already correctly bot-aware, automatically, with no explicit per-call resolution needed** — whichever bot the subscriber's message physically arrived through is the one used to grant.
3. **`app/bot/handlers.py` line 172 (`channel_access.revoke_invite_link`, the join-detection handler `on_subscriber_joined`)** — same shared-Dispatcher injection as #2 (`bot: Bot` handler parameter). **Already correctly bot-aware.**
4. **`app/services/subscriber_service.py` line 242 (`mint_invite_link`, `channel_access.grant`)** — `bot` is a parameter passed in by the caller, **not** aiogram-injected (this function is called directly from an HTTP route, not a Telegram update handler). Its only caller is `app/api/subscriber.py`'s `get_invite_link` route (line 163), which imports `from app.bot.bot import bot` (**the platform bot singleton**, line 28) and passes it verbatim — **it never resolves the blogger's own bot via `blogger_bot_service.get_blogger_bot`.**

**Conclusion:**

(a) **The two revoke sites behind Артём's exact CHAT_ADMIN_REQUIRED failure are already blogger-bot-aware — no separate code bug there.** The failure is a **downstream symptom of the page_url gap** this plan's Task 1 fixes: with `page_url` pointing at the platform bot before this fix, a subscriber's whole flow (accept offer, submit receipt, join channel) ran through the platform bot's session and channel-admin standing, while the sweep later resolved and used the **blogger's own** bot (correctly, per D-10) to attempt the revoke. Telegram's `CHAT_ADMIN_REQUIRED` is its literal response when the calling bot itself lacks admin rights in that chat — the platform bot and the blogger's own bot are two independent Telegram bot accounts that must **each** be separately confirmed as admin in the same channel (the platform bot for onboarding/channel-discovery/live-admin-polling; the blogger's own bot for subscriber-facing grant/revoke). Nothing in the code guarantees both are admin simultaneously — the most likely explanation is the blogger's own bot's channel-admin status was never solidly (re-)confirmed after provisioning in the specific test run that hit this failure, consistent with `_live_bot_is_channel_admin`'s live re-check only running from the Settings/bot-setup-status poll, not being enforced at revoke time.

(b) **However, a genuinely separate code bug was found on a different, grant-adjacent subscriber-facing path** — **`app/api/subscriber.py` lines 28 and 163 (`get_invite_link` route, `POST /api/subscriber/invite-link`)**. This route hardcodes the platform bot singleton instead of resolving the blogger's own active bot via `blogger_bot_service.get_blogger_bot(session, blogger.id)` before calling `mint_invite_link`/`channel_access.grant`. Concretely: the "Перейти в канал" retry-tap flow (minting a fresh invite link when a subscriber's original link is already spent) always uses the platform bot's admin standing in the channel, never the blogger's own bot, even for a blogger who has fully adopted white-label. **Per this task's explicit instruction, this is flagged, not fixed, in this plan** — it needs its own follow-up plan (would mirror Plan 04/05's `get_blogger_bot` + `BloggerBotNotConfiguredError`/`CorruptTokenError` resolve-and-skip pattern already established for the sweep and review-DM call sites).

## Deviations from Plan

### Auto-fixed Issues

None — Task 1's implementation matched the plan's `<action>`/`<behavior>` spec on the first pass (including the 5-call-site async migration the plan's own note anticipated as a likely correction to the fix brief's premise).

### Newly Found Issues (documented, not auto-fixed — Rule 4 territory, requires its own plan)

**1. `app/api/subscriber.py`'s `get_invite_link` route hardcodes the platform bot instead of resolving the blogger's own bot**
- **Found during:** Task 2's CHAT_ADMIN_REQUIRED investigation (grep of every grant/revoke/invite call site)
- **Files:** `app/api/subscriber.py` line 28 (`from app.bot.bot import bot`), line 163 (`subscriber_service.mint_invite_link(session, bot, subscriber, blogger)`)
- **Why not fixed here:** Task 2's scope is explicitly investigation + documentation only ("do NOT fix it in this plan; this plan's scope is page_url + this investigation"). This is a genuine white-label completeness gap (D-02/D-10) parallel to, but independent of, this plan's page_url fix — it affects a specific retry-tap invite-link mint, not the initial receipt-intake grant (which is already correctly bot-aware via aiogram's per-request bot injection, see finding #2 above).
- **Recommended follow-up:** a small gap-closure plan mirroring Plan 04/05's established pattern — resolve `blogger_bot_service.get_blogger_bot(session, blogger.id)` before calling `mint_invite_link`, catching `(BloggerBotNotConfiguredError, CorruptTokenError)` to fall back to the platform bot (or a clear error) exactly as the sweep functions already do.

## Issues Encountered

None beyond the newly-found issue documented above (out of this plan's scope by the plan's own explicit instruction).

## User Setup Required

None — pure code fix, no new environment variables or external service configuration. Requires a normal deploy (Railway `railway up --service web`) for the page_url fix to take effect in production.

## Next Phase Readiness

- The D-02 page_url gap is closed: an active-bot blogger's shared subscription link now correctly routes through their own bot on both surfaces (Settings screen, publish() response).
- The CHAT_ADMIN_REQUIRED question Артём hit is resolved from code — re-running the real-device UAT with this fix deployed should confirm subscribers now route through the blogger's own bot from the start, and that a fresh confirmation of the blogger's own bot's channel-admin status (via the Settings bot-setup-status poll) resolves the revoke failure without any further code change.
- A follow-up gap-closure plan is recommended for `app/api/subscriber.py`'s `get_invite_link` route (see "Newly Found Issues" above) before it's considered fully white-label-complete.

---
*Phase: 05-white-label-per-blogger-bots*
*Completed: 2026-08-02*

## Self-Check: PASSED

All created/modified files (tests/test_page_url_bot_aware.py, app/services/blogger_bot.py, app/services/blogger_service.py, app/api/blogger.py, this SUMMARY.md) and task commits (cbbf89d, e4c37e7) verified present on disk / in git log.
