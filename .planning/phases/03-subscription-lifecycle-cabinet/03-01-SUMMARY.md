---
phase: 03-subscription-lifecycle-cabinet
plan: 01
subsystem: api, database, ui
tags: [fastapi, sqlalchemy, alembic, postgres, vanilla-js, telegram-mini-app]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access
    provides: Subscription/Subscriber/Payment models, receipt_service provisional-grant path, subscriber initData auth (get_current_blogger), server-driven screen routing pattern
provides:
  - "Subscription lifecycle columns (expires_at, auto_renew, grace_deadline, reminder_sent_at, renewal_requested_at) the whole phase (Plans 02-03) reads/writes"
  - "get_cabinet_subscriptions() cross-blogger query + display-state derivation helper, reusable by Plan 02's detail screen"
  - "GET /api/subscriber/cabinet route + CabinetSubscriptionOut/CabinetOut schemas"
  - "Cabinet list screen (#cabinet-section) + CAB-05 empty state (#cabinet-empty-section) + D-05 entry-routing extension point (resolveNonBloggerEntry) in initApp()"
  - ".status-badge--neutral / --destructive CSS variants Plan 02's detail screen will also use"
affects: [03-02-subscription-detail-and-mutations, 03-03-renewal-automation]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Display-state derivation at read time (never stored): _resolve_cabinet_state(status, auto_renew, expires_at, grace_deadline, now) -> active|expiring|grace|cancelled|revoked"
    - "Cross-blogger query pattern: filter Subscription by subscriber_id alone, no blogger_id join filter (D-04, IDOR-safe by construction)"
    - "Store-then-showScreen frontend pattern extended to the cabinet (renderCabinetList stores data + decides cabinet vs cabinet-empty, mirrors loadSubscriberState)"

key-files:
  created:
    - alembic/versions/991716356d41_add_subscription_lifecycle_columns.py
    - tests/test_cabinet.py
  modified:
    - app/db/models.py
    - app/services/subscription_service.py
    - app/services/receipt_service.py
    - app/api/schemas.py
    - app/api/subscriber.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "SUBSCRIPTION_PERIOD (30 days) declared once in subscription_service.py as the single source of truth; receipt_service imports it rather than re-declaring the period length"
  - "expires_at is stamped ONLY at NEW Subscription row creation (provisional-grant path); a resubmission that updates an existing row in place never resets it"
  - "auto_renew defaults ON via server_default (D-01) -- never client-supplied, matching T-03-01-03's mitigation"
  - "_cabinet_blogger_display_name() is a small local copy of receipt_service._blogger_display_name() rather than a cross-import, to avoid a subscription_service <-> receipt_service circular import now that receipt_service imports SUBSCRIPTION_PERIOD from subscription_service"
  - "Tap-to-detail navigation on cabinet list rows is intentionally NOT wired this plan -- Screen B (subscription detail) is Plan 02's scope per 03-PATTERNS.md; the chevron is decorative-only for now"

requirements-completed: [CAB-01, CAB-05]

