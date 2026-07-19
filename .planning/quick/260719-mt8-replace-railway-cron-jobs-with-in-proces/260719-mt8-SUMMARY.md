---
phase: 260719-mt8
plan: 01
subsystem: infra
tags: [apscheduler, fastapi, lifespan, cron, scheduling]

requires:
  - phase: 04-blogger-operations-platform-billing
    provides: app/jobs/sweep_renewals.py and app/jobs/sweep_billing.py, both exposing an importable async run_sweep() (RENEW-01/02/03, BILL-01/02)
provides:
  - "An AsyncIOScheduler running inside the existing `web` FastAPI process, started/stopped in lifespan()"
  - "sweep_renewals.run_sweep scheduled daily at 06:00 UTC"
  - "sweep_billing.run_sweep scheduled monthly on the 1st at 07:00 UTC"
  - "Startup log lines enumerating each scheduled job and its next run time (railway logs liveness signal)"
affects: [ops, deployment, railway-cron-jobs]

tech-stack:
  added: ["apscheduler==3.11.3"]
  patterns:
    - "In-process AsyncIOScheduler wired into FastAPI's lifespan async context manager (start after existing startup work, shutdown after yield, both wrapped so failures don't crash the app)"
    - "Job wrapper coroutines import the target module (not the function) so tests can monkeypatch `module.run_sweep` on the module object"

key-files:
  created:
    - app/scheduler.py
    - tests/test_scheduler.py
  modified:
    - requirements.txt
    - app/main.py

key-decisions:
  - "Replaced the stuck Railway Cron Job services (renewals-cron/billing-cron, whose Cron Schedule field was uneditable because they were created as plain services, not the dedicated Cron Job resource type) with an in-process APScheduler inside the single-worker `web` service, rather than waiting on the manual Railway dashboard fix deferred since 2026-07-17"
  - "CronTrigger's own `timezone` kwarg must be set explicitly to 'UTC' on each trigger — it does NOT inherit the scheduler's own timezone='UTC' setting, and defaults to the host machine's local timezone otherwise (caught live: this dev/CI host is Europe/Moscow, which would have fired both jobs 3h off from 06:00/07:00 UTC)"
  - "app/jobs/sweep_resubmissions.py (PAY-06) was deliberately NOT scheduled here — see Open Decision below"

requirements-completed: [RENEW-01, RENEW-02, RENEW-03, BILL-01, BILL-02]

coverage:
  - id: D1
    description: "AsyncIOScheduler starts inside the web process on FastAPI startup and stops cleanly on shutdown"
    verification:
      - kind: unit
        ref: "tests/test_scheduler.py#test_build_scheduler_registers_exactly_the_two_expected_jobs"
        status: pass
      - kind: integration
        ref: "python3 -c \"import app.main\" (verify lifespan imports build_scheduler/log_schedule)"
        status: pass
    human_judgment: true
    rationale: "Real scheduler.start()/shutdown() only executes under the real ASGI lifespan (uvicorn), which the httpx.ASGITransport test client does not invoke — confirming the scheduler is actually alive in production requires checking `railway logs` after deploy, per the plan's own must_haves."
  - id: D2
    description: "sweep_renewals.run_sweep scheduled daily at 06:00 UTC; sweep_billing.run_sweep scheduled monthly 1st at 07:00 UTC, both in UTC regardless of host timezone"
    requirement: "RENEW-01, RENEW-02, RENEW-03, BILL-01, BILL-02"
    verification:
      - kind: unit
        ref: "tests/test_scheduler.py#test_build_scheduler_registers_exactly_the_two_expected_jobs"
        status: pass
    human_judgment: false
  - id: D3
    description: "Startup logs list each scheduled job id and its next run time; each job logs fire/complete/fail; a job exception is caught and does not stop the scheduler"
    verification:
      - kind: unit
        ref: "tests/test_scheduler.py#test_run_renewals_swallows_exception_without_raising"
        status: pass
      - kind: unit
        ref: "tests/test_scheduler.py#test_run_billing_swallows_exception_without_raising"
        status: pass
    human_judgment: true
    rationale: "The `railway logs` startup enumeration line itself (log_schedule) is only observable in a real deploy, not exercised by the test suite (lifespan doesn't run under ASGITransport)."
  - id: D4
    description: "Existing test suite still passes unchanged, plus new scheduler tests"
    verification:
      - kind: unit
        ref: "python3 -m pytest -q (118 passed: 113 pre-existing + 5 new)"
        status: pass
    human_judgment: false

