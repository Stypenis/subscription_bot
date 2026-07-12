---
phase: 03-subscription-lifecycle-cabinet
plan: 02
subsystem: api, ui
tags: [fastapi, sqlalchemy, vanilla-js, telegram-mini-app, telegram-webapp-showpopup]

# Dependency graph
requires:
  - phase: 03-subscription-lifecycle-cabinet (Plan 01)
    provides: Subscription lifecycle columns (expires_at, auto_renew, grace_deadline), get_cabinet_subscriptions()/_resolve_cabinet_state() display-state helper, cabinet list screen, .status-badge--neutral/--destructive CSS
provides:
  - "get_subscription_detail()/get_owned_subscription()/set_auto_renew()/cancel_subscription() service layer -- ownership-scoped detail read + mutations, reusing _resolve_cabinet_state() verbatim"
  - "GET /api/subscriber/subscription/{blogger_slug}, PATCH .../auto-renew, POST .../cancel routes + SubscriptionDetailOut/AutoRenewIn schemas"
  - "Screen B (#subscription-section): all 5 display-state variants, .toggle auto-renew switch component, tg.showPopup destructive cancel confirmation, Продлить/Оформить-заново CTA reusing the existing subscriber payment flow"
  - "Cabinet list rows now tap-to-detail navigate (renderCabinetCard click -> loadSubscriptionDetail)"
affects: [03-03-renewal-automation]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Ownership-gate-before-mutation: get_owned_subscription() resolves+verifies the caller's own Subscription row and raises NoSubscriptionError (-> 404) BEFORE set_auto_renew()/cancel_subscription() is ever called -- a non-owned or nonexistent subscription is indistinguishable and never mutated"
    - "tg.showPopup destructive confirmation -- first native destructive dialog in the product, guarded the same 'if (tg && tg.showXxx)' way as every existing tg.showAlert call"
    - "SUBSCRIPTION_STATE_VARIANTS keyed by the 5 server-derived states, with the 'expiring' variant branching its body/CTA/cancel-visibility on the server-provided auto_renew flag rather than a 6th state"

key-files:
  created:
    - tests/test_cabinet_detail.py
  modified:
    - app/services/subscription_service.py
    - app/api/subscriber.py
    - app/api/schemas.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "cancel_subscription() and set_auto_renew() both only ever flip Subscription.auto_renew -- cancel never touches status/expiry; the 'Отменена' badge is derived from auto_renew by the existing _resolve_cabinet_state() helper, never stored as a separate value"
  - "PATCH auto-renew and POST cancel both re-resolve get_subscription_detail() after mutating (a second identity-mapped SELECT, cheap) rather than hand-building the response inline, so the returned SubscriptionDetailOut always reflects the same state-derivation path the GET route uses -- no risk of the two ever drifting"
  - "'Продлить'/'Оформить заново' route through the existing enterSubscriberFlow(bloggerSlug) (Phase 2 PAY-01 payment/receipt flow) rather than a new renewal-specific screen or endpoint, exactly as CAB-02 specifies"
  - "The subscription detail screen keeps NO_BACK_SCREENS excluded (unlike cabinet/status/offer/payment) since it's reached from within the app (tapping a cabinet row); goBack() re-fetches via loadCabinet() rather than replaying stale cached cabinet data, so a toggle/cancel on the detail screen is reflected when returning to the list"

requirements-completed: [CAB-01, CAB-02, CAB-03, CAB-04]