coverage:
  - id: D1
    description: "Cross-blogger cabinet list (CAB-01): GET /api/subscriber/cabinet returns every subscription across every blogger for the caller, each with blogger name, expiry date, status, and auto_renew"
    requirement: CAB-01
    verification:
      - kind: unit
        ref: "tests/test_cabinet.py#test_cabinet_lists_subscriptions_across_bloggers"
        status: pass
    human_judgment: false
  - id: D2
    description: "IDOR-safe identity scoping (D-04): the cabinet endpoint takes no subscriber/subscription id parameter; identity is resolved solely from validated initData"
    requirement: CAB-01
    verification:
      - kind: unit
        ref: "tests/test_cabinet.py#test_cabinet_is_scoped_to_the_caller_identity_only"
        status: pass
    human_judgment: false
  - id: D3
    description: "CAB-05 empty state: a subscriber with zero subscriptions gets an empty list shape, not an error"
    requirement: CAB-05
    verification:
      - kind: unit
        ref: "tests/test_cabinet.py#test_cabinet_empty_state_for_subscriber_with_no_subscriptions"
        status: pass
    human_judgment: false
  - id: D4
    description: "Provisional-grant path stamps expires_at (now + SUBSCRIPTION_PERIOD) and defaults auto_renew ON for a new Subscription row"
    verification:
      - kind: unit
        ref: "tests/test_cabinet.py#test_provisional_grant_stamps_expiry_and_default_auto_renew"
        status: pass
    human_judgment: false
  - id: D5
    description: "Frontend cabinet list screen (Screen A) + CAB-05 empty state render with the exact UI-SPEC copy and badge variants, and D-05 entry routing (blogger settings -> blogger onboarding channels -> cabinet -> empty) is wired into initApp()"
    requirement: CAB-01
    verification:
      - kind: automated_ui
        ref: "node --check frontend/app.js; grep gates for status-badge--neutral/--destructive, cabinet, Пока нет подписок, loadCabinet"
        status: pass
      - kind: manual_procedural
        ref: "03-01-PLAN.md human-check: open Mini App via Menu Button as a subscriber / empty-state user / blogger and confirm correct screen routing"
        status: unknown
    human_judgment: true
    rationale: "Visual/interaction correctness inside the real Telegram Mini App (badge rendering, entry routing across the three identity cases) requires human eyes per this project's human_verify_mode: end-of-phase config; deferred to phase-level UAT, not blocking this plan's automated gates."

# Metrics
duration: 55min
completed: 2026-07-13
status: complete
---

# Phase 3 Plan 1: Cabinet List, CAB-05 Empty State, Subscription Lifecycle Schema Summary

**Cross-blogger "Мои подписки" cabinet (GET /api/subscriber/cabinet, IDOR-safe by construction) backed by five new Subscription lifecycle columns, with a vanilla-JS list screen, CAB-05 empty state, and server-side blogger-vs-subscriber entry routing (D-05).**

## Performance

- **Duration:** 55 min
- **Started:** 2026-07-12T21:35:00Z (approx, worktree spawn)
- **Completed:** 2026-07-12T21:30:40Z (UTC per commit timestamps below)
- **Tasks:** 3/3 completed
- **Files modified:** 9 (2 created, 7 modified)

## Accomplishments

- Subscription model extended with `expires_at`, `auto_renew` (default ON), `grace_deadline`, `reminder_sent_at`, `renewal_requested_at` — the schema the whole phase (Plans 02-03) reads and writes, applied via a reviewed, cleanly-named Alembic migration.
- `subscription_service.get_cabinet_subscriptions()` queries `Subscription` by `subscriber_id` alone (no `blogger_id` filter) — genuinely cross-blogger per D-04, and structurally IDOR-safe since the route resolves identity only from validated initData, never a request parameter (mirrors the Phase 2 `mint_invite_link` precedent).
- `receipt_service`'s provisional-grant path now stamps `expires_at = now + SUBSCRIPTION_PERIOD` on brand-new Subscription rows only — a resubmission that updates an existing row in place never resets it.
- Frontend cabinet list (Screen A) + CAB-05 empty state, wired into `initApp()`'s D-05 entry-routing extension: blogger settings check wins first, then a bot-admin-channels check (still-onboarding blogger), then the cabinet, then the empty state.

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for the cross-blogger cabinet query + route** - `e6965be` (test)
2. **Task 2: Subscription lifecycle columns + migration, cross-blogger cabinet service + route** - `a1d6586` (feat)
3. **Task 3: Cabinet list screen, CAB-05 empty state, and D-05 entry routing** - `5543a78` (feat)

**Plan metadata:** (pending — final docs commit runs after this summary)

_Note: Task 1 is the RED step of this plan's TDD-tagged Task 1; Task 2 is the GREEN step that makes all four `test_cabinet.py` behaviors pass._

## Files Created/Modified

