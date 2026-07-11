"""Typed environment configuration (pydantic-settings BaseSettings).

Every deployment-varying value lives here, read once from the environment —
never hardcoded, never logged. In particular PLATFORM_COMMISSION must stay a
configurable parameter even though it is unused until Phase 4 billing, per
.claude/CLAUDE.md's "Комиссия" constraint.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    bot_token: str
    bot_username: str
    webhook_secret: str
    database_url: str
    platform_commission: float = 10.0
    # Optional: the app's own public HTTPS base URL (no trailing slash), e.g.
    # a Railway domain in production. When set, app.main registers the
    # Telegram webhook (with the explicit allowed_updates fix, 02-RESEARCH.md
    # Hard Problem 2) at startup -- self-healing across redeploys. When unset
    # (e.g. local dev behind a tunnel whose URL changes every run), webhook
    # registration stays the manual README curl step.
    public_base_url: str | None = None

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
