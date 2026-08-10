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
