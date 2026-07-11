---
phase: 02-subscriber-payment-access
plan: 01
subsystem: payments
tags: [fastapi, sqlalchemy, alembic, aiogram-initdata, vanilla-js]

# Dependency graph
requires:
  - phase: 01-blogger-onboarding-subscription-page
    provides: initData auth (get_current_blogger), can_accept_payments() compliance gate, Blogger model with slug/payment_link/price, Mini App frontend shell (app.js state machine, styles.css tokens)
provides:
  - Subscriber identity model + subscribers table (telegram_user_id unique, offer_accepted_at)
  - subscriber_service (get_or_create_subscriber, accept_offer idempotent, get_subscriber_state routing)
  - GET/POST /api/subscriber/{state,accept-offer,payment-info} routes
  - Subscriber Mini App flow: Offer (Screen 1), Offer full text (Screen 1a), Payment instructions (Screen 2)
  - Server-driven subscriber-vs-blogger context routing in app.js (reuses GET /api/blogger/settings ownership check)
affects: [02-02, 02-03, 02-04, subscriber-cabinet-phase-3]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Identity-row get-or-create pattern reused verbatim for a second entity type (Subscriber mirrors Blogger)"
    - "Server-driven screen routing: client renders exactly the screen name the server returns, never derives it locally"
    - "Compliance gate reuse: payment-info calls the same blogger_service.can_accept_payments() Phase 1 built, not a re-derived check"
    - "Subscriber-vs-blogger context resolved client-side by probing GET /api/blogger/settings's existing ownership check (200=owner, 403/404=subscriber) rather than adding a new endpoint"

key-files:
  created:
    - app/services/subscriber_service.py
    - app/api/subscriber.py
    - alembic/versions/4103c791a999_add_subscribers_table.py
    - tests/test_offer_and_payment_info.py
  modified:
    - app/db/models.py
    - app/api/schemas.py
    - app/main.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "get_subscriber_state takes (session, subscriber, blogger) and is async even though this plan's logic doesn't touch the DB yet -- keeps the signature stable for Plan 02's status screen (accepted + payment submitted) without a breaking change"
  - "Subscriber-vs-blogger context on load is decided by calling the existing GET /api/blogger/settings (owner-only 200/403/404), not a new dedicated endpoint -- no new backend surface needed for a client-side routing decision"
  - "PaymentInfoOut.price defends against a theoretical null Blogger.price with `blogger.price or 0` even though save_onboarding_details always defaults it to 500 -- cheap defensive floor, not a new invariant"

requirements-completed: [OFFER-01, OFFER-02, PAY-01]

coverage:
  - id: D1
    description: "Subscriber sees the Offer screen first and it is never re-shown once accepted (OFFER-01/02), enforced server-side via GET /api/subscriber/state"
    requirement: "OFFER-01"
    verification:
      - kind: integration
        ref: "tests/test_offer_and_payment_info.py#test_offer_state_routing_and_idempotent_accept"
        status: pass
    human_judgment: false
  - id: D2
    description: "A second accept-offer call is idempotent -- one Subscriber row, offer_accepted_at unchanged"
    requirement: "OFFER-02"
    verification:
      - kind: integration
        ref: "tests/test_offer_and_payment_info.py#test_offer_state_routing_and_idempotent_accept"
        status: pass
    human_judgment: false
  - id: D3
    description: "payment-info is server-gated on offer acceptance (403 when unaccepted) -- not just hidden in the UI"
    requirement: "OFFER-01"
    verification:
      - kind: integration
        ref: "tests/test_offer_and_payment_info.py#test_payment_info_requires_offer_acceptance"
        status: pass
    human_judgment: false
  - id: D4
    description: "payment-info returns the blogger's real payment link + price only when can_accept_payments() is true; a non-compliant blogger's link is never present in the response body"
    requirement: "PAY-01"
    verification:
      - kind: integration
        ref: "tests/test_offer_and_payment_info.py#test_payment_info_reflects_compliance_gate"
        status: pass
    human_judgment: false
  - id: D5
    description: "Missing/tampered initData is rejected 401 on every subscriber route and writes no subscribers row"
    verification:
      - kind: integration
        ref: "tests/test_offer_and_payment_info.py#test_missing_or_tampered_init_data_rejected_and_no_row_written"
        status: pass
    human_judgment: false
  - id: D6
    description: "Subscriber Mini App screens (Offer, Offer full text, Payment instructions) render, are wired to the three subscriber endpoints, contain no file-upload widget, and route server-side"
    verification:
      - kind: automated_ui
        ref: "node --check frontend/app.js && grep gates for subscriber/state, subscriber/accept-offer, subscriber/payment-info, Принимаю, Перейти к оплате, не через Mini App (all pass, see task 3 verify block)"
        status: pass
      - kind: manual_procedural
        ref: "Open a blogger's startapp link in a real Telegram client as a non-owner user and walk the Offer -> full text -> back -> accept -> Payment flow, including a non-compliant blogger's payment-blocked message"
        status: unknown
    human_judgment: true
    rationale: "No real Telegram client / Mini App runtime available in this environment -- the plan's own <human-check> for Task 3 requires visually confirming screen transitions, BackButton wiring, and Telegram.WebApp.openLink() behavior in an actual Telegram session."

# Metrics
duration: 35min
completed: 2026-07-11
status: complete
---

# Phase 2 Plan 1: Subscriber Offer Gate + Payment Instructions Summary

