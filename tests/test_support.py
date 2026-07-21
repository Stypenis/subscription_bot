"""Tests for the subscriber<->blogger support relay (SUPP-01, SUPP-02, D-04,
D-05) -- Plan 04-02.

Covers:
- Test A (SUPP-01 forward): submit_support_message() persists a
  SupportMessage row and forwards a DM to the blogger's telegram_user_id
  identifying the sender (by subscriber id, never their raw Telegram
  contact) and carrying the message text verbatim; the DM's message_id is
  stored as forwarded_message_id.
- Test B (SUPP-02/D-05 rate limit, server-side): a second
  submit_support_message() for the same (subscriber, blogger) within 10
  minutes raises SupportRateLimitedError and sends NO forward DM; after the
  window passes a new message is accepted. POST /api/subscriber/support
  returns 429 with the "подождите N минут" copy on the blocked call and 200
  on the first.
- Test C (D-04 reply relay): a stored SupportMessage's forwarded_message_id
  matched by an incoming reply from the OWNING blogger relays "Ответ от
  блогера {name}: {reply_text}" to the original subscriber and stamps
  replied_at.
- Test D (D-04 no-leak): a reply whose reply_to_message.message_id matches
  no SupportMessage is a silent no-op; a reply to a tracked message from a
  user who is NOT that message's owning blogger is also a silent no-op --
  the reply never reaches any subscriber.
- Test E (D-05 replies never rate-limited): the blogger's reply-relay path
  never touches the subscriber rate limit -- two replies to the same
  tracked message, seconds apart, both relay successfully.

This is the RED step (TDD Task 1): SupportMessage, support_service, the
POST route, and the reply-relay handler do not exist yet -- this file is
expected to fail collection/execution with a ModuleNotFoundError/
ImportError/AttributeError/404, not a test-internal error. Task 2 makes
these tests pass.

Quick task 260721-kxc adds the blogger -> platform-admin one-way support
path (submit_blogger_support_message), a completely separate table/flow
from everything above:
- Test F (persist-then-notify happy path): with platform_admin_telegram_id
  set + a mocked send, a BloggerSupportMessage row is committed AND the DM
  targets platform_admin_telegram_id with text containing the blogger's
  channel_title/telegram_user_id and the message.
- Test G (platform_admin_telegram_id is None guard): the row is still
  persisted and the function returns normally without crashing and
  without attempting a send.
- Test H (blogger resolution): an unknown blogger_telegram_id raises
  NoTargetBloggerError (-> 404 at POST /api/blogger/support).

Quick task 260721-lsr adds a blogger<->admin reply-relay one level up the
chain from the subscriber<->blogger relay above (mirrors the SHAPE, not
line-for-line), plus threads the blogger's Telegram @username into the
forwarded admin DM:
- get_blogger_support_message_by_forwarded_id: known/unknown lookup.
- submit_blogger_support_message now stamps forwarded_message_id from the
  admin forward DM's message_id, and the forwarded text includes
  @{username} when known, never the literal "@None" when absent.
- on_blogger_support_reply: the admin's native reply relays "Ответ от
  поддержки: {reply_text}" to the blogger's own chat and stamps
  replied_at; no-ops when the replier isn't platform_admin_telegram_id or
  the reply targets an untracked forwarded_message_id.
- Router/filter disambiguation regression: on_support_reply (the ONLY
  aiogram-registered F.reply_to_message handler) must actually delegate to
  on_blogger_support_reply on a subscriber-lookup miss, not silently
  shadow it -- covered by a reply matching neither table (clean no-op) and
  a reply matching ONLY the blogger table, relayed correctly through
  on_support_reply's own delegation path.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
from aiogram.types import Chat, Message, User

from app.config import settings
from app.db.session import async_session_maker
from app.services import blogger_service, subscriber_service


def _bot():
    from app.bot.bot import bot as bot_instance

    return bot_instance


def _mock_send_message(monkeypatch, message_id: int = 90001) -> AsyncMock:
    """Mocks bot.send_message to return a Message-shaped object carrying a
    message_id -- support_service captures this into forwarded_message_id
    (mirrors _mock_create_invite_link's SimpleNamespace-return style in
    tests/test_receipt_flow.py)."""
    sent = Message(
        message_id=message_id,
        date=datetime.now(timezone.utc),
        chat=Chat(id=1, type="private"),
        text="forwarded",
    )
    mock = AsyncMock(return_value=sent)
    monkeypatch.setattr(_bot(), "send_message", mock)
    return mock


async def _seed_blogger(*, telegram_user_id: int, slug: str) -> int:
    async with async_session_maker() as session:
        blogger = await blogger_service.get_or_create_blogger(session, telegram_user_id)
        blogger.slug = slug
        blogger.channel_title = "Канал " + slug
        session.add(blogger)
        await session.commit()
        await session.refresh(blogger)
        return blogger.id


async def _seed_subscriber(telegram_user_id: int) -> int:
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(session, telegram_user_id)
        return subscriber.id


def _reply_message(*, reply_to_message_id: int | None, from_user_id: int, text: str) -> Message:
    """Constructs a minimal real aiogram Message carrying a
    reply_to_message -- passed directly to on_support_reply(), which is
    called here rather than routed through the Dispatcher (mirrors
    tests/test_review_queue.py's direct-handler-call style for
    on_review_confirm/on_review_reject)."""
    reply_to = None
    if reply_to_message_id is not None:
        reply_to = Message(
            message_id=reply_to_message_id,
            date=datetime.now(timezone.utc),
            chat=Chat(id=999, type="private"),
        )
    return Message(
        message_id=99999,
        date=datetime.now(timezone.utc),
        chat=Chat(id=from_user_id, type="private"),
        text=text,
        from_user=User(id=from_user_id, is_bot=False, first_name="Blogger"),
        reply_to_message=reply_to,
    )


@pytest.mark.asyncio
async def test_submit_support_message_forwards_and_stores_message_id(monkeypatch):
    """Test A (SUPP-01): submit_support_message persists a SupportMessage
    row and forwards a DM to the blogger identifying the sender (by
    subscriber id, never the subscriber's raw Telegram contact) + the
    message text verbatim; forwarded_message_id stores the DM's message_id."""
    from app.db.models import SupportMessage
    from app.services import support_service
    from sqlalchemy import select

    blogger_telegram_id = 700000111
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="support-slug-a")
    subscriber_telegram_id = 700000999
    subscriber_id = await _seed_subscriber(subscriber_telegram_id)

    send_mock = _mock_send_message(monkeypatch, message_id=90101)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-a",
            message_text="У меня не работает ссылка",
        )

    send_mock.assert_awaited_once()
    args, kwargs = send_mock.call_args
    target = args[0] if args else kwargs.get("chat_id")
    assert target == blogger_telegram_id
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert "У меня не работает ссылка" in sent_text
    assert f"№{subscriber_id}" in sent_text
    # The subscriber's raw Telegram contact (their telegram_user_id) is
    # never included in the forwarded copy (D-04).
    assert str(subscriber_telegram_id) not in sent_text

    assert support_msg.forwarded_message_id == 90101

    async with async_session_maker() as session:
        result = await session.execute(
            select(SupportMessage).where(SupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.message_text == "У меня не работает ссылка"
        assert row.forwarded_message_id == 90101


@pytest.mark.asyncio
async def test_second_support_message_within_window_is_rate_limited_server_side(monkeypatch):
    """Test B (SUPP-02/D-05, unit level): a second submit_support_message
    for the same (subscriber, blogger) within 10 minutes raises
    SupportRateLimitedError and sends NO forward DM; after the window
    passes a new message is accepted."""
    from app.services import support_service

    await _seed_blogger(telegram_user_id=700000222, slug="support-slug-b")
    subscriber_telegram_id = 700000888
    await _seed_subscriber(subscriber_telegram_id)

    send_mock = _mock_send_message(monkeypatch, message_id=90201)
    now = datetime.now(timezone.utc)

    async with async_session_maker() as session:
        await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-b",
            message_text="Первое сообщение",
            now=now,
        )
    assert send_mock.await_count == 1

    async with async_session_maker() as session:
        with pytest.raises(support_service.SupportRateLimitedError) as exc_info:
            await support_service.submit_support_message(
                session,
                _bot(),
                telegram_user_id=subscriber_telegram_id,
                blogger_slug="support-slug-b",
                message_text="Второе сообщение сразу",
                now=now + timedelta(minutes=2),
            )
    assert exc_info.value.minutes_remaining > 0
    # No second forward DM was ever sent for the blocked message.
    assert send_mock.await_count == 1

    # After the window passes, a fresh message is accepted and forwarded.
    async with async_session_maker() as session:
        third = await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-b",
            message_text="Третье сообщение после окна",
            now=now + timedelta(minutes=11),
        )
    assert third is not None
    assert send_mock.await_count == 2


