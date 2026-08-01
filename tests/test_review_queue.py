"""Tests for the blogger manual-review queue (D-01, PAY-05/PAY-06) -- Plan 03.

Covers:
- Test A (PAY-05 confirm): subscription_service.confirm_payment() sets
  Payment.status="confirmed" and the linked Subscription.status="active".
- Test B (PAY-06 reject): subscription_service.reject_payment() sets
  Payment.status="rejected" + resubmission_deadline~=+24h, and never calls
  channel_access.revoke (no ban_chat_member call) -- rejection opens a grace
  window, it does not pull access immediately.
- Test C (IDOR, T-02-03-01): the review callback handler re-verifies
  CallbackQuery.from_user.id against payment.blogger.telegram_user_id before
  mutating anything -- a foreign clicker's action is a no-op; the real owner
  succeeds.
- Test D (resubmission window): a valid receipt resubmitted before the
  deadline re-enters receipt_service.submit_receipt's flow and produces a
  fresh pending_review Payment row, moving the subscriber back toward
  confirmed.

All Bot API calls are mocked via monkeypatch/AsyncMock on the real `bot`
instance (app.bot.bot.bot), mirroring test_receipt_flow.py's approach --
never a real Telegram call.
"""
import base64
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, ChatMemberLeft, User
from sqlalchemy import select

from app.db.models import Payment, Subscription
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service

# A minimal valid 1x1 transparent PNG (same fixture as test_receipt_flow.py).
_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_not_a_member(monkeypatch, bot_user_id: int = 999999999) -> AsyncMock:
    member = ChatMemberLeft(user=User(id=bot_user_id, is_bot=False, first_name="Sub"))
    mock = AsyncMock(return_value=member)
    monkeypatch.setattr(_bot(), "get_chat_member", mock)
    return mock


def _mock_create_invite_link(monkeypatch, invite_link: str = "https://t.me/+testlink") -> AsyncMock:
    from types import SimpleNamespace

    mock = AsyncMock(return_value=SimpleNamespace(invite_link=invite_link))
    monkeypatch.setattr(_bot(), "create_chat_invite_link", mock)
    return mock


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


def _mock_answer_callback_query(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "answer_callback_query", mock)
    return mock


def _mock_ban_chat_member(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "ban_chat_member", mock)
    return mock


def _mock_send_photo(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_photo", mock)
    return mock


def _mock_send_document(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_document", mock)
    return mock


def _mock_get_blogger_bot(monkeypatch):
    """Mocks blogger_bot_service.get_blogger_bot (as imported into
    app.bot.handlers) to return a distinct fake Bot-like object -- never the
    real platform `_bot()` singleton -- so a test can assert the subscriber
    confirm/reject outcome DM went out on the BLOGGER's own bot (D-10), not
    the platform bot the callback tap itself arrived on."""
    from unittest.mock import MagicMock

    from app.bot import handlers as handlers_module

    fake_blogger_bot = MagicMock(name="fake_blogger_bot")
    fake_blogger_bot.send_message = AsyncMock(return_value=None)
    resolver = AsyncMock(return_value=fake_blogger_bot)
    monkeypatch.setattr(handlers_module.blogger_bot_service, "get_blogger_bot", resolver)
    return fake_blogger_bot, resolver


def _query_with_mocked_message(query: "CallbackQuery") -> AsyncMock:
    """Attaches a mock `.message` (with an AsyncMock `edit_reply_markup`) to a
    CallbackQuery instance, bypassing pydantic field validation via
    object.__setattr__ -- CallbackQuery.message is typed as a real aiogram
    Message model, which a bare mock object would fail to validate against
    through the normal attribute-set path."""
    from unittest.mock import MagicMock

    fake_message = MagicMock()
    fake_message.edit_reply_markup = AsyncMock(return_value=None)
    object.__setattr__(query, "message", fake_message)
    return fake_message.edit_reply_markup


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, inn: str, chat_id: int
):
    from app.db.models import ChannelLink
    from app.db.session import async_session_maker as _asm

    async with _asm() as session:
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


async def _submit_first_receipt(
    monkeypatch, *, blogger_slug: str, subscriber_telegram_id: int
):
    """Shared setup: a clean receipt that grants provisional access and
    queues a Payment -- the state every review-queue test starts from."""
    from app.services import receipt_service

    _mock_not_a_member(monkeypatch)
    _mock_create_invite_link(monkeypatch)

    async with async_session_maker() as session:
        outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id=blogger_slug,
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    assert outcome.outcome == "ok"
    return outcome.payment_id


@pytest.mark.asyncio
async def test_confirm_payment_activates_subscription(monkeypatch):
    """Test A (PAY-05): confirm_payment() sets Payment.status="confirmed"
    and the linked Subscription.status="active"."""
    from app.services import subscription_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000111, slug="review-slug-a", price=500,
        inn="1234567890", chat_id=-1002111111111,
    )
    subscriber_telegram_id = 600000999
    await _seed_subscriber(subscriber_telegram_id)

    payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-a", subscriber_telegram_id=subscriber_telegram_id
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, payment_id)
        await subscription_service.confirm_payment(session, payment)

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "confirmed"

        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_id)
        )
        subscription = result.scalar_one()
        assert subscription.status == "active"


