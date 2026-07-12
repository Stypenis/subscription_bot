---
phase: 03-subscription-lifecycle-cabinet
plan: 03
subsystem: api, jobs
tags: [aiogram, sqlalchemy, railway-cron, telegram-bot-messages]

# Dependency graph
requires:
  - phase: 03-subscription-lifecycle-cabinet (Plan 01)
    provides: Subscription lifecycle columns (expires_at, auto_renew, grace_deadline, reminder_sent_at, renewal_requested_at), SUBSCRIPTION_PERIOD/EXPIRING_WINDOW constants
  - phase: 03-subscription-lifecycle-cabinet (Plan 02)
    provides: get_subscription_detail()/_resolve_cabinet_state() grace-state handling the sweeps below populate for real
affects: []

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Sweep-notification retry-once helper (_send_with_retry_once): the TelegramRetryAfter-retry-once-then-swallow block factored into one shared function, reused by all four Plan 03 sweeps instead of re-inlining it four times"
    - "Renewal detection at confirm time: a payment confirmation counts as a renewal (extends expires_at, clears grace, resets guards) iff the linked Subscription is status='grace' OR its expires_at is already within EXPIRING_WINDOW -- otherwise it is an initial confirm and behavior is unchanged"
    - "Combined daily Cron entry point: one app/jobs/sweep_renewals.py runs all four sweeps in lifecycle order (reminders -> renewal requests -> expiry-to-grace -> grace-lapse revoke) in a single session/bot lifecycle, mirroring sweep_resubmissions.py's must-exit-on-completion shape"

key-files:
  created:
    - app/jobs/sweep_renewals.py
    - tests/test_renewals.py
    - tests/test_sweep_renewals_job.py
  modified:
    - app/services/subscription_service.py
    - README.md

key-decisions:
  - "RENEWAL_REQUEST_WINDOW (1 day) declared as its own named constant, distinct from EXPIRING_WINDOW (3 days) -- the day-before renewal-request sweep and the 3-day reminder sweep fire on different days and need independent, non-aliased windows"
  - "confirm_payment's renewal-price is resolved from blogger.price (current price) for the renewal-request bot message (PRICE-02: renewal at current price), while the 3-day reminder message uses subscription.price_paid as a reasonable preview since no payment is being requested yet at that point"
  - "sweep_renewal_grace's 'no later valid activity' re-check uses Payment.status == 'confirmed' only (not pending_review) -- a renewal only actually closes the loop once the blogger approves it, mirroring confirm_payment being the sole place expires_at is ever extended"
  - "grace_started_at is derived as grace_deadline - RENEWAL_GRACE_WINDOW rather than adding a separate grace_started_at column -- the 24h window is fixed (D-02), so the start point is always recoverable from the deadline alone"

requirements-completed: [RENEW-01, RENEW-02, RENEW-03]

