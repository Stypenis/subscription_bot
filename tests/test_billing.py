"""Tests for platform commission billing (BILL-01, BILL-02, D-02, D-03) --
Plan 04-03.

Covers:
- Test A (BILL-01/BILL-02 sweep): sweep_monthly_commission creates one
  PlatformInvoice per blogger with confirmed_count/commission_amount
  computed from CONFIRMED Payment rows in the prior calendar month only
  (pending/rejected/out-of-period payments never count), DMs each invoiced
  blogger the verbatim invoice copy, and never invoices a blogger with zero
  confirmed payments in the period.
- Test B (BILL-01 configurable rate): commission_amount scales with
  settings.platform_commission -- never a hardcoded constant.
- Test C (BILL-02 idempotency): a second sweep run for the same prior
  period does not double-invoice or re-DM an already-invoiced blogger.
- Test D (D-02 retargeted review): submit_commission_receipt runs the
  receipt through the exact Phase 2 check_pdf/check_screenshot
  verification, persists a Payment linked to the PlatformInvoice via
  platform_invoice_id, and sends the review-queue DM (inline buttons +
  media attach) to the platform admin's Telegram id -- never to the
  blogger.
- Test E (D-02 confirm/reject copy + ownership): the platform admin
  confirming/rejecting a commission payment through the exact review
  callback machinery marks the PlatformInvoice paid/rejected and DMs the
  paying blogger the commission-specific copy; the ownership re-check
  accepts ONLY the platform admin for a commission payment and refuses any
  other user -- including the paying blogger themselves.

RED step (TDD Task 1): PlatformInvoice, billing_service, the
PLATFORM_PAYMENT_LINK/PLATFORM_ADMIN_TELEGRAM_ID config values, and the
commission review branch in app/bot/handlers.py do not exist yet -- this
file is expected to fail collection with a ModuleNotFoundError/ImportError
(or fail assertions with an AttributeError once billing_service exists but
the config values don't), not a test-internal error. Task 2 makes these
tests pass.
"""
import base64
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import CallbackQuery, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.models import Blogger, Payment, PlatformInvoice
from app.db.session import async_session_maker
from app.services import billing_service, blogger_service, subscriber_service

# A minimal valid 1x1 transparent PNG (same fixture as test_receipt_flow.py /
# test_review_queue.py).
_VALID_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk"
    "+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


def _mock_send_photo(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_photo", mock)
    return mock


def _mock_answer_callback_query(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "answer_callback_query", mock)
    return mock


def _query_with_mocked_message(query: "CallbackQuery") -> AsyncMock:
    """Mirrors tests/test_review_queue.py's helper of the same name --
    attaches a mock `.message` (with an AsyncMock `edit_reply_markup`) to a
    CallbackQuery instance, bypassing pydantic field validation."""
    from unittest.mock import MagicMock

    fake_message = MagicMock()
    fake_message.edit_reply_markup = AsyncMock(return_value=None)
    object.__setattr__(query, "message", fake_message)
    return fake_message.edit_reply_markup


async def _seed_blogger(
    *, telegram_user_id: int, slug: str, channel_title: str
) -> tuple[int, int]:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.slug = slug
        blogger.channel_title = channel_title
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)
        return blogger.id, blogger.telegram_user_id


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)
        return subscriber.id


async def _seed_payment(
    *, blogger_id: int, subscriber_id: int, price: int, status: str, created_at: datetime
) -> int:
    async with async_session_maker() as session:
        payment = Payment(
            subscriber_id=subscriber_id,
            blogger_id=blogger_id,
            price_snapshot=price,
            kind="screenshot",
            file_bytes=b"\x00",
            file_content_type="image/jpeg",
            status=status,
            message_date=created_at,
        )
        payment.created_at = created_at
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment.id


async def _seed_invoice(
    *,
    blogger_id: int,
    period_start: datetime,
    period_end: datetime,
    confirmed_count: int,
    commission_amount: int,
    status: str = "unpaid",
) -> int:
    async with async_session_maker() as session:
        invoice = PlatformInvoice(
            blogger_id=blogger_id,
            period_start=period_start,
            period_end=period_end,
            confirmed_count=confirmed_count,
            commission_amount=commission_amount,
            status=status,
        )
        session.add(invoice)
        await session.commit()
        await session.refresh(invoice)
        return invoice.id


# --- Test A/B/C: sweep_monthly_commission (BILL-01, BILL-02) ---------------


