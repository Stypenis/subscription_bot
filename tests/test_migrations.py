"""Migration chain + round-trip tests (Quick task 260804-psh).

No migration test precedent existed in this project before this file.

Covers:
- The alembic chain has exactly one head (guards against an accidentally
  branched chain), and the new revision added by this quick task chains
  from the previously-confirmed head (66f2f9351e47).
- The new revision's upgrade()/downgrade() actually apply against a real
  Postgres connection, not just that the migration file parses -- proves
  `bloggers.bot_setup_wait_message_id` survives a real downgrade->upgrade
  round trip and the schema is left intact for later tests in the session.
"""
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text

from app.db.session import engine

NEW_REVISION = "2e324d5170b9"


def _alembic_config() -> Config:
    ini_path = Path(__file__).resolve().parents[1] / "alembic.ini"
    return Config(str(ini_path))


def test_single_alembic_head_and_new_revision_chains_from_blogger_bots():
    cfg = _alembic_config()
    script = ScriptDirectory.from_config(cfg)

    heads = script.get_heads()
    assert len(heads) == 1

    revision = script.get_revision(NEW_REVISION)
    assert revision.down_revision == "66f2f9351e47"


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
            "WHERE table_name = 'bloggers' AND column_name = 'bot_setup_wait_message_id'"
        )
    )
    return result.first() is not None


@pytest.mark.asyncio
async def test_migration_round_trips_against_real_postgres():
    # The session-scoped _prepare_schema fixture already created the column
    # from the models -- run the cycle in the restoring direction so a
    # mid-test failure can be safely repaired by the finally's upgrade().
    async with engine.begin() as conn:
        assert await _column_exists(conn) is True

    try:
        async with engine.begin() as conn:
            await conn.run_sync(_run_migration_fn, "downgrade")

        async with engine.begin() as conn:
            assert await _column_exists(conn) is False
    finally:
        async with engine.begin() as conn:
            await conn.run_sync(_run_migration_fn, "upgrade")

    async with engine.begin() as conn:
        assert await _column_exists(conn) is True
