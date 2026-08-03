"""Tests for the per-blogger webhook route (Phase 5 Plan 03, Task 2):
`POST /webhook/telegram/blogger/{webhook_secret}`.

Mirrors tests/test_webhook.py's style exactly (monkeypatch dp.feed_update,
assert status code + payload) -- the only difference is this route resolves
a per-blogger Bot from the DB by secret instead of comparing against the
single platform-wide `settings.webhook_secret`.
"""
from unittest.mock import AsyncMock

import pytest

from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service


async def _seed_blogger_bot(telegram_user_id: int, *, active: bool) -> tuple[str, int]:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger.id, f"{telegram_user_id}:some-fake-token-value", "webhook_test_bot"
        )
        if active:
            row.status = "active"
            session.add(row)
        await session.commit()
        return row.webhook_secret, blogger.id


@pytest.mark.asyncio
async def test_blogger_webhook_valid_active_secret_feeds_dispatcher(client, monkeypatch):
    webhook_secret, blogger_id = await _seed_blogger_bot(950000001, active=True)

    from app.bot import bot as bot_module

    feed_update_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(bot_module.dp, "feed_update", feed_update_mock)

    response = await client.post(
        f"/webhook/telegram/blogger/{webhook_secret}", json={"update_id": 1}
    )

    assert response.status_code == 200
    assert response.json() == {"ok": True}
    feed_update_mock.assert_awaited_once()
    call_kwargs = feed_update_mock.call_args.kwargs
    # Fed through the blogger's OWN bot, not the platform singleton.
    assert call_kwargs["bot"] is not bot_module.bot
    # Identity threaded from the webhook_secret DB lookup, not the update body.
    assert call_kwargs["webhook_blogger_id"] == blogger_id


@pytest.mark.asyncio
async def test_blogger_webhook_rejects_unknown_secret(client):
    response = await client.post(
        "/webhook/telegram/blogger/no-such-secret-at-all", json={"update_id": 1}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_blogger_webhook_rejects_pending_not_yet_active_secret(client):
    webhook_secret, _blogger_id = await _seed_blogger_bot(950000002, active=False)

    response = await client.post(
        f"/webhook/telegram/blogger/{webhook_secret}", json={"update_id": 1}
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_platform_webhook_dispatch_carries_no_webhook_blogger_id(client, monkeypatch):
    """Mirrors tests/test_webhook.py's style: the PLATFORM route's dispatch
    must carry no `webhook_blogger_id` key at all -- its absence is precisely
    what marks an update as platform traffic (Task 1, Quick 260803-5eg)."""
    from app.bot import bot as bot_module
    from app.config import settings

    feed_update_mock = AsyncMock(return_value=None)
    monkeypatch.setattr(bot_module.dp, "feed_update", feed_update_mock)

    response = await client.post(
        f"/webhook/telegram/{settings.webhook_secret}", json={"update_id": 1}
    )

    assert response.status_code == 200
    feed_update_mock.assert_awaited_once()
    assert "webhook_blogger_id" not in feed_update_mock.call_args.kwargs
