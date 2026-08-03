"""Tests for settings/price-change/compliance ownership + the compliance
payment gate (PRICE-01, PRICE-02, COMP-01 enforcement) -- Plan 04.

Covers: a price change updates only Blogger.price and reflects in a
subsequent settings read (Test A); a price change never cascades into an
already-created subscription/payment row, guaranteed by the snapshot data
model (Pattern 4) rather than app-layer discipline (Test B); every
blogger-only mutation/read rejects a request authenticated as a different
Telegram user than the target blogger -- identified via the blogger's own
slug carried in (validated) start_param, per Pitfall 4: start_param/slug
presence alone is never sufficient authorization (Test C); and
can_accept_payments() is a pure server-side function gating COMP-01/D-03,
never a client-supplied flag (Test D).
"""
import pytest
from sqlalchemy import select

from app.db.session import async_session_maker


def _mock_get_blogger_bot(monkeypatch):
    """Quick task 260803-ng7: _live_bot_is_admin / _refresh_channel_cache now
    resolve the blogger's OWN bot via blogger_bot_service.get_blogger_bot
    before making their Telegram call. Repoints that resolution at the
    already-mocked platform bot instance so the is_still_admin/get_chat/
    get_file/download_file mocks installed elsewhere in this file stay the
    ones actually exercised (pattern established at
    tests/test_dashboard.py:77)."""
    from unittest.mock import AsyncMock

    import app.api.blogger as blogger_api
    from app.bot.bot import bot as bot_instance

    monkeypatch.setattr(
        blogger_api.blogger_bot_service, "get_blogger_bot", AsyncMock(return_value=bot_instance)
    )
    return bot_instance


@pytest.mark.asyncio
async def test_price_change_updates_and_settings_reflects_it(client, valid_init_data):
    """Test A (PRICE-01): PATCH price updates Blogger.price; a subsequent
    settings read reflects the new value."""
    init_data = valid_init_data(user_id=333000111)

    # Establish the blogger row first (self-scoped, no start_param -- e.g.
    # the blogger opened the Mini App via the bot's Menu Button).
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.patch(
        "/api/blogger/price",
        headers={"X-Telegram-Init-Data": init_data},
        json={"price": 750},
    )
    assert response.status_code == 200
    assert response.json()["price"] == 750

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert settings_response.json()["price"] == 750


@pytest.mark.asyncio
async def test_price_change_never_cascades_to_existing_subscription_row(
    client, valid_init_data
):
    """Test B (PRICE-02): a seeded subscription row carrying a price_paid
    snapshot is untouched by a later price change (Pattern 4 -- guaranteed
    by the data model, not by app-layer discipline)."""
    from app.db.models import Blogger, Subscription

    telegram_user_id = 333000222
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        blogger = result.scalar_one()
        blogger.price = 500
        session.add(blogger)
        subscription = Subscription(blogger_id=blogger.id, price_paid=500)
        session.add(subscription)
        await session.commit()
        subscription_id = subscription.id

    response = await client.patch(
        "/api/blogger/price",
        headers={"X-Telegram-Init-Data": init_data},
        json={"price": 900},
    )
    assert response.status_code == 200
    assert response.json()["price"] == 900

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        seeded = result.scalar_one()
        assert seeded.price_paid == 500  # untouched by the later price change


