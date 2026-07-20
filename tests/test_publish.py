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
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramAPIError
from sqlalchemy import select

from app.db.session import async_session_maker


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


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
    """Test D: a non-empty payment link is stored with no format
    validation beyond save-time scheme normalization (D-07, 02-06 gap
    closure); an ИНН that's present but not 10/12 digits is flagged by the
    zero-dependency format-only check (D-01, no external call), and still
    never blocks publish (D-09)."""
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
        # No http(s):// scheme was present, so normalize_payment_link
        # prepends https:// (02-06 gap closure) — otherwise stored as-is,
        # no other reformatting.
        assert blogger.payment_link == f"https://{raw_link}"
        assert blogger.inn == "123"  # stored as-is despite failing the format check
        assert blogger.self_employed_attested is True

    from app.services.blogger_service import validate_inn

    assert validate_inn("123") is False  # too short — flagged
    assert validate_inn("1234567890") is True  # 10 digits — valid
    assert validate_inn("123456789012") is True  # 12 digits — valid
    assert validate_inn("") is True  # empty — nothing to flag (optional field)
    assert validate_inn(None) is True


@pytest.mark.asyncio
async def test_payment_link_scheme_normalized_at_save_time(client, valid_init_data):
    """02-06 gap closure (02-UAT.md test 1, severity major): a payment_link
    saved without an http(s):// scheme is stored with https:// prepended,
    so tapping it opens the blogger's external link, never the Mini App's
    own origin/404. An already-schemed link passes through unchanged."""
    init_data = valid_init_data(user_id=222000777)
    chat_id = -1005550007

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "payment_link": "pay.me/blogger"},
    )
    assert response.status_code == 200

    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 222000777)
        )
        blogger = result.scalar_one()
        assert blogger.payment_link == "https://pay.me/blogger"

    # An already-schemed link is unchanged.
    init_data_2 = valid_init_data(user_id=222000888)
    chat_id_2 = -1005550008
    response_2 = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data_2},
        json={"chat_id": chat_id_2, "payment_link": "https://pay.me/already-schemed"},
    )
    assert response_2.status_code == 200

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == 222000888)
        )
        blogger_2 = result.scalar_one()
        assert blogger_2.payment_link == "https://pay.me/already-schemed"


def test_normalize_payment_link_unit_cases():
    """Unit coverage for normalize_payment_link's edge cases directly
    (None/empty/whitespace handling, trimming, scheme detection) alongside
    the end-to-end publish() assertions above."""
    from app.services.blogger_service import normalize_payment_link

    assert normalize_payment_link(None) is None
    assert normalize_payment_link("") is None
    assert normalize_payment_link("   ") is None
    assert normalize_payment_link("https://pay.me/x") == "https://pay.me/x"
    assert normalize_payment_link("http://pay.me/x") == "http://pay.me/x"
    assert normalize_payment_link("pay.me/blogger") == "https://pay.me/blogger"
    assert normalize_payment_link("  pay.me/blogger  ") == "https://pay.me/blogger"
    assert normalize_payment_link("https://") is None
    assert normalize_payment_link("http://") is None
    assert normalize_payment_link("HTTPS://") is None
    assert normalize_payment_link("https://   ") is None
    assert normalize_payment_link("https:// ") is None


def test_can_accept_payments_stays_false_when_payment_link_was_bare_scheme():
    """New (quick-260720-pln): a bare-scheme payment_link input (e.g.
    "https://" with nothing after it) normalizes to None at save time (see
    test_normalize_payment_link_unit_cases above) -- confirm that a blogger
    whose payment_link ended up None this way still fails
    can_accept_payments(), even with ИНН + attestation otherwise complete.
    Mirrors test_settings_and_gate.py's
    test_payment_gate_is_false_until_self_attestation_complete_then_true
    unit-test style (direct Blogger construction, no DB/HTTP round-trip)."""
    from app.db.models import Blogger
    from app.services.blogger_service import can_accept_payments, normalize_payment_link

    blogger = Blogger(
        telegram_user_id=1,
        inn="1234567890",
        self_employed_attested=True,
        payment_link=normalize_payment_link("https://"),
    )
    assert blogger.payment_link is None
    assert can_accept_payments(blogger) is False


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


@pytest.mark.asyncio
async def test_publish_with_incomplete_compliance_sends_warning_dm(
    client, valid_init_data, monkeypatch
):
    """New (quick-260715-lmk): a publish where compliance (ИНН + attestation)
    is still incomplete sends exactly one bot DM to the publishing blogger,
    warning that subscribers cannot pay yet."""
    mock = _mock_send_message(monkeypatch)
    user_id = 222000999
    init_data = valid_init_data(user_id=user_id)
    chat_id = -1005550009

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "inn": "", "attested": False, "payment_link": ""},
    )

    assert response.status_code == 200
    assert mock.await_count == 1
    call = mock.call_args
    assert call.args[0] == user_id
    assert "самозанят" in call.args[1] or "ИНН" in call.args[1]


@pytest.mark.asyncio
async def test_publish_with_complete_compliance_sends_no_dm(
    client, valid_init_data, monkeypatch
):
    """New (quick-260715-lmk); updated (quick-260717-0jf): a publish where
    compliance is already complete (valid ИНН + attested True + a payment
    link) sends NO warning DM. ИНН + attestation alone, with no payment
    link, is no longer "complete" -- see
    test_publish_with_missing_payment_link_sends_warning_dm."""
    mock = _mock_send_message(monkeypatch)
    init_data = valid_init_data(user_id=222001000)
    chat_id = -1005550010

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={
            "chat_id": chat_id,
            "inn": "1234567890",
            "attested": True,
            "payment_link": "https://example.com/pay",
        },
    )

    assert response.status_code == 200
    assert mock.await_count == 0


@pytest.mark.asyncio
async def test_publish_with_missing_payment_link_sends_warning_dm(
    client, valid_init_data, monkeypatch
):
    """New (quick-260717-0jf): a publish where ИНН + attestation are
    complete but payment_link is empty still sends the warning DM, since
    can_accept_payments() now requires all three fields (COMP-01/D-03)."""
    mock = _mock_send_message(monkeypatch)
    init_data = valid_init_data(user_id=222001001)
    chat_id = -1005550011

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={
            "chat_id": chat_id,
            "inn": "1234567890",
            "attested": True,
            "payment_link": "",
        },
    )

    assert response.status_code == 200
    assert mock.await_count == 1
    call = mock.call_args
    assert call.args[0] == 222001001
    assert "ссылк" in call.args[1]


@pytest.mark.asyncio
async def test_publish_dm_send_failure_is_swallowed_and_still_returns_200(
    client, valid_init_data, monkeypatch
):
    """New (quick-260715-lmk): a DM send failure (TelegramAPIError) never
    turns a successful, already-committed publish into an HTTP error."""
    mock = AsyncMock(side_effect=TelegramAPIError(method=None, message="boom"))
    monkeypatch.setattr(_bot(), "send_message", mock)
    init_data = valid_init_data(user_id=222001001)
    chat_id = -1005550011

    response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": chat_id, "inn": "", "attested": False, "payment_link": ""},
    )

    assert response.status_code == 200
    assert mock.await_count == 1