- `app/db/models.py` — `Subscription` gains `expires_at`, `auto_renew`, `grace_deadline`, `reminder_sent_at`, `renewal_requested_at`
- `alembic/versions/991716356d41_add_subscription_lifecycle_columns.py` — the five-column migration, autogenerated then reviewed, applied cleanly to the local Postgres instance
- `app/services/subscription_service.py` — `SUBSCRIPTION_PERIOD`, `EXPIRING_WINDOW` constants; `CabinetRow` dataclass; `_resolve_cabinet_state()` display-state derivation; `get_cabinet_subscriptions()` cross-blogger query + sort
- `app/services/receipt_service.py` — `_upsert_provisional_subscription` stamps `expires_at` on new rows only
- `app/api/schemas.py` — `CabinetSubscriptionOut`, `CabinetOut`
- `app/api/subscriber.py` — `GET /api/subscriber/cabinet` route
- `frontend/index.html` — `#cabinet-section`, `#cabinet-empty-section` (exact CAB-05 copy, no button)
- `frontend/app.js` — `CABINET_BADGE_VARIANTS`, `formatCabinetExpiryDate`/`cabinetMetaText`, `renderCabinetCard`/`renderCabinetList`/`loadCabinet`, `resolveNonBloggerEntry()`, `initApp()` D-05 extension
- `frontend/styles.css` — `.status-badge--neutral`, `.status-badge--destructive`, `.cabinet-card`/`.cabinet-card__content`/`.cabinet-card__main`/`.cabinet-card__meta`
- `tests/test_cabinet.py` — Tests A-D (cross-blogger list, IDOR isolation, empty state, expiry stamping)

## Decisions Made

- `SUBSCRIPTION_PERIOD = timedelta(days=30)` lives in `subscription_service.py` as the single source of truth; `receipt_service` imports it rather than duplicating the period length.
- `_cabinet_blogger_display_name()` is a small local copy of `receipt_service._blogger_display_name()` (not a cross-import) to avoid a `subscription_service <-> receipt_service` circular import, since `receipt_service` now imports `subscription_service` for `SUBSCRIPTION_PERIOD`.
- Cabinet list rows do not wire tap-to-detail navigation in this plan — Screen B (subscription detail) is Plan 02's scope per `03-PATTERNS.md`; the trailing chevron is decorative-only until Plan 02 adds the click handler.

## Deviations from Plan

None - plan executed exactly as written. All five new `Subscription` columns, the migration, `get_cabinet_subscriptions()`, `receipt_service`'s expiry stamping, the schemas, the route, and the frontend cabinet/empty-state/D-05 routing all match the plan's `<action>` blocks. No Rule 1-4 auto-fixes were needed; no architectural changes were required.

## Issues Encountered

None. The execution worktree had no local Python virtualenv or dependencies installed; the main repo's `.venv` (`/Users/tema/Desktop/subscription_bot/.venv`) was used to run `pytest`/`alembic` against the already-running local Postgres `subbot_test` database — this is a local dev-environment detail, not a code change, and does not affect the worktree's committed diff.

## User Setup Required

None - no external service configuration required. The migration was applied to the local test database as part of verification; per STATE.md's standing Operational decision, the dev uvicorn process (in the user's own working copy, outside this worktree) must be restarted after this plan's backend changes land, since it does not run with `--reload`.

## Next Phase Readiness

- Plan 02 (subscription detail screen + CAB-02/03/04 mutations) can build directly on `get_cabinet_subscriptions()`'s display-state helper, the `.status-badge--neutral`/`--destructive` CSS, and the `expires_at`/`auto_renew`/`grace_deadline` columns declared here.
- Plan 03 (renewal automation sweeps) can read/write `grace_deadline`, `reminder_sent_at`, `renewal_requested_at` — all three columns exist and are nullable/unused by this plan's own logic, exactly as scoped.
- Outstanding: the plan's `<human-check>` (Telegram Mini App entry-routing walk-through for a subscriber/empty-state/blogger user) is deferred to end-of-phase UAT per this project's `human_verify_mode: end-of-phase` config — not a blocker for this plan's completion, but tracked in the coverage table (D5) as `human_judgment: true`.

---
*Phase: 03-subscription-lifecycle-cabinet*
*Completed: 2026-07-13*

## Self-Check: PASSED

All 10 created/modified source files and the SUMMARY.md itself verified present on disk; all 4 task/docs commit hashes (`e6965be`, `a1d6586`, `5543a78`, `3dc83ef`) verified present in `git log --oneline --all`.