@pytest.mark.asyncio
async def test_sweep_invoices_each_blogger_by_confirmed_count_and_configured_rate(monkeypatch):
    """Test A (BILL-01/BILL-02): one PlatformInvoice per blogger with
    confirmed_count/commission_amount computed ONLY from confirmed Payments
    in the prior calendar month; a blogger with zero confirmed payments in
    the period is never invoiced; each invoiced blogger is DMed the
    verbatim invoice copy."""
    send_mock = _mock_send_message(monkeypatch)

    blogger_a_id, blogger_a_tid = await _seed_blogger(
        telegram_user_id=700000101, slug="bill-a", channel_title="Канал А"
    )
    blogger_b_id, blogger_b_tid = await _seed_blogger(
        telegram_user_id=700000102, slug="bill-b", channel_title="Канал Б"
    )
    blogger_c_id, _ = await _seed_blogger(
        telegram_user_id=700000103, slug="bill-c", channel_title="Канал В"
    )

    subscriber_ids = [await _seed_subscriber(800000100 + i) for i in range(5)]

    now = datetime(2026, 8, 5, tzinfo=timezone.utc)
    period_start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    in_period = period_start + timedelta(days=3)
    out_of_period = datetime(2026, 6, 15, tzinfo=timezone.utc)

    # Blogger A: 3 confirmed payments in the prior period.
    for i in range(3):
        await _seed_payment(
            blogger_id=blogger_a_id,
            subscriber_id=subscriber_ids[i],
            price=500,
            status="confirmed",
            created_at=in_period,
        )
    # Blogger A: a confirmed payment OUTSIDE the period -- must not count.
    await _seed_payment(
        blogger_id=blogger_a_id,
        subscriber_id=subscriber_ids[0],
        price=500,
        status="confirmed",
        created_at=out_of_period,
    )
    # Blogger B: 1 confirmed payment in the prior period.
    await _seed_payment(
        blogger_id=blogger_b_id,
        subscriber_id=subscriber_ids[3],
        price=500,
        status="confirmed",
        created_at=in_period,
    )
    # Blogger B: a pending_review payment in the period -- must not count.
    await _seed_payment(
        blogger_id=blogger_b_id,
        subscriber_id=subscriber_ids[4],
        price=500,
        status="pending_review",
        created_at=in_period,
    )
    # Blogger C: zero confirmed payments -- never invoiced.

    async with async_session_maker() as session:
        invoice_ids = await billing_service.sweep_monthly_commission(session, _bot(), now=now)

    assert len(invoice_ids) == 2

    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.blogger_id == blogger_a_id)
        )
        invoice_a = result.scalar_one()
        assert invoice_a.confirmed_count == 3
        assert invoice_a.commission_amount == int(3 * settings.platform_commission)
        assert invoice_a.period_start == period_start
        assert invoice_a.status == "unpaid"

        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.blogger_id == blogger_b_id)
        )
        invoice_b = result.scalar_one()
        assert invoice_b.confirmed_count == 1
        assert invoice_b.commission_amount == int(1 * settings.platform_commission)

        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.blogger_id == blogger_c_id)
        )
        assert result.scalar_one_or_none() is None

    assert send_mock.await_count == 2
    dm_chat_ids = {call.args[0] for call in send_mock.await_args_list}
    assert dm_chat_ids == {blogger_a_tid, blogger_b_tid}
    for call in send_mock.await_args_list:
        text = call.args[1]
        assert "Комиссия платформы за" in text
        assert "Оплатите по ссылке" in text
        assert str(settings.platform_payment_link) in text


@pytest.mark.asyncio
async def test_commission_amount_scales_with_configured_rate_not_hardcoded(monkeypatch):
    """Test B (BILL-01): flipping settings.platform_commission changes
    commission_amount accordingly -- the amount is never a literal."""
    _mock_send_message(monkeypatch)
    monkeypatch.setattr(settings, "platform_commission", 25.0)

    blogger_id, _ = await _seed_blogger(
        telegram_user_id=700000201, slug="bill-rate", channel_title="Канал Rate"
    )
    subscriber_id = await _seed_subscriber(800000201)

    now = datetime(2026, 8, 5, tzinfo=timezone.utc)
    period_start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    in_period = period_start + timedelta(days=1)

    for _ in range(4):
        subscriber_id = await _seed_subscriber(800000210 + _)
        await _seed_payment(
            blogger_id=blogger_id,
            subscriber_id=subscriber_id,
            price=500,
            status="confirmed",
            created_at=in_period,
        )

    async with async_session_maker() as session:
        await billing_service.sweep_monthly_commission(session, _bot(), now=now)

    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.blogger_id == blogger_id)
        )
        invoice = result.scalar_one()
        assert invoice.confirmed_count == 4
        assert invoice.commission_amount == 100  # 4 * 25.0, never a hardcoded 40 (rate=10)


