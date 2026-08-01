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
    # Phase 5 (D-05/D-07/D-09): the Fernet key used to encrypt each blogger's
    # own bot token (BloggerBot.encrypted_token) before it is stored -- a
    # Fernet.generate_key() value held only in the env, never hardcoded,
    # never logged. Required (no default): once app/services/blogger_bot.py
    # (Plan 02) constructs Fernet(key.encode()) at import, the app must not
    # boot without it. Treat as a critical, back-up-worthy secret in the
    # same tier as database_url -- if lost, every blogger must re-send their
    # token (D-09 recovery path).
    blogger_bot_token_encryption_key: str
    platform_commission: float = 10.0
    # Phase 4 Plan 03 (BILL-02, D-02): the platform's own payment link (same
    # scheme subscribers already use for a blogger -- a link + receipt, no
    # payment-provider integration) and the platform admin's Telegram user
    # id, which receives the retargeted commission-receipt review queue DM
    # (D-02: same review machinery as Phase 2, only the reviewer changes).
    # Both optional so the app still boots before these are configured; the
    # monthly sweep DM simply carries an empty link and the commission
    # review DM is skipped until platform_admin_telegram_id is set.
    platform_payment_link: str | None = None
    platform_admin_telegram_id: int | None = None
    # Optional: the app's own public HTTPS base URL (no trailing slash), e.g.
    # a Railway domain in production. When set, app.main registers the
    # Telegram webhook (with the explicit allowed_updates fix, 02-RESEARCH.md
    # Hard Problem 2) at startup -- self-healing across redeploys. When unset
    # (e.g. local dev behind a tunnel whose URL changes every run), webhook
    # registration stays the manual README curl step.
    public_base_url: str | None = None
    # Controls the app's own root-logger threshold (see app/main.py's
    # logging.basicConfig call). Default INFO so existing logger.info(...)
    # call sites (e.g. app/scheduler.py's liveness lines) are actually
    # visible in railway logs. Raise via env var LOG_LEVEL (e.g. "DEBUG")
    # for troubleshooting, or lower verbosity (e.g. "WARNING") if volume
    # ever becomes a concern.
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
