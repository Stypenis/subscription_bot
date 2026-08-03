"""Tests for app/services/blogger_bot.py (D-05, D-06, D-08, D-09) -- Plan 05-02.

Covers:
- Task 1 (Fernet encryption + BloggerBot CRUD): encrypt/decrypt round-trip,
  CorruptTokenError on foreign bytes, create_or_replace_blogger_bot's
  one-row-per-blogger replace discipline (D-09), get_by_webhook_secret
  hit/miss, mark_token_revoked flipping status + notifying the blogger.
- Task 2 (Bot-instance cache + resolver, 401-detection middleware,
  register_webhook, close_all_blogger_bots): cache identity, missing-row
  error, revocation-detecting middleware triggering mark_token_revoked,
  register_webhook targeting the blogger's own bot with secret-in-path +
  menu button, shutdown close-all emptying the cache.

RED step (TDD Task 1): app/services/blogger_bot.py does not exist yet --
this file is expected to fail collection with a ModuleNotFoundError, not a
test-internal error. Task 1's implementation makes the Task 1 tests pass;
Task 2's implementation makes the remaining tests pass.
"""
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.types import BufferedInputFile, InputProfilePhotoStatic
from sqlalchemy import select

from app.db.models import Blogger, BloggerBot
from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service


async def _seed_blogger(*, telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        return blogger.id


async def _seed_blogger_with_bot(*, telegram_user_id: int, status: str | None) -> int:
    """Seeds a Blogger, optionally with a BloggerBot row at the given status
    ("active"/"pending"/"revoked"). status=None means no BloggerBot row at
    all -- for sync_profile_photo's no-bot-configured test case."""
    blogger_id = await _seed_blogger(telegram_user_id=telegram_user_id)
    if status is not None:
        async with async_session_maker() as session:
            row = await blogger_bot_service.create_or_replace_blogger_bot(
                session, blogger_id, f"{telegram_user_id}:sync-test-token", "sync_test_bot"
            )
            row.status = status
            session.add(row)
            await session.commit()
    return blogger_id


async def _fetch_blogger(session, blogger_id: int) -> Blogger:
    result = await session.execute(select(Blogger).where(Blogger.id == blogger_id))
    return result.scalar_one()


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


# --- Task 1: encryption ---------------------------------------------------


def test_encrypt_decrypt_round_trip():
    token = "123456789:AAExampleFakeTokenValueForTesting"
    encrypted = blogger_bot_service.encrypt_token(token)
    assert isinstance(encrypted, bytes)
    assert encrypted != token.encode()
    assert blogger_bot_service.decrypt_token(encrypted) == token


def test_decrypt_foreign_bytes_raises_corrupt_token_error():
    with pytest.raises(blogger_bot_service.CorruptTokenError):
        blogger_bot_service.decrypt_token(b"not-a-real-fernet-token")


# --- Task 1: create_or_replace_blogger_bot / lookups / mark_token_revoked -


@pytest.mark.asyncio
async def test_create_or_replace_blogger_bot_creates_one_row():
    blogger_id = await _seed_blogger(telegram_user_id=910000001)
    async with async_session_maker() as session:
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:first-token", "first_bot"
        )
        await session.commit()
        assert row.blogger_id == blogger_id
        assert row.status == "pending"
        assert row.bot_username == "first_bot"

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_create_or_replace_blogger_bot_replaces_existing_row():
    blogger_id = await _seed_blogger(telegram_user_id=910000002)
    async with async_session_maker() as session:
        first = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:first-token", "first_bot"
        )
        await session.commit()
        first_secret = first.webhook_secret

    async with async_session_maker() as session:
        second = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "222:second-token", "second_bot"
        )
        await session.commit()
        assert second.webhook_secret != first_secret
        assert second.bot_username == "second_bot"

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].bot_username == "second_bot"


