---
phase: 260719-ngg-fix-missing-info-level-log-output
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/config.py
  - app/main.py
  - tests/test_logging_config.py
autonomous: true
requirements:
  - QUICK-LOG-01
must_haves:
  truths:
    - "After the app process starts, app-owned loggers' INFO records reach railway logs (stdout/stderr)."
    - "app/scheduler.py log_schedule()'s liveness lines appear in railway logs after deploy."
    - "uvicorn's own access/error log output is unchanged (not silenced, not made more verbose)."
    - "Existing logger.info / logger.exception call sites are untouched — only their visibility changes."
  artifacts:
    - app/main.py
    - app/config.py
    - tests/test_logging_config.py
  key_links:
    - "logging.basicConfig runs at app.main import time, before uvicorn applies its own uvicorn.* logger config, so the root handler persists."
    - "Root logger gains a handler + INFO threshold → getLogger(__name__).info() records propagate to it instead of being dropped."
---

<objective>
Make the application's own INFO-level log records reach `railway logs`. Root cause (confirmed by live investigation, per the quick-task description): uvicorn's default logging config only configures the `uvicorn`, `uvicorn.error`, and `uvicorn.access` loggers (each `propagate: False`) and never touches the root logger; nothing in this codebase calls `logging.basicConfig()`. The root logger therefore stays at its default WARNING level with no handler, so every `logger.info(...)` (level 20) app-wide is silently dropped — most visibly `app/scheduler.py`'s `log_schedule()` liveness lines, which produced zero output on a real Railway deploy.

Fix: configure the root logger once, early in `app/main.py`, via a plain `logging.basicConfig`, with the level sourced from a new optional `log_level` setting (default `INFO`). This is additive — uvicorn's existing loggers are left exactly as they are.

Purpose: restore observability of the app's own INFO logs in production so the scheduler liveness signal (and other INFO diagnostics) are visible again.
Output: edited `app/config.py`, edited `app/main.py`, new regression test `tests/test_logging_config.py`.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@app/main.py
@app/config.py
@app/scheduler.py
@tests/conftest.py
@tests/test_scheduler.py
</context>

<tasks>

<task type="auto">
  <name>Task 1: Configure the root logger early in app.main from a new optional log_level setting</name>
  <files>app/config.py, app/main.py</files>
  <action>
In app/config.py: add a single optional field to the `Settings` class — a string log level named `log_level` defaulting to the value that means INFO. Place it alongside the other optional settings (e.g. near `public_base_url`) with a short comment explaining it controls the app's own root-logger threshold (default INFO) and can be raised (e.g. to a debug level) via an env var for troubleshooting. Do NOT log the value and do NOT touch any existing field. Reason: "extend rather than duplicate" — there is currently no LOG_LEVEL-style setting, so we add exactly one, matching the existing pydantic-settings pattern (env var `LOG_LEVEL`, `extra="ignore"` already set).

In app/main.py: immediately after the existing import block and BEFORE the module-level `logger = logging.getLogger(__name__)` line, call `logging.basicConfig` once, passing the level from `settings.log_level` (basicConfig accepts a level name string) and a format string that includes timestamp, level name, logger name, and message. `settings` is already imported from app.config; `logging` is already imported. Do NOT pass `force=True` (uvicorn does not install a root handler, and at app.main import time no root handler exists yet, so basicConfig will install ours; force would risk stomping any legitimately pre-installed handler). Add a short comment at the call site stating: this configures ONLY the root logger so the app's own `getLogger(__name__)` loggers reach stdout/stderr; uvicorn's own uvicorn/uvicorn.error/uvicorn.access loggers (propagate=False) are deliberately left untouched — this fix is additive, not a logging rewrite. Do NOT change any existing `logger.info` / `logger.exception` call site anywhere.

Placement rationale to preserve in the comment or nearby: app.main is imported by uvicorn (`app.main:app`) before uvicorn applies its own dictConfig; because uvicorn's config does not define the root logger and uses `disable_existing_loggers=False`, the root handler installed here survives, and uvicorn's own loggers do not double-emit through root (they have propagate=False).
  </action>
  <verify>
    <automated>grep -n "basicConfig" app/main.py && grep -n "log_level" app/config.py</automated>
  </verify>
  <done>app/config.py has a single new optional `log_level` field defaulting to INFO; app/main.py calls `logging.basicConfig` once, early, with level from `settings.log_level`; no existing field or log call site changed; no `force=True`.</done>
</task>

<task type="auto">
  <name>Task 2: Add regression test proving app.main import makes app loggers emit at INFO, then run the suite</name>
  <files>tests/test_logging_config.py</files>
  <action>
Create tests/test_logging_config.py. Because tests/conftest.py sets the required env vars before any `app.*` import, the test can safely `import app.main`. Assert the observable post-condition of the fix:

1. After importing app.main, the root logger has at least one handler attached (`logging.getLogger().handlers` is non-empty).
2. An app-owned logger's effective level is at or below INFO — assert `logging.getLogger("app.scheduler").getEffectiveLevel() <= logging.INFO`. This is the direct, non-brittle proof that a `logger.info(...)` from an app module will now pass the threshold instead of being dropped.

Prefer these two structural assertions over capturing formatted output (pytest's own logging plugin manipulates handlers/levels during capture, which would make an output-capture assertion brittle). Keep the test to a single focused test function — do not build a full logging-integration suite. Do NOT assert anything about uvicorn's own loggers (out of scope for this additive fix).
  </action>
  <verify>
    <automated>pytest tests/test_logging_config.py tests/test_scheduler.py -q</automated>
  </verify>
  <done>tests/test_logging_config.py passes, asserting root logger has a handler and app.scheduler's effective level <= INFO; test_scheduler.py still passes.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| app process → railway logs (stdout/stderr) | Newly-visible INFO records now leave the process and land in the log sink. |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-log-01 | Information Disclosure | Newly-visible INFO logs app-wide | low | accept | No new log statements are added; only visibility of existing `logger.info` calls changes. app/config.py's convention ("never logged" for secrets) already governs call sites; this fix does not log settings/secret values. |
| T-log-02 | Denial of Service | Log volume increase | low | accept | INFO-level app logs are low-frequency (scheduler liveness, job start/complete); level is env-tunable via `LOG_LEVEL` if volume ever becomes a concern. |
</threat_model>

<verification>
- `pytest tests/test_logging_config.py -q` passes (new regression test).
- Full suite green: `pytest -q` — no existing test regresses.
- `grep -rn "logger.info\|logger.exception" app/` shows the same call sites as before (none edited).
- uvicorn access/error logging config untouched: no changes to uvicorn logging config anywhere in the diff.
</verification>

<success_criteria>
- Root logger is configured with a handler and INFO threshold once app.main is imported.
- `logging.getLogger("app.scheduler").getEffectiveLevel() <= logging.INFO`.
- No existing `logger.info`/`logger.exception` call site changed; no uvicorn log config changed; no new dependency added.
- All existing tests pass.
</success_criteria>

<output>
Create `.planning/quick/260719-ngg-fix-missing-info-level-log-output-in-pro/260719-ngg-SUMMARY.md` when done.
</output>