@pytest.mark.asyncio
async def test_reject_payment_opens_resubmission_window_without_revoking(monkeypatch):
    """Test B (PAY-06): reject_payment() sets Payment.status="rejected" +
    resubmission_deadline ~= now+24h, and NEVER calls channel_access.revoke
    (no ban_chat_member call) -- rejection opens a grace window, it does not
    immediately pull access."""
    from app.services import subscription_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000222, slug="review-slug-b", price=500,
        inn="1234567890", chat_id=-1002111111112,
    )
    subscriber_telegram_id = 600000888
    await _seed_subscriber(subscriber_telegram_id)

    payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-b", subscriber_telegram_id=subscriber_telegram_id
    )

    ban_mock = _mock_ban_chat_member(monkeypatch)

    before = datetime.now(timezone.utc)
    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, payment_id)
        await subscription_service.reject_payment(session, payment)
    after = datetime.now(timezone.utc)

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "rejected"
        assert payment.resubmission_deadline is not None
        deadline = payment.resubmission_deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        assert before + timedelta(hours=23, minutes=55) <= deadline <= after + timedelta(
            hours=24, minutes=5
        )

    # The timed revoke is Plan 04's concern -- reject_payment itself must
    # never call ban_chat_member.
    ban_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_review_callback_ownership_guard_blocks_foreign_clicker(monkeypatch):
    """Test C (IDOR, T-02-03-01): a CallbackQuery whose from_user.id does not
    equal payment.blogger.telegram_user_id mutates nothing; the real owner's
    click succeeds."""
    from app.bot.handlers import ReviewAction, ReviewCallback, on_review_confirm
    from app.services import subscription_service

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=600000333, slug="review-slug-c", price=500,
        inn="1234567890", chat_id=-1002111111113,
    )
    subscriber_telegram_id = 600000777
    await _seed_subscriber(subscriber_telegram_id)

    payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-c", subscriber_telegram_id=subscriber_telegram_id
    )

    answer_mock = _mock_answer_callback_query(monkeypatch)
    _mock_send_message(monkeypatch)

    foreign_telegram_id = 600000000
    assert foreign_telegram_id != blogger_telegram_id

    foreign_query = CallbackQuery(
        id="cb1",
        from_user=User(id=foreign_telegram_id, is_bot=False, first_name="Impostor"),
        chat_instance="test",
    )
    callback_data = ReviewCallback(action=ReviewAction.confirm, payment_id=payment_id)

    await on_review_confirm(foreign_query, callback_data, _bot())

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "pending_review"  # unchanged -- no mutation

    answer_mock.assert_awaited_once()
    _, kwargs = answer_mock.call_args
    assert kwargs.get("show_alert") is True

    # The real owner's click succeeds.
    owner_query = CallbackQuery(
        id="cb2",
        from_user=User(id=blogger_telegram_id, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    await on_review_confirm(owner_query, callback_data, _bot())

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, payment_id)
        assert payment.status == "confirmed"


@pytest.mark.asyncio
async def test_resubmission_within_window_reenters_review_queue(monkeypatch):
    """Test D: a valid receipt resubmitted before the resubmission deadline
    reuses receipt_service.submit_receipt and produces a fresh
    pending_review Payment row -- the subscriber can move back toward
    confirmed via the same review flow."""
    from app.services import receipt_service, subscription_service

    blogger_id, _ = await _seed_blogger_with_channel(
        telegram_user_id=600000444, slug="review-slug-d", price=500,
        inn="1234567890", chat_id=-1002111111114,
    )
    subscriber_telegram_id = 600000666
    await _seed_subscriber(subscriber_telegram_id)

    first_payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-d", subscriber_telegram_id=subscriber_telegram_id
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, first_payment_id)
        await subscription_service.reject_payment(session, payment)

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == first_payment_id))
        rejected = result.scalar_one()
        assert rejected.status == "rejected"
        deadline = rejected.resubmission_deadline
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        assert deadline > datetime.now(timezone.utc)  # still within the window

    # A different screenshot resubmitted before the deadline re-enters the
    # normal intake flow and is queued as a fresh pending_review Payment.
    second_png = _VALID_PNG_BYTES + b"\x00"  # distinct bytes -> distinct hash
    async with async_session_maker() as session:
        second_outcome = await receipt_service.submit_receipt(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug_or_id="review-slug-d",
            file_bytes=second_png,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert second_outcome.outcome == "ok"
    assert second_outcome.payment_id != first_payment_id

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == second_outcome.payment_id))
        second_payment = result.scalar_one()
        assert second_payment.status == "pending_review"

    # The subscriber can now move this fresh payment toward confirmed via
    # the same review path Test A already covers.
    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, second_outcome.payment_id)
        await subscription_service.confirm_payment(session, payment)

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == second_outcome.payment_id))
        confirmed = result.scalar_one()
        assert confirmed.status == "confirmed"


