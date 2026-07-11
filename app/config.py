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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