coverage:
  - id: D1
    description: "CAB-01 detail read: GET /api/subscriber/subscription/{blogger_slug} returns the resolved state, expiry, auto_renew, price, and blogger name for the owning subscriber"
    requirement: CAB-01
    verification:
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_get_subscription_detail_returns_resolved_state"
        status: pass
    human_judgment: false
  - id: D2
    description: "All five display-state resolution variants (active/expiring/grace/cancelled/revoked) resolve correctly from status+auto_renew+expires_at+grace_deadline+now, including hours_left for grace"
    requirement: CAB-01
    verification:
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_state_resolution_cancelled"
        status: pass
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_state_resolution_active"
        status: pass
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_state_resolution_expiring"
        status: pass
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_state_resolution_grace"
        status: pass
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_state_resolution_revoked"
        status: pass
    human_judgment: false
  - id: D3
    description: "CAB-04 auto-renew toggle: PATCH .../auto-renew flips auto_renew on the owning subscriber's row and returns updated state; a second PATCH re-enables it"
    requirement: CAB-04
    verification:
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_patch_auto_renew_toggles_and_re_enables"
        status: pass
    human_judgment: false
  - id: D4
    description: "CAB-03 explicit cancel: POST .../cancel sets auto_renew False, leaves status/access unchanged (access continues to period end), returns expires_at"
    requirement: CAB-03
    verification:
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_post_cancel_turns_off_auto_renew_leaves_access"
        status: pass
    human_judgment: false
  - id: D5
    description: "IDOR isolation: GET/PATCH/POST for a blogger_slug the caller has no subscription under all 404 and mutate nothing -- the owning subscriber's row is verified unchanged afterward"
    verification:
      - kind: unit
        ref: "tests/test_cabinet_detail.py#test_idor_non_owned_subscription_404s_and_mutates_nothing"
        status: pass
    human_judgment: false
  - id: D6
    description: "Screen B frontend: all 5 state variants render from server state, toggle switches auto-renew optimistically with revert-on-failure, tg.showPopup destructive cancel confirmation, re-enable works, Продлить/Оформить-заново CTA opens the existing payment flow"
    verification:
      - kind: automated_ui
        ref: "node --check frontend/app.js; grep gates for toggle__knob/SUBSCRIPTION_STATE_VARIANTS/showPopup/renderSubscriptionDetail/Автопродление; full pytest suite"
        status: pass
      - kind: manual_procedural
        ref: "03-02-PLAN.md human-check: on a throwaway test bot, tap a subscription, toggle auto-renew, cancel with confirmation, re-enable, tap Продлить/Оформить заново in expiring/grace/revoked states"
        status: unknown
    human_judgment: true
    rationale: "Visual/interaction correctness inside the real Telegram Mini App (toggle animation, native showPopup rendering, badge/CTA per state) requires human eyes per this project's human_verify_mode: end-of-phase config; deferred to phase-level UAT, not blocking this plan's automated gates (same deferral Plan 01 used for its own human-check)."

# Metrics
duration: 35min
completed: 2026-07-13
status: complete
---

# Phase 3 Plan 2: Subscription Detail Screen (Screen B) + Ownership-Scoped Auto-Renew/Cancel Summary

**GET/PATCH/POST `/api/subscriber/subscription/{blogger_slug}[...]` (ownership-gated detail read, auto-renew toggle, explicit cancel) backed by a `get_owned_subscription()`/`_resolve_cabinet_state()` service layer, plus a vanilla-JS Screen B rendering all five display-state variants with a new `.toggle` switch component and the product's first `tg.showPopup` destructive confirmation.**

## Performance

- **Duration:** 35 min
- **Started:** 2026-07-13T00:05:00Z (approx, worktree spawn)
- **Completed:** 2026-07-13T00:40:00Z
- **Tasks:** 3/3 completed
- **Files modified:** 6 (1 created, 5 modified)

## Accomplishments

