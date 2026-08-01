"""Telegram Mini App initData authentication dependency (ASVS V2).

Every Mini App API call is independently authenticated from a fresh initData
header — no sessions/cookies (ASVS V3 N/A per 01-RESEARCH.md Security Domain).
Never hand-roll the HMAC check and never fall back to initDataUnsafe: this is
T-01-01 in the phase threat register.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from aiogram.utils.web_app import safe_parse_webapp_init_data
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session import get_session
from app.services import blogger_bot

# safe_parse_webapp_init_data only validates the HMAC signature — it never
# checks auth_date, so a captured/leaked initData string would otherwise
# remain valid forever (replay). Telegram's own docs recommend rejecting
# initData older than a bounded window; 24h matches their common guidance.
MAX_INIT_DATA_AGE = timedelta(hours=24)


@dataclass(frozen=True)
class AuthenticatedBlogger:
    telegram_user_id: int
    start_param: str | None = None
    # Quick Task 260719-nj1 (NJ1-SUBSCRIBERS-SCREEN): Telegram's WebAppUser
    # carries these on every initData payload; populated here so BOTH the
    # blogger and subscriber auth paths (subscriber routes already depend on
    # get_current_blogger, see app/api/subscriber.py module docstring) can
    # pass real name/username through to subscriber_service's capture-on-
    # touch without a second, identity-specific auth dependency. last_name
    # and username are optional Telegram fields and may be None.
    first_name: str | None = None
    last_name: str | None = None
    username: str | None = None
    # Plan 05-07 gap closure: set to the matching BloggerBot row's id when
    # this session's initData was signed by an ACTIVE blogger bot's own
    # token (the fallback path below), None when it resolved via the
    # platform token (the fast path -- the overwhelmingly common case).
    # Additive/defaulted so every existing construction and route is
    # unaffected; no route is forced to consume it.
    resolved_blogger_bot_id: int | None = None


async def get_current_blogger(
    x_telegram_init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
    session: AsyncSession = Depends(get_session),
) -> AuthenticatedBlogger:
    if not x_telegram_init_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing initData")

    # Fast path: the overwhelmingly common case is a Mini App session opened
    # through the PLATFORM bot (blogger's own admin/dashboard use, or any
    # request predating Phase 5). Try this first so a genuine platform-bot
    # session can never fall through to the blogger-bot fallback below.
    resolved_bot_id: int | None = None
    try:
        init_data = safe_parse_webapp_init_data(
            token=settings.bot_token, init_data=x_telegram_init_data
        )
    except ValueError:
        # Fallback: this Mini App may have been opened through a blogger's
        # OWN bot (Phase 5, D-02/D-10) -- a different signing token than the
        # platform's. Iterate active blogger bot tokens and try each.
        #
        # MVP scaling note (mirrors get_active_bot_credentials's comment):
        # O(n) over active bots on this fallback path only, acceptable at
        # this project's current scale (T-05-07-03); a future lookup keyed
        # by a bot identifier parsed from the request would bound it --
        # not built now (constraint: do not over-engineer).
        #
        # Cryptographic rationale for first-match-wins (T-05-07-01): each
        # candidate token is verified by recomputing the HMAC-SHA256 tag and
        # requiring an exact match (safe_parse_webapp_init_data). A tag
        # valid under one bot's key being ALSO valid under a distinct key is
        # a ~2^-256 event (independent PRF outputs), not a realistic
        # collision -- so returning the first token that validates cannot
        # misattribute one bot's session to another. The platform token was
        # already tried above, so a platform-bot session never reaches here.
        init_data = None
        for bot_id, token in await blogger_bot.get_active_bot_credentials(session):
            try:
                init_data = safe_parse_webapp_init_data(
                    token=token, init_data=x_telegram_init_data
                )
            except ValueError:
                continue
            resolved_bot_id = bot_id
            break

        if init_data is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid initData"
            )

    if init_data.user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="initData missing user"
        )

    age = datetime.now(timezone.utc) - init_data.auth_date
    if age > MAX_INIT_DATA_AGE or age < -timedelta(minutes=5):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="initData expired")

    return AuthenticatedBlogger(
        telegram_user_id=init_data.user.id,
        start_param=init_data.start_param,
        first_name=init_data.user.first_name,
        last_name=init_data.user.last_name,
        username=init_data.user.username,
        resolved_blogger_bot_id=resolved_bot_id,
    )
