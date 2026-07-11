"""Single FastAPI process serving the Mini App, its API, and the aiogram webhook.

Uvicorn runs this with a single worker (SKELETON.md) — bot state and any
future in-process scheduling assume one process.
"""
import hmac
from pathlib import Path

from aiogram.types import Update
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.staticfiles import StaticFiles

from app.api.blogger import blogger_router, media_router
from app.api.subscriber import subscriber_router
from app.bot.bot import bot, dp
from app.bot.handlers import receipt_router, review_router
from app.bot.handlers import router as channel_membership_router
from app.config import settings

dp.include_router(channel_membership_router)
dp.include_router(receipt_router)
dp.include_router(review_router)

app = FastAPI(title="Subscription Bot")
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


FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
