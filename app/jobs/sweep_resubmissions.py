"""Production trigger for the PAY-06 resubmission-lapse sweep.

`subscription_service.sweep_expired_resubmissions()` (Plan 04) is correctly
implemented and unit-tested but had zero production call sites (the gap
documented in 02-VERIFICATION.md) -- a rejected subscriber whose 24h
resubmission window lapsed with no valid resubmission kept channel access
indefinitely in a deployed system. This module is that call site: it is the
command a Railway Cron Job service runs on a schedule (see README.md
"Railway deployment").

Per STACK.md's "Railway Cron Job, not an in-process APScheduler loop"
decision, this module runs the sweep exactly ONCE and exits -- Railway Cron
Jobs must exit on completion, and recurrence is owned by the external cron
schedule, not by a loop in this process.
"""
import asyncio
import logging

from app.bot.bot import bot
from app.db.session import async_session_maker
from app.services import subscription_service

logger = logging.getLogger(__name__)


async def run_sweep() -> list[int]:
    """Open one session, run the sweep once, close the bot session, return
    the revoked Subscription ids. Called by `main()` (real Cron Job runs)
    and directly by tests (with `subscription_service.sweep_expired_resubmissions`
    monkeypatched) to prove the wiring without hitting Telegram/DB for real."""
    try:
        async with async_session_maker() as session:
            revoked = await subscription_service.sweep_expired_resubmissions(
                session, bot
            )
    finally:
        await bot.session.close()

    logger.info("Resubmission sweep revoked %d subscription(s)", len(revoked))
    return revoked


def main() -> None:
    """Sync entry point for `python -m app.jobs.sweep_resubmissions` -- runs
    the sweep once via asyncio.run and returns, so the Railway Cron Job
    process exits cleanly on completion."""
    asyncio.run(run_sweep())


if __name__ == "__main__":
    main()