@pytest.mark.asyncio
async def test_non_owner_requests_are_rejected_and_mutate_nothing(client, valid_init_data):
    """Test C (V4, Pitfall 4): a request authenticated as a different
    Telegram user than the target blogger -- identified via the blogger's
    own slug carried in start_param, exactly as a shared subscription-page
    link would -- is rejected (403/404) on settings-read, price-change, and
    compliance-update, and mutates nothing."""
    owner_id = 333000333
    owner_init_data = valid_init_data(user_id=owner_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1005550333},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    await client.patch(
        "/api/blogger/price",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"price": 600},
    )

    intruder_id = 333000444
    intruder_init_data = valid_init_data(user_id=intruder_id, start_param=slug)

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert settings_response.status_code in (403, 404)

    price_response = await client.patch(
        "/api/blogger/price",
        headers={"X-Telegram-Init-Data": intruder_init_data},
        json={"price": 1},
    )
    assert price_response.status_code in (403, 404)

    compliance_response = await client.patch(
        "/api/blogger/compliance",
        headers={"X-Telegram-Init-Data": intruder_init_data},
        json={"inn": "1234567890", "attested": True, "payment_link": "https://example.com/pay"},
    )
    assert compliance_response.status_code in (403, 404)

    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == owner_id)
        )
        owner = result.scalar_one()
        assert owner.price == 600  # untouched by the intruder's rejected requests
        assert owner.inn is None
        assert owner.self_employed_attested in (None, False)


def test_payment_gate_is_false_until_self_attestation_complete_then_true():
    """Test D (COMP-01/D-03): can_accept_payments is a pure server-side
    function -- False while the self-employment attestation is incomplete,
    still False once ИНН + attestation are both present but no payment link
    has been provided, and True only once all three (ИНН, attestation,
    payment_link) are present. Never a client-supplied flag."""
    from app.db.models import Blogger
    from app.services.blogger_service import can_accept_payments

    blogger = Blogger(telegram_user_id=1)
    assert can_accept_payments(blogger) is False

    blogger.self_employed_attested = True
    assert can_accept_payments(blogger) is False  # ИНН still missing

    blogger.inn = "1234567890"
    assert can_accept_payments(blogger) is False  # payment_link still missing

    blogger.payment_link = "https://example.com/pay"
    assert can_accept_payments(blogger) is True


@pytest.mark.asyncio
async def test_settings_payments_ready_reflects_compliance_gate(client, valid_init_data):
    """Complements Test D: the gate is exposed to the client only as the
    payments_ready boolean on GET /settings (D-03/T-04-02), never as raw
    compliance data the client could use to compute its own answer."""
    telegram_user_id = 333000555
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    before = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert before.status_code == 200
    assert before.json()["payments_ready"] is False

    patch_response = await client.patch(
        "/api/blogger/compliance",
        headers={"X-Telegram-Init-Data": init_data},
        json={"inn": "1234567890", "attested": True, "payment_link": "https://example.com/pay"},
    )
    assert patch_response.status_code == 200

    after = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert after.status_code == 200
    assert after.json()["payments_ready"] is True


async def _seed_channel_chat_id(telegram_user_id: int, chat_id: int) -> None:
    """Direct-seed blogger.channel_chat_id -- publish() does NOT set it
    (it's set by fetch_and_cache_channel()), so tests mirror Test B's
    direct-seed pattern rather than going through the publish flow."""
    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        blogger = result.scalar_one()
        blogger.channel_chat_id = chat_id
        session.add(blogger)
        await session.commit()


@pytest.mark.asyncio
async def test_settings_reports_bot_admin_true_when_still_admin(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260715-lgf: GET /settings reflects channel_bot_is_admin
    True when the live is_still_admin check succeeds True."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333000666
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005550666)

    mock_is_still_admin = AsyncMock(return_value=True)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is True


@pytest.mark.asyncio
async def test_settings_reports_bot_admin_false_when_not_admin(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260715-lgf: GET /settings reflects channel_bot_is_admin
    False when the live is_still_admin check returns False (bot removed)."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333000777
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005550777)

    mock_is_still_admin = AsyncMock(return_value=False)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is False


@pytest.mark.asyncio
async def test_settings_bot_admin_failsafe_true_on_api_error(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260715-lgf (T-lgf-01/T-lgf-03): a Telegram API
    error/timeout during the live check never 500s the settings endpoint
    and fails safe to channel_bot_is_admin=True (never a false alarm)."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333000888
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005550888)

    mock_is_still_admin = AsyncMock(side_effect=Exception("telegram down"))
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is True


