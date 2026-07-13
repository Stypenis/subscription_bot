---
phase: 04-blogger-operations-platform-billing
plan: 02
subsystem: messaging
tags: [fastapi, sqlalchemy, alembic, aiogram, vanilla-js, telegram-mini-app]

requires:
  - phase: 02-subscriber-payment-access
    provides: receipt_service.submit_receipt's resolve -> validate -> persist -> notify orchestration shape, mirrored by support_service.submit_support_message
  - phase: 03-subscription-lifecycle-cabinet
    provides: subscription_service._send_with_retry_once (Telegram flood-control retry-once-then-swallow helper), reused verbatim for the forward DM
provides:
  - SupportMessage model (subscriber/blogger FKs + selectin relationships, message_text, forwarded_message_id, replied_at) + Alembic migration
  - support_service.submit_support_message()/get_by_forwarded_message_id(), SupportRateLimitedError, SUPPORT_RATE_LIMIT_WINDOW
  - POST /api/subscriber/support (500-char cap, 429 rate-limit response)
  - app/bot/handlers.py::support_reply_router + on_support_reply (native-reply relay, registered before receipt_router)
  - subscription_service._send_with_retry_once now returns the sent Message (or None) instead of nothing
  - Support Mini App screen (textarea + counter + submit + inline rate-limit error) + entry links on Payment/Status/Subscription
affects: [billing-service (Plan 03 may want the same server-side rate-limit-before-persist pattern for its own receipt intake)]

tech-stack:
  added: []
  patterns:
    - "support_service.submit_support_message mirrors receipt_service.submit_receipt's resolve -> validate(rate-limit) -> persist -> notify shape, but the rate-limit check runs BEFORE persist/forward (D-05) rather than after, since a blocked message must never be forwarded at all"
    - "SupportMessage.forwarded_message_id is a self-contained reply-mapping FK (the Telegram message_id of the forward DM) -- the reply-relay handler looks the row up by this id, then re-verifies message.from_user.id == support_msg.blogger.telegram_user_id before ever relaying (mirrors _handle_review_action's T-02-03-01 ownership re-check)"
    - "support_reply_router is registered before receipt_router in app/main.py so a blogger's native reply is always claimed first and never falls through into receipt intake"

key-files:
  created:
    - app/services/support_service.py
    - alembic/versions/cb319b739193_add_support_messages_table.py
    - tests/test_support.py
  modified:
    - app/db/models.py
    - app/services/subscription_service.py
    - app/api/schemas.py
    - app/api/subscriber.py
    - app/bot/handlers.py
    - app/main.py
    - frontend/index.html
    - frontend/app.js

key-decisions:
  - "The forwarded DM identifies the sender as 'подписчика №{subscriber_id}' rather than a Telegram username/first_name -- this MVP's data model has no stored subscriber display name and the Mini App POST route (unlike a bot chat message) has no from_user object to read a first_name from; mirrors 04-01-SUMMARY.md's identical 'Подписчик #{subscriber_id}' precedent for the dashboard's joined/left lists. Never reveals the subscriber's raw Telegram contact either way (D-04)."
  - "subscription_service._send_with_retry_once now returns the sent Message (or None on ultimate failure) instead of nothing -- required so submit_support_message can capture the forward DM's message_id into forwarded_message_id; every pre-existing sweep caller ignored the previous None return, so this is backward compatible."
  - "Support screen header title uses the blogger's channel_name only when already known client-side (opened from the Subscription detail screen, which already renders blogger_name); Payment/Status screens fall back to a generic 'Поддержка' title since neither holds a blogger display name in client state and fetching one solely for a header would add an extra request 04-UI-SPEC.md didn't specify as required."

requirements-completed: [SUPP-01, SUPP-02]

