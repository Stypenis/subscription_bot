"""Proves the Railway-Cron-Job entry point (app.jobs.sweep_resubmissions) is
wired to subscription_service.sweep_expired_resubmissions() with a real
session and the shared bot -- this is the WIRING test only. The sweep's own
revoke behavior is already covered by
tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched
(per 02-04-SUMMARY.md); this plan does not retest it.
"""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs import sweep_resubmissions
from app.services import subscription_service


@pytest.mark.asyncio
async def test_run_sweep_invokes_sweep_expired_resubmissions_with_live_session_and_bot(
    monkeypatch,
):
    mock_sweep = AsyncMock(return_value=[])
    monkeypatch.setattr(
        subscription_service, "sweep_expired_resubmissions", mock_sweep
    )

    await sweep_resubmissions.run_sweep()

    mock_sweep.assert_awaited_once()
    args, _ = mock_sweep.await_args
    assert isinstance(args[0], AsyncSession)

    from app.bot.bot import bot as shared_bot

    assert args[1] is shared_bot


def test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly(monkeypatch):
    mock_sweep = AsyncMock(return_value=[])
    monkeypatch.setattr(
        subscription_service, "sweep_expired_resubmissions", mock_sweep
    )

    sweep_resubmissions.main()

    mock_sweep.assert_awaited_once()
