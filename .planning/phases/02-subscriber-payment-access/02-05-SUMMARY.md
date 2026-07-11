---
phase: 02-subscriber-payment-access
plan: 05
subsystem: infra
tags: [railway-cron, asyncio, aiogram, sqlalchemy-async, subscription-sweep]

# Dependency graph
requires:
  - phase: 02-subscriber-payment-access (Plan 04)
    provides: subscription_service.sweep_expired_resubmissions() — the already-implemented, unit-tested PAY-06 lapse-revoke function this plan wires to a real production trigger
provides:
  - "app/jobs/sweep_resubmissions.py — standalone run-once entry point (`run_sweep()` + `main()` + `__main__` guard) invokable as `python -m app.jobs.sweep_resubmissions`"
  - "app/jobs/__init__.py — package marker enabling the module invocation"
  - "README.md Railway Cron Job configuration for the resubmission sweep (command, schedule, env vars)"
  - "tests/test_sweep_job.py — wiring proof: the entry point calls sweep_expired_resubmissions() with a live AsyncSession + the shared bot"
affects: [phase-3-scheduler-infra, deployment]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Railway Cron Job entry point pattern: async run_once() coroutine + sync main() wrapping asyncio.run() + `if __name__ == '__main__'` guard, so the process exits on completion instead of looping (STACK.md constraint)."

key-files:
  created:
    - app/jobs/__init__.py
    - app/jobs/sweep_resubmissions.py
    - tests/test_sweep_job.py
  modified:
    - README.md

key-decisions:
  - "Import subscription_service as a module (not the bound function) in sweep_resubmissions.py, so the call site `subscription_service.sweep_expired_resubmissions(...)` stays monkeypatchable by tests — matches the plan's explicit instruction to keep the test patchable."
  - "bot.session.close() runs in a `finally` block around the sweep call so the Cron Job process always exits cleanly even if the sweep raises, satisfying Railway's must-exit-on-completion constraint (STACK.md)."
  - "README schedule documented as hourly (`0 * * * *`, UTC) — comfortably above Railway's 5-minute minimum granularity; no requirement dictated a specific cadence, so the plan's own suggested example was used."

patterns-established:
  - "Standalone job module under app/jobs/ as the Railway Cron Job command target, separate from the FastAPI/aiogram web process — no in-process scheduler, per STACK.md's explicit 'What NOT to Use' entry for APScheduler-as-sole-mechanism."

requirements-completed: [PAY-06]

coverage:
  - id: D1
    description: "Standalone run-once entry point (python -m app.jobs.sweep_resubmissions) that opens a live AsyncSession, calls subscription_service.sweep_expired_resubmissions() with the shared bot, and exits cleanly."
    requirement: "PAY-06"
    verification:
      - kind: unit
        ref: "tests/test_sweep_job.py#test_run_sweep_invokes_sweep_expired_resubmissions_with_live_session_and_bot"
        status: pass
      - kind: unit
        ref: "tests/test_sweep_job.py#test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly"
        status: pass
    human_judgment: false
  - id: D2
    description: "README.md documents the Railway Cron Job configuration (command, schedule, shared env vars) for the resubmission sweep."
    requirement: "PAY-06"
    verification:
      - kind: other
        ref: "grep -q 'python -m app.jobs.sweep_resubmissions' README.md && grep -Eiq 'cron' README.md"
        status: pass
    human_judgment: false
  - id: D3
    description: "On a deployed Railway environment, a rejected payment's lapsed 24h resubmission window actually results in channel removal + notification once the Cron Job fires (or the entry point is run manually against the deployed DB)."
    verification: []
    human_judgment: true
    rationale: "Requires a live Railway deployment with a real Telegram channel/bot and an actual lapsed payment record — not reproducible in the local/mocked test suite. Carried from 02-VERIFICATION.md item 4 as an end-of-phase manual check."

# Metrics
duration: ~15min
completed: 2026-07-11
status: complete
---

# Phase 2 Plan 05: Wire PAY-06 Resubmission Sweep to a Production Trigger Summary

**Standalone `python -m app.jobs.sweep_resubmissions` Railway Cron Job entry point wiring the already-implemented `sweep_expired_resubmissions()` to a real, periodic production call site.**

## Performance

- **Duration:** ~15 min
- **Tasks:** 3 completed
- **Files modified:** 4 (2 created new: `app/jobs/__init__.py`, `app/jobs/sweep_resubmissions.py`; 1 test file created: `tests/test_sweep_job.py`; 1 modified: `README.md`)

