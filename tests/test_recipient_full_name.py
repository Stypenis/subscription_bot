"""Tests for recipient_full_name threading through service/API (260721-md0).

Mirrors the EXACT existing treatment of inn/payment_link (verbatim storage,
non-blocking, optional) -- these tests confirm the field round-trips through
publish -> get_settings, survives a blank republish (Rule 1, same guard as
inn), is settable/clearable via PATCH /api/blogger/compliance, and is reset
(alongside inn/self_employed_attested/payment_link) on a genuine channel
switch -- the 4th field added to the 260721-kl9 channel-switch reset block.
"""
import pytest
from sqlalchemy import select

from app.db.models import Blogger
from app.db.session import async_session_maker


@pytest.mark.asyncio
async def test_publish_with_recipient_name_stores_it(client, valid_init_data):
    init_data = valid_init_data(user_id=444000111)
    chat_id = -1006660001

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "recipient_full_name": "Артем Арслангович Болдырев"},
    )
    assert response.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 444000111)
        )
        blogger = result.scalar_one()
        assert blogger.recipient_full_name == "Артем Арслангович Болдырев"


@pytest.mark.asyncio
async def test_blank_republish_preserves_previously_set_recipient_name(client, valid_init_data):
    """Rule 1, same guard as inn/payment_link -- a republish with a blank
    recipient_full_name must NOT erase a value already saved (e.g. via the
    Settings screen)."""
    init_data = valid_init_data(user_id=444000222)
    chat_id = -1006660002

    first = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "recipient_full_name": "Михаил Матвеев"},
    )
    assert first.status_code == 200

    second = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "recipient_full_name": ""},
    )
    assert second.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 444000222)
        )
        blogger = result.scalar_one()
        assert blogger.recipient_full_name == "Михаил Матвеев"


@pytest.mark.asyncio
async def test_update_compliance_sets_and_clears_recipient_name(client, valid_init_data):
    init_data = valid_init_data(user_id=444000333)
    chat_id = -1006660003

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert publish_response.status_code == 200

    set_response = await client.patch(
        "/api/blogger/compliance",
        headers={"X-Telegram-Init-Data": init_data},
        json={
            "inn": "1234567890",
            "attested": True,
            "payment_link": "https://example.com/pay",
            "recipient_full_name": "Иван Иванов",
        },
    )
    assert set_response.status_code == 200
    assert set_response.json()["recipient_full_name"] == "Иван Иванов"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 444000333)
        )
        blogger = result.scalar_one()
        assert blogger.recipient_full_name == "Иван Иванов"

    clear_response = await client.patch(
        "/api/blogger/compliance",
        headers={"X-Telegram-Init-Data": init_data},
        json={
            "inn": "1234567890",
            "attested": True,
            "payment_link": "https://example.com/pay",
            "recipient_full_name": "",
        },
    )
    assert clear_response.status_code == 200
    assert clear_response.json()["recipient_full_name"] is None

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 444000333)
        )
        blogger = result.scalar_one()
        assert blogger.recipient_full_name is None


@pytest.mark.asyncio
async def test_get_settings_echoes_recipient_name(client, valid_init_data):
    init_data = valid_init_data(user_id=444000444)
    chat_id = -1006660004

    await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "recipient_full_name": "Петр Петров"},
    )

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert settings_response.json()["recipient_full_name"] == "Петр Петров"


def test_can_accept_payments_never_gates_on_recipient_full_name():
    """The field is optional -- its absence must never block payments."""
    from app.services.blogger_service import can_accept_payments

    blogger = Blogger(
        telegram_user_id=1,
        inn="1234567890",
        self_employed_attested=True,
        payment_link="https://example.com/pay",
        recipient_full_name=None,
    )
    assert can_accept_payments(blogger) is True


@pytest.mark.asyncio
async def test_channel_switch_resets_recipient_full_name(client, valid_init_data, monkeypatch):
    """260721-md0: the 4th compliance field added after 260721-kl9's
    channel-switch reset fix -- a genuine channel switch must reset
    recipient_full_name to None alongside the other 3 fields, or it leaks
    across to the new channel exactly like the pre-260721-kl9 bug."""
    from tests.test_onboarding_details import _install_mock_get_chat, _seed_membership

    user_id = 444000555
    chat_id_a = -1006660005
    chat_id_b = -1006660006
    init_data = valid_init_data(user_id=user_id)

    from app.services import blogger_service

    async with async_session_maker() as session:
        await blogger_service.get_or_create_blogger(session, user_id)

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == user_id)
        )
        blogger = result.scalar_one()
        blogger.channel_chat_id = chat_id_a
        blogger.channel_title = "Old Channel"
        blogger.inn = "1234567890"
        blogger.self_employed_attested = True
        blogger.payment_link = "https://example.com/pay"
        blogger.recipient_full_name = "Старое Имя"
        session.add(blogger)
        await session.commit()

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
        assert blogger.recipient_full_name is None
