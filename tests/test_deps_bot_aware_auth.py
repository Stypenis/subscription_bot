"""Tests for bot-aware Mini App initData auth (Phase 5 gap closure, Plan 07).

Covers:
- Task 1 (app/services/blogger_bot.get_active_bot_credentials): returns
  (blogger_bot_id, decrypted_token) for status="active" rows only, skips a
  row whose token fails to decrypt (CorruptTokenError) without raising, and
  returns [] when there are no active rows.
- Task 2 (app/api/deps.get_current_blogger bot-aware auth): platform-token
  fast path (regression, resolved_blogger_bot_id is None), active-blogger-bot
  fallback path (resolved_blogger_bot_id set to the matching row's id),
  unchanged 401 on genuinely invalid/unsigned initData, and unchanged 401
  when the signing token belongs to a non-active (pending/revoked) row.

RED step (TDD Task 1): app.services.blogger_bot.get_active_bot_credentials
does not exist yet -- the `credentials`-keyed tests are expected to fail
with an AttributeError, not a test-internal error. Task 1's implementation
makes those tests pass; Task 2's implementation (get_current_blogger itself)
makes the remaining tests pass.
"""
import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.db.models import BloggerBot
from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service

from tests.conftest import sign_init_data, tamper


async def _seed_blogger(*, telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        return blogger.id


async def _seed_active_blogger_bot(*, telegram_user_id: int, token: str) -> tuple[int, int]:
    """Seeds a blogger + an ACTIVE BloggerBot row signed with `token`.

    Returns (blogger_id, blogger_bot_id).
    """
    blogger_id = await _seed_blogger(telegram_user_id=telegram_user_id)
    async with async_session_maker() as session:
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, token, "some_bot"
        )
        row.status = "active"
        await session.commit()
        blogger_bot_id = row.id
    return blogger_id, blogger_bot_id


# --- Task 1: get_active_bot_credentials -----------------------------------


@pytest.mark.asyncio
async def test_get_active_bot_credentials_returns_only_active_rows_credentials():
    active_blogger_id = await _seed_blogger(telegram_user_id=920000001)
    pending_blogger_id = await _seed_blogger(telegram_user_id=920000002)

    async with async_session_maker() as session:
        active_row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, active_blogger_id, "111:active-token", "active_bot"
        )
        active_row.status = "active"

        # pending_row inserted but left "pending" (create_or_replace's default).
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, pending_blogger_id, "222:pending-token", "pending_bot"
        )
        await session.commit()
        active_row_id = active_row.id

    async with async_session_maker() as session:
        creds = await blogger_bot_service.get_active_bot_credentials(session)

    assert creds == [(active_row_id, "111:active-token")]


@pytest.mark.asyncio
async def test_get_active_bot_credentials_skips_corrupt_row_credentials():
    good_blogger_id = await _seed_blogger(telegram_user_id=920000003)
    corrupt_blogger_id = await _seed_blogger(telegram_user_id=920000004)

    async with async_session_maker() as session:
        good_row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, good_blogger_id, "111:good-token", "good_bot"
        )
        good_row.status = "active"

        corrupt_row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, corrupt_blogger_id, "222:corrupt-token", "corrupt_bot"
        )
        corrupt_row.status = "active"
        corrupt_row.encrypted_token = b"not-a-real-fernet-token"
        await session.commit()
        good_row_id = good_row.id

    async with async_session_maker() as session:
        creds = await blogger_bot_service.get_active_bot_credentials(session)

    assert creds == [(good_row_id, "111:good-token")]


@pytest.mark.asyncio
async def test_get_active_bot_credentials_empty_when_no_active_rows_credentials():
    blogger_id = await _seed_blogger(telegram_user_id=920000005)
    async with async_session_maker() as session:
        # create_or_replace_blogger_bot leaves the row "pending" -- never flipped active.
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:pending-token", "pending_bot"
        )
        await session.commit()

    async with async_session_maker() as session:
        creds = await blogger_bot_service.get_active_bot_credentials(session)

    assert creds == []


# --- Task 2: get_current_blogger bot-aware auth ---------------------------


@pytest.mark.asyncio
async def test_get_current_blogger_platform_token_regression():
    from app.api.deps import get_current_blogger

    init_data = sign_init_data(user_id=930000001)
    async with async_session_maker() as session:
        auth = await get_current_blogger(x_telegram_init_data=init_data, session=session)

    assert auth.telegram_user_id == 930000001
    assert auth.resolved_blogger_bot_id is None


@pytest.mark.asyncio
async def test_get_current_blogger_active_blogger_bot_new_path():
    from app.api.deps import get_current_blogger

    fake_token = "333:blogger-own-token-for-mini-app-auth"
    _, blogger_bot_id = await _seed_active_blogger_bot(
        telegram_user_id=930000002, token=fake_token
    )

    init_data = sign_init_data(user_id=930000099, bot_token=fake_token)
    async with async_session_maker() as session:
        auth = await get_current_blogger(x_telegram_init_data=init_data, session=session)

    assert auth.telegram_user_id == 930000099
    assert auth.resolved_blogger_bot_id == blogger_bot_id


@pytest.mark.asyncio
async def test_get_current_blogger_invalid_init_data_still_401():
    from app.api.deps import get_current_blogger

    init_data = tamper(sign_init_data(user_id=930000003))
    async with async_session_maker() as session:
        with pytest.raises(HTTPException) as exc_info:
            await get_current_blogger(x_telegram_init_data=init_data, session=session)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid initData"


@pytest.mark.asyncio
async def test_get_current_blogger_inactive_blogger_bot_still_401():
    from app.api.deps import get_current_blogger

    fake_token = "444:pending-bot-token-never-authenticates"
    blogger_id = await _seed_blogger(telegram_user_id=930000004)
    async with async_session_maker() as session:
        # Left "pending" by create_or_replace_blogger_bot -- never flipped active.
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, fake_token, "pending_bot"
        )
        await session.commit()

    init_data = sign_init_data(user_id=930000098, bot_token=fake_token)
    async with async_session_maker() as session:
        with pytest.raises(HTTPException) as exc_info:
            await get_current_blogger(x_telegram_init_data=init_data, session=session)

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid initData"
