"""Tests for the four RENEW-01/02/03 daily sweeps + the renewal-extension
branch of confirm_payment() -- Plan 03-03.

Covers:
- Test A (RENEW-01 reminders): sweep_three_day_reminders sends the
  auto-renew-ON or -OFF copy depending on Subscription.auto_renew for a
  subscription expiring within the 3-day window, stamps reminder_sent_at,
  is idempotent (already-reminded row untouched), and ignores a subscription
  expiring further out (5 days).
- Test B (RENEW-02 request): sweep_renewal_requests sends the renewal
  payment-request copy (current blogger price + payment link) only for
  auto_renew=True subscriptions expiring "tomorrow", stamps
  renewal_requested_at, and is idempotent.
- Test C (RENEW-03 grace start): sweep_expiry_to_grace flips a
  past-expires_at active subscription to status "grace", sets
  grace_deadline = expires_at + RENEWAL_GRACE_WINDOW (anchored to the
  subscription's real expiry instant, not to the sweep run's "now" --
  REVIEW.md WR-01), sends the grace-start copy, and never calls
  bot.ban_chat_member (D-03: access continues).
- Test D (RENEW-03 grace lapse): sweep_renewal_grace mirrors
  sweep_expired_resubmissions -- revokes (bot.ban_chat_member) + notifies +
  marks "revoked" a "grace" subscription whose grace_deadline has lapsed,
  and leaves a still-in-window grace subscription untouched.
- Test E (renewal extension): confirm_payment() extends expires_at by one
  SUBSCRIPTION_PERIOD, clears grace_deadline, resets the reminder/request
  guards, and sets status "active" for a renewal (subscription in grace, or
  expiring); an initial confirm (expiry far in the future) does not extend;
  and (REVIEW.md WR-02) confirming a payment against an already-"revoked"
  Subscription leaves that Subscription row untouched (still "revoked",
  expires_at unchanged) since confirm_payment cannot itself re-grant
  channel access -- only marks the Payment "confirmed".
- Test F (Phase 5 Plan 04, D-10): two subscriptions belonging to two
  different bloggers in one sweep run send through two different resolved
  bot instances, never one shared bot; and a blogger whose bot cannot be
  resolved (BloggerBotNotConfiguredError) is skipped gracefully -- the
  sweep still processes every other blogger in the same run.

This is the RED step (TDD Task 1): sweep_three_day_reminders,
sweep_renewal_requests, sweep_expiry_to_grace, sweep_renewal_grace, the five
notification-copy constants, RENEWAL_GRACE_WINDOW, and confirm_payment's
renewal-extension branch do not exist yet -- these tests are expected to
fail with an AttributeError/ImportError, not a test-internal error. Task 2
makes them pass.

Phase 5 Plan 04 (D-10) migration: the five sweeps no longer take a shared
`bot: Bot` parameter -- each resolves `blogger_bot_service.get_blogger_bot`
per iteration instead. Tests here monkeypatch
`subscription_service.blogger_bot_service.get_blogger_bot` to resolve to the
same mocked platform `bot` instance (app.bot.bot.bot) for every blogger
seeded in this file, UNLESS a test specifically exercises multi-bot
resolution (Test F) or unresolvable-bot skip (Test F) -- this keeps every
other test's existing send/revoke assertions (mocked on `_bot()`) valid
without needing a real per-blogger BloggerBot row + Fernet-encrypted token
for every seed helper call in this file (that resolution path is already
covered end-to-end by tests/test_blogger_bot.py).
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from app.db.models import Blogger, ChannelLink, Payment, Subscription
from app.db.session import async_session_maker
from app.services import blogger_bot as blogger_bot_service
from app.services import blogger_service, subscriber_service


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_send_message(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=None)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


def _mock_ban_chat_member(monkeypatch) -> AsyncMock:
    mock = AsyncMock(return_value=True)
    monkeypatch.setattr(_bot(), "ban_chat_member", mock)
    return mock


def _mock_get_blogger_bot(monkeypatch, resolver=None) -> AsyncMock:
    """D-10: monkeypatches subscription_service's resolver so every sweep
    call in this file resolves to the mocked platform `bot()` instance by
    default (single-bot tests, unaffected by the per-blogger resolution
    plumbing being exercised), or to a custom `resolver(session, blogger_id)`
    coroutine function for tests that need distinct bot instances / a
    simulated resolution failure per blogger_id (Test F)."""
    from app.services import subscription_service

    async def _default(session, blogger_id):
        return _bot()

    mock = AsyncMock(side_effect=resolver or _default)
    monkeypatch.setattr(subscription_service.blogger_bot_service, "get_blogger_bot", mock)
    return mock


async def _seed_blogger_with_channel(
    *, telegram_user_id: int, slug: str, price: int, chat_id: int, channel_title: str
) -> int:
    """Mirrors tests/test_cabinet_detail.py's helper of the same name."""
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.price = price
        blogger.slug = slug
        blogger.channel_title = channel_title
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)

        session.add(ChannelLink(chat_id=chat_id, blogger_id=blogger.id))
        await session.commit()
        return blogger.id


