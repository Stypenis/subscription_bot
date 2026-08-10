"""Quick task 260810-mmy: two-step acquisition-source flow.

Step 1 -- park at /start: `record_touch` is called from
app/bot/handlers.py::on_start, in the Portal (platform-bot) branch only, the
instant a brand-new-or-returning Telegram user's /start carries a deep-link
payload (t.me/<PortalBot>?start=<label>). At that moment the user has no
`Blogger` row yet, so the value is staged in a short-lived
`acquisition_touches` row keyed by `telegram_user_id`.

Step 2 -- hand over at blogger creation: `consume_touch` is called from
app/services/blogger_service.py::get_or_create_blogger, ONLY on the call
that actually creates a new `Blogger` row, transferring the parked value
into `Blogger.acquisition_source` and deleting the staging row.

This module has nothing to do with the Mini App `initData` `start_param`,
which is a blogger **slug** used for authorization
(blogger_service.resolve_own_blogger) -- a different transport (Mini App
`?startapp=`, not this bot `/start` message) and a different value space
(a `secrets.token_urlsafe(9)` slug, not a free-form deep-link label). This
module adds no code to that path and imports nothing from it.
"""
import logging
import re

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AcquisitionTouch

logger = logging.getLogger(__name__)

# D-mmy-04: Telegram's own documented deep-link `start`/`startapp` payload
# charset and length bound (letters, digits, underscore, hyphen; 1-64
# chars). This is the single validation AND storage bound for this feature
# -- see also T-mmy-01 in the plan's threat register.
_SOURCE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def normalize_source(raw: str | None) -> str | None:
    """Validate a candidate acquisition-source label against Telegram's own
    deep-link charset/length bound.

    Reject-not-repair (deliberate, not an oversight): a value that fails the
    allowlist is returned as None rather than truncated or stripped of bad
    characters. A partially-rewritten label would be a silently WRONG
    analytics record, which is strictly worse than recording nothing.
    """
    if raw is None:
        return None
    candidate = raw.strip()
    if _SOURCE_RE.fullmatch(candidate):
        return candidate
    return None


async def record_touch(
    session: AsyncSession, telegram_user_id: int, raw_source: str | None
) -> str | None:
    """Park a validated acquisition-source label for a Telegram user who has
    no `Blogger` row yet. Owns and commits its own transaction -- this is
    called standalone from the bot handler, matching how
    blogger_service.get_or_create_blogger and
    subscriber_service.get_or_create_subscriber own theirs.

    D-mmy-03 (first touch wins): uses `on_conflict_do_nothing` against the
    table's unique `telegram_user_id` constraint, so a second/later /start
    with a different payload never overwrites an already-recorded first
    touch.
    """
    normalized = normalize_source(raw_source)
    if normalized is None:
        return None

    await session.execute(
        insert(AcquisitionTouch)
        .values(telegram_user_id=telegram_user_id, source=normalized)
        .on_conflict_do_nothing(constraint="uq_acquisition_touches_telegram_user_id")
    )
    await session.commit()
    logger.info(
        "acquisition_service.record_touch: telegram_user_id=%s source=%s",
        telegram_user_id,
        normalized,
    )
    return normalized


async def consume_touch(session: AsyncSession, telegram_user_id: int) -> str | None:
    """Atomically claim and delete a parked touch for `telegram_user_id`,
    returning its source (or None if no touch is parked).

    D-mmy-06: a single `DELETE ... RETURNING` statement, not a select
    followed by a delete -- this is atomic under Postgres, so two
    concurrent first-requests for the same user can never both claim the
    same touch. Deliberately does NOT commit: this runs as a sub-step
    inside get_or_create_blogger's own transaction, which commits for it. A
    stray commit here would break that caller's atomicity.
    """
    result = await session.execute(
        delete(AcquisitionTouch)
        .where(AcquisitionTouch.telegram_user_id == telegram_user_id)
        .returning(AcquisitionTouch.source)
    )
    return result.scalar_one_or_none()