## Accomplishments
- `app/jobs/sweep_resubmissions.py`: `run_sweep()` opens an `AsyncSession` via `async_session_maker`, calls `subscription_service.sweep_expired_resubmissions(session, bot)`, closes the bot's HTTP client session in a `finally`, and logs the revoked count; `main()` runs it once via `asyncio.run` and returns so the process exits on completion (Railway Cron Job requirement).
- `app/jobs/__init__.py` makes `python -m app.jobs.sweep_resubmissions` resolvable as a module invocation — this is the exact command documented as the Railway Cron Job's command target.
- README.md's "Railway deployment" section now documents a concrete Cron Job service (command, hourly UTC schedule, shared env vars with the web service) replacing the prior "added in later phases" deferral, and explains this is what enforces PAY-06's 24-hour resubmission window in a deployed system.
- `tests/test_sweep_job.py` proves the wiring only (not the sweep's own revoke logic, already covered by `tests/test_join_detection.py`): `run_sweep()` awaits `subscription_service.sweep_expired_resubmissions` exactly once with a real `AsyncSession` instance and the shared `bot` object; `main()` runs the coroutine to completion without raising.

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test — entry point invokes sweep_expired_resubmissions()** - `9a8fe80` (test)
2. **Task 2: Standalone run-once sweep entry point (Railway Cron Job command target)** - `ca98a11` (feat)
3. **Task 3: Document the Railway Cron Job configuration in README** - `8f49843` (docs)

_TDD gate sequence verified: `test(02-05)` commit (RED) precedes `feat(02-05)` commit (GREEN) in git log — no refactor commit was needed._

## Files Created/Modified
- `app/jobs/__init__.py` - package marker, empty
- `app/jobs/sweep_resubmissions.py` - `run_sweep()` + `main()` + `__main__` guard; the production call site `sweep_expired_resubmissions()` previously lacked
- `tests/test_sweep_job.py` - wiring proof (2 tests: async `run_sweep()` call assertions, sync `main()` completion)
- `README.md` - Railway deployment section, Cron Job step for the resubmission sweep

## Decisions Made
- Imported `subscription_service` as a module rather than the bound function, keeping the call site monkeypatchable — required for the wiring test to intercept the call without touching the real DB/Telegram API.
- `bot.session.close()` placed in a `finally` block so the Cron Job process exits cleanly even on a sweep exception, directly satisfying the T-02-05-02 DoS mitigation in the plan's threat model (Cron process must not hang).
- Hourly UTC schedule (`0 * * * *`) chosen for the README example — no specific cadence was mandated by requirements; well above Railway's 5-minute minimum.

## Deviations from Plan

None — plan executed exactly as written. No new architectural changes, no reimplementation of `sweep_expired_resubmissions()` itself (per the plan's explicit scope boundary).

## Issues Encountered

None. RED confirmed via `ModuleNotFoundError: No module named 'app.jobs'` on first test run (correct failure reason per acceptance criteria); GREEN achieved on first implementation attempt; full suite (`tests/` — 42 tests, the prior 40 plus these 2) passes.

## User Setup Required

None for local development/testing. For production: when the project is actually deployed to Railway, a human must create the Cron Job service in the Railway dashboard per the new README.md "Railway deployment" step 4 (command, schedule, env vars) — this is a one-time manual dashboard action, not something this plan's automated tests can perform, and is out of scope for local execution.

## Next Phase Readiness

- PAY-06's terminal clause ("...только потом доступ закрывается") now has a real, documented, tested production trigger — the 02-VERIFICATION.md gap for this item is closed at the code/test/docs level.
- Remaining manual verification (D3 above, carried from 02-VERIFICATION.md item 4): after an actual Railway deployment, confirm end-to-end that a lapsed rejected payment results in real channel removal + Telegram notification once the Cron Job fires. This requires a live deployment and is expected to happen at deploy time, not during this local plan execution.
- No blockers for Phase 3 (renewal/scheduler infrastructure) — this plan's `app/jobs/` pattern (standalone run-once module + Cron Job command) is directly reusable for any additional periodic jobs Phase 3 introduces.

---
*Phase: 02-subscriber-payment-access*
*Completed: 2026-07-11*

## Self-Check: PASSED

All created files found on disk (`app/jobs/__init__.py`, `app/jobs/sweep_resubmissions.py`, `tests/test_sweep_job.py`, `README.md`, this SUMMARY.md); all 3 task commits (`9a8fe80`, `ca98a11`, `8f49843`) found in git log. Full test suite (`tests/` — 42 tests) passes.