coverage:
  - id: D1
    description: "A subscriber submits one support message from the Mini App; it is persisted and forwarded to the blogger's own bot chat with the sender identified but never the subscriber's raw contact (SUPP-01, D-04)"
    requirement: "SUPP-01"
    verification:
      - kind: unit
        ref: "tests/test_support.py#test_submit_support_message_forwards_and_stores_message_id"
        status: pass
    human_judgment: false
  - id: D2
    description: "A second subscriber-initiated support message within 10 minutes is refused server-side (SupportRateLimitedError / HTTP 429) and never forwarded; a direct POST cannot bypass the limit (SUPP-02, D-05)"
    requirement: "SUPP-02"
    verification:
      - kind: unit
        ref: "tests/test_support.py#test_second_support_message_within_window_is_rate_limited_server_side"
        status: pass
      - kind: integration
        ref: "tests/test_support.py#test_post_support_route_returns_429_then_200"
        status: pass
    human_judgment: false
  - id: D3
    description: "The blogger's native reply-to-message on the forwarded DM relays to the exact originating subscriber and stamps replied_at (D-04)"
    verification:
      - kind: unit
        ref: "tests/test_support.py#test_reply_to_forwarded_message_relays_to_correct_subscriber"
        status: pass
    human_judgment: false
  - id: D4
    description: "A reply to an untracked message, or from a user who does not own the tracked message's blogger, is a silent no-op -- a reply can never leak to the wrong subscriber (D-04 safety, mirrors T-02-03-01)"
    verification:
      - kind: unit
        ref: "tests/test_support.py#test_reply_no_leak_untracked_and_wrong_owner"
        status: pass
    human_judgment: false
  - id: D5
    description: "The rate limit never blocks or delays the blogger's own replies -- the reply-relay path is structurally independent of submit_support_message (D-05)"
    verification:
      - kind: unit
        ref: "tests/test_support.py#test_blogger_replies_are_never_rate_limited"
        status: pass
    human_judgment: false
  - id: D6
    description: "Support Mini App screen: textarea + 500-char counter + submit CTA + inline rate-limit error; entry links on Payment/Status/Subscription screens; success confirms via alert then returns to the originating screen; no inbox/history screen exists (D-04)"
    verification:
      - kind: unit
        ref: "python -c assertion (/api/subscriber/support in app.js, 'Написать в поддержку'/'Опишите проблему' in index.html)"
        status: pass
    human_judgment: true
    rationale: "Visual/interaction correctness (the forwarded DM reaching a real blogger chat, the native swipe-to-reply gesture, and the inline rate-limit error rendering correctly) requires opening the Mini App with two real Telegram test accounts, per the plan's own human-check note -- deferred to phase-level human UAT, same precedent as 04-01-SUMMARY.md's dashboard deferral."

duration: 19min
completed: 2026-07-13
status: complete
---

# Phase 4 Plan 2: Subscriber<->Blogger Support Relay Summary

**One-way subscriber-to-blogger support relay: a Mini App form forwards one message per blogger to that blogger's own bot chat with the sender identified but never their raw contact, and the blogger's native Telegram reply relays back to the exact subscriber as a chat message, both server-side rate-limited to one new subscriber message per 10 minutes.**

## Performance

- **Duration:** 19 min
- **Started:** 2026-07-13T16:47:30Z
- **Completed:** 2026-07-13T17:06:10Z
- **Tasks:** 3
- **Files modified:** 11 (2 new backend files, 1 new migration, 1 new test file, 7 modified)