@pytest.mark.asyncio
async def test_post_support_route_returns_429_then_200(client, valid_init_data, monkeypatch):
    """Test B (SUPP-02/D-05, HTTP level): POST /api/subscriber/support
    returns 200 on the first message and 429 with the "подождите N минут"
    copy on an immediate second call for the same blogger."""
    _mock_send_message(monkeypatch, message_id=90301)

    await _seed_blogger(telegram_user_id=700000333, slug="support-slug-c")
    subscriber_telegram_id = 700000777
    init_data = valid_init_data(user_id=subscriber_telegram_id)

    first_response = await client.post(
        "/api/subscriber/support?blogger_slug=support-slug-c",
        headers={"X-Telegram-Init-Data": init_data},
        json={"message_text": "Первое сообщение"},
    )
    assert first_response.status_code == 200
    assert first_response.json()["sent"] is True

    second_response = await client.post(
        "/api/subscriber/support?blogger_slug=support-slug-c",
        headers={"X-Telegram-Init-Data": init_data},
        json={"message_text": "Второе сразу"},
    )
    assert second_response.status_code == 429
    assert "минут" in second_response.json()["detail"]


@pytest.mark.asyncio
async def test_reply_to_forwarded_message_relays_to_correct_subscriber(monkeypatch):
    """Test C (D-04): a reply from the OWNING blogger to a tracked forwarded
    message relays "Ответ от блогера {name}: {reply_text}" to the original
    subscriber and stamps replied_at."""
    from app.db.models import SupportMessage
    from app.bot.handlers import on_support_reply
    from app.services import support_service
    from sqlalchemy import select

    blogger_telegram_id = 700000444
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="support-slug-d")
    subscriber_telegram_id = 700000555
    await _seed_subscriber(subscriber_telegram_id)

    forward_mock = _mock_send_message(monkeypatch, message_id=90401)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-d",
            message_text="Проблема с оплатой",
        )
    forwarded_message_id = support_msg.forwarded_message_id
    assert forwarded_message_id == 90401
    forward_mock.reset_mock()

    reply = _reply_message(
        reply_to_message_id=forwarded_message_id,
        from_user_id=blogger_telegram_id,
        text="Уже разбираемся, подождите чуть-чуть",
    )
    await on_support_reply(reply, _bot())

    forward_mock.assert_awaited_once()
    args, kwargs = forward_mock.call_args
    target = args[0] if args else kwargs.get("chat_id")
    assert target == subscriber_telegram_id
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert sent_text == (
        "Ответ от блогера Канал support-slug-d: "
        "Уже разбираемся, подождите чуть-чуть"
    )

    async with async_session_maker() as session:
        result = await session.execute(
            select(SupportMessage).where(SupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.replied_at is not None


@pytest.mark.asyncio
async def test_reply_no_leak_untracked_and_wrong_owner(monkeypatch):
    """Test D (D-04 no-leak): a reply to an untracked forwarded_message_id
    is a silent no-op; a reply to a tracked message from a user who is NOT
    that message's owning blogger is also a silent no-op -- the reply never
    reaches any subscriber."""
    from app.db.models import SupportMessage
    from app.bot.handlers import on_support_reply
    from app.services import support_service
    from sqlalchemy import select

    blogger_telegram_id = 700000666
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="support-slug-e")
    subscriber_telegram_id = 700000777
    await _seed_subscriber(subscriber_telegram_id)

    forward_mock = _mock_send_message(monkeypatch, message_id=90501)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-e",
            message_text="Проблема",
        )
    forwarded_message_id = support_msg.forwarded_message_id
    forward_mock.reset_mock()

    # Untracked message id -- no matching SupportMessage at all.
    untracked_reply = _reply_message(
        reply_to_message_id=999999, from_user_id=blogger_telegram_id, text="Кто это?"
    )
    await on_support_reply(untracked_reply, _bot())
    forward_mock.assert_not_awaited()

    # Tracked message, but the replier is NOT the owning blogger.
    impostor_telegram_id = 700000000
    wrong_owner_reply = _reply_message(
        reply_to_message_id=forwarded_message_id,
        from_user_id=impostor_telegram_id,
        text="Не мой подписчик",
    )
    await on_support_reply(wrong_owner_reply, _bot())
    forward_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(SupportMessage).where(SupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.replied_at is None


@pytest.mark.asyncio
async def test_blogger_replies_are_never_rate_limited(monkeypatch):
    """Test E (D-05): the blogger's reply-relay path never rate-limits --
    two replies to the SAME tracked forwarded message, seconds apart, both
    relay successfully. (The 10-minute rate limit only ever gates NEW
    subscriber-initiated messages via submit_support_message, a completely
    separate code path from on_support_reply.)"""
    from app.bot.handlers import on_support_reply
    from app.services import support_service

    blogger_telegram_id = 700000888
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="support-slug-f")
    subscriber_telegram_id = 700000999111
    await _seed_subscriber(subscriber_telegram_id)

    forward_mock = _mock_send_message(monkeypatch, message_id=90601)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_support_message(
            session,
            _bot(),
            telegram_user_id=subscriber_telegram_id,
            blogger_slug="support-slug-f",
            message_text="Вопрос",
        )
    forward_mock.reset_mock()

    for reply_text in ("Первый ответ", "Второй ответ сразу"):
        reply = _reply_message(
            reply_to_message_id=support_msg.forwarded_message_id,
            from_user_id=blogger_telegram_id,
            text=reply_text,
        )
        await on_support_reply(reply, _bot())

    assert forward_mock.await_count == 2
    for call in forward_mock.await_args_list:
        args, kwargs = call
        target = args[0] if args else kwargs.get("chat_id")
        assert target == subscriber_telegram_id