@pytest.mark.asyncio
async def test_get_by_webhook_secret_hit_and_miss():
    blogger_id = await _seed_blogger(telegram_user_id=910000003)
    async with async_session_maker() as session:
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:some-token", "some_bot"
        )
        await session.commit()
        secret = row.webhook_secret

    async with async_session_maker() as session:
        hit = await blogger_bot_service.get_by_webhook_secret(session, secret)
        assert hit is not None
        assert hit.blogger_id == blogger_id

        miss = await blogger_bot_service.get_by_webhook_secret(session, "no-such-secret")
        assert miss is None


@pytest.mark.asyncio
async def test_mark_token_revoked_flips_status_and_notifies(monkeypatch):
    blogger_id = await _seed_blogger(telegram_user_id=910000004)
    async with async_session_maker() as session:
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:some-token", "some_bot"
        )
        await session.commit()

    mock_send = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock_send)

    await blogger_bot_service.mark_token_revoked(blogger_id)

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        row = result.scalar_one()
        assert row.status == "revoked"

    mock_send.assert_awaited_once()
    # D-08: never interpolate a secret/token into the notification text.
    call_args = mock_send.call_args
    notification_text = call_args.args[1] if len(call_args.args) > 1 else call_args.kwargs.get("text", "")
    assert "111:some-token" not in notification_text


# --- Task 2: cached Bot resolver, 401-detection middleware ----------------


@pytest.mark.asyncio
async def test_get_blogger_bot_returns_cached_identical_instance():
    blogger_id = await _seed_blogger(telegram_user_id=910000005)
    async with async_session_maker() as session:
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:cache-token", "cache_bot"
        )
        await session.commit()

    async with async_session_maker() as session:
        first = await blogger_bot_service.get_blogger_bot(session, blogger_id)
        second = await blogger_bot_service.get_blogger_bot(session, blogger_id)
    assert first is second

    await blogger_bot_service.close_all_blogger_bots()


@pytest.mark.asyncio
async def test_get_blogger_bot_raises_for_missing_row():
    blogger_id = await _seed_blogger(telegram_user_id=910000006)
    async with async_session_maker() as session:
        with pytest.raises(Exception):
            await blogger_bot_service.get_blogger_bot(session, blogger_id)


@pytest.mark.asyncio
async def test_revocation_middleware_marks_token_revoked_and_reraises(monkeypatch):
    blogger_id = await _seed_blogger(telegram_user_id=910000007)
    async with async_session_maker() as session:
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:revoke-token", "revoke_bot"
        )
        await session.commit()

    async with async_session_maker() as session:
        bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger_id)

    mock_send = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock_send)

    async def _raise_unauthorized(*_args, **_kwargs):
        raise TelegramUnauthorizedError(method=None, message="Unauthorized")

    # Patch the session's actual outbound call (the middleware wraps THIS,
    # not the high-level get_me() method) so the attached
    # _revocation_detecting_middleware genuinely intercepts the 401.
    monkeypatch.setattr(bot_instance.session, "make_request", _raise_unauthorized)

    with pytest.raises(TelegramUnauthorizedError):
        await bot_instance.get_me()

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger_id)
        )
        row = result.scalar_one()
        assert row.status == "revoked"

    await blogger_bot_service.close_all_blogger_bots()


@pytest.mark.asyncio
async def test_register_webhook_sets_secret_in_path_and_menu_button(monkeypatch):
    # Mirrors test_start_command.py's per-test monkeypatch of
    # settings.public_base_url -- not set globally in conftest.py since some
    # tests need it None, others a real value.
    monkeypatch.setattr(blogger_bot_service.settings, "public_base_url", "https://example.com")
    blogger_id = await _seed_blogger(telegram_user_id=910000008)
    async with async_session_maker() as session:
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:webhook-token", "webhook_bot"
        )
        await session.commit()
        webhook_secret = row.webhook_secret

    async with async_session_maker() as session:
        bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger_id)

    mock_set_webhook = AsyncMock(return_value=True)
    mock_set_menu_button = AsyncMock(return_value=True)
    monkeypatch.setattr(bot_instance, "set_webhook", mock_set_webhook)
    monkeypatch.setattr(bot_instance, "set_chat_menu_button", mock_set_menu_button)

    await blogger_bot_service.register_webhook(bot_instance, webhook_secret)

    mock_set_webhook.assert_awaited_once()
    call_kwargs = mock_set_webhook.call_args.kwargs
    assert webhook_secret in call_kwargs["url"]
    assert call_kwargs["allowed_updates"] == blogger_bot_service.ALLOWED_UPDATES
    mock_set_menu_button.assert_awaited_once()
    menu_button = mock_set_menu_button.call_args.kwargs["menu_button"]
    assert (
        menu_button.web_app.url
        == f"https://example.com?{blogger_bot_service.MINI_APP_SOURCE_PARAM}"
    )

    await blogger_bot_service.close_all_blogger_bots()


