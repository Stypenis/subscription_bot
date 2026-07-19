"""Tests for the /start command handler (QUICK-START-01).

Mirrors the direct-call handler-test style in tests/test_join_detection.py
-- calls on_start directly, bypassing aiogram's filter dispatch, with an
AsyncMock message double (on_start only ever calls message.answer(...), so
no real aiogram Message needs to be constructed).
"""
from unittest.mock import AsyncMock

import pytest
from aiogram.types import InlineKeyboardMarkup

from app.bot import handlers


@pytest.mark.asyncio
async def test_on_start_replies_with_web_app_button_when_base_url_configured(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")

    message = AsyncMock()
    await handlers.on_start(message)

    message.answer.assert_awaited_once()
    args, kwargs = message.answer.call_args
    text = args[0] if args else kwargs.get("text")
    assert text

    reply_markup = kwargs.get("reply_markup")
    assert isinstance(reply_markup, InlineKeyboardMarkup)
    button = reply_markup.inline_keyboard[0][0]
    assert button.web_app is not None
    assert button.web_app.url == "https://example.com"
    assert button.url is None


@pytest.mark.asyncio
async def test_on_start_replies_with_no_button_when_base_url_unset(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", None)

    message = AsyncMock()
    await handlers.on_start(message)

    message.answer.assert_awaited_once()
    _, kwargs = message.answer.call_args
    assert kwargs.get("reply_markup") is None
