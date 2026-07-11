"""Tests for publish (ONBD-04 deep link, COMP-01 capture) — Plan 03.

Covers: non-blocking publish with empty compliance fields (D-02/D-09), the
secrets.token_urlsafe-shaped deep link that stays stable across a republish,
DB-level channel-claim uniqueness (Pitfall 2), and the zero-dependency,
format-only ИНН check (D-01) alongside verbatim payment-link storage (D-07).

Publish never calls the Telegram Bot API itself (channel name/photo caching
is Plan 02's channel-preview concern) — these tests only need the same
signed-initData pattern as tests/test_channel_discovery.py and
tests/test_onboarding_details.py.
"""
import re

import pytest
from sqlalchemy import select

from app.db.session import async_session_maker


@pytest.mark.asyncio
async def test_publish_with_empty_compliance_fields_succeeds_and_returns_deep_link(
    client, valid_init_data
):
    """Test A: empty ИНН, unchecked checkbox, empty payment link — publish
    still succeeds (200) and returns a t.me/<bot_username>?startapp=<slug>
    URL (D-02/D-09: publishing is never blocked by compliance status)."""
    init_data = valid_init_data(user_id=222000111)
    chat_id = -1005550001

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "inn": "", "attested": False, "payment_link": ""},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["page_url"] == f"https://t.me/test_subscription_bot?startapp={body['slug']}"


@pytest.mark.asyncio
async def test_slug_is_token_urlsafe_shaped_and_stable_across_republish(
    client, valid_init_data
):
    """Test B: the slug matches secrets.token_urlsafe's url-safe alphabet and
    length, and publishing twice for the same blogger returns the same slug
    (no conflicting links silently minted on a second publish)."""
    init_data = valid_init_data(user_id=222000222)
    chat_id = -1005550002

    first = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert first.status_code == 200
    slug = first.json()["slug"]

    # secrets.token_urlsafe(9) alphabet is A-Za-z0-9_- ; unguessable length.
    assert re.fullmatch(r"[A-Za-z0-9_-]{8,16}", slug), slug

    second = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id},
    )
    assert second.status_code == 200
    assert second.json()["slug"] == slug
    assert second.json()["page_url"] == first.json()["page_url"]


@pytest.mark.asyncio
async def test_second_blogger_claiming_same_channel_is_rejected(client, valid_init_data):
    """Test C: after blogger X links channel C, blogger Y attempting to
    publish/claim the same chat_id is rejected with a clear "already claimed"
    error (Pitfall 2, DB-level uniqueness — not just an application check)."""
    chat_id = -1005550003

    blogger_x = valid_init_data(user_id=222000333)
    response_x = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": blogger_x},
        json={"chat_id": chat_id},
    )
    assert response_x.status_code == 200

    blogger_y = valid_init_data(user_id=222000444)
    response_y = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": blogger_y},
        json={"chat_id": chat_id},
    )
    assert response_y.status_code == 409
    assert "уже подключён" in response_y.json()["detail"]

    # Blogger X publishing again for the same channel (their own) must still
    # succeed — the uniqueness guard only rejects a *different* blogger.
    response_x_again = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": blogger_x},
        json={"chat_id": chat_id},
    )
    assert response_x_again.status_code == 200


@pytest.mark.asyncio
async def test_payment_link_stored_verbatim_and_inn_format_checked_without_external_call(
    client, valid_init_data
):
    """Test D: a non-empty payment link is stored verbatim with no format
    validation (D-07); an ИНН that's present but not 10/12 digits is flagged
    by the zero-dependency format-only check (D-01, no external call), and
    still never blocks publish (D-09)."""
    init_data = valid_init_data(user_id=222000555)
    chat_id = -1005550005
    raw_link = "не совсем ссылка, просто текст про оплату"

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "inn": "123", "attested": True, "payment_link": raw_link},
    )

    # Even an invalid-format ИНН never blocks publish (D-01/D-09).
    assert response.status_code == 200

    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 222000555)
        )
        blogger = result.scalar_one()
        assert blogger.payment_link == raw_link  # stored verbatim, no reformatting
        assert blogger.inn == "123"  # stored as-is despite failing the format check
        assert blogger.self_employed_attested is True

    from app.services.blogger_service import validate_inn

    assert validate_inn("123") is False  # too short — flagged
    assert validate_inn("1234567890") is True  # 10 digits — valid
    assert validate_inn("123456789012") is True  # 12 digits — valid
    assert validate_inn("") is True  # empty — nothing to flag (optional field)
    assert validate_inn(None) is True


@pytest.mark.asyncio
async def test_republish_with_blank_compliance_fields_preserves_previously_set_values(
    client, valid_init_data
):
    """Regression (Plan 04 deviation, Rule 1): once compliance data has been
    saved (e.g. later via the Plan 04 settings screen, PATCH
    /api/blogger/compliance), a republish() call with blank ИНН/checkbox/
    payment-link fields must NOT silently erase it. Only a non-empty
    incoming value may overwrite an already-set field; attested is only
    ever raised to True, never forced back to False."""
    init_data = valid_init_data(user_id=222000666)
    chat_id = -1005550006

    first = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={
            "chat_id": chat_id,
            "inn": "1234567890",
            "attested": True,
            "payment_link": "https://example.com/pay",
        },
    )
    assert first.status_code == 200

    second = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "inn": "", "attested": False, "payment_link": ""},
    )
    assert second.status_code == 200

    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 222000666)
        )
        blogger = result.scalar_one()
        assert blogger.inn == "1234567890"
        assert blogger.self_employed_attested is True
        assert blogger.payment_link == "https://example.com/pay"