@pytest.mark.asyncio
async def test_close_all_blogger_bots_empties_cache():
    blogger_id = await _seed_blogger(telegram_user_id=910000009)
    async with async_session_maker() as session:
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, "111:close-token", "close_bot"
        )
        await session.commit()

    async with async_session_maker() as session:
        await blogger_bot_service.get_blogger_bot(session, blogger_id)

    assert len(blogger_bot_service._bot_cache) == 1
    await blogger_bot_service.close_all_blogger_bots()
    assert len(blogger_bot_service._bot_cache) == 0


# --- Task 3: sync_profile_photo (Quick Task 260803-5eg) --------------------


@pytest.mark.asyncio
async def test_sync_profile_photo_calls_set_my_profile_photo_for_active_bot(monkeypatch):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000010, status="active")

    async with async_session_maker() as session:
        bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger_id)

    mock_set_photo = AsyncMock(return_value=True)
    monkeypatch.setattr(bot_instance, "set_my_profile_photo", mock_set_photo)

    photo_bytes = b"CHANNEL-PHOTO-BYTES"
    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_bot_service.sync_profile_photo(session, blogger, photo_bytes)

    mock_set_photo.assert_awaited_once()
    photo_arg = mock_set_photo.call_args.kwargs["photo"]
    assert isinstance(photo_arg, InputProfilePhotoStatic)
    assert isinstance(photo_arg.photo, BufferedInputFile)
    assert photo_arg.photo.data == photo_bytes

    await blogger_bot_service.close_all_blogger_bots()


@pytest.mark.asyncio
async def test_sync_profile_photo_never_calls_get_blogger_bot_when_no_bot_row(monkeypatch):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000011, status=None)
    mock_get_bot = AsyncMock()
    monkeypatch.setattr(blogger_bot_service, "get_blogger_bot", mock_get_bot)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_bot_service.sync_profile_photo(session, blogger, b"PHOTO")

    mock_get_bot.assert_not_awaited()


@pytest.mark.asyncio
async def test_sync_profile_photo_never_calls_get_blogger_bot_when_pending(monkeypatch):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000012, status="pending")
    mock_get_bot = AsyncMock()
    monkeypatch.setattr(blogger_bot_service, "get_blogger_bot", mock_get_bot)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_bot_service.sync_profile_photo(session, blogger, b"PHOTO")

    mock_get_bot.assert_not_awaited()


@pytest.mark.asyncio
async def test_sync_profile_photo_never_calls_get_blogger_bot_when_revoked(monkeypatch):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000013, status="revoked")
    mock_get_bot = AsyncMock()
    monkeypatch.setattr(blogger_bot_service, "get_blogger_bot", mock_get_bot)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_bot_service.sync_profile_photo(session, blogger, b"PHOTO")

    mock_get_bot.assert_not_awaited()


@pytest.mark.asyncio
async def test_sync_profile_photo_never_calls_get_blogger_bot_when_photo_bytes_empty(
    monkeypatch,
):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000014, status="active")
    mock_get_bot = AsyncMock()
    monkeypatch.setattr(blogger_bot_service, "get_blogger_bot", mock_get_bot)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_bot_service.sync_profile_photo(session, blogger, b"")
        await blogger_bot_service.sync_profile_photo(session, blogger, None)

    mock_get_bot.assert_not_awaited()