# --- Task 1 (02-08-PLAN.md, 02-UAT.md Gaps §3): review-DM attaches the -------
# actual receipt file instead of being text-only. Exercises _send_review_dm
# directly, mocking send_photo/send_document/send_message on the real bot
# instance (same style as every other test in this file).


@pytest.mark.asyncio
async def test_send_review_dm_screenshot_uses_send_photo(monkeypatch):
    """_send_review_dm no longer takes a `bot`/`file_id` -- it always sends via
    the PLATFORM bot singleton (D-11) and re-uploads the already-downloaded
    receipt bytes as a BufferedInputFile (05-05-PLAN.md Task 1) rather than
    reusing a file_id, which is invalid once the receipt arrived on a
    different (blogger's own) bot instance."""
    from aiogram.types import BufferedInputFile

    from app.bot.handlers import _send_review_dm

    photo_mock = _mock_send_photo(monkeypatch)
    document_mock = _mock_send_document(monkeypatch)
    message_mock = _mock_send_message(monkeypatch)

    file_bytes = b"fake-screenshot-bytes"
    await _send_review_dm(
        12345, file_bytes, "image/jpeg", "screenshot", "caption text", "keyboard-marker"
    )

    photo_mock.assert_awaited_once()
    args, kwargs = photo_mock.call_args
    assert args[0] == 12345
    media = kwargs["photo"]
    assert isinstance(media, BufferedInputFile)
    assert media.data == file_bytes
    assert kwargs["caption"] == "caption text"
    assert kwargs["reply_markup"] == "keyboard-marker"
    document_mock.assert_not_awaited()
    message_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_review_dm_pdf_uses_send_document(monkeypatch):
    from aiogram.types import BufferedInputFile

    from app.bot.handlers import _send_review_dm

    photo_mock = _mock_send_photo(monkeypatch)
    document_mock = _mock_send_document(monkeypatch)
    message_mock = _mock_send_message(monkeypatch)

    file_bytes = b"fake-pdf-bytes"
    await _send_review_dm(
        12345, file_bytes, "application/pdf", "pdf", "caption text", "keyboard-marker"
    )

    document_mock.assert_awaited_once()
    args, kwargs = document_mock.call_args
    assert args[0] == 12345
    media = kwargs["document"]
    assert isinstance(media, BufferedInputFile)
    assert media.data == file_bytes
    assert kwargs["caption"] == "caption text"
    assert kwargs["reply_markup"] == "keyboard-marker"
    photo_mock.assert_not_awaited()
    message_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_send_review_dm_falls_back_to_text_on_media_send_failure(monkeypatch):
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import SendPhoto

    from app.bot.handlers import _send_review_dm

    failing_photo = AsyncMock(
        side_effect=TelegramBadRequest(
            method=SendPhoto(chat_id=12345, photo="FILE_ID_ABC"), message="bad file_id"
        )
    )
    monkeypatch.setattr(_bot(), "send_photo", failing_photo)
    message_mock = _mock_send_message(monkeypatch)

    await _send_review_dm(
        12345, b"fake-screenshot-bytes", "image/jpeg", "screenshot", "caption text", "keyboard-marker"
    )

    failing_photo.assert_awaited_once()
    message_mock.assert_awaited_once_with(12345, "caption text", reply_markup="keyboard-marker")


