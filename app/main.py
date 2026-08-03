"""Single FastAPI process serving the Mini App, its API, and the aiogram webhook.

Uvicorn runs this with a single worker (SKELETON.md) — bot state and any
future in-process scheduling assume one process.
"""
import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from aiogram.exceptions import TelegramAPIError
from aiogram.types import Update
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.staticfiles import StaticFiles

from app.api.blogger import blogger_router, media_router
from app.api.subscriber import subscriber_router
from app.bot.bot import bot, dp
from app.bot.handlers import (
    bot_token_router,
    commission_receipt_router,
    receipt_router,
    review_router,
    start_router,
    support_reply_router,
)
from app.bot.handlers import router as channel_membership_router
from app.config import settings
from app.db.session import async_session_maker
from app.scheduler import build_scheduler, log_schedule
from app.services import blogger_bot as blogger_bot_service

# Configure ONLY the root logger, once, at import time -- so the app's own
# getLogger(__name__) loggers (e.g. app.scheduler's liveness lines) actually
# reach stdout/stderr instead of being silently dropped at the default
# WARNING root level with no handler. uvicorn's own uvicorn/uvicorn.error/
# uvicorn.access loggers are deliberately left untouched (they have
# propagate=False, so they never double-emit through root); this fix is
# additive, not a logging rewrite.
#
# Placement/ordering rationale: app.main is imported by uvicorn
# (`app.main:app`) before uvicorn applies its own dictConfig. Because
# uvicorn's config does not define the root logger and uses
# disable_existing_loggers=False, the handler installed here survives.
# No force=True: at this point in app.main's import, no root handler exists
# yet, so basicConfig installs ours cleanly; force would risk stomping any
# legitimately pre-installed handler.
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)

logger = logging.getLogger(__name__)

dp.include_router(channel_membership_router)
dp.include_router(start_router)
# support_reply_router MUST be registered before receipt_router (Phase 4
# Plan 02, D-04): a blogger's native reply-to-message on the forwarded
# support DM must always be claimed here first, never mis-routed into
# receipt intake -- see app/bot/handlers.py's support_reply_router docstring.
dp.include_router(support_reply_router)
# bot_token_router MUST also be registered before commission_receipt_router/
# receipt_router (Phase 5 Plan 03, D-04/D-05/D-06/D-09): an armed blogger's
# next plain-text message must always be claimed here first as a candidate
# bot token, never mis-routed into commission/subscriber receipt intake --
# see app/bot/handlers.py's bot_token_router docstring.
dp.include_router(bot_token_router)
# commission_receipt_router MUST also be registered before receipt_router
# (Phase 4 Plan 03, D-02, BILL-01/02): a blogger's commission receipt must
# always be claimed here first, never mis-routed into subscriber receipt
# intake -- see app/bot/handlers.py's commission_receipt_router docstring.
dp.include_router(commission_receipt_router)
dp.include_router(receipt_router)
dp.include_router(review_router)

# Single source of truth for the update types this webhook requests.
# `chat_member` is NOT in Telegram's default allowed_updates set -- omitting
# it is the known bug 02-RESEARCH.md Hard Problem 2 / Pitfall 3 flags: the
# join-detection revoke-on-join handler (app/bot/handlers.py::on_subscriber_joined)
# would silently never fire without it. `message`/`my_chat_member`/
# `callback_query` are preserved exactly as Phase 1/2 already relied on.
ALLOWED_UPDATES = ["message", "my_chat_member", "chat_member", "callback_query"]


async def _register_webhook() -> None:
    """Self-healing webhook registration (RESEARCH.md Pitfall 3's "more
    robust" option): re-asserts ALLOWED_UPDATES on every app startup/redeploy
    so the fix can never silently regress back to Telegram's default set.

    Only runs when settings.public_base_url is configured (stable in
    production, e.g. a Railway domain) -- local dev behind a tunnel whose URL
    changes every run keeps registering the webhook manually via the README
    setWebhook curl (which itself now documents allowed_updates too, Task 3).
    A failure here is logged, never raised -- it must not crash app startup.
    """
    if not settings.public_base_url:
        return
    url = f"{settings.public_base_url}/webhook/telegram/{settings.webhook_secret}"
    try:
        await bot.set_webhook(url=url, allowed_updates=ALLOWED_UPDATES)
    except TelegramAPIError:
        logger.exception("Failed to self-register Telegram webhook at startup")