@pytest.mark.asyncio
async def test_sync_profile_photo_swallows_telegram_api_error(monkeypatch):
    blogger_id = await _seed_blogger_with_bot(telegram_user_id=910000015, status="active")

    async with async_session_maker() as session:
        bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger_id)

    async def _raise(*_args, **_kwargs):
        raise TelegramAPIError(method=None, message="boom")

    monkeypatch.setattr(bot_instance, "set_my_profile_photo", _raise)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        # Must return normally -- never propagate.
        await blogger_bot_service.sync_profile_photo(session, blogger, b"PHOTO")

    await blogger_bot_service.close_all_blogger_bots()


# --- Task 3: blogger_service.refresh_channel_cache invoking sync_profile_photo


@pytest.mark.asyncio
async def test_refresh_channel_cache_invokes_sync_when_photo_changed(monkeypatch):
    """Quick Task 260803-5eg: blogger_service.refresh_channel_cache calls
    blogger_bot_service.sync_profile_photo when big_file_unique_id differs
    from the stored value (an actual photo change)."""
    import types

    blogger_id = await _seed_blogger(telegram_user_id=910000016)
    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        blogger.channel_chat_id = -1009990001
        blogger.channel_title = "Старое имя"
        blogger.channel_photo = b"OLDBYTES"
        blogger.channel_photo_content_type = "image/jpeg"
        blogger.channel_photo_file_unique_id = "UID_OLD"
        session.add(blogger)
        await session.commit()

    fake_bot = types.SimpleNamespace(
        get_chat=AsyncMock(
            return_value=types.SimpleNamespace(
                title="Новое имя",
                photo=types.SimpleNamespace(big_file_id="NEWBIGID", big_file_unique_id="UID_NEW"),
            )
        ),
        get_file=AsyncMock(return_value=types.SimpleNamespace(file_path="new/path.jpg")),
        download_file=AsyncMock(return_value=types.SimpleNamespace(read=lambda: b"NEWBYTES")),
    )
    mock_sync = AsyncMock(return_value=None)
    monkeypatch.setattr(blogger_service.blogger_bot_service, "sync_profile_photo", mock_sync)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_service.refresh_channel_cache(
            session, fake_bot, blogger, blogger.channel_chat_id
        )

    mock_sync.assert_awaited_once()
    assert mock_sync.call_args.args[2] == b"NEWBYTES"


@pytest.mark.asyncio
async def test_refresh_channel_cache_skips_sync_when_unique_id_unchanged(monkeypatch):
    """Quick Task 260803-5eg: sync_profile_photo is NOT invoked when
    big_file_unique_id matches the stored value (no actual photo change)."""
    import types

    blogger_id = await _seed_blogger(telegram_user_id=910000017)
    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        blogger.channel_chat_id = -1009990002
        blogger.channel_title = "Старое имя"
        blogger.channel_photo = b"SAMEBYTES"
        blogger.channel_photo_content_type = "image/jpeg"
        blogger.channel_photo_file_unique_id = "UID_SAME"
        session.add(blogger)
        await session.commit()

    fake_bot = types.SimpleNamespace(
        get_chat=AsyncMock(
            return_value=types.SimpleNamespace(
                title="Новое имя",
                photo=types.SimpleNamespace(big_file_id="BIGID", big_file_unique_id="UID_SAME"),
            )
        ),
        get_file=AsyncMock(),
        download_file=AsyncMock(),
    )
    mock_sync = AsyncMock(return_value=None)
    monkeypatch.setattr(blogger_service.blogger_bot_service, "sync_profile_photo", mock_sync)

    async with async_session_maker() as session:
        blogger = await _fetch_blogger(session, blogger_id)
        await blogger_service.refresh_channel_cache(
            session, fake_bot, blogger, blogger.channel_chat_id
        )

    mock_sync.assert_not_awaited()
