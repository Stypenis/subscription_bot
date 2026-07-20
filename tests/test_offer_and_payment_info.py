"""Tests for the subscriber offer gate + payment-info compliance gate
(OFFER-01, OFFER-02, PAY-01) -- Plan 01.

Covers: GET /api/subscriber/state routes a never-accepted subscriber to the
offer screen and an accepted one to the payment screen, with a second
accept-offer call being idempotent (Test A); GET /api/subscriber/payment-info
enforces the offer-acceptance gate server-side, 403ing an unaccepted
subscriber even if they know the blogger_slug (Test B); payment-info reuses
blogger_service.can_accept_payments() as the single compliance source of
truth -- payment_link is only ever present when eligible is True, and is
never leaked for a non-compliant blogger (Test C); and every subscriber route
requires valid initData, writing no `subscribers` row on a rejected request
(Test D).
"""
import pytest
from sqlalchemy import select

from app.db.session import async_session_maker
from app.services import blogger_service


async def _seed_blogger(
    *, telegram_user_id: int, slug: str, price: int, compliant: bool, payment_link: str
) -> None:
    """Seed a published blogger directly via blogger_service, mirroring
    test_settings_and_gate.py's seeding style, so can_accept_payments()
    returns exactly the value each test needs."""
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.price = price
        blogger.slug = slug
        if compliant:
            blogger.inn = "1234567890"
            blogger.self_employed_attested = True
        blogger.payment_link = payment_link
        session.add(blogger)
        await session.commit()


@pytest.mark.asyncio
async def test_offer_state_routing_and_idempotent_accept(client, valid_init_data):
    """Test A (OFFER-01/02): before accepting, /state returns screen=offer;
    after POST /accept-offer, /state returns screen=payment; a second
    accept-offer call is idempotent (200, still one row, offer_accepted_at
    unchanged)."""
    await _seed_blogger(
        telegram_user_id=444000111,
        slug="offer-slug-a",
        price=500,
        compliant=True,
        payment_link="https://example.com/pay-a",
    )

    subscriber_id = 444000999
    init_data = valid_init_data(user_id=subscriber_id)

    before = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": "offer-slug-a"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert before.status_code == 200
    assert before.json()["screen"] == "offer"

    accept_response = await client.post(
        "/api/subscriber/accept-offer",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert accept_response.status_code == 200
    assert accept_response.json()["accepted"] is True

    after = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": "offer-slug-a"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert after.status_code == 200
    assert after.json()["screen"] == "payment"

    from app.db.models import Subscriber

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscriber).where(Subscriber.telegram_user_id == subscriber_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        first_accepted_at = rows[0].offer_accepted_at
        assert first_accepted_at is not None

    second_accept = await client.post(
        "/api/subscriber/accept-offer",
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert second_accept.status_code == 200
    assert second_accept.json()["accepted"] is True

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscriber).where(Subscriber.telegram_user_id == subscriber_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].offer_accepted_at == first_accepted_at


@pytest.mark.asyncio
async def test_state_includes_channel_identity_fields(client, valid_init_data):
    """quick-260720-off: GET /api/subscriber/state carries the blogger's
    channel_title/channel_photo_data_uri/about so the offer screen can show
    the real channel's identity instead of a generic hero.
    channel_photo_data_uri must be None when the blogger has no
    channel_photo set (never a broken/empty data: URI)."""
    await _seed_blogger(
        telegram_user_id=444000222,
        slug="offer-slug-identity",
        price=500,
        compliant=True,
        payment_link="https://example.com/pay-identity",
    )
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, 444000222)
        blogger.channel_title = "Тестовый канал"
        blogger.about = "Немного о канале"
        session.add(blogger)
        await session.commit()

    init_data = valid_init_data(user_id=444000998)
    response = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": "offer-slug-identity"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["channel_title"] == "Тестовый канал"
    assert body["about"] == "Немного о канале"
    assert body["channel_photo_data_uri"] is None


@pytest.mark.asyncio
async def test_payment_info_requires_offer_acceptance(client, valid_init_data):
    """Test B (OFFER-01 gate): payment-info 403s when the subscriber has not
    accepted the offer."""
    await _seed_blogger(
        telegram_user_id=444000222,
        slug="offer-slug-b",
        price=500,
        compliant=True,
        payment_link="https://example.com/pay-b",
    )

    init_data = valid_init_data(user_id=444000888)

    response = await client.get(
        "/api/subscriber/payment-info",
        params={"blogger_slug": "offer-slug-b"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_payment_info_reflects_compliance_gate(client, valid_init_data):
    """Test C (PAY-01 + compliance): after acceptance, payment-info for a
    compliant blogger returns payment_link + price + eligible: true; for a
    non-compliant blogger it returns eligible: false and never leaks
    payment_link."""
    await _seed_blogger(
        telegram_user_id=444000333,
        slug="offer-slug-c-compliant",
        price=700,
        compliant=True,
        payment_link="https://example.com/pay-c",
    )
    await _seed_blogger(
        telegram_user_id=444000444,
        slug="offer-slug-c-noncompliant",
        price=900,
        compliant=False,
        payment_link="https://example.com/pay-c-hidden",
    )

    subscriber_id = 444000777
    init_data = valid_init_data(user_id=subscriber_id)
    await client.post(
        "/api/subscriber/accept-offer", headers={"X-Telegram-Init-Data": init_data}
    )

    compliant_response = await client.get(
        "/api/subscriber/payment-info",
        params={"blogger_slug": "offer-slug-c-compliant"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert compliant_response.status_code == 200
    body = compliant_response.json()
    assert body["eligible"] is True
    assert body["price"] == 700
    assert body["payment_link"] == "https://example.com/pay-c"

    noncompliant_response = await client.get(
        "/api/subscriber/payment-info",
        params={"blogger_slug": "offer-slug-c-noncompliant"},
        headers={"X-Telegram-Init-Data": init_data},
    )
    assert noncompliant_response.status_code == 200
    noncompliant_body = noncompliant_response.json()
    assert noncompliant_body["eligible"] is False
    assert noncompliant_body["payment_link"] is None
    assert "https://example.com/pay-c-hidden" not in noncompliant_response.text


@pytest.mark.asyncio
async def test_missing_or_tampered_init_data_rejected_and_no_row_written(
    client, valid_init_data
):
    """Test D (auth): missing/tampered initData -> 401 and no subscribers
    row is written."""
    from tests.conftest import tamper

    await _seed_blogger(
        telegram_user_id=444000555,
        slug="offer-slug-d",
        price=500,
        compliant=True,
        payment_link="https://example.com/pay-d",
    )

    missing_response = await client.get(
        "/api/subscriber/state", params={"blogger_slug": "offer-slug-d"}
    )
    assert missing_response.status_code == 401

    tampered_init_data = tamper(valid_init_data(user_id=444000666))
    tampered_response = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": "offer-slug-d"},
        headers={"X-Telegram-Init-Data": tampered_init_data},
    )
    assert tampered_response.status_code == 401

    from app.db.models import Subscriber

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscriber).where(
                Subscriber.telegram_user_id.in_([444000555, 444000666])
            )
        )
        assert result.scalars().all() == []
