"""SQLAlchemy models for the Walking Skeleton (Plan 01).

Blogger and BotChannelMembership are the only tables this plan needs.
BotChannelMembership.chat_id is intentionally NOT unique here — it is a raw
Telegram-state tracking table populated straight from my_chat_member events.
Uniqueness (one channel -> one blogger) is enforced at the *link* step in
Plan 03, per 01-RESEARCH.md Pitfall 2.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    LargeBinary,
    String,
    UniqueConstraint,
    func,
)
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

    # Compliance self-attestation (COMP-01, D-01), payment link (D-06), and
    # publish slug (ONBD-04) — captured at publish() time (Plan 03). All
    # optional; publishing never blocks on them (D-02/D-09). The Plan 04 gate
    # is what actually enforces compliance before payments are accepted.
    inn: Mapped[str | None] = mapped_column(String(12), nullable=True)
    self_employed_attested: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    payment_link: Mapped[str | None] = mapped_column(String, nullable=True)
    slug: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)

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


class Subscription(Base):
    """Minimal reserved shape for the price-snapshot guarantee (Pattern 4,
    PRICE-02). Phase 2 owns the real payment/subscription-creation flow and
    will extend this table (subscriber identity, status, expiry, etc.) --
    this phase only needs enough columns to prove that a blogger price
    change never cascades into an already-created row: price_paid is
    copied from Blogger.price at row-creation time and never re-read from
    the live column afterward.
    """

    __tablename__ = "subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    price_paid: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Subscriber(Base):
    """Subscriber identity row (OFFER-01/02, Phase 2 Plan 01). Mirrors
    Blogger's identity-row shape verbatim -- a subscriber is just a distinct
    Telegram user, resolved/created the same get-or-create way as a blogger.

    offer_accepted_at is the server-side timestamp proving OFFER-01/02: set
    exactly once (subscriber_service.accept_offer is idempotent), never a
    client-supplied flag, and never re-prompted once set.
    """

    __tablename__ = "subscribers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    offer_accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint("telegram_user_id", name="uq_subscribers_telegram_user_id"),
    )


class ChannelLink(Base):
    """Enforces one-channel-to-one-blogger (01-RESEARCH.md Pitfall 2).

    Created only at publish() time (Plan 03) — NOT at the raw
    BotChannelMembership upsert stage, and NOT merely when a blogger
    selects/previews a channel during onboarding (Blogger.channel_chat_id,
    Plan 02). Only an actual publish claims a channel; the UNIQUE constraint
    on chat_id is what makes a concurrent second claim fail atomically.
    """

    __tablename__ = "channel_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    blogger_id: Mapped[int] = mapped_column(
        ForeignKey("bloggers.id"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
