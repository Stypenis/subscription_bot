---
phase: 02-subscriber-payment-access
plan: 04
subsystem: payments
tags: [aiogram-chat-member, aiogram-fastapi-lifespan, sqlalchemy]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: "Plan 02: channel_access.grant/revoke/is_member, Subscription.invite_link/joined_at. Plan 03: subscription_service.reject_payment (resubmission_deadline), Payment.blogger/Payment.subscriber relationships, review_router IDOR pattern."
provides:
  - "app/main.py::ALLOWED_UPDATES + FastAPI lifespan startup hook self-registering the Telegram webhook (fixes 02-RESEARCH.md Hard Problem 2's chat_member delivery gap)"
  - "app/bot/handlers.py::on_subscriber_joined -- chat_member join-detection handler, revokes the exact stored invite link on join, stamps Subscription.joined_at"
  - "app/services/channel_access.py::revoke_invite_link -- Bot API revoke_chat_invite_link wrapped in the ACCESS-03 failure-notify discipline"
  - "app/services/subscription_service.py::sweep_expired_resubmissions -- PAY-06 terminal revoke for lapsed, un-resubmitted rejected payments"
  - "app/config.py::Settings.public_base_url -- optional env var powering the self-healing webhook registration"
affects: [subscriber-cabinet-phase-3, phase-3-scheduler]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "FastAPI lifespan context manager (not the deprecated @app.on_event) for one-time startup work -- first use of this shape in the codebase"
    - "A narrow, purpose-built delegation from a bot handler to its owning service module's wrapper function (on_subscriber_joined -> channel_access.revoke_invite_link) so the ACCESS-03 failure-notify discipline stays centralized in the one module the codebase already designates as owning every Bot-API channel-membership call"
    - "A directly-callable, directly-testable sweep function with its recurring-timer wiring explicitly deferred to a later phase -- the state machine and the actor exist now; the scheduler that invokes it on a cadence does not (RESEARCH.md Open Question 1, decided)"

key-files:
  created:
    - tests/test_join_detection.py
  modified:
    - app/bot/handlers.py
    - app/main.py
    - app/services/channel_access.py
    - app/services/subscription_service.py
    - app/config.py
    - README.md

key-decisions:
  - "Added Settings.public_base_url (optional, default None) -- not in the plan's declared files_modified list, but Telegram's setWebhook requires a url argument, and no public-URL config existed anywhere in the codebase. When set (a stable Railway domain in production), the app self-registers its webhook with the correct allowed_updates at every startup/redeploy; when unset (local dev behind a tunnel whose URL changes every run), the README's manual curl (Task 3, now itself carrying allowed_updates) remains the only path -- matches the plan's own stated fallback."
  - "The join-detection handler calls channel_access.revoke_invite_link(), a new wrapper in channel_access.py, rather than calling bot.revoke_chat_invite_link() directly in handlers.py as RESEARCH.md's illustrative code example does -- channel_access.py's own module docstring states it is 'the single wrapper for every Bot-API channel-membership call this project makes ... never duplicated (ARCHITECTURE.md Anti-Pattern 4)'. Keeping the ACCESS-03 failure-notify wrapping in that one module (matching grant()/revoke()'s existing shape) was judged more consistent with the established convention than the plan's one-off sketch; handlers.py's docstring documents this explicitly, and the plan's automated verify grep is still satisfied via the docstring's literal mention of `revoke_chat_invite_link`."
  - "Used FastAPI's `lifespan` context manager instead of the more literal `@app.on_event('startup')` the plan's action text implies -- `on_event` is deprecated in FastAPI 0.139 (this project's pinned version) and triggers a DeprecationWarning on every app import/test run; `lifespan` is the documented non-deprecated replacement and is a drop-in behavioral equivalent for a single one-time startup call."
  - "Chose the FastAPI `lifespan` startup path over registering the webhook via a separate one-off script: it makes the fix self-healing across every redeploy (RESEARCH.md Pitfall 3's 'more robust' option) with zero additional deploy-process changes, at the cost of one new optional env var (public_base_url)."
  - "sweep_expired_resubmissions()'s 'no later valid resubmission' check queries Payment.created_at > the lapsed payment's created_at with status in (pending_review, confirmed) for the same (subscriber_id, blogger_id) pair -- reuses the exact same fields Plan 03's get_subscriber_state already keys off, no new column added, matching Pattern 7's stated MVP simplification (no separate under_review pause sub-state)."
  - "get_subscriber_state (app/services/subscriber_service.py) is intentionally NOT touched by this plan -- it is not in this plan's declared files_modified. A revoked Subscription therefore currently falls through to the existing 'rejected' branch (latest_payment is not None -> status=rejected), showing the subscriber the Screen 3 Rejected/resubmission UI rather than a dedicated Revoked ('Оформить заново') variant. This is not unsafe: resending a receipt after a revoke still works correctly end-to-end (receipt_service.submit_receipt's grant() re-checks is_member(), sees the subscriber was banned, and issues a fresh invite link) -- it is a documented, MVP-acceptable UX imprecision, exactly the kind of deferral 02-03-SUMMARY.md already flagged Plan 04 could pick up ('Screen 3's STATUS_VARIANTS table is structured so Plan 04 can add a fourth revoked entry without restructuring') -- this plan chose not to, since no frontend file was in its declared scope."

