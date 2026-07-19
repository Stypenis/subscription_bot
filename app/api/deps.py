"""Telegram Mini App initData authentication dependency (ASVS V2).

Every Mini App API call is independently authenticated from a fresh initData
header — no sessions/cookies (ASVS V3 N/A per 01-RESEARCH.md Security Domain).
Never hand-roll the HMAC check and never fall back to initDataUnsafe: this is
T-01-01 in the phase threat register.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from aiogram.utils.web_app import safe_parse_webapp_init_data
from fastapi import Header, HTTPException, status

from app.config import settings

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


async def get_current_blogger(
    x_telegram_init_data: str | None = Header(default=None, alias="X-Telegram-Init-Data"),
) -> AuthenticatedBlogger:
    if not x_telegram_init_data:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing initData")

    try:
        init_data = safe_parse_webapp_init_data(
            token=settings.bot_token, init_data=x_telegram_init_data
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid initData"
        ) from exc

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
    )