**Subscriber offer-acceptance gate (OFFER-01/02) and payment-instructions screen (PAY-01) built on a new `Subscriber` identity model, reusing Phase 1's `can_accept_payments()` compliance gate as the single source of truth for whether a blogger's real payment link is ever exposed.**

## Performance

- **Duration:** 35 min
- **Started:** 2026-07-11T13:55:00Z (approx.)
- **Completed:** 2026-07-11T14:30:00Z (approx.)
- **Tasks:** 3
- **Files modified:** 10 (4 created, 6 modified)

## Accomplishments
- `Subscriber` model + migration establishing subscriber identity (`telegram_user_id` unique, `offer_accepted_at`), mirroring `Blogger`'s identity-row shape exactly
- `subscriber_service` with idempotent offer acceptance (OFFER-02: second accept is a documented no-op, never re-prompts) and server-driven screen routing
- Three new API routes (`GET /state`, `POST /accept-offer`, `GET /payment-info`) that reuse `get_current_blogger` for auth and `blogger_service.can_accept_payments()` for the payment-eligibility gate — no parallel auth or compliance logic invented
- Subscriber Mini App flow (Offer, Offer full text, Payment instructions) added to the existing vanilla-JS frontend, with subscriber-vs-blogger context resolved by probing the existing owner-only settings endpoint rather than adding new backend surface
- All screen routing is server-driven: the client renders whatever screen `/api/subscriber/state` names, never deciding locally

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for offer gate + payment-info compliance gate** - `566d86a` (test)
2. **Task 2: Subscriber model, migration, subscriber_service, and subscriber API routes** - `d4aa88d` (feat)
3. **Task 3: Subscriber Mini App screens — Offer, Offer full text, Payment instructions** - `6f123a4` (feat)

_TDD tasks 1-2 form a RED -> GREEN pair (no refactor commit needed — code was written directly to the pattern-matched shape)._

## Files Created/Modified
- `app/db/models.py` - added `Subscriber` (identity row, mirrors `Blogger`)
- `alembic/versions/4103c791a999_add_subscribers_table.py` - migration for the `subscribers` table
- `app/services/subscriber_service.py` - `get_or_create_subscriber`, `accept_offer` (idempotent), `get_subscriber_state`
- `app/api/schemas.py` - added `SubscriberStateOut`, `OfferStatusOut`, `PaymentInfoOut`
- `app/api/subscriber.py` - `subscriber_router` with `/state`, `/accept-offer`, `/payment-info`
- `app/main.py` - registered `subscriber_router`
- `tests/test_offer_and_payment_info.py` - Tests A-D covering routing, gate enforcement, compliance-gate reflection, and auth rejection
- `frontend/index.html` - Offer, Offer full text, Payment instructions sections
- `frontend/app.js` - subscriber-flow screen handlers, `initApp()` subscriber-vs-blogger routing
- `frontend/styles.css` - `.offer-body`, `.offer-fulltext-link`, `.link-card`, `.instruction-list`

## Decisions Made
- `get_subscriber_state(session, subscriber, blogger)` kept as an async function taking `session`/`blogger` even though this plan's logic doesn't need them yet, so Plan 02 can extend it to the "status" screen (payment/receipt submitted) without changing the call signature at every call site.
- Subscriber-vs-blogger context on Mini App load is decided by calling the existing `GET /api/blogger/settings` (which already does ownership resolution via `resolve_own_blogger`) rather than adding a dedicated "who am I" endpoint — 200 means the caller owns the slug (blogger flow), 403/404 means they don't (subscriber flow). This adds zero new backend surface for a purely client-side routing decision, and never mutates data for a non-owner since the `start_param` branch of `resolve_own_blogger` is read-only.
- `PaymentInfoOut.price` reads `blogger.price or 0` as a defensive floor against a theoretical `None` price, even though `save_onboarding_details` already defaults price to 500 on first save — cheap and harmless, not a new invariant.

## Deviations from Plan

None - plan executed exactly as written. Alembic autogenerate produced the constraint name (`uq_subscribers_telegram_user_id`) directly from the model's explicit `UniqueConstraint`, so no manual substitution of autogenerate `None` placeholders was needed (unlike the Plan 03 precedent the plan anticipated).

## Issues Encountered
None - all tests passed on first implementation attempt; migration applied cleanly against the local Postgres container on the first try.

## User Setup Required

None - no external service configuration required. Uses the existing local Postgres container (`subscription_bot_pg`) and `.venv`.

## Next Phase Readiness

- `Subscriber` model, `subscriber_service`, and the three subscriber API routes are ready for Plan 02 to extend (receipt intake, `Payment` model, the "status" screen in `get_subscriber_state`).
- The frontend's subscriber-vs-blogger routing and server-driven screen pattern (`/api/subscriber/state`) is established and should be followed, not re-derived, when Plan 02 adds Screen 3 (Access & Review status).
- **Not yet done:** the plan's Task 3 `<human-check>` (opening the flow in a real Telegram client) has not been performed — no Telegram runtime available in this environment. Automated verification (pytest, `node --check`, grep gates) all pass; this is deferred to the end-of-phase manual verification the plan itself schedules, not a blocker for continuing to Plan 02.
- Full suite: 27/27 tests passing (23 Phase 1 + 4 new).

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-11*

## Self-Check: PASSED

All 10 created/modified files confirmed present on disk; all 3 task commit hashes (566d86a, d4aa88d, 6f123a4) confirmed in git log.
