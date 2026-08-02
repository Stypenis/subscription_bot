"""Tests for bot-aware page_url resolution (Phase 5 gap closure, Plan 08,
D-02/D-10).

Covers Task 1's `resolve_page_bot_username` (unit-level, all three
bot-adoption states) and both page_url construction sites that must use it:
`blogger_service.get_settings` (via GET /api/blogger/settings) and
`blogger_service.publish`'s returned page_url.

RED step: `app.services.blogger_bot.get_active_row` and
`app.services.blogger_service.resolve_page_bot_username` do not exist yet --
every test below is expected to fail with an AttributeError until Task 1's
implementation lands.
"""
import pytest

from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service


async def _seed_blogger(*, telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        return blogger.id


async def _seed_blogger_bot(
    *, telegram_user_id: int, bot_username: str | None, status: str
) -> int:
    """Seeds a blogger + a BloggerBot row in the given status, returning the
    blogger_id. bot_username may be None to exercise the "active row but no
    username" fallback case."""
    blogger_id = await _seed_blogger(telegram_user_id=telegram_user_id)
    async with async_session_maker() as session:
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, f"{telegram_user_id}:token", bot_username
        )
        row.status = status
        await session.commit()
    return blogger_id


# --- Task 1 unit coverage: get_active_row + resolve_page_bot_username ------


@pytest.mark.asyncio
async def test_get_active_row_returns_row_only_when_active():
    active_blogger_id = await _seed_blogger_bot(
        telegram_user_id=940000001, bot_username="active_bot", status="active"
    )
    pending_blogger_id = await _seed_blogger_bot(
        telegram_user_id=940000002, bot_username="pending_bot", status="pending"
    )
    revoked_blogger_id = await _seed_blogger_bot(
        telegram_user_id=940000003, bot_username="revoked_bot", status="revoked"
    )
    no_bot_blogger_id = await _seed_blogger(telegram_user_id=940000004)

    async with async_session_maker() as session:
        active_row = await blogger_bot_service.get_active_row(session, active_blogger_id)
        pending_row = await blogger_bot_service.get_active_row(session, pending_blogger_id)
        revoked_row = await blogger_bot_service.get_active_row(session, revoked_blogger_id)
        no_bot_row = await blogger_bot_service.get_active_row(session, no_bot_blogger_id)

    assert active_row is not None
    assert active_row.bot_username == "active_bot"
    assert pending_row is None
    assert revoked_row is None
    assert no_bot_row is None


@pytest.mark.asyncio
async def test_resolve_page_bot_username_returns_own_bot_when_active():
    blogger_id = await _seed_blogger_bot(
        telegram_user_id=940000011, bot_username="own_active_bot", status="active"
    )
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 940000011)
        assert blogger.id == blogger_id
        username = await blogger_service.resolve_page_bot_username(session, blogger)

    assert username == "own_active_bot"


@pytest.mark.asyncio
async def test_resolve_page_bot_username_falls_back_when_no_bot_row():
    from app.config import settings as app_settings

    blogger_id = await _seed_blogger(telegram_user_id=940000012)
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 940000012)
        assert blogger.id == blogger_id
        username = await blogger_service.resolve_page_bot_username(session, blogger)

    assert username == app_settings.bot_username


@pytest.mark.asyncio
async def test_resolve_page_bot_username_falls_back_when_revoked():
    from app.config import settings as app_settings

    await _seed_blogger_bot(
        telegram_user_id=940000013, bot_username="revoked_bot", status="revoked"
    )
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 940000013)
        username = await blogger_service.resolve_page_bot_username(session, blogger)

    assert username == app_settings.bot_username


@pytest.mark.asyncio
async def test_resolve_page_bot_username_falls_back_when_pending():
    from app.config import settings as app_settings

    await _seed_blogger_bot(
        telegram_user_id=940000014, bot_username="pending_bot", status="pending"
    )
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 940000014)
        username = await blogger_service.resolve_page_bot_username(session, blogger)

    assert username == app_settings.bot_username


@pytest.mark.asyncio
async def test_resolve_page_bot_username_falls_back_when_active_row_username_none():
    """An active BloggerBot row whose bot_username is None cannot build a
    valid t.me link -- falls back to the platform bot rather than
    interpolating None into the URL."""
    from app.config import settings as app_settings

    await _seed_blogger_bot(
        telegram_user_id=940000015, bot_username=None, status="active"
    )
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 940000015)
        username = await blogger_service.resolve_page_bot_username(session, blogger)

    assert username == app_settings.bot_username


# --- get_settings() page_url site (via GET /api/blogger/settings) ---------


@pytest.mark.asyncio
async def test_get_settings_page_url_uses_own_bot_when_active(client, valid_init_data):
    user_id = 940000021
    chat_id = -1005560021
    init_data = valid_init_data(user_id=user_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, user_id)
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger.id, f"{user_id}:token", "my_own_bot"
        )
        row.status = "active"
        await session.commit()

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert settings_response.json()["page_url"] == f"https://t.me/my_own_bot?startapp={slug}"


@pytest.mark.asyncio
async def test_get_settings_page_url_uses_platform_bot_when_no_bot(client, valid_init_data):
    user_id = 940000022
    chat_id = -1005560022
    init_data = valid_init_data(user_id=user_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert (
        settings_response.json()["page_url"]
        == f"https://t.me/test_subscription_bot?startapp={slug}"
    )


@pytest.mark.asyncio
async def test_get_settings_page_url_is_none_when_slug_is_none(client, valid_init_data):
    user_id = 940000023
    init_data = valid_init_data(user_id=user_id)

    # Establish the blogger row without publishing (no slug yet).
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert settings_response.json()["page_url"] is None


# --- publish() returned page_url site --------------------------------------


@pytest.mark.asyncio
async def test_publish_returned_page_url_uses_own_bot_when_active(client, valid_init_data):
    user_id = 940000031
    chat_id = -1005560031
    init_data = valid_init_data(user_id=user_id)

    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, user_id)
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger.id, f"{user_id}:token", "publish_own_bot"
        )
        row.status = "active"
        await session.commit()

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert publish_response.status_code == 200
    body = publish_response.json()
    assert body["page_url"] == f"https://t.me/publish_own_bot?startapp={body['slug']}"


@pytest.mark.asyncio
async def test_publish_returned_page_url_uses_platform_bot_when_no_bot(
    client, valid_init_data
):
    """Regression guard for D-07: an ordinary (no BloggerBot row) blogger's
    publish() return is byte-for-byte unchanged -- matches
    tests/test_publish.py's existing platform-bot assertion."""
    user_id = 940000032
    chat_id = -1005560032
    init_data = valid_init_data(user_id=user_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert publish_response.status_code == 200
    body = publish_response.json()
    assert body["page_url"] == f"https://t.me/test_subscription_bot?startapp={body['slug']}"
