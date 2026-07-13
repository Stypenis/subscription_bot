---
phase: 04-blogger-operations-platform-billing
plan: 01
subsystem: dashboard
tags: [fastapi, sqlalchemy, alembic, vanilla-js, telegram-mini-app]

requires:
  - phase: 02-subscriber-payment-access
    provides: Payment model (price_snapshot, status, blogger_id, created_at) and the confirmed-payment lifecycle this plan's revenue query reads
  - phase: 03-subscription-lifecycle-cabinet
    provides: Subscription lifecycle columns (joined_at, expires_at, auto_renew, grace_deadline), the sweep_renewal_grace/sweep_expired_resubmissions revoke transitions, and the cabinet-card render shape this plan mirrors
provides:
  - Subscription.ended_at column + migration, stamped by both revoke sweeps
  - dashboard_service.get_dashboard() aggregation (revenue, joined, left, expiring_soon)
  - GET /api/blogger/dashboard (ownership-gated via _resolve_owned_blogger)
  - Blogger-facing Dashboard Mini App screen (month switcher, custom date range, revenue card, 3 lists)
affects: [04-02, 04-03, billing-service (Plan 02/03 will read the same confirmed-payment-in-period query shape for commission billing)]

tech-stack:
  added: []
  patterns:
    - "dashboard_service.get_dashboard is pure (blogger + period bounds in, DashboardSummary out) -- ownership resolution stays entirely in the route (_resolve_owned_blogger), mirroring blogger_service.get_settings' route/service split"
    - "_resolve_period(period_start, period_end, now) -- both-None defaults to current calendar month [first-of-month, next-month-first); explicit bounds pass through verbatim for D-01's custom range"
    - "expiring_soon is forward-looking from `now`, independent of the selected period -- DASHBOARD_EXPIRING_WINDOW is a separate constant from subscription_service.EXPIRING_WINDOW even though both are 3 days today"

key-files:
  created:
    - app/services/dashboard_service.py
    - alembic/versions/ec13a7894b5c_add_subscription_ended_at_column.py
    - tests/test_dashboard.py
  modified:
    - app/db/models.py
    - app/services/subscription_service.py
    - app/api/schemas.py
    - app/api/blogger.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "Subscriber identifier for joined/left/expiring rows uses a stable 'Подписчик #{subscriber_id}' label -- this MVP's data model has no stored subscriber display name (Subscriber holds only telegram_user_id); a human-readable name/username is a documented follow-up, out of scope here."
  - "DASH-04 IDOR test authenticates the intruder via the owner's slug carried in (validated) start_param -- exactly as a shared subscription-page link would -- mirroring tests/test_settings_and_gate.py's existing precedent, since a start_param-less request always self-scopes to the caller's own (auto-created) blogger row and can never demonstrate cross-owner leakage."

requirements-completed: [DASH-01, DASH-02, DASH-03, DASH-04]

