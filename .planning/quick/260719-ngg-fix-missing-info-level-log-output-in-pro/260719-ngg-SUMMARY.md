---
phase: 260719-ngg-fix-missing-info-level-log-output
plan: 01
subsystem: infra
tags: [logging, observability, config, uvicorn]

requires: []
provides:
  - "Root logger configured (handler + INFO threshold) at app.main import time"
  - "New optional Settings.log_level (default INFO, env var LOG_LEVEL)"
affects: [scheduler, jobs, any future app-level logger.info diagnostics]

tech-stack:
  added: []
  patterns:
    - "logging.basicConfig called once, early in app/main.py, before the module logger is created — configures only the root logger, leaves uvicorn's own uvicorn/uvicorn.error/uvicorn.access loggers (propagate=False) untouched"

key-files:
  created:
    - tests/test_logging_config.py
  modified:
    - app/config.py
    - app/main.py

key-decisions:
  - "log_level sourced from a new optional pydantic-settings field (env var LOG_LEVEL, default INFO), matching the existing Settings pattern rather than hardcoding a level"
  - "No force=True on logging.basicConfig — at app.main import time no root handler exists yet, so basicConfig installs cleanly; force would risk stomping a legitimately pre-installed handler"

patterns-established:
  - "Any future app-level logger.info/logger.exception call site now reaches railway logs automatically via the root logger config — no per-module logging setup needed"

requirements-completed: [QUICK-LOG-01]

coverage:
  - id: D1
    description: "Root logger is configured with a handler and INFO threshold once app.main is imported, so app-owned logger.info(...) calls (e.g. app/scheduler.py's log_schedule() liveness lines) reach railway logs instead of being silently dropped"
    requirement: "QUICK-LOG-01"
    verification:
      - kind: unit
        ref: "tests/test_logging_config.py#test_app_main_import_configures_root_logger_for_info_level"
        status: pass
    human_judgment: false

duration: 2min
completed: 2026-07-19
status: complete
---

# Quick Task 260719-ngg: Fix missing INFO-level log output Summary

**Root logger now configured via `logging.basicConfig` at app.main import time (level from new `Settings.log_level`, default INFO), so app-owned `logger.info(...)` calls — most notably `app/scheduler.py`'s scheduler-liveness lines — actually reach `railway logs` instead of being silently dropped by the default WARNING-level, handler-less root logger.**

## Performance

- **Duration:** ~2 min
- **Started:** 2026-07-19T13:58:17Z
- **Tasks:** 2
- **Files modified:** 2 (app/config.py, app/main.py); 1 file created (tests/test_logging_config.py)

## Accomplishments
- Added an optional `log_level` field to `Settings` (default `"INFO"`, env var `LOG_LEVEL`) documenting that it controls the app's own root-logger threshold and is tunable for troubleshooting
- Added a single `logging.basicConfig(level=settings.log_level, format=...)` call in `app/main.py`, placed after imports and before the module-level `logger = logging.getLogger(__name__)`, with comments explaining why this is additive (uvicorn's own loggers have `propagate=False` and are untouched) and why `force=True` was deliberately not used
- Added `tests/test_logging_config.py` proving, via two structural assertions, that importing `app.main` leaves the root logger with a handler and that `app.scheduler`'s effective level is `<= INFO`

## Task Commits

Each task was committed atomically:

1. **Task 1: Configure the root logger early in app.main from a new optional log_level setting** - `cd5991e` (feat)
2. **Task 2: Add regression test proving app.main import makes app loggers emit at INFO** - `f1ae067` (test)

_Plan metadata commit deferred to orchestrator per this task's constraints (docs artifacts not committed here)._

## Files Created/Modified
- `app/config.py` - Added optional `log_level: str = "INFO"` field to `Settings`
- `app/main.py` - Added `logging.basicConfig(...)` call, early, before `logger = logging.getLogger(__name__)`
- `tests/test_logging_config.py` - New regression test (root logger has a handler; `app.scheduler` effective level `<= logging.INFO`)

## Decisions Made
- `log_level` sourced from a new, single optional `Settings` field rather than duplicating an existing one — no LOG_LEVEL-style setting existed prior to this task
- Structural assertions (handler presence, effective level) chosen over output-capture assertions in the test, since pytest's own logging plugin manipulates handlers/levels during capture and would make output-capture brittle

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None - no external service configuration required. The new `LOG_LEVEL` env var is optional; omitting it preserves the default `INFO` behavior this fix introduces. No Railway env var change is needed unless the user later wants to raise/lower verbosity.

## Next Phase Readiness

- App-owned INFO logs (including the scheduler's liveness lines fixed by quick tasks 260719-mt8/n67) will now be visible in `railway logs` on the next deploy — no further code changes needed to observe this in production, only a redeploy.
- uvicorn's access/error logging is confirmed unchanged (no diff to any uvicorn logging config).
- Full test suite (121 tests) passes.

---
*Phase: 260719-ngg-fix-missing-info-level-log-output*
*Completed: 2026-07-19*

## Self-Check: PASSED

All claimed files (app/config.py, app/main.py, tests/test_logging_config.py, this SUMMARY.md) confirmed present on disk. Both task commits (cd5991e, f1ae067) confirmed in git log.