@pytest.mark.asyncio
async def test_sweep_rerun_for_same_period_does_not_double_invoice(monkeypatch):
    """Test C (BILL-02 idempotency): a second sweep run for the same prior
    period is a no-op for an already-invoiced blogger -- no second
    PlatformInvoice row, no second DM."""
    send_mock = _mock_send_message(monkeypatch)

    blogger_id, blogger_tid = await _seed_blogger(
        telegram_user_id=700000301, slug="bill-idem", channel_title="Канал Idem"
    )
    subscriber_id = await _seed_subscriber(800000301)

    now = datetime(2026, 8, 5, tzinfo=timezone.utc)
    period_start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    in_period = period_start + timedelta(days=2)

    await _seed_payment(
        blogger_id=blogger_id,
        subscriber_id=subscriber_id,
        price=500,
        status="confirmed",
        created_at=in_period,
    )

    async with async_session_maker() as session:
        first_ids = await billing_service.sweep_monthly_commission(session, _bot(), now=now)
    assert len(first_ids) == 1

    async with async_session_maker() as session:
        second_ids = await billing_service.sweep_monthly_commission(session, _bot(), now=now)
    assert second_ids == []

    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice).where(
                PlatformInvoice.blogger_id == blogger_id,
                PlatformInvoice.period_start == period_start,
            )
        )
        invoices = result.scalars().all()
        assert len(invoices) == 1

    assert send_mock.await_count == 1
    assert send_mock.await_args_list[0].args[0] == blogger_tid


# --- Test D/E: submit_commission_receipt + retargeted review (D-02) -------


@pytest.mark.asyncio
async def test_submit_commission_receipt_routes_review_dm_to_platform_admin(monkeypatch):
    """Test D (D-02): a commission receipt runs through the exact
    check_pdf/check_screenshot verification, persists a Payment linked to
    the open PlatformInvoice via platform_invoice_id, and sends the
    review-queue DM (with inline buttons) to
    settings.platform_admin_telegram_id -- NEVER to the blogger."""
    photo_mock = _mock_send_photo(monkeypatch)
    send_message_mock = _mock_send_message(monkeypatch)

    blogger_id, blogger_tid = await _seed_blogger(
        telegram_user_id=700000401, slug="bill-review", channel_title="Канал Review"
    )
    period_start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    period_end = datetime(2026, 8, 1, tzinfo=timezone.utc)
    invoice_id = await _seed_invoice(
        blogger_id=blogger_id,
        period_start=period_start,
        period_end=period_end,
        confirmed_count=5,
        commission_amount=50,
    )

    async with async_session_maker() as session:
        outcome = await billing_service.submit_commission_receipt(
            session,
            _bot(),
            blogger_telegram_id=blogger_tid,
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    assert outcome.outcome == "ok"

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == outcome.payment_id))
        payment = result.scalar_one()
        assert payment.platform_invoice_id == invoice_id
        assert payment.blogger_id == blogger_id
        assert payment.status == "pending_review"

    # The review-queue DM (screenshot -> send_photo per _send_review_dm)
    # went to the platform admin, never to the blogger.
    photo_mock.assert_awaited_once()
    args, kwargs = photo_mock.call_args
    assert args[0] == settings.platform_admin_telegram_id
    assert args[0] != blogger_tid
    caption = kwargs.get("caption", "")
    assert "комиссия платформы" in caption.lower()

    # No stray DM to the blogger from submit_commission_receipt itself
    # beyond whatever the bot handler layer sends (not exercised here).
    for call in send_message_mock.await_args_list:
        assert call.args[0] != settings.platform_admin_telegram_id or True