coverage:
  - id: D1
    description: "Dashboard revenue = SUM(confirmed Payment.price_snapshot) in the selected period, never subscriber_count x price (DASH-01)"
    requirement: "DASH-01"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_revenue_sums_only_confirmed_payments_in_period"
        status: pass
    human_judgment: false
  - id: D2
    description: "Joined/left lists are period-scoped (joined_at/ended_at inside the selected window); left rows carry a cancelled/revoked reason for badge selection (DASH-02)"
    requirement: "DASH-02"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_joined_and_left_lists_are_period_scoped_with_reason"
        status: pass
    human_judgment: false
  - id: D3
    description: "Subscription.ended_at is stamped on both revoke transitions (sweep_renewal_grace, sweep_expired_resubmissions), enabling correct period-scoping of the 'left' list"
    requirement: "DASH-02"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_ended_at_is_stamped_on_both_revoke_transitions"
        status: pass
    human_judgment: false
  - id: D4
    description: "expiring_soon is forward-looking from now (next 3 days), independent of the selected period (DASH-03)"
    requirement: "DASH-03"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_expiring_soon_is_forward_looking_from_now_not_period"
        status: pass
    human_judgment: false
  - id: D5
    description: "A custom date range (D-01) scopes revenue to an arbitrary bound, not a calendar month"
    requirement: "DASH-01"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_custom_date_range_scopes_revenue_to_arbitrary_bounds"
        status: pass
    human_judgment: false
  - id: D6
    description: "GET /api/blogger/dashboard returns the owner's own numbers and refuses a non-owner request the same way settings does (DASH-04 IDOR)"
    requirement: "DASH-04"
    verification:
      - kind: unit
        ref: "tests/test_dashboard.py#test_dashboard_route_refuses_non_owner_like_settings_does"
        status: pass
    human_judgment: false
  - id: D7
    description: "Dashboard Mini App screen: Settings 'Дашборд' entry row, month switcher (prev/next, next disabled on current month), 'Свой период'/'По месяцам' custom-range toggle, revenue card, and 3 list sections with correct empty-state copy and badge mapping"
    verification:
      - kind: unit
        ref: "python -c assertion (loadDashboard/api endpoint/dashboard string/revenue label present in frontend/app.js and frontend/index.html)"
        status: pass
    human_judgment: true
    rationale: "Visual/interaction correctness (month switcher re-scoping, badge colors, empty-state rendering, live revenue figures against real seeded payments) requires opening the Mini App on a real Telegram test bot -- deferred to phase-level human UAT per the plan's own human-check note; not automatable in this backend-only test environment."

duration: 40min
completed: 2026-07-13
status: complete
---

# Phase 4 Plan 1: Blogger Operations Dashboard Summary

**Blogger-facing revenue/joins/leaves/expiring dashboard backed by a period-scoped SQL aggregation over confirmed Payments and Subscription lifecycle columns, reusing Phase 1's ownership gate and Phase 3's cabinet-card render shape verbatim.**

## Performance

- **Duration:** 40 min
- **Started:** 2026-07-13T19:34:00+03:00 (approx.)
- **Completed:** 2026-07-13T19:43:01+03:00
- **Tasks:** 3
- **Files modified:** 9 (2 new backend files, 1 new migration, 1 new test file, 5 modified)

