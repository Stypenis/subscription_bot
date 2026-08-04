"""Tests for the token-handoff onboarding backend (Phase 5 Plan 03,
D-03/D-04/D-05/D-06/D-07/D-09).

Covers:
- Task 1 (app/bot/handlers.py): the `_blogger_awaiting_bot_token` custom
  filter (armed/not-armed) and the `on_bot_token` handler -- valid token
  (getMe mocked success) creates+activates a BloggerBot row, deletes the
  token message, registers the webhook, and clears the arm flag; invalid
  token (getMe mocked to raise) deletes the message, replies with the error
  copy, and leaves the flow armed with no row created; a resubmission after
  an existing (e.g. revoked) row replaces it (D-09).
- Task 3 (app/api/blogger.py): the owner-gated `POST /bot-setup/arm` and
  `GET /bot-setup-status` endpoints backing the Mini App poll.

Mirrors tests/test_start_command.py's direct-handler-call style (AsyncMock
message double, no real aiogram Message construction needed) for Task 1, and
tests/test_settings_and_gate.py's `client`/`valid_init_data` fixture style
for Task 3. `Bot.get_me` is monkeypatched at the class level (mirrors
tests/test_blogger_bot.py's per-test settings monkeypatch precedent) so no
real Telegram API call is ever made.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from sqlalchemy import select

from app.bot import handlers
from app.bot.bot import bot as platform_bot
from app.config import settings
from app.db.models import BloggerBot
from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service


async def _seed_armed_blogger(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.bot_setup_started_at = datetime.now(timezone.utc)
        session.add(blogger)
        await session.commit()
        return blogger.id


def _fake_message(telegram_user_id: int, text: str) -> AsyncMock:
    message = AsyncMock()
    message.from_user = SimpleNamespace(id=telegram_user_id)
    message.text = text
    return message


VALID_CANDIDATE = "111111111:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"


# --- Task 1: _blogger_awaiting_bot_token filter -----------------------------


@pytest.mark.asyncio
async def test_filter_true_when_armed_and_within_ttl():
    telegram_user_id = 940000001
    await _seed_armed_blogger(telegram_user_id)
    message = _fake_message(telegram_user_id, VALID_CANDIDATE)

    assert await handlers._blogger_awaiting_bot_token(message) is True


@pytest.mark.asyncio
async def test_filter_false_when_never_armed():
    telegram_user_id = 940000002
    async with async_session_maker() as session:
        await blogger_service.get_or_create_blogger(session, telegram_user_id)
    message = _fake_message(telegram_user_id, VALID_CANDIDATE)

    assert await handlers._blogger_awaiting_bot_token(message) is False


@pytest.mark.asyncio
async def test_filter_false_when_arm_expired():
    telegram_user_id = 940000003
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.bot_setup_started_at = datetime.now(timezone.utc) - timedelta(hours=2)
        session.add(blogger)
        await session.commit()
    message = _fake_message(telegram_user_id, VALID_CANDIDATE)

    assert await handlers._blogger_awaiting_bot_token(message) is False


@pytest.mark.asyncio
async def test_filter_false_for_unrelated_message():
    """A message from a Telegram user with no Blogger row at all falls
    through unaffected (e.g. a genuine subscriber)."""
    message = _fake_message(940000999, VALID_CANDIDATE)

    assert await handlers._blogger_awaiting_bot_token(message) is False


# --- Task 1: on_bot_token handler -------------------------------------------


@pytest.mark.asyncio
async def test_valid_token_creates_active_row_deletes_message_registers_webhook(
    monkeypatch,
):
    telegram_user_id = 940000010
    await _seed_armed_blogger(telegram_user_id)

    fake_me = SimpleNamespace(username="freshly_minted_bot")
    monkeypatch.setattr(Bot, "get_me", AsyncMock(return_value=fake_me))
    mock_register_webhook = AsyncMock(return_value=None)
    monkeypatch.setattr(handlers.blogger_bot_service, "register_webhook", mock_register_webhook)

    message = _fake_message(telegram_user_id, VALID_CANDIDATE)
    await handlers.on_bot_token(message)

    message.delete.assert_awaited_once()
    mock_register_webhook.assert_awaited_once()

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_started_at is None

        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger.id)
        )
        row = result.scalar_one()
        assert row.status == "active"
        assert row.bot_username == "freshly_minted_bot"


@pytest.mark.asyncio
async def test_invalid_token_deletes_message_replies_error_no_row_stays_armed(
    monkeypatch,
):
    telegram_user_id = 940000011
    await _seed_armed_blogger(telegram_user_id)

    monkeypatch.setattr(
        Bot,
        "get_me",
        AsyncMock(side_effect=TelegramUnauthorizedError(method=None, message="Unauthorized")),
    )

    message = _fake_message(telegram_user_id, VALID_CANDIDATE)
    await handlers.on_bot_token(message)

    message.delete.assert_awaited_once()
    message.answer.assert_awaited_once_with(handlers._TOKEN_INVALID_MESSAGE)

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_started_at is not None  # still armed

        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger.id)
        )
        assert result.scalar_one_or_none() is None


@pytest.mark.asyncio
async def test_garbage_shaped_text_never_calls_get_me(monkeypatch):
    telegram_user_id = 940000012
    await _seed_armed_blogger(telegram_user_id)

    mock_get_me = AsyncMock(return_value=SimpleNamespace(username="irrelevant"))
    monkeypatch.setattr(Bot, "get_me", mock_get_me)

    message = _fake_message(telegram_user_id, "not a token at all")
    await handlers.on_bot_token(message)

    mock_get_me.assert_not_awaited()
    message.answer.assert_awaited_once_with(handlers._TOKEN_INVALID_MESSAGE)


@pytest.mark.asyncio
async def test_resubmission_after_existing_row_replaces_it(monkeypatch):
    """D-09: a blogger who re-arms and resends after an existing (e.g.
    revoked) BloggerBot row gets a fresh row, not an in-place patch."""
    telegram_user_id = 940000013
    blogger_id = await _seed_armed_blogger(telegram_user_id)

    async with async_session_maker() as session:
        old_row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "222:old-revoked-token", "old_bot"
        )
        old_row.status = "revoked"
        session.add(old_row)
        await session.commit()
        old_secret = old_row.webhook_secret

    fake_me = SimpleNamespace(username="brand_new_bot")
    monkeypatch.setattr(Bot, "get_me", AsyncMock(return_value=fake_me))
    monkeypatch.setattr(
        handlers.blogger_bot_service, "register_webhook", AsyncMock(return_value=None)
    )

    message = _fake_message(telegram_user_id, VALID_CANDIDATE)
    await handlers.on_bot_token(message)

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].bot_username == "brand_new_bot"
        assert rows[0].webhook_secret != old_secret
        assert rows[0].status == "active"


# --- Task 3: owner-gated arm + bot-setup-status endpoints ------------------


@pytest.mark.asyncio
async def test_arm_sets_bot_setup_started_at(client, valid_init_data, monkeypatch):
    telegram_user_id = 940000020
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    # Task 3: arm now sends a real waiting-message DM -- patch it so this
    # test never attempts a real Telegram HTTP call.
    monkeypatch.setattr(
        platform_bot, "send_message", AsyncMock(return_value=SimpleNamespace(message_id=1))
    )

    response = await client.post(
        "/api/blogger/bot-setup/arm", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["armed"] is True

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_started_at is not None


@pytest.mark.asyncio
async def test_status_returns_none_with_no_row(client, valid_init_data):
    telegram_user_id = 940000021
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "none"
    assert body["bot_username"] is None
    assert body["bot_is_channel_admin"] is False


@pytest.mark.asyncio
async def test_status_returns_platform_bot_username_with_no_row(client, valid_init_data):
    """Task 1: platform_bot_username must be present even in the "none"
    state -- this is the state Screen B is polled in, before any BloggerBot
    row exists."""
    telegram_user_id = 940000025
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "none"
    assert body["platform_bot_username"] == settings.bot_username


@pytest.mark.asyncio
async def test_status_returns_active_with_bot_username_no_live_call_until_active(
    client, valid_init_data, monkeypatch
):
    telegram_user_id = 940000022
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger.id, "333:status-token", "status_bot"
        )
        row.status = "active"
        session.add(row)
        await session.commit()

    import app.services.channel_service as channel_service

    mock_is_still_admin = AsyncMock(return_value=True)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "active"
    assert body["bot_username"] == "status_bot"
    # No channel linked yet -- no live Telegram call should be made.
    assert body["bot_is_channel_admin"] is False
    mock_is_still_admin.assert_not_awaited()
    # Task 1: platform_bot_username (the PLATFORM bot's own username) must
    # coexist with bot_username (the blogger's own bot) without confusion.
    assert body["platform_bot_username"] == settings.bot_username


@pytest.mark.asyncio
async def test_status_endpoint_rejects_non_owner(client, valid_init_data):
    owner_id = 940000023
    owner_init_data = valid_init_data(user_id=owner_id)
    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1009400023},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    intruder_id = 940000024
    intruder_init_data = valid_init_data(user_id=intruder_id, start_param=slug)

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert response.status_code in (403, 404)

    arm_response = await client.post(
        "/api/blogger/bot-setup/arm", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert arm_response.status_code in (403, 404)


# --- Task 3: waiting-message send on arm + edit-in-place on token accept ---


@pytest.mark.asyncio
async def test_arm_sends_waiting_message_and_stores_message_id(client, valid_init_data, monkeypatch):
    telegram_user_id = 940000030
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    mock_send = AsyncMock(return_value=SimpleNamespace(message_id=555))
    monkeypatch.setattr(platform_bot, "send_message", mock_send)

    response = await client.post(
        "/api/blogger/bot-setup/arm", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200

    mock_send.assert_awaited_once()
    call_args = mock_send.await_args.args
    call_kwargs = mock_send.await_args.kwargs
    sent_chat_id = call_args[0] if call_args else call_kwargs.get("chat_id")
    sent_text = call_args[1] if len(call_args) > 1 else call_kwargs.get("text")
    assert sent_chat_id == telegram_user_id
    from app.api import blogger as blogger_api

    assert sent_text == blogger_api._BOT_SETUP_WAITING_MESSAGE

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_wait_message_id == 555


@pytest.mark.asyncio
async def test_arm_survives_waiting_message_send_failure(client, valid_init_data, monkeypatch):
    telegram_user_id = 940000031
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    monkeypatch.setattr(
        platform_bot,
        "send_message",
        AsyncMock(side_effect=TelegramAPIError(method=None, message="boom")),
    )

    response = await client.post(
        "/api/blogger/bot-setup/arm", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["armed"] is True

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_started_at is not None
        assert blogger.bot_setup_wait_message_id is None


@pytest.mark.asyncio
async def test_valid_token_edits_wait_message_and_clears_id(monkeypatch):
    telegram_user_id = 940000032
    blogger_id = await _seed_armed_blogger(telegram_user_id)
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.bot_setup_wait_message_id = 777
        session.add(blogger)
        await session.commit()

    fake_me = SimpleNamespace(username="freshly_minted_bot_2")
    monkeypatch.setattr(Bot, "get_me", AsyncMock(return_value=fake_me))
    monkeypatch.setattr(
        handlers.blogger_bot_service, "register_webhook", AsyncMock(return_value=None)
    )
    mock_edit = AsyncMock(return_value=None)
    monkeypatch.setattr(handlers.platform_bot, "edit_message_text", mock_edit)

    message = _fake_message(telegram_user_id, VALID_CANDIDATE)
    await handlers.on_bot_token(message)

    mock_edit.assert_awaited_once()
    call_kwargs = mock_edit.await_args.kwargs
    assert call_kwargs["message_id"] == 777
    assert call_kwargs["text"] == handlers._BOT_TOKEN_RECEIVED_EDIT
    assert call_kwargs["chat_id"] == telegram_user_id

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_wait_message_id is None


@pytest.mark.asyncio
async def test_invalid_token_leaves_wait_message_untouched(monkeypatch):
    telegram_user_id = 940000033
    await _seed_armed_blogger(telegram_user_id)
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.bot_setup_wait_message_id = 888
        session.add(blogger)
        await session.commit()

    monkeypatch.setattr(
        Bot,
        "get_me",
        AsyncMock(side_effect=TelegramUnauthorizedError(method=None, message="Unauthorized")),
    )
    mock_edit = AsyncMock(return_value=None)
    monkeypatch.setattr(handlers.platform_bot, "edit_message_text", mock_edit)

    message = _fake_message(telegram_user_id, VALID_CANDIDATE)
    await handlers.on_bot_token(message)

    mock_edit.assert_not_awaited()

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        assert blogger.bot_setup_wait_message_id == 888
