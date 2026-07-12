"""Proves the Railway-Cron-Job entry point (app.jobs.sweep_renewals) is
wired to all four Plan 03 subscription_service sweeps with a real session
and the shared bot -- this is the WIRING test only. Each sweep's own
send/revoke behavior is already covered by tests/test_renewals.py; this
plan does not retest it.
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
async def test_run_sweep_invokes_all_four_sweeps_with_live_session_and_bot(monkeypatch):
    mocks = _patch_all_sweeps(monkeypatch)

    await sweep_renewals.run_sweep()

    from app.bot.bot import bot as shared_bot

    for mock in mocks.values():
        mock.assert_awaited_once()
        args, _ = mock.await_args
        assert isinstance(args[0], AsyncSession)
        assert args[1] is shared_bot


def test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly(monkeypatch):
    mocks = _patch_all_sweeps(monkeypatch)

    sweep_renewals.main()

    for mock in mocks.values():
        mock.assert_awaited_once()
