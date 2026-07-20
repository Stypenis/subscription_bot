"""Tests for receipt intake -> auto-verify -> provisional grant + access edges
(PAY-02, PAY-03, PAY-04, ACCESS-01, ACCESS-02, ACCESS-03) -- Plan 02.

Exercises receipt_service.submit_receipt() directly at the unit level (not
via HTTP) since receipt intake is a bot chat message, not a Mini App route
(02-RESEARCH.md Hard Problem 1) -- app/bot/handlers.py's router (Task 3) is
a thin wrapper around this same service call, verified separately by Task 3's
grep gates + human-check.

Covers:
- Test A (PAY-04/ACCESS-01 happy path): a never-seen screenshot receipt ->
  Payment row (pending_review) + an immediate provisional grant.
- Test B (PAY-03 duplicate): resubmitting the exact same screenshot bytes ->
  outcome=duplicate, no second grant.
- Test C (PAY-03 PDF checks): amount_mismatch and recipient_mismatch, each
  via a monkeypatched PDF-text-extraction step fed through the real regex
  (D-03 best-guess extraction) -- no real PDF file needed.
- Test D (ACCESS-02 idempotent): an already-a-member subscriber never gets a
  second invite link, but the Payment row is still recorded.
- Test E (ACCESS-03): a Bot API failure on invite-link creation is caught
  and DMs the blogger instead of failing silently.

All Bot API calls are mocked via monkeypatch/AsyncMock on the real `bot`
instance (app.bot.bot.bot) -- never a real Telegram call, mirroring
conftest.mock_bot_admin's approach.
"""
import base64
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import ChatMemberLeft, ChatMemberMember, User
from sqlalchemy import select

from app.db.models import ChannelLink, Payment
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

# A minimal valid 1x1 transparent PNG -- real image bytes so Pillow's
# Image.verify() genuinely succeeds, without needing Pillow installed to
# construct the fixture (Task 1 is RED before Pillow is even installed).
_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)

_NOT_AN_IMAGE_OR_PDF = b"this is not a valid image or pdf file at all"


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_not_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    """The subscriber has never joined the channel -- is_member() must
    return False so grant() proceeds to mint a new invite link."""
    member = ChatMemberLeft(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_already_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    """ACCESS-02: the subscriber is already an active member."""
    member = ChatMemberMember(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+testlink") -> AsyncMock:
    from types import SimpleNamespace

    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


def _mock_create_invite_link_fails(monkeypatch) -> AsyncMock:
    error = TelegramBadRequest(method=object(), message="CHAT_ADMIN_REQUIRED")
    mock = AsyncMock(side_effect=error)
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


async def _seed_blogger_with_channel(
    *,
    telegram_user_id: int,
    slug: str,
    price: int,
    inn: str,
    chat_id: int,
):
    """Seed a published, payment-eligible blogger with a linked channel
    (reuses blogger_service exactly like test_offer_and_payment_info.py)."""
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

        session.add(ChannelLink(chat_id=chat_id, blogger_id=blogger.id))
        await session.commit()
        return blogger.id, blogger.telegram_user_id


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, telegram_user_id
        )
        return subscriber.id


@pytest.mark.asyncio
async def test_screenshot_receipt_grants_provisional_access_and_queues_payment(
    monkeypatch,
):
    """Test A (PAY-04/ACCESS-01): a never-seen screenshot -> Payment row
    (pending_review) + immediate provisional grant with an invite link."""
    from app.services import receipt_service

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=500000111, slug="receipt-slug-a", price=500,
        inn="1234567890", chat_id=-1001111111111,
    )
    subscriber_telegram_id = 500000999
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-a",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link == "https://t.me/+testlink"
    invite_mock.assert_awaited_once()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "pending_review"
        assert rows[0].kind == "screenshot"
        assert rows[0].file_hash is not None