@pytest.mark.asyncio
async def test_settings_bot_admin_false_on_forbidden_error(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rgz: is_still_admin raising TelegramForbiddenError
    (bot kicked/not a member of the channel chat) is a definitive removal,
    not a transient failure -- channel_bot_is_admin must be False so the
    banner fires."""
    from unittest.mock import AsyncMock

    from aiogram.exceptions import TelegramForbiddenError

    import app.services.channel_service as channel_service

    telegram_user_id = 333001111
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005551111)

    error = TelegramForbiddenError(
        method=object(), message="Forbidden: bot is not a member of the channel chat"
    )
    mock_is_still_admin = AsyncMock(side_effect=error)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is False


@pytest.mark.asyncio
async def test_settings_bot_admin_false_on_bad_request_error(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rgz: is_still_admin raising TelegramBadRequest
    (e.g. member list inaccessible) is a definitive removal, not transient
    -- channel_bot_is_admin must be False."""
    from unittest.mock import AsyncMock

    from aiogram.exceptions import TelegramBadRequest

    import app.services.channel_service as channel_service

    telegram_user_id = 333001222
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005551222)

    error = TelegramBadRequest(
        method=object(), message="Bad Request: member list is inaccessible"
    )
    mock_is_still_admin = AsyncMock(side_effect=error)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is False


@pytest.mark.asyncio
async def test_settings_bot_admin_false_on_not_found_error(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rgz: is_still_admin raising TelegramNotFound (chat
    not found) is a definitive removal, not transient -- channel_bot_is_admin
    must be False."""
    from unittest.mock import AsyncMock

    from aiogram.exceptions import TelegramNotFound

    import app.services.channel_service as channel_service

    telegram_user_id = 333001333
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005551333)

    error = TelegramNotFound(method=object(), message="Not Found: chat not found")
    mock_is_still_admin = AsyncMock(side_effect=error)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is False


@pytest.mark.asyncio
async def test_settings_bot_admin_failsafe_true_on_timeout(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rgz: asyncio.TimeoutError (the wrapper's own
    wait_for timing out) is transient/ambiguous, not a definitive removal --
    channel_bot_is_admin must stay True (fail-safe preserved)."""
    import asyncio
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333001444
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_chat_id(telegram_user_id, -1005551444)

    mock_is_still_admin = AsyncMock(side_effect=asyncio.TimeoutError())
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is True


@pytest.mark.asyncio
async def test_settings_no_channel_skips_admin_check(client, valid_init_data, monkeypatch):
    """Quick Task 260715-lgf: when no channel is linked (channel_chat_id is
    None), no live Telegram call is made and channel_bot_is_admin defaults
    to True."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333000999
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    # channel_chat_id intentionally left None -- no seeding.

    mock_is_still_admin = AsyncMock(return_value=True)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_bot_is_admin"] is True
    mock_is_still_admin.assert_not_awaited()


# --- Quick task 260803-ng7: onboarding-phase bot-setup-status gate --------
#
# GET /api/blogger/bot-setup-status' new no-channel-linked branch
# (_live_bot_is_admin_of_any_promoted_channel) is what unblocks Шаг 3 under
# the reordered bot-before-channel onboarding, where blogger.channel_chat_id
# is still NULL. Covers the three behaviours from the plan's <behavior>
# block: true when a live admin check on a promoted channel succeeds, false
# (never the fail-safe true used elsewhere) when the live check errors, and
# false with zero Telegram calls when there are no candidate rows at all.


async def _seed_active_blogger_bot(telegram_user_id: int) -> int:
    """Seeds an ACTIVE BloggerBot row for telegram_user_id's Blogger (the
    blogger must already exist -- e.g. via a prior GET /api/blogger/channels
    call). Returns the blogger id. Mirrors
    tests/test_blogger_bot.py::_seed_blogger_with_bot's status-setting
    pattern."""
    from app.db.models import Blogger
    from app.services import blogger_bot as blogger_bot_service

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        blogger_id = result.scalar_one().id
        row = await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger_id, f"{telegram_user_id}:ng7-test-token", "ng7_own_bot"
        )
        row.status = "active"
        session.add(row)
        await session.commit()
    return blogger_id


async def _seed_promoted_channel_membership(
    telegram_user_id: int, chat_id: int, *, title: str = "Promoted Channel"
) -> None:
    """Records chat_id as a channel this Telegram user promoted a bot into
    as administrator (BotChannelMembership) -- mirrors
    tests/test_onboarding_details.py::_seed_membership."""
    from app.services import channel_service

    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=chat_id,
            title=title,
            added_by_user_id=telegram_user_id,
            status="administrator",
        )


@pytest.mark.asyncio
async def test_bot_setup_status_true_when_no_channel_linked_but_live_admin_of_promoted_channel(
    client, valid_init_data, monkeypatch
):
    """Quick task 260803-ng7 (Task 1 behavior 1): an active own bot with NO
    channel linked yet (channel_chat_id NULL) whose live is_still_admin
    check succeeds True for a channel this user promoted it into -->
    bot_is_channel_admin=true. This is what unblocks Шаг 3 during
    onboarding, where today's channel-linked-only check would return false
    forever."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333002111
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_active_blogger_bot(telegram_user_id)
    await _seed_promoted_channel_membership(telegram_user_id, -1005552111)

    mock_is_still_admin = AsyncMock(return_value=True)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["bot_is_channel_admin"] is True