async def _set_payment_link(blogger_id: int, payment_link: str) -> None:
    async with async_session_maker() as session:
        result = await session.execute(select(Blogger).where(Blogger.id == blogger_id))
        blogger = result.scalar_one()
        blogger.payment_link = payment_link
        session.add(blogger)
        await session.commit()


async def _seed_subscription(
    *,
    blogger_id: int,
    subscriber_telegram_id: int,
    price: int,
    status: str = "active",
    auto_renew: bool = True,
    expires_at: datetime | None = None,
    grace_deadline: datetime | None = None,
) -> int:
    """Mirrors tests/test_cabinet_detail.py's helper of the same name."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, subscriber_telegram_id
        )
        subscription = Subscription(
            blogger_id=blogger_id,
            subscriber_id=subscriber.id,
            price_paid=price,
            status=status,
            auto_renew=auto_renew,
            expires_at=expires_at,
            grace_deadline=grace_deadline,
        )
        session.add(subscription)
        await session.commit()
        await session.refresh(subscription)
        return subscription.id


async def _set_subscription_field(subscription_id: int, **fields) -> None:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        subscription = result.scalar_one()
        for key, value in fields.items():
            setattr(subscription, key, value)
        session.add(subscription)
        await session.commit()


async def _get_subscription(subscription_id: int) -> Subscription:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.id == subscription_id)
        )
        return result.scalar_one()


async def _seed_payment(*, blogger_id: int, subscriber_id: int, price: int) -> int:
    """Seeds a minimal Payment row directly via the ORM (bypassing
    receipt_service, which this test doesn't need) -- confirm_payment only
    reads payment.blogger_id/subscriber_id to resolve the linked
    Subscription, so the receipt content itself is irrelevant here."""
    async with async_session_maker() as session:
        payment = Payment(
            subscriber_id=subscriber_id,
            blogger_id=blogger_id,
            price_snapshot=price,
            kind="screenshot",
            file_bytes=b"\x00",
            file_content_type="image/jpeg",
            status="pending_review",
            message_date=datetime.now(timezone.utc),
        )
        session.add(payment)
        await session.commit()
        await session.refresh(payment)
        return payment.id


@pytest.mark.asyncio
async def test_sweep_three_day_reminders_sends_by_autorenew_and_is_idempotent(monkeypatch):
    """Test A (RENEW-01)."""
    from app.services import subscription_service

    send_mock = _mock_send_message(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)
    now = datetime.now(timezone.utc)

    blogger_on_id = await _seed_blogger_with_channel(
        telegram_user_id=820000101, slug="renew-on-3d", price=500,
        chat_id=-1005555000101, channel_title="Канал ON-3d",
    )
    sub_on_tid = 820000201
    await _seed_subscription(
        blogger_id=blogger_on_id, subscriber_telegram_id=sub_on_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )

    blogger_off_id = await _seed_blogger_with_channel(
        telegram_user_id=820000102, slug="renew-off-3d", price=500,
        chat_id=-1005555000102, channel_title="Канал OFF-3d",
    )
    sub_off_tid = 820000202
    await _seed_subscription(
        blogger_id=blogger_off_id, subscriber_telegram_id=sub_off_tid, price=500,
        status="active", auto_renew=False, expires_at=now + timedelta(days=2, hours=12),
    )

    blogger_already_id = await _seed_blogger_with_channel(
        telegram_user_id=820000103, slug="renew-already-3d", price=500,
        chat_id=-1005555000103, channel_title="Канал Already",
    )
    sub_already_tid = 820000203
    sub_already_id = await _seed_subscription(
        blogger_id=blogger_already_id, subscriber_telegram_id=sub_already_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )
    await _set_subscription_field(sub_already_id, reminder_sent_at=now - timedelta(days=1))

    blogger_far_id = await _seed_blogger_with_channel(
        telegram_user_id=820000104, slug="renew-far", price=500,
        chat_id=-1005555000104, channel_title="Канал Far",
    )
    sub_far_tid = 820000204
    sub_far_id = await _seed_subscription(
        blogger_id=blogger_far_id, subscriber_telegram_id=sub_far_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=5),
    )

    async with async_session_maker() as session:
        await subscription_service.sweep_three_day_reminders(session, now=now)

    sent_texts = {call.args[0]: call.args[1] for call in send_mock.await_args_list}
    assert sub_on_tid in sent_texts
    assert sent_texts[sub_on_tid] == subscription_service._REMINDER_3D_AUTORENEW_ON_MESSAGE.format(
        blogger_name="Канал ON-3d", price=500
    )
    assert sub_off_tid in sent_texts
    assert sent_texts[sub_off_tid] == subscription_service._REMINDER_3D_AUTORENEW_OFF_MESSAGE.format(
        blogger_name="Канал OFF-3d", price=500
    )
    assert sub_already_tid not in sent_texts
    assert sub_far_tid not in sent_texts

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_on_id)
        )
        assert result.scalar_one().reminder_sent_at is not None

        result = await session.execute(
            select(Subscription).where(Subscription.id == sub_far_id)
        )
        assert result.scalar_one().reminder_sent_at is None


@pytest.mark.asyncio
async def test_sweep_renewal_requests_sends_only_for_autorenew_on_and_is_idempotent(monkeypatch):
    """Test B (RENEW-02)."""
    from app.services import subscription_service

    send_mock = _mock_send_message(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)
    now = datetime.now(timezone.utc)

    blogger_on_id = await _seed_blogger_with_channel(
        telegram_user_id=820000301, slug="req-on", price=700,
        chat_id=-1005555000301, channel_title="Канал Req ON",
    )
    await _set_payment_link(blogger_on_id, "https://pay.example/on")
    sub_on_tid = 820000401
    await _seed_subscription(
        blogger_id=blogger_on_id, subscriber_telegram_id=sub_on_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(hours=20),
    )

    blogger_off_id = await _seed_blogger_with_channel(
        telegram_user_id=820000302, slug="req-off", price=700,
        chat_id=-1005555000302, channel_title="Канал Req OFF",
    )
    sub_off_tid = 820000402
    await _seed_subscription(
        blogger_id=blogger_off_id, subscriber_telegram_id=sub_off_tid, price=500,
        status="active", auto_renew=False, expires_at=now + timedelta(hours=20),
    )

    blogger_already_id = await _seed_blogger_with_channel(
        telegram_user_id=820000303, slug="req-already", price=700,
        chat_id=-1005555000303, channel_title="Канал Req Already",
    )
    sub_already_tid = 820000403
    sub_already_id = await _seed_subscription(
        blogger_id=blogger_already_id, subscriber_telegram_id=sub_already_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(hours=20),
    )
    await _set_subscription_field(sub_already_id, renewal_requested_at=now - timedelta(hours=1))

    async with async_session_maker() as session:
        await subscription_service.sweep_renewal_requests(session, now=now)

    sent_texts = {call.args[0]: call.args[1] for call in send_mock.await_args_list}
    assert sub_on_tid in sent_texts
    expected = subscription_service._RENEWAL_REQUEST_MESSAGE.format(
        blogger_name="Канал Req ON", price=700, payment_link="https://pay.example/on"
    )
    assert sent_texts[sub_on_tid] == expected
    assert sub_off_tid not in sent_texts
    assert sub_already_tid not in sent_texts

    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription).where(Subscription.blogger_id == blogger_on_id)
        )
        assert result.scalar_one().renewal_requested_at is not None


@pytest.mark.asyncio
async def test_sweep_expiry_to_grace_starts_grace_without_revoking(monkeypatch):
    """Test C (RENEW-03 grace start)."""
    from app.services import subscription_service

    send_mock = _mock_send_message(monkeypatch)
    ban_mock = _mock_ban_chat_member(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)
    now = datetime.now(timezone.utc)

    blogger_id = await _seed_blogger_with_channel(
        telegram_user_id=820000501, slug="grace-start", price=500,
        chat_id=-1005555000501, channel_title="Канал Grace Start",
    )
    sub_tid = 820000601
    expires_at = now - timedelta(hours=2)
    subscription_id = await _seed_subscription(
        blogger_id=blogger_id, subscriber_telegram_id=sub_tid, price=500,
        status="active", auto_renew=True, expires_at=expires_at,
    )

    async with async_session_maker() as session:
        started_ids = await subscription_service.sweep_expiry_to_grace(session, now=now)

    assert subscription_id in started_ids
    ban_mock.assert_not_awaited()
    send_mock.assert_awaited_once()
    args, _ = send_mock.await_args
    assert args[0] == sub_tid
    assert args[1] == subscription_service._GRACE_START_MESSAGE.format(
        blogger_name="Канал Grace Start"
    )

    subscription = await _get_subscription(subscription_id)
    assert subscription.status == "grace"
    assert subscription.grace_deadline is not None
    # WR-01: grace_deadline is anchored to expires_at (the subscription's
    # real expiry instant), not to `now` (the sweep run's execution time) --
    # otherwise a delayed cron run would grant a fresh 24h window instead
    # of a deadline that reflects the actual 24h-from-expiry policy.
    delta = (
        subscription.grace_deadline - expires_at
    ) - subscription_service.RENEWAL_GRACE_WINDOW
    assert abs(delta.total_seconds()) < 1


@pytest.mark.asyncio
async def test_sweep_renewal_grace_revokes_lapsed_and_leaves_in_window_untouched(monkeypatch):
    """Test D (RENEW-03 terminal, mirrors sweep_expired_resubmissions)."""
    from app.services import subscription_service

    send_mock = _mock_send_message(monkeypatch)
    ban_mock = _mock_ban_chat_member(monkeypatch)
    _mock_get_blogger_bot(monkeypatch)
    now = datetime.now(timezone.utc)

    blogger_lapsed_id = await _seed_blogger_with_channel(
        telegram_user_id=820000701, slug="grace-lapsed", price=500,
        chat_id=-1005555000701, channel_title="Канал Lapsed",
    )
    sub_lapsed_tid = 820000801
    subscription_lapsed_id = await _seed_subscription(
        blogger_id=blogger_lapsed_id, subscriber_telegram_id=sub_lapsed_tid, price=500,
        status="grace", auto_renew=True,
        expires_at=now - timedelta(hours=25),
        grace_deadline=now - timedelta(hours=1),
    )

    blogger_window_id = await _seed_blogger_with_channel(
        telegram_user_id=820000702, slug="grace-window", price=500,
        chat_id=-1005555000702, channel_title="Канал Window",
    )
    sub_window_tid = 820000802
    subscription_window_id = await _seed_subscription(
        blogger_id=blogger_window_id, subscriber_telegram_id=sub_window_tid, price=500,
        status="grace", auto_renew=True,
        expires_at=now - timedelta(hours=1),
        grace_deadline=now + timedelta(hours=23),
    )

    async with async_session_maker() as session:
        revoked_ids = await subscription_service.sweep_renewal_grace(session, now=now)

    assert subscription_lapsed_id in revoked_ids
    assert subscription_window_id not in revoked_ids

    ban_mock.assert_awaited_once()
    _, ban_kwargs = ban_mock.call_args
    assert ban_kwargs.get("user_id") == sub_lapsed_tid

    send_mock.assert_awaited_once()
    args, _ = send_mock.await_args
    assert args[0] == sub_lapsed_tid
    assert args[1] == subscription_service._GRACE_LAPSED_MESSAGE.format(
        blogger_name="Канал Lapsed"
    )

    lapsed = await _get_subscription(subscription_lapsed_id)
    assert lapsed.status == "revoked"
    window = await _get_subscription(subscription_window_id)
    assert window.status == "grace"  # untouched


@pytest.mark.asyncio
async def test_confirm_payment_extends_period_for_renewal_but_not_for_initial_confirm():
    """Test E (renewal extension)."""
    from app.services import subscription_service

    now = datetime.now(timezone.utc)

    # Case 1: renewal while in grace -- extends, clears grace, resets guards.
    blogger_grace_id = await _seed_blogger_with_channel(
        telegram_user_id=820000901, slug="confirm-grace", price=500,
        chat_id=-1005555000901, channel_title="Канал Confirm Grace",
    )
    sub_grace_tid = 820001001
    subscription_grace_id = await _seed_subscription(
        blogger_id=blogger_grace_id, subscriber_telegram_id=sub_grace_tid, price=500,
        status="grace", auto_renew=True,
        expires_at=now - timedelta(hours=10),
        grace_deadline=now + timedelta(hours=14),
    )
    await _set_subscription_field(
        subscription_grace_id,
        reminder_sent_at=now - timedelta(days=1),
        renewal_requested_at=now - timedelta(hours=20),
    )
    grace_subscriber_id = (await _get_subscription(subscription_grace_id)).subscriber_id
    grace_payment_id = await _seed_payment(
        blogger_id=blogger_grace_id, subscriber_id=grace_subscriber_id, price=500
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, grace_payment_id)
        await subscription_service.confirm_payment(session, payment)

    renewed = await _get_subscription(subscription_grace_id)
    assert renewed.status == "active"
    assert renewed.grace_deadline is None
    assert renewed.reminder_sent_at is None
    assert renewed.renewal_requested_at is None
    assert renewed.expires_at is not None
    extension_delta = (renewed.expires_at - now) - subscription_service.SUBSCRIPTION_PERIOD
    assert abs(extension_delta.total_seconds()) < 5

    # Case 2: renewal while merely "expiring" (still active, not yet grace).
    blogger_expiring_id = await _seed_blogger_with_channel(
        telegram_user_id=820000902, slug="confirm-expiring", price=500,
        chat_id=-1005555000902, channel_title="Канал Confirm Expiring",
    )
    sub_expiring_tid = 820001002
    expiring_old_expiry = now + timedelta(days=1)
    subscription_expiring_id = await _seed_subscription(
        blogger_id=blogger_expiring_id, subscriber_telegram_id=sub_expiring_tid, price=500,
        status="active", auto_renew=True, expires_at=expiring_old_expiry,
    )
    expiring_subscriber_id = (await _get_subscription(subscription_expiring_id)).subscriber_id
    expiring_payment_id = await _seed_payment(
        blogger_id=blogger_expiring_id, subscriber_id=expiring_subscriber_id, price=500
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, expiring_payment_id)
        await subscription_service.confirm_payment(session, payment)

    renewed_expiring = await _get_subscription(subscription_expiring_id)
    assert renewed_expiring.status == "active"
    assert renewed_expiring.expires_at > expiring_old_expiry  # extended forward by one period

    # Case 3: initial confirm (expiry far in the future) does NOT extend.
    blogger_initial_id = await _seed_blogger_with_channel(
        telegram_user_id=820000903, slug="confirm-initial", price=500,
        chat_id=-1005555000903, channel_title="Канал Confirm Initial",
    )
    sub_initial_tid = 820001003
    original_expiry = now + subscription_service.SUBSCRIPTION_PERIOD
    subscription_initial_id = await _seed_subscription(
        blogger_id=blogger_initial_id, subscriber_telegram_id=sub_initial_tid, price=500,
        status="provisional", auto_renew=True, expires_at=original_expiry,
    )
    initial_subscriber_id = (await _get_subscription(subscription_initial_id)).subscriber_id
    initial_payment_id = await _seed_payment(
        blogger_id=blogger_initial_id, subscriber_id=initial_subscriber_id, price=500
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, initial_payment_id)
        await subscription_service.confirm_payment(session, payment)

    unchanged = await _get_subscription(subscription_initial_id)
    assert unchanged.status == "active"
    assert abs((unchanged.expires_at - original_expiry).total_seconds()) < 1  # unchanged

    # Case 4 (WR-02): a Payment confirmed against an already-"revoked"
    # Subscription must NOT flip it back to "active" -- confirm_payment has
    # no `bot` parameter and cannot re-grant channel access itself, so doing
    # so would report a healthy subscription while the subscriber is still
    # banned from the channel. The Payment itself still becomes "confirmed"
    # (the review outcome is recorded), but the Subscription row is left
    # exactly as it was.
    blogger_revoked_id = await _seed_blogger_with_channel(
        telegram_user_id=820000904, slug="confirm-revoked", price=500,
        chat_id=-1005555000904, channel_title="Канал Confirm Revoked",
    )
    sub_revoked_tid = 820001004
    revoked_expiry = now - timedelta(days=6)
    subscription_revoked_id = await _seed_subscription(
        blogger_id=blogger_revoked_id, subscriber_telegram_id=sub_revoked_tid, price=500,
        status="revoked", auto_renew=True, expires_at=revoked_expiry,
    )
    revoked_subscriber_id = (await _get_subscription(subscription_revoked_id)).subscriber_id
    revoked_payment_id = await _seed_payment(
        blogger_id=blogger_revoked_id, subscriber_id=revoked_subscriber_id, price=500
    )

    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, revoked_payment_id)
        await subscription_service.confirm_payment(session, payment)
        await session.refresh(payment)
        assert payment.status == "confirmed"

    still_revoked = await _get_subscription(subscription_revoked_id)
    assert still_revoked.status == "revoked"
    assert abs((still_revoked.expires_at - revoked_expiry).total_seconds()) < 1


@pytest.mark.asyncio
async def test_two_bloggers_reminders_send_through_two_different_bot_instances(monkeypatch):
    """Test F part 1 (Phase 5 Plan 04, D-10): two subscriptions belonging to
    two different bloggers in one sweep_three_day_reminders run send through
    two DISTINCT resolved bot instances -- never one shared bot for the
    whole run."""
    from app.services import subscription_service

    now = datetime.now(timezone.utc)

    blogger_a_id = await _seed_blogger_with_channel(
        telegram_user_id=820001101, slug="multibot-a", price=500,
        chat_id=-1005555001101, channel_title="Канал Multibot A",
    )
    sub_a_tid = 820001201
    await _seed_subscription(
        blogger_id=blogger_a_id, subscriber_telegram_id=sub_a_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )

    blogger_b_id = await _seed_blogger_with_channel(
        telegram_user_id=820001102, slug="multibot-b", price=500,
        chat_id=-1005555001102, channel_title="Канал Multibot B",
    )
    sub_b_tid = 820001202
    await _seed_subscription(
        blogger_id=blogger_b_id, subscriber_telegram_id=sub_b_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )

    bot_a = AsyncMock(name="blogger_a_bot")
    bot_b = AsyncMock(name="blogger_b_bot")
    bot_by_blogger_id = {blogger_a_id: bot_a, blogger_b_id: bot_b}

    async def _resolver(session, blogger_id):
        return bot_by_blogger_id[blogger_id]

    _mock_get_blogger_bot(monkeypatch, resolver=_resolver)

    async with async_session_maker() as session:
        await subscription_service.sweep_three_day_reminders(session, now=now)

    bot_a.send_message.assert_awaited_once()
    bot_b.send_message.assert_awaited_once()
    assert bot_a.send_message.await_args.args[0] == sub_a_tid
    assert bot_b.send_message.await_args.args[0] == sub_b_tid
    # The two resolved bot instances are genuinely distinct objects.
    assert bot_a is not bot_b


@pytest.mark.asyncio
async def test_unresolvable_blogger_bot_is_skipped_without_aborting_the_sweep(monkeypatch):
    """Test F part 2 (T-05-04-02): a blogger whose bot cannot be resolved
    (BloggerBotNotConfiguredError -- no active BloggerBot row / revoked) is
    skipped gracefully (logged, no crash, no send) -- while the OTHER
    blogger's subscription in the same run is still fully processed."""
    from app.services import subscription_service

    now = datetime.now(timezone.utc)

    blogger_broken_id = await _seed_blogger_with_channel(
        telegram_user_id=820001103, slug="multibot-broken", price=500,
        chat_id=-1005555001103, channel_title="Канал Multibot Broken",
    )
    sub_broken_id = 820001203
    broken_subscription_id = await _seed_subscription(
        blogger_id=blogger_broken_id, subscriber_telegram_id=sub_broken_id, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )

    blogger_ok_id = await _seed_blogger_with_channel(
        telegram_user_id=820001104, slug="multibot-ok", price=500,
        chat_id=-1005555001104, channel_title="Канал Multibot OK",
    )
    sub_ok_tid = 820001204
    await _seed_subscription(
        blogger_id=blogger_ok_id, subscriber_telegram_id=sub_ok_tid, price=500,
        status="active", auto_renew=True, expires_at=now + timedelta(days=2, hours=12),
    )

    bot_ok = AsyncMock(name="blogger_ok_bot")

    async def _resolver(session, blogger_id):
        if blogger_id == blogger_broken_id:
            raise blogger_bot_service.BloggerBotNotConfiguredError(blogger_id)
        return bot_ok

    _mock_get_blogger_bot(monkeypatch, resolver=_resolver)

    async with async_session_maker() as session:
        # Must not raise -- the sweep run completes for every other blogger.
        reminded_ids = await subscription_service.sweep_three_day_reminders(session, now=now)

    bot_ok.send_message.assert_awaited_once()
    assert bot_ok.send_message.await_args.args[0] == sub_ok_tid

    # The unresolvable blogger's subscription is still stamped/counted --
    # sweep_three_day_reminders's own established "best-effort send, always
    # stamp" discipline (mirrors a swallowed TelegramAPIError) -- but no send
    # was ever attempted for it.
    assert broken_subscription_id in reminded_ids


def test_reminder_3d_messages_contain_no_stale_autorenewal_vocabulary():
    """Copy-regression guard (quick-260803-7ja Task 3): neither 3-day
    reminder constant may claim anything renews automatically, in any case
    form -- both are manual-renewal prompts."""
    from app.services import subscription_service

    needle = "автопродл"
    assert needle not in subscription_service._REMINDER_3D_AUTORENEW_ON_MESSAGE.lower()
    assert needle not in subscription_service._REMINDER_3D_AUTORENEW_OFF_MESSAGE.lower()


@pytest.mark.skipif(
    not (Path(__file__).resolve().parent.parent / ".planning" / "phases"
         / "03-subscription-lifecycle-cabinet" / "03-UI-SPEC.md").exists(),
    reason="03-UI-SPEC.md not present in this checkout (no .planning/ directory)",
)
def test_reminder_3d_messages_match_ui_spec_verbatim():
    """SPEC-sync guard (quick-260803-7ja Task 3): pins the two 3-day
    reminder constants to their 03-UI-SPEC.md Bot Message Components rows
    so code and SPEC cannot silently drift apart again."""
    from app.services import subscription_service

    spec_path = (
        Path(__file__).resolve().parent.parent / ".planning" / "phases"
        / "03-subscription-lifecycle-cabinet" / "03-UI-SPEC.md"
    )
    spec_text = spec_path.read_text(encoding="utf-8")

    assert subscription_service._REMINDER_3D_AUTORENEW_ON_MESSAGE in spec_text
    assert subscription_service._REMINDER_3D_AUTORENEW_OFF_MESSAGE in spec_text
