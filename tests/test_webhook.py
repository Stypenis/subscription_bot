"""Tests for the Telegram webhook secret check (T-01-02).

Confirms functional behavior (reject wrong secret, accept correct secret) is
unchanged after switching the comparison to hmac.compare_digest (constant-time)
— this was a non-functional security hardening (timing side-channel fix), not
a behavior change.
"""
import pytest


@pytest.mark.asyncio
async def test_webhook_rejects_wrong_secret(client):
    response = await client.post(
        "/webhook/telegram/wrong-secret", json={"update_id": 1}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_webhook_accepts_correct_secret(client, monkeypatch):
    from unittest.mock import AsyncMock

    from app.bot import bot as bot_module

    feed_update_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(bot_module.dp, "feed_update", feed_update_mock)

    response = await client.post(
        "/webhook/telegram/test-webhook-secret", json={"update_id": 1}
    )

    assert response.status_code == 200
    feed_update_mock.assert_awaited_once()