coverage:
  - id: D1
    description: "RENEW-01: sweep_three_day_reminders sends the auto-renew-ON/OFF reminder copy for a subscription expiring within 3 days, stamps reminder_sent_at (idempotent), and ignores a subscription expiring in 5 days"
    requirement: RENEW-01
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_sweep_three_day_reminders_sends_by_autorenew_and_is_idempotent"
        status: pass
    human_judgment: false
  - id: D2
    description: "RENEW-02: sweep_renewal_requests sends the renewal-payment-request copy (current blogger price + payment link) only for auto_renew=True subscriptions expiring tomorrow, stamps renewal_requested_at (idempotent); auto_renew=False is never auto-requested (D-01, no silent charge)"
    requirement: RENEW-02
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_sweep_renewal_requests_sends_only_for_autorenew_on_and_is_idempotent"
        status: pass
    human_judgment: false
  - id: D3
    description: "RENEW-03 start: sweep_expiry_to_grace moves a past-expiry active subscription to status=grace with grace_deadline=now+24h, sends the grace-start copy, and never calls bot.ban_chat_member (D-03: access continues uninterrupted)"
    requirement: RENEW-03
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_sweep_expiry_to_grace_starts_grace_without_revoking"
        status: pass
    human_judgment: false
  - id: D4
    description: "RENEW-03 terminal: sweep_renewal_grace revokes access + notifies + marks revoked for a grace subscription whose grace_deadline has lapsed with no confirmed renewal, and leaves a still-in-window grace subscription untouched -- mirrors sweep_expired_resubmissions' structure exactly (T-03-03-02)"
    requirement: RENEW-03
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_sweep_renewal_grace_revokes_lapsed_and_leaves_in_window_untouched"
        status: pass
    human_judgment: false
  - id: D5
    description: "Renewal-extension: confirm_payment extends expires_at by one SUBSCRIPTION_PERIOD, clears grace_deadline, and resets the reminder/request guards for a renewal (grace, or expiring within EXPIRING_WINDOW); an initial confirm (expiry far out) does not extend"
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_confirm_payment_extends_period_for_renewal_but_not_for_initial_confirm"
        status: pass
    human_judgment: false
  - id: D6
    description: "Combined daily Railway Cron entry point (app/jobs/sweep_renewals.py) runs all four sweeps once with a live session + shared bot, then exits; README documents the new Cron Job command"
    verification:
      - kind: unit
        ref: "tests/test_sweep_renewals_job.py#test_run_sweep_invokes_all_four_sweeps_with_live_session_and_bot / #test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly"
        status: pass
      - kind: other
        ref: "python -c \"import app.jobs.sweep_renewals\" (with env vars set); grep -q 'sweep_renewals' README.md"
        status: pass
    human_judgment: false
  - id: D7
    description: "End-to-end manual walkthrough on a real test bot: reminder/renewal-request/grace-start/grace-lapsed DMs arrive with correct wording and access is revoked only after grace lapses"
    verification: []
    human_judgment: true
    rationale: "Requires observing real Telegram DM delivery and channel-membership state on a live test bot/channel over a forced-expiry timeline; deferred to end-of-phase UAT per this project's human_verify_mode: end-of-phase config, same deferral Plans 01/02 used."

# Metrics
duration: 15min
completed: 2026-07-13
status: complete
---

# Phase 3 Plan 3: Renewal Automation Sweeps (RENEW-01/02/03) Summary

**One combined daily Railway Cron Job (`app/jobs/sweep_renewals.py`) running four `subscription_service` sweeps in lifecycle order — 3-day reminder, day-before renewal request (current price + payment link), expiry-to-24h-grace, grace-lapse revoke — plus a `confirm_payment` extension that closes the loop by extending `expires_at` and clearing grace on a confirmed renewal receipt.**

## Performance

- **Duration:** 15 min
- **Started:** 2026-07-13T00:44:45Z (worktree base commit)
- **Completed:** 2026-07-13T00:55:31Z (last task commit)
- **Tasks:** 3/3 completed
- **Files modified:** 5 (2 created test files, 1 created job file, 1 modified service file, 1 modified README)

## Accomplishments

