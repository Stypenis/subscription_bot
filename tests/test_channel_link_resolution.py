"""Regression test for a live production 500 (quick task 260802-42z).

`receipt_service._resolve_channel_link` selected `ChannelLink` filtered only
by `blogger_id` (which has an index, not a UNIQUE constraint) and called
`scalar_one_or_none()`. A blogger who accumulated more than one `ChannelLink`
row (repeated `publish()` across sessions) triggered SQLAlchemy's
multiple-results error -> unhandled 500 -> the subscriber's receipt message
got NO reply at all (confirmed live via Railway logs).

Fix under test: all blogger_id-scoped ChannelLink queries must resolve to
the single NEWEST row (`created_at` desc, `id` desc tie-break) instead of
raising when more than one row exists.

Test 1 exercises `_resolve_channel_link` directly -- this is the exact
crash path from the live incident.
Test 2 exercises the full `submit_receipt()` flow end-to-end, confirming a
real subscriber gets a normal SubmitOutcome (not an exception) and that the
grant targets the newest link's chat_id.
"""
import base64
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from app.db.models import ChannelLink
from app.db.session import async_session_maker
from app.services import blogger_service, receipt_service, subscriber_service

# Same minimal valid 1x1 transparent PNG fixture as test_receipt_flow.py --
# real image bytes so Pillow's Image.verify() genuinely succeeds.
_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_not_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    from aiogram.types import ChatMemberLeft, User

    member = ChatMemberLeft(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+newestlink") -> AsyncMock:
    from types import SimpleNamespace

    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


async def _seed_blogger_with_duplicate_channel_links(
    *,
    telegram_user_id: int,
    slug: str,
    price: int,
    inn: str,
    older_chat_id: int,
    newest_chat_id: int,
):
    """Seed a published, payment-eligible blogger with TWO ChannelLink rows
    for the same blogger_id -- the real-world cause is repeated publish()
    across separate sessions. created_at is set explicitly on each row to
    two distinct, timezone-aware datetimes so "newest" is deterministic and
    never depends on same-tick ordering."""
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.price = price
        blogger.slug = slug
        blogger.inn = inn
        blogger.self_employed_attested = True
        blogger.payment_link = "https://example.com/pay"
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)

        older_created_at = datetime.now(timezone.utc) - timedelta(days=1)
        newest_created_at = datetime.now(timezone.utc)

        session.add(
            ChannelLink(
                chat_id=older_chat_id,
                blogger_id=blogger.id,
                created_at=older_created_at,
            )
        )
        session.add(
            ChannelLink(
                chat_id=newest_chat_id,
                blogger_id=blogger.id,
                created_at=newest_created_at,
            )
        )
        await session.commit()
        return blogger.id, blogger.telegram_user_id


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, telegram_user_id
        )
        return subscriber.id


@pytest.mark.asyncio
async def test_resolve_channel_link_returns_newest_without_raising():
    """The live crash, direct: _resolve_channel_link on a blogger_id with
    two ChannelLink rows must return the NEWEST one (by created_at) instead
    of raising sqlalchemy.exc.MultipleResultsFound."""
    blogger_id, _ = await _seed_blogger_with_duplicate_channel_links(
        telegram_user_id=600000111,
        slug="clr-slug-a",
        price=500,
        inn="1234567890",
        older_chat_id=-1002222222221,
        newest_chat_id=-1002222222222,
    )

    async with async_session_maker() as session:
        link = await receipt_service._resolve_channel_link(session, blogger_id)

    assert link is not None
    assert link.chat_id == -1002222222222


@pytest.mark.asyncio
async def test_submit_receipt_end_to_end_no_500_with_duplicate_channel_links(monkeypatch):
    """End-to-end: submit_receipt() for a subscriber against a blogger with
    2 ChannelLink rows completes normally (returns a SubmitOutcome, does not
    raise) and the mocked grant targets the newest link's chat_id."""
    blogger_id, _ = await _seed_blogger_with_duplicate_channel_links(
        telegram_user_id=600000222,
        slug="clr-slug-b",
        price=500,
        inn="1234567890",
        older_chat_id=-1002222222223,
        newest_chat_id=-1002222222224,
    )
    subscriber_telegram_id = 600000999
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="clr-slug-b",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link == "https://t.me/+newestlink"
    invite_mock.assert_awaited_once()
    # The grant targeted the NEWEST link's chat_id, not the older one.
    awaited_args = invite_mock.await_args
    assert awaited_args.kwargs.get("chat_id") == -1002222222224 or (
        awaited_args.args and awaited_args.args[0] == -1002222222224
    )
