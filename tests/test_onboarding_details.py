"""Tests for onboarding details persistence + channel preview (ONBD-02/03/05).

Covers: price default (500) when unset, about/price input validation, the
channel-preview endpoint proxying Telegram's channel name/photo without ever
leaking a token-bearing Telegram file URL to the client (Pitfall 3), and the
photo-caching-once behavior (fetch on first preview, reuse on the second).

Mocks aiogram Bot API calls (get_chat, get_file, download_file) rather than
hitting real Telegram, matching tests/test_channel_discovery.py's convention.
"""
import io

import pytest
from aiogram.types import Chat, ChatPhoto, File
from sqlalchemy import select

from app.db.models import Blogger
from app.db.session import async_session_maker


def _install_mock_get_chat(monkeypatch, *, title: str, chat_id: int, with_photo: bool = True):
    """Mock bot.get_chat / get_file / download_file for a channel preview fetch."""
    from unittest.mock import AsyncMock

    import app.api.blogger as blogger_api
    from app.bot.bot import bot as bot_instance

    photo = (
        ChatPhoto(
            small_file_id="small-file-id",
            small_file_unique_id="small-unique",
            big_file_id="big-file-id",
            big_file_unique_id="big-unique",
        )
        if with_photo
        else None
    )
    chat = Chat(id=chat_id, type="channel", title=title, photo=photo)
    get_chat_mock = AsyncMock(return_value=chat)
    monkeypatch.setattr(bot_instance, "get_chat", get_chat_mock)

    get_file_mock = AsyncMock(
        return_value=File(file_id="big-file-id", file_unique_id="big-unique", file_path="photos/file.jpg")
    )
    monkeypatch.setattr(bot_instance, "get_file", get_file_mock)

    download_file_mock = AsyncMock(return_value=io.BytesIO(b"fake-jpeg-bytes"))
    monkeypatch.setattr(bot_instance, "download_file", download_file_mock)

    # Quick task 260803-ng7: channel_preview now resolves the blogger's OWN
    # bot via blogger_bot_service.get_blogger_bot rather than the platform
    # bot singleton -- repoint that resolution at the already-mocked
    # platform bot instance so this helper's get_chat/get_file/download_file
    # mocks stay the ones actually exercised (pattern established at
    # tests/test_dashboard.py:77).
    monkeypatch.setattr(
        blogger_api.blogger_bot_service, "get_blogger_bot", AsyncMock(return_value=bot_instance)
    )

    return get_chat_mock, get_file_mock, download_file_mock


@pytest.mark.asyncio
async def test_price_defaults_to_500_when_unset(client, valid_init_data):
    """Test A: POST onboarding-details with about only stores price == 500."""
    init_data = valid_init_data(user_id=111000111)

    response = await client.post(
        "/api/blogger/onboarding-details",
        headers={"X-Telegram-Init-Data": init_data},
        json={"about": "Фитнес-тренер, помогаю похудеть без диет."},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["about"] == "Фитнес-тренер, помогаю похудеть без диет."
    assert body["price"] == 500


@pytest.mark.asyncio
async def test_about_over_limit_and_non_positive_price_are_rejected(client, valid_init_data):
    """Test B: about over 300 chars -> 422; price <= 0 -> 422."""
    init_data = valid_init_data(user_id=111000222)

    too_long_about = "a" * 301
    response = await client.post(
        "/api/blogger/onboarding-details",
        headers={"X-Telegram-Init-Data": init_data},
        json={"about": too_long_about},
    )
    assert response.status_code == 422

    response = await client.post(
        "/api/blogger/onboarding-details",
        headers={"X-Telegram-Init-Data": init_data},
        json={"price": 0},
    )
    assert response.status_code == 422

    response = await client.post(
        "/api/blogger/onboarding-details",
        headers={"X-Telegram-Init-Data": init_data},
        json={"price": -10},
    )
    assert response.status_code == 422


async def _seed_membership(user_id: int, chat_id: int, *, title: str = "Channel") -> None:
    """Record chat_id as a channel this user administers (BotChannelMembership),
    so channel-preview's ownership check (T-02-03) accepts the request."""
    from app.db.session import async_session_maker
    from app.services import channel_service

    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=chat_id,
            title=title,
            added_by_user_id=user_id,
            status="administrator",
        )


@pytest.mark.asyncio
async def test_channel_preview_rejects_chat_id_caller_does_not_administer(
    client, valid_init_data, monkeypatch
):
    """Security regression: without a BotChannelMembership row for this
    (user, chat_id) pair, channel-preview must reject with 403 — an
    authenticated user must not be able to preview/cache an arbitrary
    channel's name/photo just by guessing a chat_id (T-02-03)."""
    init_data = valid_init_data(user_id=111000999)
    chat_id = -1009876543299

    get_chat_mock, _, _ = _install_mock_get_chat(monkeypatch, title="Someone Else's Channel", chat_id=chat_id)

    response = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id},
        headers={"X-Telegram-Init-Data": init_data},
    )

    assert response.status_code == 403
    get_chat_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_channel_preview_returns_title_and_token_safe_photo_url(
    client, valid_init_data, monkeypatch
):
    """Test C: channel-preview returns title + app-controlled photo URL, never
    a raw Telegram file-download URL (which embeds the bot token)."""
    init_data = valid_init_data(user_id=111000333)
    chat_id = -1009876543210
    await _seed_membership(111000333, chat_id)

    _install_mock_get_chat(monkeypatch, title="My Fitness Channel", chat_id=chat_id)

    response = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id},
        headers={"X-Telegram-Init-Data": init_data},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "My Fitness Channel"
    assert body["photo_url"] == f"/media/channel/{chat_id}"

    # Pitfall 3: the raw Telegram file host/path must never appear in the response.
    raw_text = response.text
    assert "api.telegram.org/file" not in raw_text
    assert "bot123456" not in raw_text  # bot-token-bearing path segment


