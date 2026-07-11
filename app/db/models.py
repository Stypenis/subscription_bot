"""SQLAlchemy models for the Walking Skeleton (Plan 01).

Blogger and BotChannelMembership are the only tables this plan needs.
BotChannelMembership.chat_id is intentionally NOT unique here — it is a raw
Telegram-state tracking table populated straight from my_chat_member events.
Uniqueness (one channel -> one blogger) is enforced at the *link* step in
Plan 03, per 01-RESEARCH.md Pitfall 2.
"""
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Blogger(Base):
    __tablename__ = "bloggers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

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