@pytest.mark.asyncio
async def test_bot_setup_status_false_when_no_channel_linked_and_live_check_errors(
    client, valid_init_data, monkeypatch
):
    """Quick task 260803-ng7 (Task 1 behavior 2): same blogger/candidate row
    as above, but the live is_still_admin check raises
    TelegramForbiddenError --> bot_is_channel_admin=false. This is the
    INVERTED polarity from _live_bot_is_admin/_live_bot_is_channel_admin's
    fail-safe true: a spurious true here would walk the blogger past a step
    they have not actually completed."""
    from unittest.mock import AsyncMock

    from aiogram.exceptions import TelegramForbiddenError
    import app.services.channel_service as channel_service

    telegram_user_id = 333002222
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_active_blogger_bot(telegram_user_id)
    await _seed_promoted_channel_membership(telegram_user_id, -1005552222)

    error = TelegramForbiddenError(
        method=object(), message="Forbidden: bot is not a member of the channel chat"
    )
    mock_is_still_admin = AsyncMock(side_effect=error)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["bot_is_channel_admin"] is False


@pytest.mark.asyncio
async def test_bot_setup_status_false_and_no_telegram_call_with_zero_administrator_rows(
    client, valid_init_data, monkeypatch
):
    """Quick task 260803-ng7 (Task 1 behavior 3): same active own bot, but
    ZERO BotChannelMembership administrator rows for this Telegram user -->
    bot_is_channel_admin=false, and NO Telegram call is made at all -- the
    cheap-path guarantee an assertion on the response body alone would not
    catch."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service

    telegram_user_id = 333002333
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_active_blogger_bot(telegram_user_id)
    # No BotChannelMembership rows seeded at all.

    mock_is_still_admin = AsyncMock(return_value=True)
    monkeypatch.setattr(channel_service, "is_still_admin", mock_is_still_admin)

    response = await client.get(
        "/api/blogger/bot-setup-status", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["bot_is_channel_admin"] is False
    mock_is_still_admin.assert_not_awaited()


async def _seed_channel_cache(
    telegram_user_id: int,
    chat_id: int,
    title: str,
    *,
    photo_bytes: bytes | None = None,
    content_type: str | None = None,
    file_unique_id: str | None = None,
) -> None:
    """Direct-seed blogger.channel_chat_id AND channel_title -- mirrors
    _seed_channel_chat_id, additionally seeding a cached title so the
    refresh tests can assert a before/after change. Optional photo_bytes/
    content_type/file_unique_id seed the cached photo fields (Quick Task
    260716-rtl) for the download-gating tests; default to None so existing
    callers keep their current title-only behavior."""
    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        blogger = result.scalar_one()
        blogger.channel_chat_id = chat_id
        blogger.channel_title = title
        if photo_bytes is not None:
            blogger.channel_photo = photo_bytes
        if content_type is not None:
            blogger.channel_photo_content_type = content_type
        if file_unique_id is not None:
            blogger.channel_photo_file_unique_id = file_unique_id
        session.add(blogger)
        await session.commit()


@pytest.mark.asyncio
async def test_settings_refreshes_channel_title_on_load(client, valid_init_data, monkeypatch):
    """Quick Task 260716-r7d: GET /settings live-refreshes the cached
    channel title from Telegram on every load and persists the new value."""
    import types
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service
    from app.bot.bot import bot
    from app.db.models import Blogger

    telegram_user_id = 333001111
    chat_id = -1005551111
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_cache(telegram_user_id, chat_id, "Старое имя")

    mock_get_chat = AsyncMock(return_value=types.SimpleNamespace(title="Новое имя", photo=None))
    monkeypatch.setattr(bot, "get_chat", mock_get_chat)
    monkeypatch.setattr(channel_service, "is_still_admin", AsyncMock(return_value=True))
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_title"] == "Новое имя"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        refreshed = result.scalar_one()
        assert refreshed.channel_title == "Новое имя"  # persisted


@pytest.mark.asyncio
async def test_settings_skips_photo_download_when_unique_id_unchanged(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rtl (T-rtl-01): when chat.photo.big_file_unique_id
    matches the stored channel_photo_file_unique_id, GET /settings does NOT
    call bot.get_file/bot.download_file -- regression guard for the r7d
    per-load photo-download latency bug. Title still refreshes."""
    import types
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service
    from app.bot.bot import bot

    telegram_user_id = 333001444
    chat_id = -1005551444
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_cache(
        telegram_user_id,
        chat_id,
        "Старое имя",
        photo_bytes=b"OLDBYTES",
        content_type="image/jpeg",
        file_unique_id="UID_SAME",
    )

    mock_get_chat = AsyncMock(
        return_value=types.SimpleNamespace(
            title="Новое имя",
            photo=types.SimpleNamespace(big_file_id="BIGID", big_file_unique_id="UID_SAME"),
        )
    )
    mock_get_file = AsyncMock()
    mock_download_file = AsyncMock()
    monkeypatch.setattr(bot, "get_chat", mock_get_chat)
    monkeypatch.setattr(bot, "get_file", mock_get_file)
    monkeypatch.setattr(bot, "download_file", mock_download_file)
    monkeypatch.setattr(channel_service, "is_still_admin", AsyncMock(return_value=True))
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_title"] == "Новое имя"
    mock_get_file.assert_not_awaited()
    mock_download_file.assert_not_awaited()


