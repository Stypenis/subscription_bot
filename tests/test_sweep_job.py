"""Proves the Railway-Cron-Job entry point (app.jobs.sweep_resubmissions) is
wired to subscription_service.sweep_expired_resubmissions() with a real
session -- this is the WIRING test only. The sweep's own revoke behavior is
already covered by
tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched
(per 02-04-SUMMARY.md); this plan does not retest it.

Phase 5 Plan 04 (D-10): sweep_expired_resubmissions no longer takes a
shared `bot` argument (it resolves its own per-blogger bot internally), and
this job no longer imports/closes the platform bot session -- both
assertions below are updated accordingly.
"""
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs import sweep_resubmissions
from app.services import subscription_service


@pytest.mark.asyncio
async def test_run_sweep_invokes_sweep_expired_resubmissions_with_live_session_and_no_bot_arg(
    monkeypatch,
):
    mock_sweep = AsyncMock(return_value=[])
    monkeypatch.setattr(
        subscription_service, "sweep_expired_resubmissions", mock_sweep
    )

    await sweep_resubmissions.run_sweep()

    mock_sweep.assert_awaited_once()
    args, kwargs = mock_sweep.await_args
    assert len(args) == 1
    assert isinstance(args[0], AsyncSession)
    assert kwargs == {}


def test_main_runs_the_sweep_coroutine_to_completion_and_exits_cleanly(monkeypatch):
    mock_sweep = AsyncMock(return_value=[])
    monkeypatch.setattr(
        subscription_service, "sweep_expired_resubmissions", mock_sweep
    )

    sweep_resubmissions.main()

    mock_sweep.assert_awaited_once()


def test_no_shared_bot_import_or_session_close():
    """D-10: this job must not import the platform bot singleton or close
    any bot session after a run -- the per-blogger Bot cache is
    process-lifetime and closes only on app shutdown (app/main.py)."""
    import inspect

    source = inspect.getsource(sweep_resubmissions)
    assert "from app.bot.bot import bot" not in source
    assert "bot.session.close" not in source
