"""Pydantic v2 request/response DTOs for the onboarding-details step (Plan 02).

Server-side validation is the source of truth (ASVS V5, T-02-02) — client-side
limits in frontend/app.js are UX only and must mirror these bounds, not
replace them.
"""
from pydantic import BaseModel, Field


class OnboardingDetailsIn(BaseModel):
    """POST /api/blogger/onboarding-details body.

    Both fields are optional so Screen 2 (about) and Screen 3 (price) can each
    submit independently; the service layer applies the 500 default only when
    price has never been set (see blogger_service.save_onboarding_details).
    """

    about: str | None = Field(default=None, max_length=300)
    price: float | None = Field(default=None, gt=0)


class OnboardingDetailsOut(BaseModel):
    about: str | None
    price: int


class ChannelPreviewOut(BaseModel):
    """GET /api/blogger/channel-preview response — token-safe (Pitfall 3):
    photo_url is always an app-controlled /media path, never a raw Telegram
    file-download URL."""

    title: str
    photo_url: str | None
