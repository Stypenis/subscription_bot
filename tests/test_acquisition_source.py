"""Tests for Quick Task 260810-mmy (QUICK-260810-MMY): tracking which
tagged Portal deep link (t.me/<PortalBot>?start=<label>) first brought a
brand-new blogger to the bot.

Covers, in order matching the plan's three tasks:
1. The new Alembic revision (Blogger.acquisition_source + the
   acquisition_touches table) chains cleanly from the previous head and
   round-trips against real Postgres -- mirrors tests/test_migrations.py's
   established shape verbatim.
2. acquisition_service.normalize_source/record_touch and on_start's
   platform-branch recording (first touch wins, malformed/absent payloads
   write nothing, white-label traffic writes nothing, the greeting itself
   is byte-for-byte unchanged).
3. blogger_service.get_or_create_blogger's transfer of a parked touch into
   Blogger.acquisition_source on first-ever creation only, plus three
   regression guards proving blogger_service.resolve_own_blogger's slug
   authorization path (a DIFFERENT transport/value-space -- Mini App
   initData start_param, not this bot /start payload) is completely
   unperturbed.
"""
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from aiogram.filters import CommandObject
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import select, text

from app.bot import handlers
from app.db.models import AcquisitionTouch
from app.db.session import async_session_maker, engine
from app.services import acquisition_service, blogger_service

NEW_REVISION = "b9d3dc8ae09f"


def _alembic_config() -> Config:
    ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
    return Config(str(ini_path))


# --- Task 1: migration chain + round trip -----------------------------------


def test_migration_chain_has_single_head_and_chains_from_current_head():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    assert len(heads) == 1

    revision = script.get_revision(NEW_REVISION)
    assert revision.down_revision == "2e324d5170b9"


def _run_migration_fn(sync_conn, fn_name: str) -> None:
    ctx = MigrationContext.configure(sync_conn)
    with Operations.context(ctx):
        cfg = _alembic_config()
        script = ScriptDirectory.from_config(cfg)
        module = script.get_revision(NEW_REVISION).module
        getattr(module, fn_name)()


async def _column_exists(conn) -> bool:
    result = await conn.execute(
        text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'bloggers' AND column_name = 'acquisition_source'"
        )
    )
    return result.first() is not None


async def _table_exists(conn) -> bool:
    result = await conn.execute(
        text(
            "SELECT 1 FROM information_schema.tables "
            "WHERE table_name = 'acquisition_touches'"
        )
    )
    return result.first() is not None


@pytest.mark.asyncio
async def test_acquisition_migration_round_trips_against_real_postgres():
    # The session-scoped _prepare_schema fixture already created the column
    # and table from the models -- run the cycle in the restoring direction
    # so a mid-test failure can be safely repaired by the finally's upgrade().
    async with engine.begin() as conn:
        assert await _column_exists(conn) is True
        assert await _table_exists(conn) is True

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_run_migration_fn, "downgrade")

        async with engine.begin() as conn:
            assert await _column_exists(conn) is False
            assert await _table_exists(conn) is False
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(_run_migration_fn, "upgrade")

    async with engine.begin() as conn:
        assert await _column_exists(conn) is True
        assert await _table_exists(conn) is True


# --- Task 2: normalize_source / record_touch / on_start recording -----------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("instagram_bio", "instagram_bio"),
        (None, None),
        ("", None),
        ("  ", None),
        ("has space", None),
        ("привет", None),
        ("x" * 65, None),
    ],
)
def test_normalize_source(raw, expected):
    assert acquisition_service.normalize_source(raw) == expected


async def _touch_source(telegram_user_id: int) -> str | None:
    async with async_session_maker() as session:
        result = await session.execute(
            select(AcquisitionTouch).where(
                AcquisitionTouch.telegram_user_id == telegram_user_id
            )
        )
        row = result.scalar_one_or_none()
        return row.source if row is not None else None