# --- Quick task 260721-kxc: blogger -> platform-admin support ------------


@pytest.mark.asyncio
async def test_submit_blogger_support_message_persists_and_notifies_admin(monkeypatch):
    """Test F: persist-then-notify happy path -- with
    platform_admin_telegram_id set + a mocked send, a BloggerSupportMessage
    row is committed AND the DM targets platform_admin_telegram_id with
    text containing the blogger's channel_title/telegram_user_id and the
    message."""
    from app.db.models import BloggerSupportMessage
    from app.services import support_service
    from sqlalchemy import select

    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640028)
    blogger_telegram_id = 700001111
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="kxc-support-a")
    send_mock = _mock_send_message(monkeypatch, message_id=90701)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Не приходит уведомление о новой оплате",
        )

    assert support_msg.id is not None
    assert support_msg.message_text == "Не приходит уведомление о новой оплате"

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerSupportMessage).where(BloggerSupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.blogger_id is not None
        assert row.message_text == "Не приходит уведомление о новой оплате"

    send_mock.assert_awaited_once()
    args, kwargs = send_mock.call_args
    target = args[0] if args else kwargs.get("chat_id")
    assert target == 1212640028
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert "Канал kxc-support-a" in sent_text
    assert str(blogger_telegram_id) in sent_text
    assert "Не приходит уведомление о новой оплате" in sent_text


@pytest.mark.asyncio
async def test_submit_blogger_support_message_none_admin_guard_still_persists(monkeypatch):
    """Test G: platform_admin_telegram_id is None guard -- the row is still
    persisted and the function returns normally without crashing and
    without attempting a send."""
    from app.db.models import BloggerSupportMessage
    from app.services import support_service
    from sqlalchemy import select

    monkeypatch.setattr(settings, "platform_admin_telegram_id", None)
    blogger_telegram_id = 700002222
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="kxc-support-b")
    send_mock = _mock_send_message(monkeypatch, message_id=90801)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Проверка без администратора",
        )

    assert support_msg.id is not None
    send_mock.assert_not_awaited()

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerSupportMessage).where(BloggerSupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.message_text == "Проверка без администратора"


@pytest.mark.asyncio
async def test_submit_blogger_support_message_unknown_blogger_raises(monkeypatch):
    """Test H: blogger resolution -- an unknown blogger_telegram_id raises
    NoTargetBloggerError (-> 404 at the endpoint), and no DM is attempted."""
    from app.services import support_service

    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640028)
    send_mock = _mock_send_message(monkeypatch, message_id=90901)

    async with async_session_maker() as session:
        with pytest.raises(support_service.NoTargetBloggerError):
            await support_service.submit_blogger_support_message(
                session,
                _bot(),
                blogger_telegram_id=999999999999,
                message_text="Кто я?",
            )

    send_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_post_blogger_support_route_returns_200_and_404(client, valid_init_data, monkeypatch):
    """Test H (HTTP level): POST /api/blogger/support returns 200 for an
    authenticated, existing blogger, and 404 when auth resolves to a
    telegram_user_id with no Blogger row (mirrors the subscriber route's
    NoTargetBloggerError -> 404 mapping) -- get_current_blogger itself
    never checks the DB (deps.py), so this 404 can only come from
    support_service's blogger resolution."""
    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640028)
    _mock_send_message(monkeypatch, message_id=91001)

    blogger_telegram_id = 700003333
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="kxc-support-c")
    init_data = valid_init_data(user_id=blogger_telegram_id)

    response = await client.post(
        "/api/blogger/support",
        headers={"X-Telegram-Init-Data": init_data},
        json={"message_text": "Помогите разобраться с выплатой"},
    )
    assert response.status_code == 200
    assert response.json()["sent"] is True

    unknown_init_data = valid_init_data(user_id=700003334)
    not_found_response = await client.post(
        "/api/blogger/support",
        headers={"X-Telegram-Init-Data": unknown_init_data},
        json={"message_text": "Кто я?"},
    )
    assert not_found_response.status_code == 404