## Accomplishments
- `SupportMessage` model (subscriber/blogger FKs + `lazy="selectin"` relationships, `message_text`, `forwarded_message_id`, `replied_at`) + Alembic migration, applied to the local dev Postgres DB
- `support_service.submit_support_message()`: resolves the blogger by slug, enforces the 10-minute server-side rate limit (SUPP-02, D-05) BEFORE any persist/forward, persists the `SupportMessage` row, forwards a DM to the blogger identifying the sender by subscriber id (never their raw Telegram contact, D-04) via `subscription_service._send_with_retry_once`, and captures the forward DM's `message_id` into `forwarded_message_id` for reply matching
- `POST /api/subscriber/support`: 500-char cap enforced server-side via `SupportMessageIn`, returns 429 with the exact "подождите N минут" copy on `SupportRateLimitedError`
- `app/bot/handlers.py::support_reply_router` + `on_support_reply`: matches a blogger's native reply-to-message back to its `SupportMessage` row, re-verifies the replying user actually owns that message's blogger BEFORE relaying (mirrors `_handle_review_action`'s T-02-03-01 ownership re-check) -- an untracked or wrong-owner reply is a silent no-op, and is never subject to the subscriber rate limit (D-05). Registered before `receipt_router` in `app/main.py` so a reply is never mis-routed into receipt intake.
- Support Mini App screen: 500-char textarea (generalized `attachAboutLimit(inputEl, counterEl, errorEl, maxLen)`, default 300 unchanged for existing callers), inline rate-limit error, success confirmation via `tg.showAlert` then `goBack()` to the originating screen; "Написать в поддержку" entry links on the Payment/Status/Subscription screens
- `tests/test_support.py`: 6 tests covering the forward + sender-identification (SUPP-01), unit + HTTP-level rate limiting (SUPP-02/D-05), the reply relay reaching the correct subscriber (D-04), the untracked/wrong-owner no-leak guarantee (D-04 safety), and the reply path's independence from the rate limit (D-05)

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing tests for support submit, rate limit, and reply relay (with no-leak)** - `52b1524` (test)
2. **Task 2: SupportMessage model + migration, support_service, POST route, reply-relay handler** - `5c61fe8` (feat)
3. **Task 3: Support Mini App screen — textarea + counter + submit + inline rate-limit error + entry links** - `8c5efe6` (feat)

_No REFACTOR commit needed — the GREEN implementation required no cleanup pass._

## Files Created/Modified
- `app/services/support_service.py` (new) - `SUPPORT_RATE_LIMIT_WINDOW`, `SupportRateLimitedError`, `NoTargetBloggerError`, `submit_support_message()`, `get_by_forwarded_message_id()`, copy constants (`FORWARDED_MESSAGE_TEMPLATE`, `REPLY_RELAY_TEMPLATE`, `RATE_LIMIT_MESSAGE_TEMPLATE`)
- `alembic/versions/cb319b739193_add_support_messages_table.py` (new) - `support_messages` table
- `app/db/models.py` - `SupportMessage` model
- `app/services/subscription_service.py` - `_send_with_retry_once` now returns the sent `Message` (or `None`)
- `app/api/schemas.py` - `SupportMessageIn` (`max_length=500`), `SupportMessageOut`
- `app/api/subscriber.py` - `POST /api/subscriber/support`
- `app/bot/handlers.py` - `support_reply_router` + `on_support_reply`
- `app/main.py` - `support_reply_router` registration, before `receipt_router`
- `frontend/index.html` - Support `<section>`, "Написать в поддержку" links on Payment/Status/Subscription
- `frontend/app.js` - generalized `attachAboutLimit(maxLen)`, `openSupportScreen()`, Support submit handler, `goBack()`/`showScreen()`/`hideAllSections()` wiring
- `tests/test_support.py` (new) - Tests A-E (RED in Task 1, GREEN after Task 2)

## Decisions Made
- The forwarded DM identifies the sender as "подписчика №{subscriber_id}" rather than a Telegram username/first_name — the Mini App POST route has no `from_user` object to read a first_name from (unlike the bot-chat-message receipt intake path), and this MVP's data model has no stored subscriber display name. Mirrors 04-01-SUMMARY.md's identical "Подписчик #{subscriber_id}" precedent. The subscriber's raw Telegram contact is never revealed either way (D-04).
- `subscription_service._send_with_retry_once` now returns the sent `Message` (or `None` on ultimate failure) instead of nothing, so `submit_support_message` can capture the forward DM's `message_id`. Every pre-existing sweep caller (Plan 03) discarded the previous `None` return, so this is backward compatible and required no other changes.
- The Support screen's header title uses the blogger's `channel_name` only when already known client-side (opened from the Subscription detail screen, which already renders `blogger_name`); Payment/Status fall back to a generic "Поддержка" title rather than adding an extra fetch solely for a header value 04-UI-SPEC.md left to Claude's discretion.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing Critical] `_send_with_retry_once` had no way to return the sent message's id**
- **Found during:** Task 2 (support_service implementation)
- **Issue:** The plan's action explicitly requires capturing the forward DM's `message_id` into `forwarded_message_id` via `subscription_service._send_with_retry_once` (04-PATTERNS.md), but that helper returned `None` unconditionally — without a return value, the reply-relay mapping (D-04's core mechanism) could never work at all.
- **Fix:** Changed `_send_with_retry_once` to return the awaited `bot.send_message(...)` result (a `Message`) on success, or `None` if the send was ultimately swallowed after the retry-once. No other caller consumed the previous return value, so this is non-breaking.
- **Files modified:** `app/services/subscription_service.py`
- **Verification:** `tests/test_support.py`'s forward/reply tests assert `forwarded_message_id` is set to the mocked message id; full suite (`tests/test_renewals.py`, `tests/test_sweep_renewals_job.py`) still green with no regression.
- **Committed in:** `5c61fe8` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical)
**Impact on plan:** Necessary to make the plan's own explicitly-required reply-mapping mechanism function at all. No scope creep — the change is a single return-type widening on an existing helper.

## Issues Encountered
- The local dev Postgres database (`subbot`) had no tables at all and no `alembic_version` row (unlike the disposable `subbot_test` database pytest manages automatically) — `alembic revision --autogenerate` refused to run against it ("Target database is not up to date"). Resolved by running `alembic upgrade head` first to bring `subbot` to the existing head revision (`ec13a7894b5c`, empty DB so no data at risk), then generating and applying this plan's new migration on top.

## User Setup Required

None - no external service configuration required. The `support_messages` migration was applied to both the local dev (`subbot`) and test (`subbot_test`) Postgres databases during this session; a production deploy will need `alembic upgrade head` run against Railway Postgres per the project's existing "restart uvicorn after any backend change" operational note (STATE.md).

## Known Stubs

None. The forwarded-message sender identifier ("подписчика №{subscriber_id}") is real data derived from the actual persisted `Subscriber.id`, not a placeholder — this MVP genuinely has no stored subscriber display name (documented decision, consistent with 04-01-SUMMARY.md).

## Next Phase Readiness
- Backend + frontend support relay fully wired and covered by automated tests (86/86 suite green, no regression).
- **Pending human verification** (per the plan's own human-check note, deferred to phase-level UAT): opening the Mini App with two real Telegram test accounts to confirm a subscriber's message reaches the blogger's chat with the sender named, the blogger's native swipe-to-reply relays back correctly, and a second immediate support message shows the inline rate-limit error without reaching the blogger — the automated tests already prove all of this at the service/route/handler layer.
- Plan 04-03 (platform billing) can proceed independently — this plan touched no shared billing surface, only the new `support_messages` table/`support_service`/`support_reply_router` and a backward-compatible return-type widening on `subscription_service._send_with_retry_once` (any future caller MAY use the returned `Message`, none is required to).

---
*Phase: 04-blogger-operations-platform-billing*
*Completed: 2026-07-13*

## Self-Check: PASSED

- FOUND: app/services/support_service.py
- FOUND: alembic/versions/cb319b739193_add_support_messages_table.py
- FOUND: tests/test_support.py
- FOUND: .planning/phases/04-blogger-operations-platform-billing/04-02-SUMMARY.md
- FOUND commit: 52b1524 (Task 1)
- FOUND commit: 5c61fe8 (Task 2)
- FOUND commit: 8c5efe6 (Task 3)