@pytest.mark.asyncio
async def test_on_start_records_first_touch_and_greeting_is_unchanged(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    message = AsyncMock()
    message.from_user.id = 970000001
    command = CommandObject(command="start", args="instagram_bio", prefix="/")

    await handlers.on_start(message, command=command)

    assert await _touch_source(970000001) == "instagram_bio"

    message.answer_photo.assert_awaited_once()
    _, kwargs = message.answer_photo.call_args
    assert isinstance(kwargs.get("photo"), BufferedInputFile)
    assert kwargs.get("caption") == handlers._WELCOME_TEXT
    reply_markup = kwargs.get("reply_markup")
    assert isinstance(reply_markup, InlineKeyboardMarkup)
    button = reply_markup.inline_keyboard[0][0]
    assert button.web_app is not None
    assert button.web_app.url == "https://example.com"


@pytest.mark.asyncio
async def test_on_start_second_start_keeps_first_touch(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    message = AsyncMock()
    message.from_user.id = 970000002

    await handlers.on_start(
        message, command=CommandObject(command="start", args="instagram_bio", prefix="/")
    )
    await handlers.on_start(
        message, command=CommandObject(command="start", args="telegram_ads", prefix="/")
    )

    assert await _touch_source(970000002) == "instagram_bio"


@pytest.mark.asyncio
async def test_on_start_no_command_writes_no_row(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    message = AsyncMock()
    message.from_user.id = 970000003

    await handlers.on_start(message)

    assert await _touch_source(970000003) is None


@pytest.mark.asyncio
async def test_on_start_args_none_writes_no_row(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    message = AsyncMock()
    message.from_user.id = 970000004

    await handlers.on_start(
        message, command=CommandObject(command="start", args=None, prefix="/")
    )

    assert await _touch_source(970000004) is None


@pytest.mark.asyncio
async def test_on_start_white_label_traffic_writes_no_row(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 970000005)
        blogger.channel_title = "Канал блогера"
        session.add(blogger)
        await session.commit()
        blogger_id = blogger.id

    message = AsyncMock()
    message.from_user.id = 970000006  # a different Telegram user -- a subscriber DMing the blogger's own bot

    await handlers.on_start(
        message,
        command=CommandObject(command="start", args="instagram_bio", prefix="/"),
        webhook_blogger_id=blogger_id,
    )

    assert await _touch_source(970000006) is None


# --- Task 3: transfer into Blogger.acquisition_source + non-interference ----


@pytest.mark.asyncio
async def test_get_or_create_blogger_claims_parked_touch_on_first_creation():
    telegram_user_id = 970000010
    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, telegram_user_id, "instagram_bio")

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)

    assert blogger.acquisition_source == "instagram_bio"
    assert await _touch_source(telegram_user_id) is None


@pytest.mark.asyncio
async def test_get_or_create_blogger_second_call_is_idempotent_and_no_error():
    telegram_user_id = 970000011
    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, telegram_user_id, "instagram_bio")

    async with async_session_maker() as session:
        first = await blogger_service.get_or_create_blogger(session, telegram_user_id)
    assert first.acquisition_source == "instagram_bio"

    async with async_session_maker() as session:
        second = await blogger_service.get_or_create_blogger(session, telegram_user_id)

    assert second.id == first.id
    assert second.acquisition_source == "instagram_bio"


@pytest.mark.asyncio
async def test_existing_blogger_never_retro_attributed():
    telegram_user_id = 970000012
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.acquisition_source is None

    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, telegram_user_id, "instagram_bio")

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)

    assert blogger.acquisition_source is None
    assert await _touch_source(telegram_user_id) == "instagram_bio"


@pytest.mark.asyncio
async def test_get_or_create_blogger_with_no_touch_row_leaves_source_none():
    telegram_user_id = 970000013

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)

    assert blogger.acquisition_source is None


# Non-interference contract (T-mmy-03): these three regression cases prove
# resolve_own_blogger's slug authorization boundary -- a DIFFERENT transport
# (Mini App initData start_param) and value space (a secrets.token_urlsafe(9)
# slug) from this quick task's bot /start payload -- is completely unchanged
# by this plan, even in the presence of a parked acquisition touch row for
# the same Telegram user.


@pytest.mark.asyncio
async def test_resolve_own_blogger_slug_lookup_unaffected_by_touch_row():
    owner_id = 970000020
    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, owner_id, "instagram_bio")
        blogger = await blogger_service.get_or_create_blogger(session, owner_id)
        page_url, slug = await blogger_service.publish(
            session,
            blogger,
            chat_id=970000020123,
            inn=None,
            attested=False,
            payment_link=None,
        )

    async with async_session_maker() as session:
        resolved = await blogger_service.resolve_own_blogger(session, owner_id, slug)

    assert resolved.id == blogger.id


@pytest.mark.asyncio
async def test_resolve_own_blogger_raises_no_such_blogger_for_unknown_slug():
    owner_id = 970000021
    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, owner_id, "instagram_bio")

    async with async_session_maker() as session:
        with pytest.raises(blogger_service.NoSuchBloggerError):
            await blogger_service.resolve_own_blogger(session, owner_id, "no-such-slug")


@pytest.mark.asyncio
async def test_resolve_own_blogger_raises_not_owner_for_mismatched_user():
    owner_id = 970000022
    other_id = 970000023
    async with async_session_maker() as session:
        await acquisition_service.record_touch(session, owner_id, "instagram_bio")
        blogger = await blogger_service.get_or_create_blogger(session, owner_id)
        _, slug = await blogger_service.publish(
            session,
            blogger,
            chat_id=970000021456,
            inn=None,
            attested=False,
            payment_link=None,
        )

    async with async_session_maker() as session:
        with pytest.raises(blogger_service.NotBloggerOwnerError):
            await blogger_service.resolve_own_blogger(session, other_id, slug)