# --- Quick task 260721-lsr: blogger <-> admin reply-relay + @username -----
#
# Adds the SAME one-shot request/response relay one level up the chain from
# the subscriber<->blogger relay above (D-04): the platform admin's native
# reply to a forwarded blogger support message relays to that blogger's own
# chat. Covers: the new lookup, forwarded_message_id capture on the blogger
# side, the None-safe @username template, the admin-reply relay happy path
# + both no-op branches, and -- critically -- that on_support_reply's
# restructure actually delegates to on_blogger_support_reply rather than
# silently shadowing it (the ROUTER / FILTER DISAMBIGUATION risk called out
# in 260721-lsr-PLAN.md).


@pytest.mark.asyncio
async def test_get_blogger_support_message_by_forwarded_id_known_and_unknown(monkeypatch):
    """get_blogger_support_message_by_forwarded_id resolves a known
    forwarded_message_id (with its blogger relationship eager-loaded) and
    returns None for an unknown one."""
    from app.services import support_service

    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640101)
    blogger_telegram_id = 700004001
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="lsr-support-a")
    _mock_send_message(monkeypatch, message_id=91101)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Не работает ссылка на оплату",
        )

    async with async_session_maker() as session:
        found = await support_service.get_blogger_support_message_by_forwarded_id(
            session, support_msg.forwarded_message_id
        )
        assert found is not None
        assert found.id == support_msg.id
        assert found.blogger.telegram_user_id == blogger_telegram_id

        missing = await support_service.get_blogger_support_message_by_forwarded_id(
            session, 999999999
        )
        assert missing is None