# Metrics
duration: 5min
completed: 2026-07-19
status: complete
---

# Quick Task 260719-mt8: Replace Railway Cron Jobs with In-Process APScheduler Summary

**In-process AsyncIOScheduler wired into FastAPI's lifespan, running the existing sweep_renewals (daily 06:00 UTC) and sweep_billing (monthly 1st 07:00 UTC) callables inside the single-worker `web` service, since the dedicated Railway Cron Job services were never actually created as Cron Jobs and their schedule field is uneditable.**

## Performance

- **Duration:** ~5 min (task commits 16:35–16:37 UTC+3)
- **Tasks:** 3/3 completed
- **Files modified:** 4 (requirements.txt, app/scheduler.py, app/main.py, tests/test_scheduler.py)

## Accomplishments

- Added `apscheduler==3.11.3` (the version already pinned in `.claude/CLAUDE.md`'s stack doc) and installed it into the project's `.venv`.
- Created `app/scheduler.py`: `build_scheduler()` registers `sweep_renewals` (daily 06:00 UTC) and `sweep_billing` (monthly 1st 07:00 UTC) via `CronTrigger`, with `coalesce=True`, `max_instances=1`, `misfire_grace_time=300` hardening. Wrapper coroutines log fire/complete and swallow exceptions via `logger.exception` so one bad run can't kill the scheduler. `log_schedule()` logs each job's id and next run time for `railway logs` liveness confirmation.
- Wired `build_scheduler()`/`scheduler.start()`/`log_schedule()` into `app/main.py`'s `lifespan()` after the existing webhook registration, and `scheduler.shutdown(wait=False)` (guarded by try/except) after `yield`.
- Added `tests/test_scheduler.py`: structural schedule assertions (job ids, CronTrigger fields, UTC timezone), wrapper-invokes-job tests for both jobs, and exception-swallowed tests for both jobs.
- Full suite: 118 passed (113 pre-existing + 5 new), confirming no regression from the lifespan change or new dependency.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add apscheduler dependency and create the in-process scheduler module** - `054a3bf` (feat)
2. **Task 2: Wire scheduler start/stop into the FastAPI lifespan** - `a873635` (feat)
3. **Task 3: Add scheduler wiring test and confirm the full suite passes** - `549a3a8` (test) — also contains the Rule 1 timezone fix, see Deviations below

**Plan metadata:** committed separately by the orchestrator (not part of this SUMMARY per the constraints — docs commit deferred to a later step).

## Files Created/Modified

- `requirements.txt` - added `apscheduler==3.11.3`
- `app/scheduler.py` - new module: `build_scheduler()`, `_run_renewals()`, `_run_billing()`, `log_schedule()`
- `app/main.py` - `lifespan()` now starts/stops the scheduler and logs the schedule
- `tests/test_scheduler.py` - new wiring test file (5 tests)

## Decisions Made

- **CronTrigger timezone must be set explicitly per-trigger, not just on the scheduler.** `AsyncIOScheduler(timezone="UTC")` does NOT make trigger objects passed via `trigger=CronTrigger(...)` inherit that timezone — `CronTrigger` has its own independent `timezone` kwarg that defaults to the host machine's local zone. This was caught live while writing `tests/test_scheduler.py`'s structural test (this dev/CI host reports `Europe/Moscow`, which without the fix would have silently scheduled both jobs 3 hours off from the intended 06:00/07:00 UTC — a correctness bug that would have shipped silently to Railway, since Railway containers' local timezone is not guaranteed to be UTC either). Fixed by passing `timezone="UTC"` explicitly to both `CronTrigger(...)` calls.
- Did not touch `app/jobs/sweep_renewals.py` or `app/jobs/sweep_billing.py` — both already expose the needed `run_sweep()` callable as-is, per the plan's constraint.
- Did not gate the scheduler behind a new settings flag — it starts whenever the real ASGI lifespan runs, matching the plan's explicit instruction (the test suite doesn't invoke lifespan via `httpx.ASGITransport`, so this doesn't fire under pytest).

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] CronTrigger did not default to UTC**
- **Found during:** Task 3 (writing the structural schedule test)
- **Issue:** `CronTrigger(hour=6, minute=0)` / `CronTrigger(day=1, hour=7, minute=0)` as originally written (Task 1) did not pass `timezone="UTC"`, so each trigger fell back to the host's local timezone (`Europe/Moscow` on this dev/CI host) instead of inheriting the scheduler's `timezone="UTC"`. This contradicted the plan's must-have "CronTriggers interpreted in UTC (scheduler timezone=UTC)".
- **Fix:** Added `timezone="UTC"` explicitly to both `CronTrigger(...)` calls in `app/scheduler.py`, with a comment explaining triggers don't inherit the scheduler's timezone.
- **Files modified:** `app/scheduler.py`
- **Verification:** `tests/test_scheduler.py#test_build_scheduler_registers_exactly_the_two_expected_jobs` asserts `str(job.trigger.timezone) == "UTC"` for both jobs; full suite re-run green (118 passed).
- **Committed in:** `549a3a8` (part of the Task 3 commit — the fix was made in the same commit as the test that caught it, before the task-3 commit was created; Tasks 1/2's earlier commits (`054a3bf`, `a873635`) still contain the pre-fix trigger construction, which is a pre-existing-commit artifact of normal incremental development, not a regression left in the final state).

---

**Total deviations:** 1 auto-fixed (Rule 1 - correctness bug)
**Impact on plan:** Necessary for correctness — without this fix the schedule would have silently run 3 hours off from the intended UTC times in this environment, and Railway container timezone is not guaranteed to be UTC either. No scope creep.

## Issues Encountered

- Neither `python3` on PATH nor `/opt/homebrew/bin/python3.12` had the project's dependencies (aiogram, fastapi, apscheduler) installed; found and used the project's actual `.venv` at `/Users/tema/Desktop/subscription_bot/.venv` (not inside this worktree — a sibling of the worktree's parent repo) for all verification and test runs. `apscheduler==3.11.3` was not yet installed there; installed it via `pip install apscheduler==3.11.3` (matches the version already vetted/pinned in `.claude/CLAUDE.md`'s stack doc — not a new/unvetted package, so no package-legitimacy checkpoint was warranted).
- No other issues.

## OPEN DECISION — surfaced per plan's `<output>` instruction, not resolved here

`app/jobs/sweep_resubmissions.py` is a **third**, currently unscheduled production job (PAY-06 — the rejected-subscriber 24h lapse sweep: a subscriber whose payment was rejected keeps channel access until this sweep runs). It exposes an importable `run_sweep()` in the same shape as the two jobs scheduled by this task, but it was **deliberately not added** to `app/scheduler.py` — this task specified only two jobs and two schedules (RENEW-01/02/03 combined + BILL-01/02); inventing a schedule for a third job would have been unsourced scope (Rule 4 territory, not auto-fixable).

**Needs a decision from the user:** should `sweep_resubmissions.run_sweep` be added to the scheduler? If yes, it's a one-line `add_job()` call in `app/scheduler.py::build_scheduler()` once a schedule is chosen — e.g. daily at **06:30 UTC** (30 minutes after the 06:00 renewals sweep, to avoid the two daily jobs overlapping and both touching subscription/access state concurrently). This is explicitly flagged, not silently added and not silently dropped.

## User Setup Required

None — no external service configuration required for this task itself. However, per the constraints, the existing broken `renewals-cron`/`billing-cron` Railway services were intentionally left untouched (code-only change). The user should be aware:

- Once this deploys, the daily/monthly sweeps will run from inside the `web` service instead. The old `renewals-cron`/`billing-cron` Railway services (which were never actually scheduling anything, per `.planning/STATE.md`'s deferred item) can now be safely deleted at the user's discretion — that decision was explicitly out of scope for this task and was not made here.
- `PLATFORM_ADMIN_TELEGRAM_ID`/`PLATFORM_PAYMENT_LINK` are still test values per `.planning/STATE.md` — this pre-existing gap is unrelated to this task but worth repeating: replace with real values before the now-actually-running `sweep_billing` fires for real on the 1st of a month.

## Next Phase Readiness

The daily renewal sweep and monthly billing sweep will actually run in production once this deploys — closing the gap that had them fully implemented and tested but never scheduled anywhere (deferred since 2026-07-17). No blockers for further Phase 04 work. The one open item is the `sweep_resubmissions` scheduling decision above, which does not block anything else.

---
*Phase: 260719-mt8*
*Completed: 2026-07-19*

## Self-Check: PASSED

All files created/modified (requirements.txt, app/scheduler.py, app/main.py, tests/test_scheduler.py, this SUMMARY.md) confirmed present on disk. All three task commits (054a3bf, a873635, 549a3a8) confirmed present in git log.
