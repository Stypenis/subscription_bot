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
    True only once ИНН + attestation are both present. Never a
    client-supplied flag."""
    from app.db.models import Blogger
    from app.services.blogger_service import can_accept_payments

    blogger = Blogger(telegram_user_id=1)
    assert can_accept_payments(blogger) is False

    blogger.self_employed_attested = True
    assert can_accept_payments(blogger) is False  # ИНН still missing

    blogger.inn = "1234567890"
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