- `subscription_service.get_owned_subscription()` is the single IDOR gate every mutation resolves through BEFORE touching a row -- a non-owned or nonexistent subscription raises `NoSubscriptionError`, which the route layer turns into a 404 indistinguishable from "doesn't exist."
- `get_subscription_detail()` reuses Plan 01's `_resolve_cabinet_state()` verbatim (no duplicated state logic) to derive the same 5-value display state for the detail screen, plus `hours_left` for the grace variant.
- `set_auto_renew()`/`cancel_subscription()` mirror `confirm_payment`'s resolve-row -> mutate -> single-commit shape exactly; cancel is documented as auto_renew-off only -- it never touches `status`, since the "Отменена" badge is a derived read, not a stored value.
- Three new ownership-checked routes (`GET`/`PATCH .../auto-renew`/`POST .../cancel`) all resolve the blogger by slug, the caller's own `Subscriber` via `get_or_create_subscriber`, then the caller's own `Subscription` via `get_owned_subscription` -- the same three-step resolution shape on every route.
- Screen B (`#subscription-section`) mirrors the existing `#status-section` skeleton (`.success-hero`/`.status-badge`/`.status-body`/`.cta-button`) exactly, adding a new `.toggle`/`.toggle__knob` switch component (44x24 track, 20px knob, CSS-only slide transition, disabled modifier for grace) and a destructive-colored `.secondary-link--destructive` "Отменить подписку" link.
- `SUBSCRIPTION_STATE_VARIANTS` encodes all 5 states with the "expiring" variant branching its body copy, CTA, and cancel-link visibility on the server-provided `auto_renew` flag (rather than inventing a 6th state) -- the client never computes which branch to show, it only reads the flag.
- The auto-renew toggle is optimistic (flips immediately, PATCHes in the background, reverts + `tg.showAlert`s on failure); the cancel link fires the product's first `tg.showPopup` destructive confirmation (`"Отменить подписку"` / `"Не отменять"`), confirming turns auto-renew off via the same PATCH-equivalent POST endpoint.
- Cabinet list rows now navigate into the detail screen on tap (`renderCabinetCard`'s click handler -> `loadSubscriptionDetail`); `goBack()` from the detail screen re-fetches the cabinet list rather than replaying stale data, so a toggle/cancel is reflected on return.

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for detail read + ownership-scoped auto-renew toggle + cancel** - `ef88962` (test)
2. **Task 2: Detail state-resolver service + ownership-checked auto-renew/cancel routes** - `48ee303` (feat)
3. **Task 3: Screen B detail UI — state variants, auto-renew toggle, cancel confirmation, renew CTA** - `8837c51` (feat)

**Plan metadata:** (pending — final docs commit runs after this summary)

_Note: Task 1 is the RED step of this plan's TDD-tagged Task 1 (confirmed 404 on the missing route, not a test-internal error); Task 2 is the GREEN step that makes all 9 `test_cabinet_detail.py` cases pass._

## Files Created/Modified

- `app/services/subscription_service.py` — `NoSubscriptionError`, `SubscriptionDetail` dataclass, `get_owned_subscription()`, `_build_subscription_detail()`, `get_subscription_detail()`, `set_auto_renew()`, `cancel_subscription()`
- `app/api/subscriber.py` — `GET /api/subscriber/subscription/{blogger_slug}`, `PATCH .../auto-renew`, `POST .../cancel`, `_subscription_detail_out()` mapper
- `app/api/schemas.py` — `SubscriptionDetailOut`, `AutoRenewIn`
- `frontend/index.html` — `#subscription-section` (Screen B skeleton, toggle row, cancel link)
- `frontend/app.js` — `SUBSCRIPTION_STATE_VARIANTS`, `renderSubscriptionDetail()`, `loadSubscriptionDetail()`, toggle click handler (optimistic + revert), cancel-link `tg.showPopup` handler, CTA dispatch (`enterSubscriberFlow` reuse), cabinet-row tap wiring, `goBack()`/`SCREEN_META`/`hideAllSections()` extensions
- `frontend/styles.css` — `.toggle`/`.toggle__knob` (+ `.toggle--disabled`), `.secondary-link--destructive`
- `tests/test_cabinet_detail.py` — 9 tests: detail read, 5 state-resolution variants, toggle on/off/re-enable, cancel, IDOR

## Decisions Made

- `cancel_subscription()` never mutates `status` — cancel is defined purely as auto_renew-off; the "Отменена" display state is derived by the existing `_resolve_cabinet_state()` helper, not a separately tracked column. This keeps the state machine single-sourced (one derivation function for both the cabinet list and the detail screen).
- After a PATCH/POST mutation, the route re-calls `get_subscription_detail()` rather than hand-assembling a response inline — since `AsyncSession` is `expire_on_commit=False` and both calls hit the same identity-mapped row, this is a cheap extra `SELECT` that guarantees the mutation response and the GET response can never drift in their state-derivation logic.
- The "Продлить"/"Оформить заново" CTA calls the existing `enterSubscriberFlow(bloggerSlug)` (Phase 2's `loadSubscriberState`-driven offer/payment/status routing) rather than adding a parallel renewal-specific code path, per CAB-02's explicit instruction that a renewal is the same receipt flow at the blogger's current price.
- Subscription detail is deliberately excluded from `NO_BACK_SCREENS` (unlike cabinet/status/offer/payment, which are session entry points) since it's always reached by tapping a cabinet row within the same session — the back button returns to a freshly re-fetched cabinet list.

## Deviations from Plan

**1. [Rule 2 - Missing Critical] Added `.secondary-link--destructive` CSS modifier**

- **Found during:** Task 3 (Screen B detail UI)
- **Issue:** The plan's file list for `frontend/styles.css` only names `.toggle`/`.toggle__knob`, but 03-UI-SPEC.md's Color table and Screen B field spec both specify the "Отменить подписку" link must render in the Destructive color token (`#FF3B30`/`var(--color-destructive)`) — "first user-tappable destructive control in the product." The existing `.secondary-link` class hardcodes `var(--color-accent)` (blue), which would have shipped the cancel link in the wrong color, contradicting the UI contract's explicit rationale (destructive action must not look like a neutral navigation link).
- **Fix:** Added a one-line `.secondary-link--destructive { color: var(--color-destructive); }` modifier reusing the existing `--color-destructive` custom property (no new hardcoded value) and the existing `.secondary-link` layout — applied as an additional class on the "Отменить подписку" button, `.secondary-link.secondary-link--destructive`.
- **Files modified:** `frontend/styles.css`, `frontend/index.html`
- **Verification:** `grep -q 'secondary-link--destructive' frontend/styles.css`; visual correctness deferred to the end-of-phase human-check per this project's `human_verify_mode: end-of-phase`.
- **Committed in:** `8837c51` (Task 3 commit)

---

**Total deviations:** 1 auto-fixed (1 missing critical — correct color token per the UI design contract)
**Impact on plan:** Necessary for UI-SPEC compliance (Dimension 3 Color). No scope creep — reuses an existing CSS variable and layout class, adds no new visual primitive.

## Issues Encountered

None. Ran `pytest`/`node --check` against the main repo's `.venv` (`/Users/tema/Desktop/subscription_bot/.venv`) and the already-running local Postgres `subbot_test` database, same as Plan 01's execution — a local dev-environment detail, not a code change.

## User Setup Required

None - no external service configuration required. Per STATE.md's standing Operational decision, the dev uvicorn process (in the user's own working copy, outside this worktree) must be restarted after this plan's backend changes land, since it does not run with `--reload`; the frontend changes (app.js/styles.css/index.html) are picked up live.

## Next Phase Readiness

- Plan 03 (renewal automation sweeps, RENEW-01..03) can read `grace_deadline`/`reminder_sent_at`/`renewal_requested_at` and write `grace_deadline`/`status="grace"` — the display-state resolver this plan's detail screen consumes (`_resolve_cabinet_state`) already handles the "grace" branch and `hours_left` computation Plan 03's sweep will populate for real.
- `get_owned_subscription()`/`get_subscription_detail()` are now the canonical ownership-scoped read/resolve helpers any future subscriber-facing subscription route should reuse rather than re-deriving a parallel resolution query.
- Outstanding: the plan's `<human-check>` (toggle/cancel/re-enable/renew-CTA walkthrough on a throwaway test bot) is deferred to end-of-phase UAT per this project's `human_verify_mode: end-of-phase` config — not a blocker for this plan's completion, tracked in the coverage table (D6) as `human_judgment: true`.

---
*Phase: 03-subscription-lifecycle-cabinet*
*Completed: 2026-07-13*

## Self-Check: PASSED

All 8 created/modified files and the SUMMARY.md itself verified present on disk; all 4 task/docs commit hashes (`ef88962`, `48ee303`, `8837c51`, `cd6de4a`) verified present in `git log --oneline --all`.