@pytest.mark.asyncio
async def test_channel_preview_fetches_and_caches_photo_only_once(
    client, valid_init_data, monkeypatch
):
    """Test D: get_chat/get_file/download_file are called exactly once across
    two preview requests for the same chat_id — bytes are cached, not
    re-downloaded."""
    init_data = valid_init_data(user_id=111000444)
    chat_id = -1009876543211
    await _seed_membership(111000444, chat_id)

    get_chat_mock, get_file_mock, download_file_mock = _install_mock_get_chat(
        monkeypatch, title="Second Channel", chat_id=chat_id
    )

    first = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert first.status_code == 200

    second = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert second.status_code == 200
    assert second.json() == first.json()

    assert get_chat_mock.await_count == 1
    assert get_file_mock.await_count == 1
    assert download_file_mock.await_count == 1


async def _seed_blogger_with_channel_and_compliance(
    user_id: int,
    *,
    channel_chat_id: int | None,
    channel_title: str | None = "Existing Channel",
    inn: str | None = "123456789012",
    self_employed_attested: bool | None = True,
    payment_link: str | None = "https://example.com/pay",
) -> None:
    """Direct-seed a Blogger row with a pre-existing linked channel plus
    compliance/payment fields (COMP-01/D-06), mirroring
    tests/test_settings_and_gate.py:196-209's _seed_channel_chat_id
    direct-seed pattern (fetch_and_cache_channel, not publish(), owns
    channel_chat_id/channel_title, so tests must seed it directly)."""
    from app.db.models import Blogger
    from app.db.session import async_session_maker
    from app.services import blogger_service

    async with async_session_maker() as session:
        await blogger_service.get_or_create_blogger(session, user_id)

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == user_id)
        )
        blogger = result.scalar_one()
        blogger.channel_chat_id = channel_chat_id
        blogger.channel_title = channel_title
        blogger.inn = inn
        blogger.self_employed_attested = self_employed_attested
        blogger.payment_link = payment_link
        session.add(blogger)
        await session.commit()


@pytest.mark.asyncio
async def test_reselecting_same_channel_preserves_compliance_data(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260721-kl9: regression guard — re-selecting the SAME
    already-linked chat_id must NOT reset inn/self_employed_attested/
    payment_link. The same-channel cache-hit early-return short-circuits
    before the new genuine-switch reset, so re-configuring the same channel
    keeps old compliance data exactly as before this fix."""
    user_id = 111000501
    chat_id_a = -1009876500001
    init_data = valid_init_data(user_id=user_id)

    await _seed_blogger_with_channel_and_compliance(
        user_id, channel_chat_id=chat_id_a
    )
    await _seed_membership(user_id, chat_id_a)
    # Quick task 260803-ng7: channel_preview resolves the blogger's OWN bot
    # unconditionally before calling fetch_and_cache_channel, even though
    # this test's same-chat_id cache-hit never actually reaches Telegram --
    # the resolution itself must still succeed, so install the same
    # get_blogger_bot mock the helper sets up (get_chat/get_file/
    # download_file stay unused here, matching the cache-hit early return).
    _install_mock_get_chat(monkeypatch, title="Existing Channel", chat_id=chat_id_a)

    response = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id_a},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == user_id)
        )
        blogger = result.scalar_one()
        assert blogger.inn == "123456789012"
        assert blogger.self_employed_attested is True
        assert blogger.payment_link == "https://example.com/pay"


@pytest.mark.asyncio
async def test_selecting_different_channel_resets_compliance_data(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260721-kl9: the core fix — selecting a genuinely DIFFERENT
    chat_id than the currently-linked one must reset inn to None,
    self_employed_attested to False, and payment_link to None, so the OLD
    channel's payment setup never silently carries over to the NEW
    channel (COMP-01/D-06)."""
    user_id = 111000502
    chat_id_a = -1009876500002
    chat_id_b = -1009876500003
    init_data = valid_init_data(user_id=user_id)

    await _seed_blogger_with_channel_and_compliance(
        user_id, channel_chat_id=chat_id_a
    )
    await _seed_membership(user_id, chat_id_b, title="New Channel")

    _install_mock_get_chat(monkeypatch, title="New Channel", chat_id=chat_id_b)

    response = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id_b},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == user_id)
        )
        blogger = result.scalar_one()
        assert blogger.channel_chat_id == chat_id_b
        assert blogger.inn is None
        assert blogger.self_employed_attested is False
        assert blogger.payment_link is None


@pytest.mark.asyncio
async def test_first_time_channel_selection_resets_nothing(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260721-kl9: first-time-ever channel selection
    (channel_chat_id is None beforehand) must behave exactly as before this
    fix — there is nothing to reset, so the guard's `channel_chat_id is not
    None` check stays False and compliance fields remain their untouched
    defaults."""
    user_id = 111000503
    chat_id_c = -1009876500004
    init_data = valid_init_data(user_id=user_id)

    await _seed_membership(user_id, chat_id_c, title="First Channel")

    _install_mock_get_chat(monkeypatch, title="First Channel", chat_id=chat_id_c)

    response = await client.get(
        "/api/blogger/channel-preview",
        params={"chat_id": chat_id_c},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == user_id)
        )
        blogger = result.scalar_one()
        assert blogger.channel_chat_id == chat_id_c
        assert blogger.inn is None
        assert blogger.self_employed_attested is None
        assert blogger.payment_link is None
