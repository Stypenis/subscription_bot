"""Proves the in-process scheduler (app.scheduler) is wired to the three
job callables on the intended schedules, and that a failing job cannot
kill the scheduler -- structural + wrapper-invocation coverage only.
Each sweep's own send/revoke behavior is already covered by
tests/test_sweep_renewals_job.py and tests/test_sweep_billing_job.py (if
present); this file does not retest that.
"""
from unittest.mock import AsyncMock

import pytest

from app import scheduler as scheduler_module
from app.scheduler import build_scheduler


def test_build_scheduler_registers_exactly_the_three_expected_jobs():
    sched = build_scheduler()
    jobs = {j.id: j for j in sched.get_jobs()}

    assert set(jobs) == {"sweep_renewals", "sweep_billing", "sweep_resubmissions"}

    renewals_trigger = str(jobs["sweep_renewals"].trigger)
    assert "hour='6'" in renewals_trigger
    assert "minute='0'" in renewals_trigger
    assert str(jobs["sweep_renewals"].trigger.timezone) == "UTC"

    billing_trigger = str(jobs["sweep_billing"].trigger)
    assert "day='1'" in billing_trigger
    assert "hour='7'" in billing_trigger
    assert "minute='0'" in billing_trigger
    assert str(jobs["sweep_billing"].trigger.timezone) == "UTC"

    resubmissions_trigger = str(jobs["sweep_resubmissions"].trigger)
    assert "hour='6'" in resubmissions_trigger
    assert "minute='30'" in resubmissions_trigger
    assert str(jobs["sweep_resubmissions"].trigger.timezone) == "UTC"


@pytest.mark.asyncio
async def test_run_renewals_awaits_sweep_renewals_run_sweep(monkeypatch):
    mock = AsyncMock(return_value={})
    monkeypatch.setattr(scheduler_module.sweep_renewals, "run_sweep", mock)

    await scheduler_module._run_renewals()

    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_billing_awaits_sweep_billing_run_sweep(monkeypatch):
    mock = AsyncMock(return_value={})
    monkeypatch.setattr(scheduler_module.sweep_billing, "run_sweep", mock)

    await scheduler_module._run_billing()

    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_resubmissions_awaits_sweep_resubmissions_run_sweep(monkeypatch):
    mock = AsyncMock(return_value=[])
    monkeypatch.setattr(scheduler_module.sweep_resubmissions, "run_sweep", mock)

    await scheduler_module._run_resubmissions()

    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_renewals_swallows_exception_without_raising(monkeypatch):
    mock = AsyncMock(side_effect=RuntimeError("boom"))
    monkeypatch.setattr(scheduler_module.sweep_renewals, "run_sweep", mock)

    await scheduler_module._run_renewals()  # must not raise

    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_billing_swallows_exception_without_raising(monkeypatch):
    mock = AsyncMock(side_effect=RuntimeError("boom"))
    monkeypatch.setattr(scheduler_module.sweep_billing, "run_sweep", mock)

    await scheduler_module._run_billing()  # must not raise

    mock.assert_awaited_once()


@pytest.mark.asyncio
async def test_run_resubmissions_swallows_exception_without_raising(monkeypatch):
    mock = AsyncMock(side_effect=RuntimeError("boom"))
    monkeypatch.setattr(scheduler_module.sweep_resubmissions, "run_sweep", mock)

    await scheduler_module._run_resubmissions()  # must not raise

    mock.assert_awaited_once()
