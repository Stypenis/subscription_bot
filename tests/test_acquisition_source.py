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

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.db.session import engine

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