- `subscription_service.sweep_three_day_reminders()` (RENEW-01) sends the exact auto-renew-ON or -OFF copy from 03-UI-SPEC.md for any active subscription within `EXPIRING_WINDOW` (3 days) of `expires_at`, stamping `reminder_sent_at` so a twice-daily cron run never double-notifies.
- `subscription_service.sweep_renewal_requests()` (RENEW-02) sends the renewal-payment-request copy — resolving the blogger's **current** `payment_link` + `price` (PRICE-02) — only for `auto_renew=True` subscriptions expiring within `RENEWAL_REQUEST_WINDOW` (1 day), stamping `renewal_requested_at`. `auto_renew=False` subscribers are never auto-requested (D-01: no silent charge, ever).
- `subscription_service.sweep_expiry_to_grace()` (RENEW-03 start) moves a past-`expires_at` active subscription to `status="grace"` with `grace_deadline = now + RENEWAL_GRACE_WINDOW` (24h, D-02) and sends the grace-start DM — access is never revoked here (D-03).
- `subscription_service.sweep_renewal_grace()` (RENEW-03 terminal) mirrors `sweep_expired_resubmissions()`'s exact structure: query lapsed grace rows → re-check no confirmed renewal Payment landed after grace started → `channel_access.revoke` + retry-once notify → mark `"revoked"` → commit.
- `confirm_payment()` now detects a renewal (subscription in grace, or `expires_at` already within `EXPIRING_WINDOW`) and extends `expires_at` by one `SUBSCRIPTION_PERIOD` from `max(expires_at, now)`, clears `grace_deadline`, and resets `reminder_sent_at`/`renewal_requested_at` — an initial confirm (fresh subscription, expiry far out) is unaffected, preserving the pre-Plan-03 behavior exactly.
- `app/jobs/sweep_renewals.py` is the one combined daily Railway Cron entry point: opens a single session, runs all four sweeps in lifecycle order (reminders → requests → expiry-to-grace → grace-lapse revoke), closes the bot session, logs a per-sweep count, and exits — per Railway's must-exit-on-completion constraint for Cron Jobs.
- `_send_with_retry_once()` factors the `TelegramRetryAfter`-retry-once-then-swallow block into one shared helper, reused verbatim by all four new sweeps instead of re-inlining the same four-line pattern four times.

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing tests for the four sweeps + renewal-extension on confirm** - `48ac62d` (test)
2. **Task 2: Reminder/request/grace sweep functions + renewal-extension logic** - `0962851` (feat)
3. **Task 3: Combined daily Railway Cron entry point + wiring test + README** - `74cdb97` (feat)

**Plan metadata:** (pending — final docs commit runs after this summary)

_Note: Task 1 is the RED step of this plan's TDD-tagged Task 1 (confirmed `AttributeError` on the missing sweep functions, not a test-internal error); Task 2 is the GREEN step that makes all 5 `test_renewals.py` cases pass._

## Files Created/Modified

- `app/services/subscription_service.py` — `RENEWAL_GRACE_WINDOW`, `RENEWAL_REQUEST_WINDOW` constants; five notification-copy constants (`_REMINDER_3D_AUTORENEW_ON_MESSAGE`, `_REMINDER_3D_AUTORENEW_OFF_MESSAGE`, `_RENEWAL_REQUEST_MESSAGE`, `_GRACE_START_MESSAGE`, `_GRACE_LAPSED_MESSAGE`); `_send_with_retry_once()` shared notify helper; `sweep_three_day_reminders()`, `sweep_renewal_requests()`, `sweep_expiry_to_grace()`, `sweep_renewal_grace()`; renewal-extension branch in `confirm_payment()`
- `app/jobs/sweep_renewals.py` — combined daily Railway Cron entry point (`run_sweep`, `main`)
- `README.md` — new "Add a second Cron Job service" step documenting `python -m app.jobs.sweep_renewals`
- `tests/test_renewals.py` — Tests A-E (three-day reminder, renewal request, grace start, grace lapse, confirm-payment extension)
- `tests/test_sweep_renewals_job.py` — wiring tests proving `run_sweep()`/`main()` invoke all four sweeps with a live session + shared bot

## Decisions Made