@pytest.mark.asyncio
async def test_duplicate_screenshot_receipt_never_grants_twice(monkeypatch):
    """Test B (PAY-03 duplicate): resubmitting the exact same screenshot
    bytes for the same blogger -> outcome=duplicate, no second grant."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=500000222, slug="receipt-slug-b", price=500,
        inn="1234567890", chat_id=-1001111111112,
    )
    subscriber_telegram_id = 500000888
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        first = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-b",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    assert first.outcome == "ok"
    assert invite_mock.await_count == 1

    async with async_session_maker() as session:
        second = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-b",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert second.outcome == "duplicate"
    assert second.invite_link is None
    # No second invite link was ever minted for the duplicate submission.
    assert invite_mock.await_count == 1

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 2


@pytest.mark.asyncio
async def test_pdf_amount_mismatch_and_recipient_mismatch_never_grant(monkeypatch):
    """Test C (PAY-03 PDF checks): amount_mismatch when the extracted total
    differs from the blogger's price; recipient_mismatch when the extracted
    seller identity doesn't match Blogger.inn. Both fed through the real
    regex via a monkeypatched text-extraction step (D-03)."""
    from app.services import receipt_service, receipt_verification

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=500000333, slug="receipt-slug-c", price=500,
        inn="1234567890", chat_id=-1001111111113,
    )
    subscriber_telegram_id = 500000777
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    wrong_amount_text = (
        "Чек №aaa-111\nСамозанятый Иванов Иван Иванович\nИНН 1234567890\n"
        "Итого 300,00 ₽\n"
    )
    monkeypatch.setattr(
        receipt_verification, "_extract_text_from_pdf", lambda _bytes: wrong_amount_text
    )

    async with async_session_maker() as session:
        amount_outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-c",
            file_bytes=b"fake-pdf-bytes-1",
            content_type="application/pdf",
            kind="pdf",
            message_date=datetime.now(timezone.utc),
        )
    assert amount_outcome.outcome == "amount_mismatch"
    assert amount_outcome.invite_link is None

    wrong_seller_text = (
        "Чек №bbb-222\nСамозанятый Петров Пётр Петрович\nИНН 9999999999\n"
        "Итого 500,00 ₽\n"
    )
    monkeypatch.setattr(
        receipt_verification, "_extract_text_from_pdf", lambda _bytes: wrong_seller_text
    )

    async with async_session_maker() as session:
        recipient_outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-c",
            file_bytes=b"fake-pdf-bytes-2",
            content_type="application/pdf",
            kind="pdf",
            message_date=datetime.now(timezone.utc),
        )
    assert recipient_outcome.outcome == "recipient_mismatch"
    assert recipient_outcome.invite_link is None

    # Neither violation ever triggered a grant.
    invite_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 2
        assert {row.status for row in rows} == {"pending_review"}


@pytest.mark.asyncio
async def test_pdf_receipt_date_is_extracted_and_persisted_but_never_gates_outcome(monkeypatch):
    """260720-rdt: the receipt's own printed date is extracted best-effort
    and threaded through to both the persisted Payment row and
    SubmitOutcome -- purely informational, an "ok" outcome with a clean
    date-bearing chek is unaffected either way."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=500000555, slug="receipt-slug-rdt", price=500,
        inn="1234567890", chat_id=-1001111111199,
    )
    subscriber_telegram_id = 500000888
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    dated_text = (
        "Чек №ccc-333 от 09.07.2026 21:18\nСамозанятый Иванов Иван Иванович\n"
        "ИНН 1234567890\nИтого 500,00 ₽\n"
    )
    from app.services import receipt_verification

    monkeypatch.setattr(receipt_verification, "_extract_text_from_pdf", lambda _bytes: dated_text)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-rdt",
            file_bytes=b"fake-pdf-bytes-rdt",
            content_type="application/pdf",
            kind="pdf",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.receipt_date == "09.07.2026 21:18"

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        payment = result.scalar_one()
        assert payment.receipt_date_extracted == "09.07.2026 21:18"


@pytest.mark.asyncio
async def test_pdf_with_no_extractable_fields_is_rejected_as_unreadable(monkeypatch):
    """02-UAT.md Gaps §2 (severity blocker): a PDF that extracts non-empty
    text -- even containing the blogger's ИНН, so the seller check passes --
    but yields neither a чек number nor an amount must not fall through to
    outcome=ok. check_pdf() now requires POSITIVE evidence (both fields
    extracted) before granting; a field-less PDF is "unreadable" and grants
    no access. Exercises the previously-unused _NOT_AN_IMAGE_OR_PDF fixture."""
    from app.services import receipt_service, receipt_verification

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=500000222111, slug="receipt-slug-c2", price=500,
        inn="1234567890", chat_id=-1001111111116,
    )
    subscriber_telegram_id = 500000222222
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    # ИНН present (seller check passes) but no "Чек №" token and no
    # "Итого"/"Сумма" amount line -- no positive evidence for either field.
    no_fields_text = (
        "Самозанятый Иванов Иван Иванович\nИНН 1234567890\n"
        "Спасибо за покупку\n"
    )
    monkeypatch.setattr(
        receipt_verification, "_extract_text_from_pdf", lambda _bytes: no_fields_text
    )

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-c2",
            file_bytes=_NOT_AN_IMAGE_OR_PDF,
            content_type="application/pdf",
            kind="pdf",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "unreadable"
    assert outcome.invite_link is None
    invite_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "pending_review"


@pytest.mark.asyncio
async def test_already_a_member_never_gets_a_second_invite_link(monkeypatch):
    """Test D (ACCESS-02): when is_member() reports the subscriber already
    an active channel member, grant() returns None (no create_chat_invite_link
    call) and the flow still records the Payment."""
    from app.services import receipt_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=500000444, slug="receipt-slug-d", price=500,
        inn="1234567890", chat_id=-1001111111114,
    )
    subscriber_telegram_id = 500000666
    await _seed_subscriber(subscriber_telegram_id)

    _mock_already_a_member(monkeypatch)
    invite_mock = _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-d",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link is None
    invite_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "pending_review"


@pytest.mark.asyncio
async def test_grant_failure_notifies_blogger_instead_of_failing_silently(monkeypatch):
    """Test E (ACCESS-03): when create_chat_invite_link raises a Telegram
    error, channel_access.grant() catches it and DMs the blogger -- the
    failure is not swallowed silently."""
    from app.services import receipt_service

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=500000555, slug="receipt-slug-e", price=500,
        inn="1234567890", chat_id=-1001111111115,
    )
    subscriber_telegram_id = 500000333
    await _seed_subscriber(subscriber_telegram_id)

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link_fails(monkeypatch)
    send_message_mock = _mock_send_message(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="receipt-slug-e",
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"
    assert outcome.invite_link is None
    send_message_mock.assert_awaited_once()
    awaited_args = send_message_mock.await_args
    assert awaited_args.args[0] == blogger_telegram_id or awaited_args.kwargs.get(
        "chat_id"
    ) == blogger_telegram_id

    async with async_session_maker() as session:
        result = await session.execute(
            select(Payment).where(Payment.blogger_id == blogger_id)
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].status == "pending_review"