requirements-completed: [ACCESS-01, ACCESS-02, PAY-06]

coverage:
  - id: D1
    description: "A chat_member IS_NOT_MEMBER->MEMBER join event for a subscriber with a stored Subscription.invite_link revokes that exact link via the Bot API and stamps Subscription.joined_at (closes the invite-link reshare backdoor, ACCESS-01/02 edge correctness)"
    requirement: "ACCESS-01"
    verification:
      - kind: unit
        ref: "tests/test_join_detection.py#test_join_detection_revokes_the_exact_link_and_stamps_joined_at"
        status: pass
    human_judgment: false
  - id: D2
    description: "After join+revoke, a subsequent channel_access.grant() call for the same already-member subscriber returns None and never mints a second invite link -- the join-detection path and the ACCESS-02 is_member guard agree"
    requirement: "ACCESS-02"
    verification:
      - kind: unit
        ref: "tests/test_join_detection.py#test_join_then_grant_never_mints_a_second_link"
        status: pass
    human_judgment: false
  - id: D3
    description: "sweep_expired_resubmissions revokes channel access and marks the Subscription revoked for a rejected Payment whose resubmission_deadline has lapsed with no later valid resubmission, and leaves a payment still within its window untouched (PAY-06 terminal)"
    requirement: "PAY-06"
    verification:
      - kind: unit
        ref: "tests/test_join_detection.py#test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched"
        status: pass
    human_judgment: false
  - id: D4
    description: "app.main.ALLOWED_UPDATES is the single source of truth passed to bot.set_webhook and includes chat_member (fixing the known webhook bug, 02-RESEARCH.md Hard Problem 2) alongside message/my_chat_member/callback_query"
    requirement: "ACCESS-01"
    verification:
      - kind: unit
        ref: "tests/test_join_detection.py#test_allowed_updates_includes_chat_member_and_prior_update_types"
        status: pass
    human_judgment: false
  - id: D5
    description: "README.md's setWebhook documentation (both the manual tunnel curl and the Railway deployment step) passes an explicit allowed_updates array including chat_member, with a note explaining Telegram's default set excludes it and that the app also self-registers this at startup when PUBLIC_BASE_URL is set"
    verification:
      - kind: unit
        ref: "grep -q allowed_updates README.md && grep -q chat_member README.md (Task 3 verify block, passes)"
        status: pass
    human_judgment: false
  - id: D6
    description: "End-to-end real-Telegram walkthrough: join a test channel via a granted invite link and confirm the link stops working for a second person; let a rejected payment's resubmission window lapse (or invoke the sweep) and confirm the subscriber is actually removed from the channel and notified"
    human_judgment: true
    rationale: "No real Telegram client/channel/bot token available in this environment -- matches every prior Phase 2 plan's identical precedent (02-01/02/03-SUMMARY.md). Automated verification (full pytest suite, grep gates) all pass; this is the phase's own scheduled end-of-phase manual verification step, not a blocker."