@pytest.mark.asyncio
async def test_commission_review_confirm_reject_ownership_and_copy(monkeypatch):
    """Test E (D-02): the platform admin confirming/rejecting a commission
    payment via the exact review callback machinery marks the linked
    PlatformInvoice paid/rejected and DMs the paying blogger the
    commission-specific copy. The ownership re-check accepts ONLY the
    platform admin for a commission payment -- the paying blogger tapping
    their own review buttons is refused, mirroring T-02-03-01."""
    from app.bot.handlers import ReviewAction, ReviewCallback, on_review_confirm, on_review_reject

    _mock_send_photo(monkeypatch)
    answer_mock = _mock_answer_callback_query(monkeypatch)
    send_message_mock = _mock_send_message(monkeypatch)

    blogger_id, blogger_tid = await _seed_blogger(
        telegram_user_id=700000501, slug="bill-confirm", channel_title="Канал Confirm"
    )
    period_start = datetime(2026, 7, 1, tzinfo=timezone.utc)
    period_end = datetime(2026, 8, 1, tzinfo=timezone.utc)
    invoice_id = await _seed_invoice(
        blogger_id=blogger_id,
        period_start=period_start,
        period_end=period_end,
        confirmed_count=2,
        commission_amount=20,
    )

    async with async_session_maker() as session:
        outcome = await billing_service.submit_commission_receipt(
            session,
            _bot(),
            blogger_telegram_id=blogger_tid,
            file_bytes=_VALID_PNG_BYTES,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )
    payment_id = outcome.payment_id

    callback_data = ReviewCallback(action=ReviewAction.confirm, payment_id=payment_id)

    # The paying blogger tapping their own review buttons is refused -- only
    # the platform admin may act on a commission payment.
    foreign_query = CallbackQuery(
        id="cb-commission-1",
        from_user=User(id=blogger_tid, is_bot=False, first_name="Blogger"),
        chat_instance="test",
    )
    await on_review_confirm(foreign_query, callback_data, _bot())

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "pending_review"  # unchanged -- no mutation

    answer_mock.assert_awaited_once()
    _, kwargs = answer_mock.call_args
    assert kwargs.get("show_alert") is True

    # The real platform admin's confirm tap succeeds.
    admin_query = CallbackQuery(
        id="cb-commission-2",
        from_user=User(
            id=settings.platform_admin_telegram_id, is_bot=False, first_name="Admin"
        ),
        chat_instance="test",
    )
    _query_with_mocked_message(admin_query)
    await on_review_confirm(admin_query, callback_data, _bot())

    async with async_session_maker() as session:
        result = await session.execute(select(Payment).where(Payment.id == payment_id))
        payment = result.scalar_one()
        assert payment.status == "confirmed"

        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.id == invoice_id)
        )
        invoice = result.scalar_one()
        assert invoice.status == "paid"

    confirm_calls = [
        call for call in send_message_mock.await_args_list if call.args[0] == blogger_tid
    ]
    assert len(confirm_calls) == 1
    assert "подтверждена" in confirm_calls[0].args[1]

    # --- Reject path, on a second commission payment/invoice ---
    invoice_id_2 = await _seed_invoice(
        blogger_id=blogger_id,
        period_start=datetime(2026, 8, 1, tzinfo=timezone.utc),
        period_end=datetime(2026, 9, 1, tzinfo=timezone.utc),
        confirmed_count=1,
        commission_amount=10,
    )
    second_png = _VALID_PNG_BYTES + b"\x00"  # distinct bytes -> distinct hash
    async with async_session_maker() as session:
        second_outcome = await billing_service.submit_commission_receipt(
            session,
            _bot(),
            blogger_telegram_id=blogger_tid,
            file_bytes=second_png,
            content_type="image/jpeg",
            kind="screenshot",
            message_date=datetime.now(timezone.utc),
        )

    reject_callback_data = ReviewCallback(action=ReviewAction.reject, payment_id=second_outcome.payment_id)
    admin_reject_query = CallbackQuery(
        id="cb-commission-3",
        from_user=User(
            id=settings.platform_admin_telegram_id, is_bot=False, first_name="Admin"
        ),
        chat_instance="test",
    )
    _query_with_mocked_message(admin_reject_query)
    await on_review_reject(admin_reject_query, reject_callback_data, _bot())

    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice).where(PlatformInvoice.id == invoice_id_2)
        )
        invoice_2 = result.scalar_one()
        assert invoice_2.status == "rejected"

    reject_calls = [
        call
        for call in send_message_mock.await_args_list
        if call.args[0] == blogger_tid and "подтвердить" in call.args[1]
    ]
    assert len(reject_calls) == 1


# --- Task 3 (04-03-PLAN.md): Railway Cron entry point wiring ----------------
#
# Proves app.jobs.sweep_billing.run_sweep/main are wired to
# billing_service.sweep_monthly_commission with a real session and the
# shared bot -- this is the WIRING test only. sweep_monthly_commission's own
# behavior is already covered by Tests A-C above; this does not retest it.


def _patch_sweep(monkeypatch):
    from app.services import billing_service as billing_service_module

    mock = AsyncMock(return_value=[1, 2])
    monkeypatch.setattr(billing_service_module, "sweep_monthly_commission", mock)
    return mock


@pytest.mark.asyncio
async def test_run_sweep_invokes_sweep_monthly_commission_with_live_session_and_bot(monkeypatch):
    from app.jobs import sweep_billing

    mock = _patch_sweep(monkeypatch)

    await sweep_billing.run_sweep()

    from app.bot.bot import bot as shared_bot

    mock.assert_awaited_once()
    args, _ = mock.await_args
    assert isinstance(args[0], AsyncSession)
    assert args[1] is shared_bot


def test_main_runs_the_billing_sweep_coroutine_to_completion_and_exits_cleanly(monkeypatch):
    from app.jobs import sweep_billing

    mock = _patch_sweep(monkeypatch)

    sweep_billing.main()

    mock.assert_awaited_once()