@pytest.mark.asyncio
async def test_submit_blogger_support_message_stamps_forwarded_message_id(monkeypatch):
    """submit_blogger_support_message now captures the admin forward DM's
    message_id into forwarded_message_id (mirrors submit_support_message's
    forwarded_message_id == 90101 assertion style), so the reply-relay can
    look the row back up."""
    from app.db.models import BloggerSupportMessage
    from app.services import support_service
    from sqlalchemy import select

    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640102)
    blogger_telegram_id = 700004002
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="lsr-support-b")
    _mock_send_message(monkeypatch, message_id=91201)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Проблема с выплатой",
        )

    assert support_msg.forwarded_message_id == 91201

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerSupportMessage).where(BloggerSupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.forwarded_message_id == 91201


@pytest.mark.asyncio
async def test_submit_blogger_support_message_username_conditional_template(monkeypatch):
    """The forwarded admin DM includes @{username} when known, and never
    emits the literal "@None" when the blogger has no Telegram username --
    the identifier still contains telegram_user_id= either way."""
    from app.services import support_service

    monkeypatch.setattr(settings, "platform_admin_telegram_id", 1212640103)

    with_username_id = 700004003
    await _seed_blogger(telegram_user_id=with_username_id, slug="lsr-support-c")
    send_mock = _mock_send_message(monkeypatch, message_id=91301)

    async with async_session_maker() as session:
        await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=with_username_id,
            message_text="Вопрос про доступ",
            username="somehandle",
        )
    args, kwargs = send_mock.call_args
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert "@somehandle" in sent_text
    assert f"telegram_user_id={with_username_id}" in sent_text

    without_username_id = 700004004
    await _seed_blogger(telegram_user_id=without_username_id, slug="lsr-support-d")
    send_mock2 = _mock_send_message(monkeypatch, message_id=91302)

    async with async_session_maker() as session:
        await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=without_username_id,
            message_text="Вопрос без username",
            username=None,
        )
    args2, kwargs2 = send_mock2.call_args
    sent_text2 = args2[1] if len(args2) > 1 else kwargs2.get("text")
    assert "@None" not in sent_text2
    assert f"telegram_user_id={without_username_id}" in sent_text2


