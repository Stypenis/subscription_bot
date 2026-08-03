"""Tests for the /start command handler (QUICK-START-01, personalized by
Quick Task 260803-5eg).

Mirrors the direct-call handler-test style in tests/test_join_detection.py
-- calls on_start directly, bypassing aiogram's filter dispatch, with an
AsyncMock message double (on_start sends the branded banner via
message.answer_photo(...), so no real aiogram Message needs to be
constructed).
"""
from unittest.mock import AsyncMock

import pytest
from aiogram.types import BufferedInputFile, InlineKeyboardMarkup

from app.bot import handlers
from app.db.session import async_session_maker
from app.services import blogger_service


async def _seed_blogger(
    telegram_user_id: int,
    *,
    channel_title: str | None = None,
    about: str | None = None,
    price: int | None = None,
    channel_photo: bytes | None = None,
) -> int:
    """Seeds a Blogger row via the existing get_or_create_blogger helper
    plus direct attribute assignment -- mirrors tests/test_blogger_webhook.py
    and tests/test_settings_and_gate.py's precedent (do not hand-construct
    ORM rows)."""
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.channel_title = channel_title
        blogger.about = about
        blogger.price = price
        blogger.channel_photo = channel_photo
        if channel_photo is not None:
            blogger.channel_photo_content_type = "image/jpeg"
        session.add(blogger)
        await session.commit()
        return blogger.id


@pytest.mark.asyncio
async def test_on_start_replies_with_web_app_button_when_base_url_configured(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")

    message = AsyncMock()
    await handlers.on_start(message)

    message.answer_photo.assert_awaited_once()
    message.answer.assert_not_awaited()
    _, kwargs = message.answer_photo.call_args

    photo = kwargs.get("photo")
    assert isinstance(photo, BufferedInputFile)

    caption = kwargs.get("caption")
    assert caption == handlers._WELCOME_TEXT
    assert len(caption) <= 1024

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

    message.answer_photo.assert_awaited_once()
    message.answer.assert_not_awaited()
    _, kwargs = message.answer_photo.call_args

    photo = kwargs.get("photo")
    assert isinstance(photo, BufferedInputFile)

    caption = kwargs.get("caption")
    assert caption == handlers._WELCOME_TEXT
    assert len(caption) <= 1024

    assert kwargs.get("reply_markup") is None


@pytest.mark.asyncio
async def test_on_start_personalizes_for_fully_populated_blogger(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    channel_photo_bytes = b"FAKE-CHANNEL-PHOTO-BYTES"
    blogger_id = await _seed_blogger(
        960000001,
        channel_title="Фитнес с Аней",
        about="Тренировки и рецепты для дома",
        price=990,
        channel_photo=channel_photo_bytes,
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    message.answer_photo.assert_awaited_once()
    message.answer.assert_not_awaited()
    _, kwargs = message.answer_photo.call_args

    photo = kwargs.get("photo")
    assert isinstance(photo, BufferedInputFile)
    assert photo.data == channel_photo_bytes

    caption = kwargs.get("caption")
    assert "Фитнес с Аней" in caption
    assert "Тренировки и рецепты для дома" in caption
    assert "990" in caption
    assert "₽" in caption
    assert "<blockquote>" in caption
    assert "\U0001f4b3" in caption
    assert "\U0001f513" not in caption
    assert "<b>990 ₽</b>" in caption
    assert "Нажмите «Открыть»" not in caption
    assert handlers._WELCOME_TEXT not in caption
    assert "Portal" not in caption
    assert len(caption) <= 1024

    reply_markup = kwargs.get("reply_markup")
    assert isinstance(reply_markup, InlineKeyboardMarkup)
    button = reply_markup.inline_keyboard[0][0]
    assert button.web_app is not None
    from app.services.blogger_bot import MINI_APP_SOURCE_PARAM

    assert MINI_APP_SOURCE_PARAM in button.web_app.url


@pytest.mark.asyncio
async def test_on_start_omits_about_block_when_about_is_none(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000002,
        channel_title="Канал без описания",
        about=None,
        price=500,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "Канал без описания" in caption
    assert "500" in caption
    assert "не заполнено" not in caption
    assert "\n\n\n" not in caption
    assert "<blockquote>" not in caption


@pytest.mark.asyncio
async def test_on_start_omits_about_block_when_about_is_whitespace(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000003,
        channel_title="Канал с пробелом",
        about="   ",
        price=750,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "Канал с пробелом" in caption
    assert "750" in caption
    assert "не заполнено" not in caption
    assert "\n\n\n" not in caption
    assert "<blockquote>" not in caption


@pytest.mark.asyncio
async def test_on_start_omits_price_line_when_price_is_none(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000004,
        channel_title="Канал без цены",
        about="Описание есть",
        price=None,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "Канал без цены" in caption
    assert "Описание есть" in caption
    assert "₽" not in caption
    assert "\U0001f4b3" not in caption
    assert "\U0001f513" in caption


@pytest.mark.asyncio
async def test_on_start_escapes_html_in_channel_title(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000005,
        channel_title="<script>alert(1)</script>",
        about=None,
        price=None,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "<script>alert(1)</script>" not in caption
    assert "&lt;script&gt;" in caption


@pytest.mark.asyncio
async def test_on_start_sends_plain_answer_when_no_channel_photo(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000006, channel_title="Без фото", about=None, price=None, channel_photo=None
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    message.answer.assert_awaited_once()
    message.answer_photo.assert_not_awaited()
    args, kwargs = message.answer.call_args
    caption = args[0] if args else kwargs.get("text")
    assert "Без фото" in caption


@pytest.mark.asyncio
async def test_on_start_falls_back_to_platform_greeting_for_unmatched_blogger_id(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=999999999)

    message.answer_photo.assert_awaited_once()
    message.answer.assert_not_awaited()
    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert caption == handlers._WELCOME_TEXT


@pytest.mark.asyncio
async def test_on_start_truncates_long_about_in_greeting(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000007,
        channel_title="Длинное описание",
        about="я" * 300,
        price=None,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "я" * 150 in caption
    assert "я" * 151 not in caption
    assert "…" in caption


@pytest.mark.asyncio
async def test_on_start_blockquotes_and_escapes_about(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000008,
        channel_title=None,
        about="<b>жирный</b>",
        price=None,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert "&lt;b&gt;жирный&lt;/b&gt;" in caption
    assert "<b>жирный</b>" not in caption
    assert "<blockquote>" in caption
    assert "</blockquote>" in caption


@pytest.mark.asyncio
async def test_on_start_truncation_cannot_split_an_escaped_entity(monkeypatch):
    monkeypatch.setattr(handlers.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(
        960000009,
        channel_title=None,
        about=("я" * 149) + "<b>опасно</b>" + ("x" * 100),
        price=None,
        channel_photo=b"PHOTO",
    )

    message = AsyncMock()
    await handlers.on_start(message, webhook_blogger_id=blogger_id)

    _, kwargs = message.answer_photo.call_args
    caption = kwargs.get("caption")
    assert caption.count("<") == 2
    assert "&lt;" in caption
