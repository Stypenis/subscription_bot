"""Production trigger for the RENEW-01/02/03 daily renewal sweep.

Combines all four Plan 03 sweeps -- three-day reminders, day-before renewal
requests, expiry-to-grace, and grace-lapse revocation -- into ONE Railway
Cron Job entry point (03-CONTEXT.md Integration Points: simplest ops, and
Railway Cron Jobs must exit on completion; a combined job avoids scheduling
four separate services for what is, in practice, always run together once a
day). Copies app/jobs/sweep_resubmissions.py's skeleton verbatim ("open one
session, run the sweep(s) once, log a count, exit").

Order matters within one run: reminders (RENEW-01) -> renewal requests
(RENEW-02) -> expiry-to-grace (RENEW-03 start) -> grace-lapse revoke
(RENEW-03 terminal) -- the same order a subscription would naturally move
through its own lifecycle, so a subscription that crosses two thresholds in
a single missed-cron-day (e.g. expiry-to-grace AND immediately
grace-lapse, only possible with a multi-day gap) is still handled
correctly in one pass.

Phase 5 Plan 04 (D-10): this job no longer imports or passes the platform
`bot` singleton, and no longer closes any bot session after the run -- each
sweep resolves its own per-blogger bot internally, and that per-blogger Bot
cache is process-lifetime, closed only on app shutdown
(app/services/blogger_bot.py::close_all_blogger_bots, wired into
app/main.py's lifespan). sweep_billing.py (D-11) is the contrast case that
correctly KEEPS its platform-bot import and session-close -- do not copy
that shape here.
"""
import asyncio
import logging

from app.db.session import async_session_maker
from app.services import subscription_service

logger = logging.getLogger(__name__)


async def run_sweep() -> dict[str, list[int]]:
    """Open one session, run all four sweeps once in order, return each
    sweep's affected Subscription ids keyed by name. Called by `main()`
    (real Cron Job runs) and directly by tests (with the four
    subscription_service sweep functions monkeypatched) to prove the
    wiring without hitting Telegram/DB for real.

    Phase 5 Plan 04 (D-10): each sweep now resolves its own per-blogger bot
    internally (no shared `bot` argument here), and this job intentionally
    never closes a bot's client session afterward -- the per-blogger Bot
    cache (app/services/blogger_bot.py) is process-lifetime and is torn
    down ONLY on app shutdown (app/main.py's lifespan), never after a
    single cron run. Do not add that teardown call back here by
    pattern-matching sweep_billing.py (D-11 contrast case, platform bot
    only, correctly keeps its own teardown)."""
    async with async_session_maker() as session:
        reminded = await subscription_service.sweep_three_day_reminders(session)
        requested = await subscription_service.sweep_renewal_requests(session)
        started_grace = await subscription_service.sweep_expiry_to_grace(session)
        revoked = await subscription_service.sweep_renewal_grace(session)

    logger.info(
        "Renewal sweep: %d reminder(s), %d renewal request(s), %d grace start(s), "
        "%d grace-lapse revoke(s)",
        len(reminded),
        len(requested),
        len(started_grace),
        len(revoked),
    )
    return {
        "reminded": reminded,
        "requested": requested,
        "started_grace": started_grace,
        "revoked": revoked,
    }


def main() -> None:
    """Sync entry point for `python -m app.jobs.sweep_renewals` -- runs the
    combined sweep once via asyncio.run and returns, so the Railway Cron Job
    process exits cleanly on completion."""
    asyncio.run(run_sweep())


if __name__ == "__main__":
    main()
