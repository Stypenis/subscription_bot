"""End-to-end tests for the channel-discovery skeleton (ONBD-01, D-04, D-05).

Covers: initData auth accept/reject, my_chat_member promotion -> DB -> API list,
and the empty-list case the Mini App renders as add-admin instructions.

Mocks aiogram Bot API calls and signs a real Telegram WebApp initData string
(see conftest.sign_init_data) rather than hitting real Telegram — per
.claude/CLAUDE.md's pytest + pytest-asyncio convention.
"""
from datetime import datetime, timezone

import pytest
from aiogram.types import (
    Chat,
    ChatMemberAdministrator,
    ChatMemberLeft,
    ChatMemberUpdated,
    User,
)
from sqlalchemy import select

from tests.conftest import tamper


@pytest.mark.asyncio
async def test_valid_init_data_returns_200_and_channel_list(client, valid_init_data):
    """Test A: a request with a validly-signed initData header is accepted."""
    init_data = valid_init_data(user_id=111222333)

    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data}
    )

    assert response.status_code == 200
    assert response.json() == []


@pytest.mark.asyncio
async def test_missing_or_tampered_init_data_returns_401_and_never_touches_db(
    client, valid_init_data
):
    """Test B: missing or forged initData is rejected with 401, no DB write happens."""
    response = await client.get("/api/blogger/channels")
    assert response.status_code == 401

    tampered = tamper(valid_init_data(user_id=444555666))
    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": tampered}
    )
    assert response.status_code == 401

    from app.db.models import Blogger
    from app.db.session import async_session_maker

    async with async_session_maker() as session:
        result = await session.execute(select(Blogger))
        assert result.scalars().all() == []


@pytest.mark.asyncio
async def test_stale_init_data_is_rejected(client, valid_init_data):
    """Security regression: initData older than the freshness window must be
    rejected even though its HMAC signature is valid — otherwise a captured/
    leaked initData string would remain usable forever (replay)."""
    from datetime import timedelta

    stale = valid_init_data(
        user_id=555111222, auth_date=datetime.now(timezone.utc) - timedelta(hours=25)
    )

    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": stale}
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_fresh_init_data_within_window_is_accepted(client, valid_init_data):
    """A signed initData well within the freshness window is still accepted
    (guards against an overly aggressive freshness check)."""
    from datetime import timedelta

    fresh = valid_init_data(
        user_id=555111333, auth_date=datetime.now(timezone.utc) - timedelta(hours=1)
    )

    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": fresh}
    )

    assert response.status_code == 200


@pytest.mark.asyncio
async def test_promoted_membership_appears_in_channel_list(client, valid_init_data):
    """Test C: after a my_chat_member promotion event, GET /api/blogger/channels
    (authenticated as the user who added the bot) returns that chat."""
    from app.bot.handlers import bot_promoted

    user_id = 777888999
    chat_id = -1001234567890
    bot_user = User(id=999999999, is_bot=True, first_name="SubscriptionBot")

    event = ChatMemberUpdated(
        chat=Chat(id=chat_id, type="channel", title="My Fitness Channel"),
        from_user=User(id=user_id, is_bot=False, first_name="Blogger"),
        date=datetime.now(timezone.utc),
        old_chat_member=ChatMemberLeft(user=bot_user),
        new_chat_member=ChatMemberAdministrator(
            user=bot_user,
            can_be_edited=False,
            is_anonymous=False,
            can_manage_chat=True,
            can_delete_messages=True,
            can_manage_video_chats=True,
            can_restrict_members=True,
            can_promote_members=False,
            can_change_info=True,
            can_invite_users=True,
            can_post_stories=False,
            can_edit_stories=False,
            can_delete_stories=False,
        ),
    )

    await bot_promoted(event)

    init_data = valid_init_data(user_id=user_id)
    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data}
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body) == 1
    assert body[0]["chat_id"] == chat_id
    assert body[0]["title"] == "My Fitness Channel"
    assert body[0]["status"] == "administrator"


@pytest.mark.asyncio
async def test_no_admin_memberships_returns_empty_list(client, valid_init_data):
    """Test D: a user with no admin memberships gets an empty list
    (the Mini App renders the add-admin instructions for this case, D-05)."""
    init_data = valid_init_data(user_id=222333444)

    response = await client.get(
        "/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data}
    )

    assert response.status_code == 200
    assert response.json() == []
