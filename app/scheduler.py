"""In-process job scheduler, replacing the stuck Railway Cron Job services.

The `renewals-cron`/`billing-cron` Railway services were created as plain
services (a repo clone inheriting `railway.json`'s web start command), not as
Railway's dedicated Cron Job resource type -- their Cron Schedule field is
uneditable, so nothing is actually scheduled in production today
(.planning/STATE.md, deferred since 2026-07-17). This module runs the same
two jobs in-process instead, via APScheduler's AsyncIOScheduler, started
inside the existing FastAPI `web` service on startup (see app/main.py's
lifespan).

This is valid specifically because `railway.json` pins `web` to
`uvicorn ... --workers 1` -- a single process, not horizontally scaled. The
".claude/CLAUDE.md" stack doc's "What NOT to Use" objection to an in-process
scheduler ("ties job execution to the web process's lifecycle; if you ever
run more than one web replica, an in-process scheduler fires the job once
per replica") cannot occur with exactly one worker. If `web` is ever scaled
to more than one worker/replica, this must be revisited (see PLAN.md's
threat register, T-mt8-01).

All three production jobs are scheduled in-process here: sweep_renewals
daily at 06:00 UTC, sweep_resubmissions daily at 06:30 UTC, and sweep_billing
monthly on the 1st at 07:00 UTC. The 06:30 offset for sweep_resubmissions is
chosen to run after the 06:00 renewals sweep completes rather than
overlapping it.
"""
import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.jobs import sweep_billing, sweep_renewals, sweep_resubmissions

logger = logging.getLogger(__name__)


async def _run_renewals() -> None:
    """Fire sweep_renewals.run_sweep(), logging start/completion. Any
    exception is caught and logged, never re-raised -- one failed run must
    not tear down the scheduler; the next scheduled run should still fire."""
    logger.info("Scheduled job sweep_renewals firing")
    try:
        result = await sweep_renewals.run_sweep()
        logger.info("Scheduled job sweep_renewals completed: %s", result)
    except Exception:
        logger.exception("Scheduled job sweep_renewals failed")


async def _run_billing() -> None:
    """Fire sweep_billing.run_sweep(), logging start/completion. Any
    exception is caught and logged, never re-raised -- one failed run must
    not tear down the scheduler; the next scheduled run should still fire."""
    logger.info("Scheduled job sweep_billing firing")
    try:
        result = await sweep_billing.run_sweep()
        logger.info("Scheduled job sweep_billing completed: %s", result)
    except Exception:
        logger.exception("Scheduled job sweep_billing failed")


async def _run_resubmissions() -> None:
    """Fire sweep_resubmissions.run_sweep(), logging start/completion. Any
    exception is caught and logged, never re-raised -- one failed run must
    not tear down the scheduler; the next scheduled run should still fire."""
    logger.info("Scheduled job sweep_resubmissions firing")
    try:
        result = await sweep_resubmissions.run_sweep()
        logger.info("Scheduled job sweep_resubmissions completed: %s", result)
    except Exception:
        logger.exception("Scheduled job sweep_resubmissions failed")


def build_scheduler() -> AsyncIOScheduler:
    """Construct (but do not start) an AsyncIOScheduler with both jobs
    registered. Construction and start are kept separate so this module is
    importable/testable without a running event loop -- call `.start()` on
    the returned scheduler once inside an async context (app.main's
    lifespan)."""
    scheduler = AsyncIOScheduler(timezone="UTC")

    # coalesce=True + max_instances=1: collapse any pile-up into a single
    # run and never let two runs of the same job overlap. misfire_grace_time
    # tolerates a little event-loop lag before treating a fire as missed.
    # Because AsyncIOScheduler's default jobstore is in-memory and is
    # recreated fresh on every process boot, a fire missed due to downtime
    # (e.g. a redeploy at 06:00 UTC) is simply skipped until the job's next
    # regularly scheduled occurrence -- this matches ordinary cron semantics
    # (a cron daemon that was down at the scheduled minute also just misses
    # that run), so it is an accepted, not a bug.
    # CronTrigger's own `timezone` defaults to the host machine's local
    # timezone if not explicitly passed here -- it does NOT inherit the
    # scheduler's timezone="UTC" set above. Passing timezone="UTC" on each
    # trigger explicitly is required so the schedule is correct regardless
    # of what timezone the Railway container (or a dev machine) happens to
    # be running in.
    scheduler.add_job(
        _run_renewals,
        trigger=CronTrigger(hour=6, minute=0, timezone="UTC"),
        id="sweep_renewals",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        _run_billing,
        trigger=CronTrigger(day=1, hour=7, minute=0, timezone="UTC"),
        id="sweep_billing",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    scheduler.add_job(
        _run_resubmissions,
        trigger=CronTrigger(hour=6, minute=30, timezone="UTC"),
        id="sweep_resubmissions",
        coalesce=True,
        max_instances=1,
        misfire_grace_time=300,
    )
    return scheduler


def log_schedule(scheduler: AsyncIOScheduler) -> None:
    """Log one line per scheduled job with its next run time, plus a summary
    count -- this is the `railway logs` liveness signal that confirms the
    scheduler is alive after a deploy."""
    jobs = scheduler.get_jobs()
    for job in jobs:
        logger.info("Scheduled job %s -> next run %s", job.id, job.next_run_time)
    logger.info("Scheduler started with %d job(s)", len(jobs))
