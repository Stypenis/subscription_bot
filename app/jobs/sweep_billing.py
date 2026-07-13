"""Production trigger for the BILL-01/BILL-02 monthly commission sweep.

Copies app/jobs/sweep_renewals.py's skeleton verbatim ("open one session, run
the sweep once, close the bot session, log a count, exit") -- a Railway Cron
Job, scheduled once a month (e.g. the 1st, 07:00 UTC), since a monthly
commission billing run doesn't need daily granularity like the renewal
sweeps. Railway Cron Jobs must exit on completion; this entry point does.
"""
import asyncio
import logging

from app.bot.bot import bot
from app.db.session import async_session_maker
from app.services import billing_service

logger = logging.getLogger(__name__)


async def run_sweep() -> dict[str, list[int]]:
    """Open one session, run the monthly commission sweep once, close the
    bot session, return the newly created PlatformInvoice ids. Called by
    `main()` (real Cron Job runs) and directly by tests (with
    billing_service.sweep_monthly_commission monkeypatched) to prove the
    wiring without hitting Telegram/DB for real."""
    try:
        async with async_session_maker() as session:
            invoiced = await billing_service.sweep_monthly_commission(session, bot)
    finally:
        await bot.session.close()

    logger.info("Billing sweep: %d invoice(s) sent", len(invoiced))
    return {"invoiced": invoiced}


def main() -> None:
    """Sync entry point for `python -m app.jobs.sweep_billing` -- runs the
    monthly sweep once via asyncio.run and returns, so the Railway Cron Job
    process exits cleanly on completion."""
    asyncio.run(run_sweep())


if __name__ == "__main__":
    main()