@asynccontextmanager
async def lifespan(_: FastAPI):
    await _register_webhook()

    # In-process replacement for the stuck Railway Cron Job services
    # (renewals-cron/billing-cron) -- see app/scheduler.py's module
    # docstring for why this is safe (web is pinned to --workers 1).
    scheduler = build_scheduler()
    scheduler.start()
    log_schedule(scheduler)

    yield

    try:
        scheduler.shutdown(wait=False)
    except Exception:
        logger.exception("Error shutting down scheduler")

    # Phase 5 (D-08's Pitfall 3 fix): close every cached per-blogger Bot
    # session on app shutdown -- these are never closed mid-process
    # (RESEARCH.md Pitfall 3), only here, alongside the scheduler shutdown.
    try:
        await blogger_bot_service.close_all_blogger_bots()
    except Exception:
        logger.exception("Error closing cached blogger bot sessions")


app = FastAPI(title="Subscription Bot", lifespan=lifespan)
app.include_router(blogger_router)
app.include_router(media_router)
app.include_router(subscriber_router)


@app.post("/webhook/telegram/{secret}")
async def telegram_webhook(secret: str, request: Request) -> dict:
    """Feed raw Telegram updates into the aiogram Dispatcher (T-01-02).

    The path secret gates who may post updates — mismatches are rejected so
    arbitrary posters cannot inject fake Telegram updates. Compared with
    hmac.compare_digest (constant-time) rather than != to avoid a timing
    side-channel on the secret.
    """
    if not hmac.compare_digest(secret, settings.webhook_secret):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook secret"
        )
    update_data = await request.json()
    update = Update.model_validate(update_data)
    await dp.feed_update(bot=bot, update=update)
    return {"ok": True}


@app.post("/webhook/telegram/blogger/{webhook_secret}")
async def blogger_telegram_webhook(webhook_secret: str, request: Request) -> dict:
    """Per-blogger sibling of telegram_webhook() (Phase 5 Plan 03, T-05-03-02):
    feeds updates for a blogger's OWN bot into the shared Dispatcher.

    Authenticates via a per-BloggerBot-row, unguessable webhook_secret in the
    path (never the bot token itself, RESEARCH.md Anti-Patterns) looked up
    against the DB -- an active row matching the secret is required, else
    403. Same constant-time-compare discipline note as the platform route
    applies in spirit here too, though a DB-indexed lookup (rather than a
    single fixed-value compare) is the actual mechanism.

    Security property (Quick Task 260803-5eg, T-QT5EG-01): the
    `webhook_blogger_id` passed into the dispatcher below originates solely
    from this DB row matched by the path secret -- never from any field of
    the Telegram update payload -- so a subscriber cannot influence which
    blogger's branding they are shown.
    """
    async with async_session_maker() as session:
        row = await blogger_bot_service.get_by_webhook_secret(session, webhook_secret)
        if row is None or row.status != "active":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook secret"
            )
        bot_instance = await blogger_bot_service.get_blogger_bot(session, row.blogger_id)
        webhook_blogger_id = row.blogger_id

    update_data = await request.json()
    update = Update.model_validate(update_data, context={"bot": bot_instance})
    await dp.feed_update(
        bot=bot_instance, update=update, webhook_blogger_id=webhook_blogger_id
    )
    return {"ok": True}


@app.middleware("http")
async def no_cache_shell(request: Request, call_next):
    """Force revalidation on the Mini App's HTML shell, and forbid caching
    of API responses entirely.

    Telegram's in-app WebView does not reliably re-fetch a Mini App's static
    bundle across reopens (observed live: closing/reopening the app kept
    serving a stale index.html/styles.css after a deploy, even with a
    cache-busting `?v=` query string on the asset tags themselves, since a
    stale shell just keeps referencing the old, still-cached asset URLs).
    `no-cache` forces the browser to revalidate with the server (a cheap
    304 via the existing ETag when unchanged) on every load of the shell
    itself, so a fresh deploy's asset URLs are always picked up immediately
    — versioned assets (styles.css?v=.., app.js?v=..) are left to their
    default caching untouched.

    Quick task 260722-q2m (BUG 3): the same WebView caching behavior also
    hit `/api/*` GET responses. The blogger Dashboard's default month-scoped
    query string (`period_start`/`period_end` bounding the current calendar
    month) is *identical* on every visit for the whole month, unlike most
    other endpoints — direct Postgres queries and a full reproduction of
    `GET /api/blogger/dashboard` through the real route (matching the exact
    live query string, milliseconds + `Z` suffix included) both returned the
    correct, non-zero numbers, and the backend/ORM path was otherwise ruled
    out — so a stale cached response body for that exact repeated URL is the
    remaining explanation consistent with all observed evidence. `no-store`
    (stronger than `no-cache`: forbids the client from keeping a cached copy
    at all, not just requiring revalidation) is applied to every `/api/*`
    response so no endpoint's response — Dashboard's or otherwise — can ever
    be replayed stale, regardless of query-string repetition.
    """
    response = await call_next(request)
    if request.url.path in ("/", "/index.html"):
        response.headers["Cache-Control"] = "no-cache"
    elif request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
