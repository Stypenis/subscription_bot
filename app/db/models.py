"""SQLAlchemy models for the Walking Skeleton (Plan 01).

Blogger and BotChannelMembership are the only tables this plan needs.
BotChannelMembership.chat_id is intentionally NOT unique here — it is a raw
Telegram-state tracking table populated straight from my_chat_member events.
Uniqueness (one channel -> one blogger) is enforced at the *link* step in
Plan 03, per 01-RESEARCH.md Pitfall 2.
"""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Blogger(Base):
    __tablename__ = "bloggers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Onboarding details (ONBD-02/03, Plan 02). price is the *current* asking
    # price only (Pattern 4) — Phase 2's payment/subscription rows snapshot it
    # at creation time, never reference this column live.
    about: Mapped[str | None] = mapped_column(String(300), nullable=True)
    price: Mapped[int | None] = mapped_column(nullable=True)

    # Channel selected during onboarding + its cached name/photo (ONBD-05).
    # No unique constraint on channel_chat_id here — that lands in Plan 03 at
    # the publish/link step (01-RESEARCH.md Pitfall 2); this column just
    # remembers which channel this blogger is currently onboarding/previewing.
    channel_chat_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    channel_title: Mapped[str | None] = mapped_column(String, nullable=True)
    channel_photo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    channel_photo_content_type: Mapped[str | None] = mapped_column(String, nullable=True)

    __table_args__ = (UniqueConstraint("telegram_user_id", name="uq_bloggers_telegram_user_id"),)


class BotChannelMembership(Base):
    __tablename__ = "bot_channel_memberships"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    added_by_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        UniqueConstraint(
            "chat_id", "added_by_user_id", name="uq_bot_channel_memberships_chat_added_by"
        ),
    )
