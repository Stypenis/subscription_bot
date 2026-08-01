"""Shared pytest fixtures for the FastAPI + aiogram test suite.

Sets required environment variables *before* any `app.*` module is imported,
since `app.config.Settings()` (pydantic-settings) reads them at import time.
Tests never hit real Telegram or a production database — Telegram Bot API
calls are mocked (see `mock_bot_admin` below) and Postgres points at a local
disposable `subbot_test` database (see README.md "Local development").
"""
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from unittest.mock import AsyncMock
from urllib.parse import urlencode

import pytest
import pytest_asyncio

# --- Env vars must be set before any `app.*` import. ---
TEST_BOT_TOKEN = "123456:TEST-fake-bot-token-for-pytest-signing"
os.environ.setdefault("BOT_TOKEN", TEST_BOT_TOKEN)
os.environ.setdefault("BOT_USERNAME", "test_subscription_bot")
os.environ.setdefault("WEBHOOK_SECRET", "test-webhook-secret")
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://subbot:subbot@localhost:5432/subbot_test",
)
os.environ.setdefault("PLATFORM_COMMISSION", "10")
os.environ.setdefault("PLATFORM_PAYMENT_LINK", "https://example.com/platform-pay")
os.environ.setdefault("PLATFORM_ADMIN_TELEGRAM_ID", "900000001")
os.environ.setdefault(
    "BLOGGER_BOT_TOKEN_ENCRYPTION_KEY",
    "9h_aK93ynw7kabEsDmuOKPkQsmpb-5r5K93WV13blsg=",
)

from httpx import ASGITransport, AsyncClient  # noqa: E402

from app.db.base import Base  # noqa: E402
from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


def sign_init_data(
    user_id: int,
    *,
    first_name: str = "Blogger",
    last_name: str | None = None,
    username: str | None = None,
    start_param: str | None = None,
    auth_date: datetime | None = None,
    bot_token: str = TEST_BOT_TOKEN,
) -> str:
    """Build a validly HMAC-signed Telegram WebApp initData string.

    Implements the exact algorithm aiogram's `check_webapp_signature` /
    `safe_parse_webapp_init_data` validate against — see
    https://core.telegram.org/bots/webapps#validating-data-received-via-the-web-app
    (also documented in 01-RESEARCH.md Pattern 3). Signed with TEST_BOT_TOKEN
    so the app under test (configured with the same token) accepts it.

    `auth_date` defaults to now; pass an explicit (possibly stale) datetime to
    test the initData freshness check in app.api.deps.

    `last_name`/`username` default to omitted (None) -- backward-compatible
    with every existing call site that only ever passed `first_name`
    (NJ1-SUBSCRIBERS-SCREEN, Quick Task 260719-nj1).

    `bot_token` defaults to TEST_BOT_TOKEN (backward-compatible with every
    existing caller); pass a different token to produce initData signed by
    a blogger's own bot, for Plan 05-07's bot-aware auth fallback tests.
    """
    user_payload = {"id": user_id, "is_bot": False, "first_name": first_name}
    if last_name is not None:
        user_payload["last_name"] = last_name
    if username is not None:
        user_payload["username"] = username
    data = {
        "user": json.dumps(user_payload, separators=(",", ":")),
        "auth_date": str(int((auth_date or datetime.now(timezone.utc)).timestamp())),
    }
    if start_param:
        data["start_param"] = start_param
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(
        secret_key, data_check_string.encode(), hashlib.sha256
    ).hexdigest()
    data["hash"] = computed_hash
    return urlencode(data)


def tamper(init_data: str) -> str:
    """Flip the last character of a signed initData string so the HMAC check fails."""
    return init_data[:-1] + ("0" if init_data[-1] != "0" else "1")


@pytest.fixture
def valid_init_data():
    """Factory fixture: call as `valid_init_data(user_id=123)` to get a signed initData string."""
    return sign_init_data


@pytest_asyncio.fixture(scope="session", autouse=True)
async def _prepare_schema():
    """(Re)create all tables once per test session against the disposable test
    database. Drops first so the test DB always matches the current model
    definitions even after a column is added/changed between sessions — this
    DB is explicitly disposable (see module docstring), never shared with dev."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def _reset_tables():
    """Give every test disposable state: truncate all app tables before it runs."""
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())
    yield


@pytest_asyncio.fixture
async def client():
    """In-process HTTP client against the real FastAPI app (no real network/server)."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest.fixture
def mock_bot_admin(monkeypatch):
    """Mock `bot.get_chat_member` to report the bot as a channel administrator.

    Used by tests exercising the defensive re-check pattern (channel_service.is_still_admin)
    without ever calling the real Telegram Bot API.
    """
    from aiogram.types import ChatMemberAdministrator, User

    def _install(chat_id: int, bot_user_id: int = 999999999) -> AsyncMock:
        from app.bot.bot import bot as bot_instance

        member = ChatMemberAdministrator(
            user=User(id=bot_user_id, is_bot=True, first_name="SubscriptionBot"),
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
        )
        mock = AsyncMock(return_value=member)
        monkeypatch.setattr(bot_instance, "get_chat_member", mock)
        return mock

    return _install