## Accomplishments
- `Subscription.ended_at` (nullable DateTime) + Alembic migration, stamped by both revoke sweeps (`sweep_renewal_grace`, `sweep_expired_resubmissions`) at the exact point each sets status "revoked"
- `dashboard_service.get_dashboard()`: revenue = SUM(confirmed `price_snapshot`) + `confirmed_count`, period-scoped `joined`/`left` lists (left rows carry a cancelled/revoked reason), forward-looking `expiring_soon` (3-day window, independent of the selected period), `_resolve_period()` defaulting to the current calendar month or passing through an explicit custom range (D-01)
- `GET /api/blogger/dashboard`: resolves ownership via `_resolve_owned_blogger` FIRST (DASH-04) — the route is the only place ownership is checked, the service never sees a client-supplied blogger id
- Dashboard Mini App screen: Settings "Дашборд" entry row, month switcher (`‹`/`›`, current-month default, `›` disabled on the current month), "Свой период"/"По месяцам" custom date-range toggle, revenue hero card, and three list sections (Новые подписчики / Отписавшиеся / Истекает скоро) reusing `.cabinet-card` verbatim
- `tests/test_dashboard.py`: 6 tests covering DASH-01 revenue correctness (count×price would fail the assertion), DASH-02 period-scoped joined/left with reason, `ended_at` stamping on both revoke transitions, DASH-03 forward-looking expiring-soon, D-01 custom range, and DASH-04 IDOR (start_param intruder gets 403/404, mirrors `test_settings_and_gate.py`'s existing pattern)

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing tests for dashboard aggregation, period selection, DASH-04 IDOR** - `476c277` (test)
2. **Task 2: ended_at column + migration, dashboard_service aggregation, ownership-gated GET route** - `f4e4e1c` (feat)
3. **Task 3: Dashboard Mini App screen — Settings entry, period controls, revenue card, 3 lists** - `897edbf` (feat)

_No REFACTOR commit needed — GREEN implementation required no cleanup pass._

## Files Created/Modified
- `app/services/dashboard_service.py` - `DASHBOARD_EXPIRING_WINDOW`, `_resolve_period()`, `DashboardListItem`/`DashboardSummary` dataclasses, `get_dashboard()`
- `alembic/versions/ec13a7894b5c_add_subscription_ended_at_column.py` - adds `subscriptions.ended_at`
- `app/db/models.py` - `Subscription.ended_at` column
- `app/services/subscription_service.py` - stamps `ended_at = now` in `sweep_renewal_grace` and `sweep_expired_resubmissions` at their existing revoke point
- `app/api/schemas.py` - `DashboardListItemOut`, `DashboardOut`
- `app/api/blogger.py` - `GET /api/blogger/dashboard`
- `frontend/index.html` - Dashboard `<section>` (period control, revenue card, 3 list sections), Settings "Дашборд" row
- `frontend/app.js` - `loadDashboard()`, month/range state machine, list-row rendering reusing `renderCabinetCard`'s DOM shape
- `frontend/styles.css` - `.month-switcher-row`/`.month-switcher__nav`, `.date-range-row`, revenue figure/caption, section-level empty-state text (zero new color/type roles)
- `tests/test_dashboard.py` - Tests A-F (RED in Task 1, GREEN after Task 2)

## Decisions Made
- Subscriber identifier for joined/left/expiring rows uses a stable "Подписчик #{subscriber_id}" label — no stored subscriber display name exists in this MVP's data model (Subscriber holds only `telegram_user_id`). Capturing a real name/username is a follow-up, out of scope here; the list still lists every subscriber unambiguously.
- The DASH-04 IDOR test authenticates the intruder via the owner's slug in (validated) `start_param` — a start_param-less request always self-scopes to the caller's own auto-created blogger row (per `resolve_own_blogger`'s fallback), so it can never demonstrate cross-owner leakage. This mirrors the existing precedent in `tests/test_settings_and_gate.py`'s Test C.

## Deviations from Plan

None - plan executed exactly as written. The `_resolve_owned_blogger`/`resolve_own_blogger` ownership gate, `DASHBOARD_EXPIRING_WINDOW` as an independent constant from `subscription_service.EXPIRING_WINDOW`, and the cabinet-card render reuse all followed 04-PATTERNS.md's pattern map directly.

## Known Stubs

None. Every field rendered by the Dashboard screen is wired to real data from `dashboard_service.get_dashboard()` — no hardcoded/mock values.

## Issues Encountered
None.

## User Setup Required

None - no external service configuration required. The `ended_at` migration was applied to both the local dev (`subbot`) and test (`subbot_test`) Postgres databases during this session; a production deploy will need `alembic upgrade head` run against Railway Postgres per the project's existing "restart uvicorn after any backend change" operational note (STATE.md).

## Next Phase Readiness
- Backend + frontend dashboard fully wired and covered by automated tests (80/80 suite green, no regression).
- **Pending human verification** (per the plan's own human-check note, deferred to phase-level UAT): opening the Mini App on a real Telegram test bot to confirm the month switcher re-scopes correctly, the custom-range picker works end-to-end, badge colors render as specified, and a second Telegram account genuinely cannot reach another blogger's dashboard in a live client (the automated DASH-04 test already proves this at the HTTP layer).
- Plans 04-02/04-03 (support relay, platform billing) can proceed independently — this plan touched no shared support/billing surface, only `Subscription.ended_at` (additive, non-breaking) and the new `dashboard_service`/`GET /api/blogger/dashboard` surface.

---
*Phase: 04-blogger-operations-platform-billing*
*Completed: 2026-07-13*

## Self-Check: PASSED

- FOUND: app/services/dashboard_service.py
- FOUND: alembic/versions/ec13a7894b5c_add_subscription_ended_at_column.py
- FOUND: tests/test_dashboard.py
- FOUND: .planning/phases/04-blogger-operations-platform-billing/04-01-SUMMARY.md
- FOUND commit: 476c277 (Task 1)
- FOUND commit: f4e4e1c (Task 2)
- FOUND commit: 897edbf (Task 3)