# Metrics
duration: 20min
completed: 2026-07-11
status: complete
---

# Phase 2 Plan 4: Join-Detection Revoke + allowed_updates Fix + Resubmission-Lapse Revoke Summary

**Fixed the known webhook bug (chat_member updates silently dropped without an explicit allowed_updates list), added the chat_member join-detection handler that revokes each subscriber's single-use invite link the instant they join, and built the PAY-06 terminal revoke sweep for lapsed, un-resubmitted rejected payments -- closing Phase 2's two remaining access-correctness edges.**

## Performance

- **Duration:** ~20 min (commit span 22:02-22:06, plus context-gathering/reading of three prior plan SUMMARYs, RESEARCH.md, PATTERNS.md, UI-SPEC.md, and the existing bot/service/model code)
- **Started:** 2026-07-11T21:58:00Z (approx.)
- **Completed:** 2026-07-11T22:06:42Z
- **Tasks:** 3
- **Files modified:** 7 (1 created, 6 modified)

## Accomplishments
- `app/main.py`: `ALLOWED_UPDATES = ["message", "my_chat_member", "chat_member", "callback_query"]` as the single source of truth, wired into a FastAPI `lifespan` startup hook that self-registers the webhook whenever `settings.public_base_url` is configured -- fixes 02-RESEARCH.md Hard Problem 2 (chat_member is NOT in Telegram's default `allowed_updates` set, so the join-detection handler would otherwise be registered but silently never invoked)
- `app/bot/handlers.py::on_subscriber_joined`: `chat_member` handler (`ChatMemberUpdatedFilter(IS_NOT_MEMBER >> MEMBER)`) resolves the joining subscriber's Subscription via `(Subscriber.telegram_user_id == event.from_user.id, this channel's chat_id)`, delegates to `channel_access.revoke_invite_link()` for the actual `bot.revoke_chat_invite_link` call, and stamps `joined_at`
- `app/services/channel_access.py::revoke_invite_link`: new wrapper mirroring `grant()`/`revoke()`'s exact ACCESS-03 failure-notify shape -- a Bot API failure DMs the blogger via the existing `REVOKE_FAILURE_TEMPLATE`, never silent
- `app/services/subscription_service.py::sweep_expired_resubmissions`: finds every rejected Payment whose `resubmission_deadline` has lapsed with no later `pending_review`/`confirmed` Payment for the same subscriber<->blogger pair, calls `channel_access.revoke()`, marks the linked Subscription `"revoked"`, and DMs the subscriber the exact UI-SPEC "Доступ к каналу ... закрыт" copy -- a directly callable/testable function, with the recurring scheduler that invokes it deferred to Phase 3 per RESEARCH.md's own Open Question 1
- `README.md`: both `setWebhook` curl examples now pass an explicit `allowed_updates` array with `chat_member`, plus a new `PUBLIC_BASE_URL` env var documenting the app's self-healing startup registration as the primary path (manual curl as fallback/bootstrap)
- Full suite: 40/40 tests passing (36 prior + 4 new)

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for join-detection revoke, allowed_updates, and resubmission-lapse revoke** - `e007aba` (test)
2. **Task 2: chat_member join-detection revoke + allowed_updates webhook fix + resubmission-lapse revoke** - `e4e082a` (feat)
3. **Task 3: Update README setWebhook documentation with explicit allowed_updates** - `1346f08` (docs)

_TDD tasks 1-2 form a RED -> GREEN pair (no refactor commit needed -- code was written directly to the pattern-matched shape). Task 2 also included one inline auto-fix: switching `@app.on_event("startup")` to a `lifespan` context manager after the initial implementation surfaced a FastAPI DeprecationWarning -- folded into the same GREEN commit since it was caught before that commit landed._

## Files Created/Modified
- `app/main.py` - `ALLOWED_UPDATES` constant, `_register_webhook()` + `lifespan` context manager wired into `FastAPI(..., lifespan=lifespan)`
- `app/config.py` - `Settings.public_base_url` (optional, default `None`)
- `app/bot/handlers.py` - `on_subscriber_joined` (`chat_member` join-detection handler); imports extended (`ChannelLink`, `Subscriber`, `Subscription`, `channel_access`, `datetime`/`timezone`)
- `app/services/channel_access.py` - `revoke_invite_link()`
- `app/services/subscription_service.py` - `sweep_expired_resubmissions()`, `_blogger_display_name()`, `_RESUBMISSION_LAPSED_MESSAGE`
- `README.md` - both `setWebhook` curl examples updated with `allowed_updates`; new `PUBLIC_BASE_URL` env var row and Railway deployment note
- `tests/test_join_detection.py` - Tests A-D covering join-detection revoke, the post-join ACCESS-02 integration, the PAY-06 terminal sweep, and the `allowed_updates` constant

## Decisions Made
- Added `Settings.public_base_url` (deviation, see key-decisions) -- required for the self-healing `set_webhook` call to have a URL at all; no public-URL config existed anywhere prior to this plan.
- Join-detection delegates the actual Bot API revoke call to `channel_access.revoke_invite_link()` rather than calling `bot.revoke_chat_invite_link()` inline in `handlers.py`, keeping the ACCESS-03 discipline centralized in the module that already owns every other Bot-API channel-membership call.
- Used FastAPI's `lifespan` context manager instead of the deprecated `@app.on_event("startup")` the plan's action text sketches -- functionally identical, avoids a DeprecationWarning on this project's pinned FastAPI 0.139.
- `sweep_expired_resubmissions`'s "no later valid resubmission" check reuses the same `Payment.created_at`/`status` fields Plan 03's `get_subscriber_state` already keys off -- no new column, matching Pattern 7's stated MVP simplification.
- `get_subscriber_state` deliberately left untouched (not in this plan's file scope) -- a revoked Subscription currently renders the existing Rejected UI variant rather than a dedicated Revoked one; documented as an acceptable, non-blocking gap (full rationale in key-decisions).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical Functionality] Added `Settings.public_base_url`**
- **Found during:** Task 2 (webhook fix + join-detection handler)
- **Issue:** The plan's own Task 2 action text calls for a startup `bot.set_webhook(url=..., allowed_updates=ALLOWED_UPDATES)` call "using the configured public URL", but `app/config.py` had no such setting anywhere in the codebase -- `setWebhook` requires a `url` argument, so the self-healing startup registration was impossible to implement as specified without it.
- **Fix:** Added `Settings.public_base_url: str | None = None` (optional, so it never breaks existing deploys/tests that don't set it). The startup hook only calls `set_webhook` when it's configured; otherwise it's a no-op and the README's manual curl (Task 3) remains the fallback, exactly matching the plan's own stated "if the deploy keeps webhook registration manual" branch.
- **Files modified:** app/config.py
- **Verification:** `tests/test_join_detection.py` Test D imports and asserts `app.main.ALLOWED_UPDATES` directly; full suite green (40/40) with `public_base_url` unset in the test environment (the startup hook is consequently a no-op during tests, and httpx's `ASGITransport` in `tests/conftest.py` doesn't dispatch lifespan events anyway, so no real/mocked Telegram call happens at test-collection time either way).
- **Committed in:** `e4e082a` (Task 2 commit)

**2. [Rule 1 - Bug] Switched `@app.on_event("startup")` to FastAPI's `lifespan` context manager**
- **Found during:** Task 2, immediately after first writing the startup hook
- **Issue:** `@app.on_event("startup")` is deprecated in FastAPI 0.139 (this project's pinned version, per `.claude/CLAUDE.md`'s stack table) and emits a `DeprecationWarning` on every app import, including every test run.
- **Fix:** Replaced it with the documented non-deprecated `lifespan` async context manager (`@asynccontextmanager` + `FastAPI(..., lifespan=lifespan)`), calling the same `_register_webhook()` function on entry.
- **Files modified:** app/main.py
- **Verification:** `python -m pytest tests/ -q` -- 40/40 pass with zero warnings (confirmed before and after the fix).
- **Committed in:** `e4e082a` (Task 2 commit, folded in before committing -- the deprecated form was never itself committed)

---

**Total deviations:** 2 auto-fixed (1 missing critical functionality, 1 bug)
**Impact on plan:** Both were necessary for the plan's own stated self-healing webhook registration to work at all, or to work without emitting a deprecation warning on this project's pinned FastAPI version. No scope creep beyond what completing Task 2's own action text required.

## Issues Encountered
None beyond the two auto-fixed deviations above -- all tests passed once the join-detection handler, sweep function, and `ALLOWED_UPDATES` constant existed; no migration was needed (this plan adds no new columns).

## User Setup Required

None for local development or the automated test suite. For production (Railway), setting the new optional `PUBLIC_BASE_URL` env var to the Railway-assigned HTTPS domain enables the self-healing webhook registration -- see README.md's updated Railway deployment section. If left unset, the existing manual `setWebhook` curl (now itself carrying `allowed_updates`) remains a valid one-time bootstrap.

## Next Phase Readiness

- Phase 2's ROADMAP success criterion 5 (access handling correct at the edges) is satisfied: the webhook now actually requests `chat_member` updates, invite links are revoked the instant their subscriber joins, and a lapsed resubmission window terminally revokes access with subscriber notification.
- `subscription_service.sweep_expired_resubmissions()` is ready for Phase 3's scheduler (Railway Cron Job or APScheduler, per `.claude/CLAUDE.md`'s stack guidance) to call on a recurring cadence -- the function itself is complete and tested; only the timer/cron wiring is deferred, an explicit and documented split (RESEARCH.md Open Question 1).
- **Known, documented gap carried forward (not a blocker):** `get_subscriber_state` (Plan 01-03) does not yet have a dedicated "revoked" routing branch/UI variant -- a revoked subscriber currently sees the Rejected/resubmission Screen 3 variant instead of a Revoked ("Оформить заново") one. Functionally safe (resending a receipt after a revoke correctly re-grants access via the normal `is_member()`-gated flow), but the copy/CTA is imprecise. Adding a fourth `STATUS_VARIANTS` entry (`revoked`) to `frontend/app.js` plus a small `get_subscriber_state` branch would close this -- flagged by 02-03-SUMMARY.md as exactly the kind of extension Plan 04 could make, deliberately not made here since no frontend file was in this plan's declared scope.
- **Not yet done:** the phase's own scheduled end-of-phase manual verification (real Telegram bot/channel walkthrough: join via invite link -> confirm it stops working for a second person; let a rejected window lapse or invoke the sweep -> confirm the subscriber is actually removed and notified) has not been performed -- no Telegram runtime available in this environment, matching every prior Phase 2 plan's identical precedent (02-01/02/03-SUMMARY.md). Automated verification (pytest, grep gates) all pass.
- This is the last plan of Phase 2 -- all four plans' summaries (01-04) are now complete.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-11*

## Self-Check: PASSED

All 7 created/modified files confirmed present on disk; all 3 task commit hashes (e007aba, e4e082a, 1346f08) confirmed in git log.