@pytest.mark.asyncio
async def test_on_blogger_support_reply_relays_to_blogger_and_stamps(monkeypatch):
    """The platform admin's native reply to a forwarded blogger support
    message relays "Ответ от поддержки: {reply_text}" to that blogger's own
    chat and stamps replied_at."""
    from app.db.models import BloggerSupportMessage
    from app.bot.handlers import on_blogger_support_reply
    from app.services import support_service
    from sqlalchemy import select

    admin_telegram_id = 1212640104
    monkeypatch.setattr(settings, "platform_admin_telegram_id", admin_telegram_id)
    blogger_telegram_id = 700004005
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="lsr-support-e")
    forward_mock = _mock_send_message(monkeypatch, message_id=91401)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Не приходят уведомления",
        )
    forwarded_message_id = support_msg.forwarded_message_id
    forward_mock.reset_mock()

    reply = _reply_message(
        reply_to_message_id=forwarded_message_id,
        from_user_id=admin_telegram_id,
        text="Уже разбираемся, подождите",
    )
    await on_blogger_support_reply(reply, _bot())

    forward_mock.assert_awaited_once()
    args, kwargs = forward_mock.call_args
    target = args[0] if args else kwargs.get("chat_id")
    assert target == blogger_telegram_id
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert sent_text == "Ответ от поддержки: Уже разбираемся, подождите"

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerSupportMessage).where(BloggerSupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.replied_at is not None


@pytest.mark.asyncio
async def test_on_blogger_support_reply_noop_when_not_admin(monkeypatch):
    """No-op (a): a reply from a user who is NOT platform_admin_telegram_id
    is a silent no-op, even if it targets a genuinely tracked
    forwarded_message_id -- the admin-identity gate is checked before any
    DB lookup."""
    from app.bot.handlers import on_blogger_support_reply
    from app.services import support_service

    admin_telegram_id = 1212640105
    monkeypatch.setattr(settings, "platform_admin_telegram_id", admin_telegram_id)
    blogger_telegram_id = 700004006
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="lsr-support-f")
    forward_mock = _mock_send_message(monkeypatch, message_id=91501)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Вопрос",
        )
    forward_mock.reset_mock()

    impostor_telegram_id = 700004000
    reply = _reply_message(
        reply_to_message_id=support_msg.forwarded_message_id,
        from_user_id=impostor_telegram_id,
        text="Я не админ",
    )
    await on_blogger_support_reply(reply, _bot())
    forward_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_on_blogger_support_reply_noop_when_untracked(monkeypatch):
    """No-op (b): the admin replying to an untracked
    reply_to_message.message_id is a silent no-op."""
    from app.bot.handlers import on_blogger_support_reply

    admin_telegram_id = 1212640106
    monkeypatch.setattr(settings, "platform_admin_telegram_id", admin_telegram_id)
    forward_mock = _mock_send_message(monkeypatch, message_id=91601)
    forward_mock.reset_mock()

    reply = _reply_message(
        reply_to_message_id=999999998,
        from_user_id=admin_telegram_id,
        text="Кто это?",
    )
    await on_blogger_support_reply(reply, _bot())
    forward_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_on_support_reply_delegates_to_blogger_relay_no_shadowing(monkeypatch):
    """Proves the router/filter disambiguation fix actually works --
    on_support_reply (the ONLY aiogram-registered handler) must NOT shadow
    the blogger-support relay. (a) a reply matching NEITHER a subscriber
    SupportMessage NOR a BloggerSupportMessage is a clean no-op. (b) a
    reply matching ONLY the blogger table still relays correctly THROUGH
    on_support_reply itself (not called directly on
    on_blogger_support_reply), proving the delegation path is actually
    exercised rather than a second aiogram-registered handler that would
    be silently shadowed."""
    from app.db.models import BloggerSupportMessage
    from app.bot.handlers import on_support_reply
    from app.services import support_service
    from sqlalchemy import select

    admin_telegram_id = 1212640107
    monkeypatch.setattr(settings, "platform_admin_telegram_id", admin_telegram_id)
    blogger_telegram_id = 700004007
    await _seed_blogger(telegram_user_id=blogger_telegram_id, slug="lsr-support-g")
    forward_mock = _mock_send_message(monkeypatch, message_id=91701)

    async with async_session_maker() as session:
        support_msg = await support_service.submit_blogger_support_message(
            session,
            _bot(),
            blogger_telegram_id=blogger_telegram_id,
            message_text="Проблема с доступом",
        )
    forwarded_message_id = support_msg.forwarded_message_id
    forward_mock.reset_mock()

    # (a) matches NEITHER table -- must no-op cleanly through on_support_reply.
    unmatched_reply = _reply_message(
        reply_to_message_id=999999997,
        from_user_id=admin_telegram_id,
        text="Кто это?",
    )
    await on_support_reply(unmatched_reply, _bot())
    forward_mock.assert_not_awaited()

    # (b) matches ONLY the blogger table -- on_support_reply's own
    # subscriber lookup misses (no SupportMessage exists with this
    # forwarded_message_id at all, and admin_telegram_id is not any
    # blogger's telegram_user_id), so it must fall out of its session
    # block and delegate to on_blogger_support_reply rather than silently
    # swallowing the reply.
    blogger_only_reply = _reply_message(
        reply_to_message_id=forwarded_message_id,
        from_user_id=admin_telegram_id,
        text="Проверьте настройки канала",
    )
    await on_support_reply(blogger_only_reply, _bot())

    forward_mock.assert_awaited_once()
    args, kwargs = forward_mock.call_args
    target = args[0] if args else kwargs.get("chat_id")
    assert target == blogger_telegram_id
    sent_text = args[1] if len(args) > 1 else kwargs.get("text")
    assert sent_text == "Ответ от поддержки: Проверьте настройки канала"

    async with async_session_maker() as session:
        result = await session.execute(
            select(BloggerSupportMessage).where(BloggerSupportMessage.id == support_msg.id)
        )
        row = result.scalar_one()
        assert row.replied_at is not None