@pytest.mark.asyncio
async def test_settings_downloads_and_persists_when_unique_id_changed(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-rtl: when chat.photo.big_file_unique_id differs from
    the stored channel_photo_file_unique_id, bot.get_file/bot.download_file
    ARE awaited and the new photo bytes + content_type + unique id are
    persisted to the Blogger row."""
    import types
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service
    from app.bot.bot import bot
    from app.db.models import Blogger

    telegram_user_id = 333001555
    chat_id = -1005551555
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_cache(
        telegram_user_id,
        chat_id,
        "Старое имя",
        photo_bytes=b"OLDBYTES",
        content_type="image/jpeg",
        file_unique_id="UID_OLD",
    )

    mock_get_chat = AsyncMock(
        return_value=types.SimpleNamespace(
            title="Новое имя",
            photo=types.SimpleNamespace(big_file_id="NEWBIGID", big_file_unique_id="UID_NEW"),
        )
    )
    mock_get_file = AsyncMock(return_value=types.SimpleNamespace(file_path="new/path.jpg"))
    mock_download_file = AsyncMock(return_value=types.SimpleNamespace(read=lambda: b"NEWBYTES"))
    monkeypatch.setattr(bot, "get_chat", mock_get_chat)
    monkeypatch.setattr(bot, "get_file", mock_get_file)
    monkeypatch.setattr(bot, "download_file", mock_download_file)
    monkeypatch.setattr(channel_service, "is_still_admin", AsyncMock(return_value=True))
    _mock_get_blogger_bot(monkeypatch)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    mock_get_file.assert_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        refreshed = result.scalar_one()
        assert refreshed.channel_photo == b"NEWBYTES"
        assert refreshed.channel_photo_file_unique_id == "UID_NEW"


@pytest.mark.asyncio
async def test_settings_refresh_failsafe_serves_cached_on_error(
    client, valid_init_data, monkeypatch
):
    """Quick Task 260716-r7d (T-r7d-01): a Telegram API error/timeout during
    the live channel refresh never 500s the settings endpoint and falls back
    to serving the existing cached title unchanged (both in the response and
    in the DB row)."""
    from unittest.mock import AsyncMock

    import app.services.channel_service as channel_service
    from app.bot.bot import bot
    from app.db.models import Blogger

    telegram_user_id = 333001222
    chat_id = -1005551222
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    await _seed_channel_cache(telegram_user_id, chat_id, "Старое имя")

    mock_get_chat = AsyncMock(side_effect=Exception("telegram down"))
    monkeypatch.setattr(bot, "get_chat", mock_get_chat)
    monkeypatch.setattr(channel_service, "is_still_admin", AsyncMock(return_value=True))

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["channel_title"] == "Старое имя"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == telegram_user_id)
        )
        unchanged = result.scalar_one()
        assert unchanged.channel_title == "Старое имя"


@pytest.mark.asyncio
async def test_settings_published_false_for_channels_only_blogger(client, valid_init_data):
    """Quick Task 260717-0sr: a blogger established only via GET
    /api/blogger/channels (no publish -- slug is None) still gets 200 from
    GET /api/blogger/settings (the 200 contract is unchanged), but the
    response body's published flag is False. This is the exact scenario
    that was silently misrouting subscribers to the Settings screen on
    Menu Button entry (response.ok alone was treated as "published")."""
    telegram_user_id = 333001555
    init_data = valid_init_data(user_id=telegram_user_id)

    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["published"] is False


@pytest.mark.asyncio
async def test_settings_published_true_after_publish(client, valid_init_data):
    """Quick Task 260717-0sr: after a successful POST /api/blogger/publish
    (slug minted), a subsequent GET /api/blogger/settings reports
    published=True."""
    telegram_user_id = 333001666
    init_data = valid_init_data(user_id=telegram_user_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": -1005551666},
    )
    assert publish_response.status_code == 200

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    assert response.json()["published"] is True


@pytest.mark.asyncio
async def test_settings_no_channel_skips_refresh(client, valid_init_data, monkeypatch):
    """Quick Task 260716-r7d: when no channel is linked (channel_chat_id is
    None), no live channel-refresh Telegram call is made."""
    from unittest.mock import AsyncMock

    from app.bot.bot import bot

    telegram_user_id = 333001333
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})
    # channel_chat_id intentionally left None -- no seeding.

    mock_get_chat = AsyncMock()
    monkeypatch.setattr(bot, "get_chat", mock_get_chat)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    mock_get_chat.assert_not_awaited()


@pytest.mark.asyncio
async def test_settings_exposes_platform_bot_username(client, valid_init_data):
    """Quick task 260803-9td: GET /api/blogger/settings must carry the
    PLATFORM bot's own username so the Mini App's add-admin instructions
    can name the exact bot the user needs to grant channel-admin rights to,
    instead of a vague "этого бота". Regression guard: if this field ever
    goes missing, becomes empty, or gains a leading "@", the frontend's
    instructions silently degrade back to the ambiguous generic wording."""
    from app.config import settings as app_settings

    telegram_user_id = 333001777
    init_data = valid_init_data(user_id=telegram_user_id)

    response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert response.status_code == 200
    body = response.json()
    assert "platform_bot_username" in body
    assert body["platform_bot_username"] == app_settings.bot_username
    assert body["platform_bot_username"] == "test_subscription_bot"
    assert not body["platform_bot_username"].startswith("@")