- `RENEWAL_REQUEST_WINDOW = timedelta(days=1)` is its own named constant, kept distinct from `EXPIRING_WINDOW` (3 days) since the two sweeps trigger on different days within the lifecycle.
- The renewal-request bot message resolves `blogger.price` (current price) rather than `subscription.price_paid` (the original snapshot), directly implementing PRICE-02 ("renewal at current price"). The 3-day reminder message (which requests nothing yet, just previews) uses `price_paid` as a reasonable preview figure.
- `sweep_renewal_grace()`'s re-check for "no later valid activity" only counts a `Payment.status == "confirmed"` row created after grace started — a `pending_review` receipt alone does not stop the revoke, since `confirm_payment()` (blogger-gated) is the only place that actually extends `expires_at`. This mirrors the product's manual-review backstop.
- `grace_started_at` is computed as `grace_deadline - RENEWAL_GRACE_WINDOW` rather than adding a new column, since the grace window is a fixed 24h (D-02) and is therefore always recoverable from the deadline alone.
- Extracted `_send_with_retry_once()` as a small shared helper for the four new sweeps' Telegram notify calls, rather than re-inlining the existing `TelegramRetryAfter`/`TelegramAPIError` block four separate times — the retry *policy* (reused verbatim per the plan's instruction) was never re-derived, only its repetition was reduced.

## Deviations from Plan

None — plan executed exactly as written. All four sweep functions, the five notification-copy constants, `RENEWAL_GRACE_WINDOW`, the `confirm_payment` renewal-extension branch, the combined Cron entry point, the wiring test, and the README update all match the plan's `<action>` blocks. The only addition beyond the plan's explicit artifact list is `RENEWAL_REQUEST_WINDOW` (a small named constant for the day-before window) and the `_send_with_retry_once()` helper (a DRY factoring of a block the plan explicitly said to reuse verbatim) — both are implementation details in service of the plan's own instructions, not new scope, so not logged as Rule 1-4 deviations.

## Issues Encountered

None. Ran `pytest`/`python -c "import ..."` against the main repo's `.venv` (`/Users/tema/Desktop/subscription_bot/.venv`) and the already-running local Postgres `subbot_test` database, same as Plans 01/02's execution — a local dev-environment detail, not a code change. `python -c "import app.jobs.sweep_renewals"` requires the same env vars (`BOT_TOKEN`, `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`) as the pre-existing `sweep_resubmissions.py` module already does — not a regression, just how `app.config.Settings()` has always behaved for any standalone-import verification outside pytest's `conftest.py`.

## User Setup Required

None — no external service configuration required for this plan itself. Per STATE.md's standing Operational decision, the dev uvicorn process (in the user's own working copy, outside this worktree) must be restarted after this plan's backend changes land, since it does not run with `--reload`. Separately, per README's new step 5, a second Railway Cron Job service (`python -m app.jobs.sweep_renewals`, e.g. daily at `0 6 * * *` UTC) needs to be provisioned before this phase's automation is live in production — tracked as a deployment step, not a blocker for this plan's completion.

## Next Phase Readiness

- Phase 3 (Subscription Lifecycle & Cabinet) is now feature-complete across all three plans: cabinet list + schema (01), detail screen + mutations (02), renewal automation (03). RENEW-01/02/03 and CAB-01..05 are all implemented.
- Outstanding: this plan's manual end-to-end walkthrough (forcing a subscription's `expires_at` near/past on a test bot and running `python -m app.jobs.sweep_renewals` to confirm DM wording + access timing) is deferred to end-of-phase UAT per this project's `human_verify_mode: end-of-phase` config — not a blocker for this plan's completion, tracked in the coverage table (D7) as `human_judgment: true`. Plans 01 and 02's own deferred human-checks (Mini App entry-routing walkthrough, toggle/cancel/re-enable/renew-CTA walkthrough) remain outstanding from earlier in the phase and should be walked through in the same end-of-phase UAT session.
- The second Railway Cron Job (README step 5) needs to actually be provisioned in Railway before this automation runs in production — a deployment action, not a code gap.

---
*Phase: 03-subscription-lifecycle-cabinet*
*Completed: 2026-07-13*

## Self-Check: PASSED

All 6 created/modified files (`app/services/subscription_service.py`, `app/jobs/sweep_renewals.py`, `tests/test_renewals.py`, `tests/test_sweep_renewals_job.py`, `README.md`, and this SUMMARY.md) verified present on disk; all 4 task/docs commit hashes (`48ac62d`, `0962851`, `74cdb97`, `09233d4`) verified present in `git log --oneline --all`.
