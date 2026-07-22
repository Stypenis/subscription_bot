"""Tests for the custom offer-page background image feature (quick task
260722-6z0) -- upload/replace/remove from Settings, public unauthenticated
serve by slug, size/mimetype validation before persistence, ownership
(IDOR) rejection, and subscriber-state wiring.

Mirrors test_settings_and_gate.py's shape: the `client` + `valid_init_data`
fixtures, signed initData via `X-Telegram-Init-Data`, and direct-session
access to seed/inspect Blogger rows.
"""
import pytest
from sqlalchemy import select

from app.db.session import async_session_maker

# A tiny, syntactically-plausible PNG byte string -- the endpoint only
# checks size/mimetype, it never decodes pixels (mirrors receipt_service's
# treatment of receipt files).
TINY_PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
OVERSIZED_BYTES = b"x" * (6 * 1024 * 1024)  # > MAX_BACKGROUND_IMAGE_BYTES (5MB)


@pytest.mark.asyncio
async def test_upload_sets_background_and_settings_reflects_it(client, valid_init_data):
    telegram_user_id = 660000111
    init_data = valid_init_data(user_id=telegram_user_id)

    # Establish the blogger row first (self-scoped, no start_param).
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    upload_response = await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": init_data, "Content-Type": "image/png"},
        content=TINY_PNG_BYTES,
    )
    assert upload_response.status_code == 200
    body = upload_response.json()
    assert body["background_image_data_uri"] is not None
    assert body["background_image_data_uri"].startswith("data:image/png;base64,")

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.status_code == 200
    assert settings_response.json()["background_image_data_uri"] == body["background_image_data_uri"]


@pytest.mark.asyncio
async def test_public_serve_returns_bytes_and_404s_when_unset(client, valid_init_data):
    telegram_user_id = 660000222
    init_data = valid_init_data(user_id=telegram_user_id)

    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": init_data, "Content-Type": "image/png"},
        content=TINY_PNG_BYTES,
    )

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": -1006600222},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    # NO auth header -- this endpoint is intentionally public.
    serve_response = await client.get(f"/media/background/{slug}")
    assert serve_response.status_code == 200
    assert serve_response.content == TINY_PNG_BYTES
    assert serve_response.headers["content-type"] == "image/png"

    missing_response = await client.get("/media/background/no-such-slug")
    assert missing_response.status_code == 404


@pytest.mark.asyncio
async def test_public_serve_404s_for_published_blogger_with_no_background(
    client, valid_init_data
):
    telegram_user_id = 660000333
    init_data = valid_init_data(user_id=telegram_user_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": -1006600333},
    )
    assert publish_response.status_code == 200
    slug = publish_response.json()["slug"]

    response = await client.get(f"/media/background/{slug}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_oversized_upload_rejected_and_not_persisted(client, valid_init_data):
    telegram_user_id = 660000444
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": init_data, "Content-Type": "image/png"},
        content=OVERSIZED_BYTES,
    )
    assert response.status_code == 400

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.json()["background_image_data_uri"] is None


@pytest.mark.asyncio
async def test_non_image_mimetype_rejected_and_not_persisted(client, valid_init_data):
    telegram_user_id = 660000555
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    response = await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": init_data, "Content-Type": "application/pdf"},
        content=b"%PDF-1.4 fake pdf bytes",
    )
    assert response.status_code == 400

    settings_response = await client.get(
        "/api/blogger/settings", headers={"X-Telegram-Init-Data": init_data}
    )
    assert settings_response.json()["background_image_data_uri"] is None


@pytest.mark.asyncio
async def test_remove_clears_background_and_serve_404s_afterward(client, valid_init_data):
    telegram_user_id = 660000666
    init_data = valid_init_data(user_id=telegram_user_id)
    await client.get("/api/blogger/channels", headers={"X-Telegram-Init-Data": init_data})

    await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": init_data, "Content-Type": "image/png"},
        content=TINY_PNG_BYTES,
    )
    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": init_data},
        json={"chat_id": -1006600666},
    )
    slug = publish_response.json()["slug"]

    remove_response = await client.delete(
        "/api/blogger/background", headers={"X-Telegram-Init-Data": init_data}
    )
    assert remove_response.status_code == 200
    assert remove_response.json()["background_image_data_uri"] is None

    serve_response = await client.get(f"/media/background/{slug}")
    assert serve_response.status_code == 404


@pytest.mark.asyncio
async def test_non_owner_cannot_upload_or_remove_and_owner_image_unchanged(
    client, valid_init_data
):
    owner_id = 660000777
    owner_init_data = valid_init_data(user_id=owner_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1006600777},
    )
    slug = publish_response.json()["slug"]

    await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": owner_init_data, "Content-Type": "image/png"},
        content=TINY_PNG_BYTES,
    )

    intruder_id = 660000778
    intruder_init_data = valid_init_data(user_id=intruder_id, start_param=slug)

    upload_response = await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": intruder_init_data, "Content-Type": "image/png"},
        content=b"\x89PNG\r\n\x1a\n" + b"\x01" * 32,
    )
    assert upload_response.status_code in (403, 404)

    remove_response = await client.delete(
        "/api/blogger/background", headers={"X-Telegram-Init-Data": intruder_init_data}
    )
    assert remove_response.status_code in (403, 404)

    from app.db.models import Blogger

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == owner_id)
        )
        owner = result.scalar_one()
        assert owner.background_image == TINY_PNG_BYTES


@pytest.mark.asyncio
async def test_subscriber_state_background_url_reflects_set_and_unset(client, valid_init_data):
    owner_id = 660000888
    owner_init_data = valid_init_data(user_id=owner_id)

    publish_response = await client.post(
        "/api/blogger/publish",
        headers={"X-Telegram-Init-Data": owner_init_data},
        json={"chat_id": -1006600888},
    )
    slug = publish_response.json()["slug"]

    subscriber_init_data = valid_init_data(user_id=660000889)

    before = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": slug},
        headers={"X-Telegram-Init-Data": subscriber_init_data},
    )
    assert before.status_code == 200
    assert before.json()["background_url"] is None

    await client.post(
        "/api/blogger/background",
        headers={"X-Telegram-Init-Data": owner_init_data, "Content-Type": "image/png"},
        content=TINY_PNG_BYTES,
    )

    after = await client.get(
        "/api/subscriber/state",
        params={"blogger_slug": slug},
        headers={"X-Telegram-Init-Data": subscriber_init_data},
    )
    assert after.status_code == 200
    assert after.json()["background_url"] == f"/media/background/{slug}"
