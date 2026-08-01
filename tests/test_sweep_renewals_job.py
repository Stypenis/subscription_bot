"""Proves the Railway-Cron-Job entry point (app.jobs.sweep_renewals) is
wired to all four Plan 03 subscription_service sweeps with a real session --
this is the WIRING test only. Each sweep's own send/revoke behavior is
already covered by tests/test_renewals.py; this plan does not retest it.

Phase 5 Plan 04 (D-10): the four subscription_service sweep calls no longer
take a shared `bot` argument (each resolves its own per-blogger bot
internally), and this job no longer imports/closes the platform bot
session -- both assertions below are updated accordingly.
"""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs import sweep_renewals
from app.services import subscription_service


def _patch_all_sweeps(monkeypatch):
    mocks = {
        "sweep_three_day_reminders": AsyncMock(return_value=[]),
        "sweep_renewal_requests": AsyncMock(return_value=[]),
        "sweep_expiry_to_grace": AsyncMock(return_value=[]),
        "sweep_renewal_grace": AsyncMock(return_value=[]),
    }
    for name, mock in mocks.items():
        monkeypatch.setattr(subscription_service, name, mock)
    return mocks


@pytest.mark.asyncio
async def test_run_sweep_invokes_all_four_sweeps_with_live_session_and_no_bot_arg(monkeypatch):
    mocks = _patch_all_sweeps(monkeypatch)

    await sweep_renewals.run_sweep()

    for mock in mocks.values():
        mock.assert_awaited_once()
        args, kwargs = mock.await_args
        assert len(args) == 1
        assert isinstance(args[0], AsyncSession)
        assert kwargs == {}


def test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly(monkeypatch):
    mocks = _patch_all_sweeps(monkeypatch)

    sweep_renewals.main()

    for mock in mocks.values():
        mock.assert_awaited_once()


def test_no_shared_bot_import_or_session_close():
    """D-10: this job must not import the platform bot singleton or close
    any bot session after a run -- the per-blogger Bot cache is
    process-lifetime and closes only on app shutdown (app/main.py)."""
    import inspect

    source = inspect.getsource(sweep_renewals)
    assert "from app.bot.bot import bot" not in source
    assert "bot.session.close" not in source