# --- Task 2 (02-08-PLAN.md, 02-UAT.md Gaps §4): the review callback must be --
# idempotent -- a repeated confirm/reject callback for the same payment
# processes exactly once (one subscriber DM, one status mutation).


@pytest.mark.asyncio
async def test_reject_callback_twice_sends_subscriber_dm_only_once(monkeypatch):
    """The subscriber reject-outcome DM must go through the blogger's OWN
    bot (D-10, 05-05-PLAN.md Task 2), resolved via get_blogger_bot -- the
    callback itself is still tapped in the platform bot, but that platform
    bot's send_message must NOT receive this DM."""
    from app.bot.handlers import (
        _REJECT_OUTCOME_MESSAGE,
        ReviewAction,
        ReviewCallback,
        on_review_reject,
    )

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=600000555, slug="review-slug-e", price=500,
        inn="1234567890", chat_id=-1002111111115,
    )
    subscriber_telegram_id = 600000222
    await _seed_subscriber(subscriber_telegram_id)

    payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-e", subscriber_telegram_id=subscriber_telegram_id
    )

    answer_mock = _mock_answer_callback_query(monkeypatch)
    platform_send_message_mock = _mock_send_message(monkeypatch)
    fake_blogger_bot, resolver = _mock_get_blogger_bot(monkeypatch)

    callback_data = ReviewCallback(action=ReviewAction.reject, payment_id=payment_id)

    first_query = CallbackQuery(
        id="cb-reject-1",
        from_user=User(id=blogger_telegram_id, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    first_edit_mock = _query_with_mocked_message(first_query)
    await on_review_reject(first_query, callback_data, _bot())

    second_query = CallbackQuery(
        id="cb-reject-2",
        from_user=User(id=blogger_telegram_id, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    _query_with_mocked_message(second_query)
    await on_review_reject(second_query, callback_data, _bot())

    # Exactly one reject DM to the subscriber across both invocations,
    # via the resolved blogger bot -- never the platform bot.
    fake_blogger_bot.send_message.assert_awaited_once_with(
        subscriber_telegram_id, _REJECT_OUTCOME_MESSAGE
    )
    platform_send_message_mock.assert_not_awaited()
    resolver.assert_awaited_once()
    assert resolver.call_args.args[1] == blogger_id

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "rejected"

    # Second tap gets an "already processed" toast, not the normal outcome text.
    assert answer_mock.await_count == 2
    _, second_kwargs = answer_mock.call_args
    assert second_kwargs.get("text") != "Отклонено"

    # The keyboard was removed after the first (successful) decision.
    first_edit_mock.assert_awaited_once_with(reply_markup=None)


@pytest.mark.asyncio
async def test_confirm_callback_twice_sends_subscriber_dm_only_once(monkeypatch):
    """Same D-10 assertion as the reject test above, for the confirm path."""
    from app.bot.handlers import (
        _CONFIRM_OUTCOME_MESSAGE,
        ReviewAction,
        ReviewCallback,
        on_review_confirm,
    )
    from app.services import subscription_service

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=600000666, slug="review-slug-f", price=500,
        inn="1234567890", chat_id=-1002111111116,
    )
    subscriber_telegram_id = 600000111
    await _seed_subscriber(subscriber_telegram_id)

    payment_id = await _submit_first_receipt(
        monkeypatch, blogger_slug="review-slug-f", subscriber_telegram_id=subscriber_telegram_id
    )

    _mock_answer_callback_query(monkeypatch)
    platform_send_message_mock = _mock_send_message(monkeypatch)
    fake_blogger_bot, resolver = _mock_get_blogger_bot(monkeypatch)

    callback_data = ReviewCallback(action=ReviewAction.confirm, payment_id=payment_id)

    first_query = CallbackQuery(
        id="cb-confirm-1",
        from_user=User(id=blogger_telegram_id, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    _query_with_mocked_message(first_query)
    await on_review_confirm(first_query, callback_data, _bot())

    second_query = CallbackQuery(
        id="cb-confirm-2",
        from_user=User(id=blogger_telegram_id, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    _query_with_mocked_message(second_query)
    await on_review_confirm(second_query, callback_data, _bot())

    fake_blogger_bot.send_message.assert_awaited_once_with(
        subscriber_telegram_id, _CONFIRM_OUTCOME_MESSAGE
    )
    platform_send_message_mock.assert_not_awaited()
    resolver.assert_awaited_once()
    assert resolver.call_args.args[1] == blogger_id

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, payment_id)
        assert payment.status == "confirmed"


@pytest.mark.asyncio
async def test_commission_confirm_dm_stays_on_platform_bot(monkeypatch):
    """05-05-PLAN.md Task 2, threat T-05-05-03 (accept): the commission
    branch (payment.platform_invoice_id set) is untouched by the D-10 fix
    above -- its outcome DM to the PAYING BLOGGER stays on the platform bot
    (D-11), never routed through get_blogger_bot."""
    from app.db.models import PlatformInvoice
    from app.services import billing_service

    blogger_id, blogger_telegram_id = await _seed_blogger_with_channel(
        telegram_user_id=600000999, slug="review-slug-commission", price=500,
        inn="1234567890", chat_id=-1002111111117,
    )

    async with async_session_maker() as session:
        invoice = PlatformInvoice(
            blogger_id=blogger_id,
            period_start=datetime(2026, 7, 1, tzinfo=timezone.utc),
            period_end=datetime(2026, 8, 1, tzinfo=timezone.utc),
            confirmed_count=2,
            commission_amount=20,
        )
        session.add(invoice)
        await session.commit()

    platform_send_message_mock = _mock_send_message(monkeypatch)
    _mock_send_photo(monkeypatch)
    answer_mock = _mock_answer_callback_query(monkeypatch)
    _, resolver = _mock_get_blogger_bot(monkeypatch)

    async with async_session_maker() as session:
        outcome = await billing_service.submit_commission_receipt(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    from app.bot.handlers import ReviewAction, ReviewCallback, on_review_confirm
    from app.config import settings

    callback_data = ReviewCallback(action=ReviewAction.confirm, payment_id=outcome.payment_id)
    admin_query = CallbackQuery(
        id="cb-commission-platform-bot",
        from_user=User(
            id=settings.platform_admin_telegram_id, is_bot=False, first_name="Admin"
        ),
        chat_instance="test",
    )
    _query_with_mocked_message(admin_query)
    await on_review_confirm(admin_query, callback_data, _bot())

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == outcome.payment_id))
        payment = result.scalar_one()
        assert payment.status == "confirmed"

    # DM to the paying blogger went via the platform bot, never resolved
    # through get_blogger_bot (that resolver is only invoked on the
    # subscriber-payment branch).
    commission_calls = [
        call for call in platform_send_message_mock.await_args_list
        if call.args[0] == blogger_telegram_id
    ]
    assert len(commission_calls) == 1
    resolver.assert_not_awaited()


# --- Quick task 260717-0ud: review-queue DM shows the receipt's Telegram --
# message timestamp (Moscow local time) so a blogger has a concrete date/time
# to search their bank statement by. Targeted unit test on the copy builder
# itself -- no DB, no bot needed.


def test_review_queue_text_includes_moscow_local_date_line():
    from app.bot.handlers import _review_queue_text

    text = _review_queue_text(
        "vasya", 500, "screenshot", datetime(2026, 7, 16, 18, 15, tzinfo=timezone.utc)
    )

    assert "Дата: 16.07.2026 21:15" in text
    assert "Сумма: 500 ₽" in text
    assert "Сверьте с банком" in text


# --- Quick task 260720-rdt: review-queue DM shows the receipt's OWN
# extracted date (informational, non-blocking) alongside the message date.


def test_review_queue_text_omits_receipt_date_line_when_none():
    """Default/None behavior stays byte-identical to the pre-260720-rdt
    text -- this is the purely-additive contract the plan requires."""
    from app.bot.handlers import _review_queue_text

    text = _review_queue_text(
        "vasya", 500, "screenshot", datetime(2026, 7, 16, 18, 15, tzinfo=timezone.utc)
    )

    assert "Дата на чеке" not in text


def test_review_queue_text_includes_receipt_date_line_when_extracted():
    from app.bot.handlers import _review_queue_text

    text = _review_queue_text(
        "vasya",
        500,
        "pdf",
        datetime(2026, 7, 16, 18, 15, tzinfo=timezone.utc),
        "09.07.2026 21:18",
    )

    assert "Дата: 16.07.2026 21:15" in text
    assert "Дата на чеке: 09.07.2026 21:18" in text
    assert "сверьте вручную" in text
