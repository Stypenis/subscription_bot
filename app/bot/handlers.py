"""my_chat_member event handlers — channel discovery (D-04/D-05) — and the
receipt-intake router (PAY-02, Plan 02).

Registered unconditionally at app startup (not scoped to any onboarding
state machine): this event stream is the *only* source of truth for "which
channels is this bot admin in" (01-RESEARCH.md Pattern 1). Gaps in listening
create permanent, unrecoverable-without-a-manual-recheck gaps in D-04's list
(Pitfall 1) — so this router must be live from the very first deploy.
"""
import html
import logging
import re
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from zoneinfo import ZoneInfo

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError, TelegramUnauthorizedError
from aiogram.filters import CommandObject, CommandStart
from aiogram.filters.callback_data import CallbackData
from aiogram.filters.chat_member_updated import (
    ADMINISTRATOR,
    IS_NOT_MEMBER,
    KICKED,
    LEFT,
    MEMBER,
    ChatMemberUpdatedFilter,
)
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    ChatMemberUpdated,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from app.bot.bot import bot as platform_bot
from app.config import settings
from app.db.models import Blogger, BloggerBot, ChannelLink, PlatformInvoice, Subscriber, Subscription
from app.db.session import async_session_maker
from app.services import (
    acquisition_service,
    billing_service,
    channel_access,
    channel_service,
    receipt_service,
    subscriber_service,
    subscription_service,
    support_service,
)
from app.services import blogger_bot as blogger_bot_service

logger = logging.getLogger(__name__)

router = Router(name="channel_membership")


# --- First-touch greeting (QUICK-START-01, personalized by Quick Task
# 260803-5eg) -----------------------------------------------------------------
#
# Two branches, split on whether bot identity arrived as dispatcher data from
# the per-blogger webhook route (app/main.py::blogger_telegram_webhook) --
# NEVER from any field of the update payload itself, so a subscriber cannot
# influence which blogger's branding they are shown:
#   - webhook_blogger_id is None: platform-bot traffic -- today's generic
#     Portal greeting, byte-for-byte unchanged.
#   - webhook_blogger_id is set: a blogger's own bot -- the greeting is built
#     from that blogger's channel identity (title/about/price/photo) instead.

start_router = Router(name="start_command")

_WELCOME_TEXT = (
    "Добро пожаловать в Portal! \U0001f44b\n\n"
    "Portal берёт на себя оплату и вход в закрытый канал, пока вы его ведёте:\n"
    "\U0001f4b3 оплата подписки идёт напрямую по вашей ссылке — деньги не проходят через бота\n"
    "\U0001f513 доступ к каналу открывается сразу после оплаты и закрывается при отмене или просрочке\n"
    "\U0001f501 подписчикам приходят напоминания о продлении\n"
    "\U0001f4ca подписчики, выручка и история оплат — в одном месте\n\n"
    "Нажмите «Открыть», чтобы продолжить."
)

_START_BANNER_PATH = Path(__file__).resolve().parent.parent / "assets" / "start_banner.jpg"

# Telegram's photo-caption limit (mirrors tests/test_start_command.py's
# pre-existing platform-copy assertion).
_GREETING_CAPTION_LIMIT = 1024

# Deliberately tighter than the About field's own 300-char limit (unchanged
# everywhere else) -- applies only to this chat greeting, where a wall of
# text reads worse than it does on a Mini App screen with cards/spacing.
_GREETING_ABOUT_LIMIT = 150


def _blogger_welcome_text(blogger: Blogger) -> str:
    """Pure, side-effect-free caption builder for a blogger's own bot's
    /start greeting. Assembles identity/about/price/closing blocks, joining
    only the present ones with blank lines -- an empty About produces no
    placeholder and no blank paragraph (matches the precedent Quick Task
    260720-off already set for the subscriber offer screen).

    channel_title and about are both blogger-controlled free text passed
    through html.escape before interpolation: the bot's default parse mode
    is HTML (app/bot/bot.py, app/services/blogger_bot.py), so unescaped text
    either fails the send with a Telegram parse error or injects markup into
    a subscriber's chat.
    """
    blocks: list[str] = []

    title = (blogger.channel_title or "").strip()
    if title:
        blocks.append(f"\U0001f44b <b>{html.escape(title)}</b>")
    else:
        blocks.append("\U0001f44b Добро пожаловать!")

    about = (blogger.about or "").strip()
    if about:
        # Truncate the RAW string first, THEN escape -- this order is
        # load-bearing, not stylistic. Escaping first and cutting second
        # can slice an HTML entity in half (e.g. "&am" + "p;"), emitting a
        # malformed fragment into an HTML-parsed message (T-7ja-01).
        if len(about) > _GREETING_ABOUT_LIMIT:
            cut = about[:_GREETING_ABOUT_LIMIT]
            last_space = cut.rfind(" ")
            if last_space > 0:
                cut = cut[:last_space]
            about = cut.rstrip() + "…"
        about_escaped = html.escape(about)
        # The blockquote wrapper is built by concatenating literal tag
        # strings around the already-escaped value -- never itself passed
        # through html.escape (T-8ed-01) -- so escaping-before-wrapping
        # still holds.
        blocks.append("<blockquote>" + about_escaped + "</blockquote>")

    access_clause = (
        "доступ к каналу открывается сразу после оплаты и закрывается при "
        "отмене или просрочке"
    )
    if blogger.price is not None:
        blocks.append(f"\U0001f4b3 <b>{blogger.price} ₽</b> в месяц — {access_clause}.")
    else:
        blocks.append(f"\U0001f513 Доступ к каналу открывается сразу после оплаты и закрывается при "
                       f"отмене или просрочке.")

    text = "\n\n".join(blocks)
    if len(text) > _GREETING_CAPTION_LIMIT:
        text = text[: _GREETING_CAPTION_LIMIT - 1] + "…"
    return text


@start_router.message(CommandStart())
async def on_start(
    message: Message,
    command: CommandObject | None = None,
    webhook_blogger_id: int | None = None,
) -> None:
    # Quick task 260810-mmy (D-mmy-07): gated on `webhook_blogger_id is None`,
    # NOT on `blogger is None` below -- these differ in exactly one case, a
    # deleted blogger behind a still-live white-label bot (see the warning
    # log a few lines down), which falls through to the platform greeting.
    # That traffic is still a blogger's own bot, and its /start payload
    # carries that blogger's semantics, not Portal's -- so acquisition
    # recording must never run for it. This makes non-interference with the
    # white-label branch structural, not incidental. This reads the bot
    # /start payload (aiogram's CommandObject) -- a different transport and
    # value space from the Mini App initData start_param slug that
    # blogger_service.resolve_own_blogger handles; this plan touches nothing
    # there. Wrapped so analytics can never stop a user from getting their
    # greeting.
    if webhook_blogger_id is None and command is not None and message.from_user is not None:
        try:
            async with async_session_maker() as session:
                await acquisition_service.record_touch(
                    session, message.from_user.id, command.args
                )
        except Exception:
            logger.warning(
                "on_start: acquisition_service.record_touch failed, continuing",
                exc_info=True,
            )

    blogger: Blogger | None = None
    if webhook_blogger_id is not None:
        async with async_session_maker() as session:
            result = await session.execute(
                select(Blogger).where(Blogger.id == webhook_blogger_id)
            )
            blogger = result.scalar_one_or_none()
        if blogger is None:
            # A deleted blogger against a still-live bot -- a subscriber
            # must always get SOME reply, so fall through to the platform
            # branch below rather than raising.
            logger.warning(
                "on_start: webhook_blogger_id %s matched no Blogger row; "
                "falling back to the platform greeting",
                webhook_blogger_id,
            )

    if blogger is None:
        # Platform bot path -- unchanged from before this task.
        keyboard = None
        if settings.public_base_url:
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="Открыть", web_app=WebAppInfo(url=settings.public_base_url)
                        )
                    ]
                ]
            )
        banner_bytes = _START_BANNER_PATH.read_bytes()
        banner = BufferedInputFile(banner_bytes, filename="start_banner.jpg")
        await message.answer_photo(photo=banner, caption=_WELCOME_TEXT, reply_markup=keyboard)
        return

    # Blogger's own bot path.
    caption = _blogger_welcome_text(blogger)
    keyboard = None
    if settings.public_base_url:
        # blogger_bot_mini_app_url() carries Quick Task 260803-48l's
        # MINI_APP_SOURCE_PARAM marker -- without it, a blogger tapping
        # their own bot's /start button would land in the blogger admin
        # screen instead of the subscriber-facing Mini App flow.
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Открыть",
                        web_app=WebAppInfo(url=blogger_bot_service.blogger_bot_mini_app_url()),
                    )
                ]
            ]
        )

    if blogger.channel_photo:
        banner = BufferedInputFile(blogger.channel_photo, filename="channel_photo.jpg")
        await message.answer_photo(photo=banner, caption=caption, reply_markup=keyboard)
    else:
        # Deliberately NOT the platform banner file -- showing platform
        # artwork inside a blogger's own bot is the exact problem this task
        # removes.
        await message.answer(caption, reply_markup=keyboard)


@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> ADMINISTRATOR)
)
async def bot_promoted(event: ChatMemberUpdated) -> None:
    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=event.chat.id,
            title=event.chat.title,
            added_by_user_id=event.from_user.id,
            status="administrator",
        )


@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=ADMINISTRATOR >> (LEFT | KICKED | MEMBER))
)
async def bot_demoted_or_removed(event: ChatMemberUpdated) -> None:
    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session,
            chat_id=event.chat.id,
            title=event.chat.title,
            added_by_user_id=event.from_user.id,
            status="left",
        )


# --- Join-detection revoke-on-join (T-02-04-01/02, RESEARCH.md Pitfalls 1/3) -
#
# Only fires once the webhook's allowed_updates includes chat_member
# (app/main.py::ALLOWED_UPDATES) -- this is the concrete bug 02-RESEARCH.md
# Hard Problem 2 flags: chat_member is NOT in Telegram's default set, so
# without that fix this handler is registered but silently never invoked.


@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> MEMBER))
async def on_subscriber_joined(event: ChatMemberUpdated, bot: Bot) -> None:
    """The instant a subscriber joins a channel via their single-use invite
    link, revoke that exact link (Bot API `revoke_chat_invite_link`) so it
    can never be re-shared (Pitfall 1 -- member_limit=1 only caps
    *concurrent* use, the link itself stays valid until explicitly revoked).
    Resolves which Subscription this join belongs to via
    (Subscriber.telegram_user_id == event.from_user.id, this channel's
    chat_id) -- own-session-per-event, matching bot_promoted's convention
    above. Delegates the actual `bot.revoke_chat_invite_link` call to
    channel_access.revoke_invite_link() rather than calling the Bot API
    directly here, so the ACCESS-03 failure-notify wrapping stays in the
    single module that owns every Bot-API channel-membership call
    (channel_access.py's own docstring, ARCHITECTURE.md Anti-Pattern 4)."""
    async with async_session_maker() as session:
        result = await session.execute(
            select(Subscription, Blogger.telegram_user_id)
            .join(Subscriber, Subscriber.id == Subscription.subscriber_id)
            .join(Blogger, Blogger.id == Subscription.blogger_id)
            .join(ChannelLink, ChannelLink.blogger_id == Subscription.blogger_id)
            .where(
                Subscriber.telegram_user_id == event.from_user.id,
                ChannelLink.chat_id == event.chat.id,
                Subscription.invite_link.isnot(None),
                Subscription.joined_at.is_(None),
            )
        )
        row = result.first()
        if row is None:
            # No matching provisional/active Subscription for this
            # (subscriber, channel) pair -- e.g. someone who joined without
            # ever going through this bot's payment flow. Nothing to revoke.
            return

        subscription, blogger_telegram_id = row
        await channel_access.revoke_invite_link(
            bot,
            event.chat.id,
            subscription.invite_link,
            event.from_user.id,
            blogger_telegram_id,
        )
        subscription.joined_at = datetime.now(timezone.utc)
        session.add(subscription)
        await session.commit()


# --- Receipt intake (PAY-02, RESEARCH.md Pattern 3) -------------------------
#
# Receipts arrive as a plain Telegram message sent directly to the bot, not a
# Mini App HTTP request (Hard Problem 1) -- there is no query param to carry
# "which blogger is this for", so the target blogger is resolved via
# Subscriber.active_blogger_id, set the last time this subscriber loaded
# GET /api/subscriber/payment-info for a blogger (see that model field's
# docstring). Copy is the exact 02-UI-SPEC.md Bot Message Components text.

receipt_router = Router(name="receipt_intake")

_VIOLATION_MESSAGES = {
    "recipient_mismatch": (
        "Не удалось подтвердить: получатель в чеке не совпадает с данными "
        "блогера. Проверьте, что оплата отправлена по ссылке из этого "
        "бота, и пришлите чек ещё раз."
    ),
    "amount_mismatch": (
        "Не удалось подтвердить: сумма в чеке не совпадает с ценой "
        "подписки ({price} ₽). Пришлите корректный чек."
    ),
    "duplicate": (
        "Этот чек уже был использован ранее. Если это ошибка — напишите в "
        "поддержку."
    ),
}

_INVALID_FILE_MESSAGE = (
    "Не получилось прочитать файл. Пришлите PDF из «Мой налог» или "
    "скриншот оплаты."
)

_NO_TARGET_MESSAGE = (
    "Не нашли, к какой подписке относится этот чек. Откройте страницу "
    "оплаты блогера в Mini App и повторите — если вы ещё не переходили к "
    "оплате, начните с неё."
)

_ALREADY_ACTIVE_MESSAGE = (
    "У вас уже активная подписка на этот канал — дополнительная оплата "
    "сейчас не нужна. Когда подойдёт время продления, мы сами напомним и "
    "пришлём ссылку на оплату."
)

_TOO_MANY_REJECTIONS_MESSAGE = (
    "Доступ к этому каналу заблокирован после нескольких отклонённых "
    "чеков. Свяжитесь напрямую с блогером, чтобы разобраться в ситуации."
)

_PROVISIONAL_GRANT_TEMPLATE = (
    "Чек получен ✅ Доступ уже открыт — добро пожаловать в канал «{blogger_name}»! "
    "Финальную проверку блогер завершит в течение 24 часов; если что-то не "
    "сойдётся — мы сообщим и попросим прислать чек ещё раз."
)


async def _blogger_row(session, blogger_id: int) -> Blogger | None:
    result = await session.execute(select(Blogger).where(Blogger.id == blogger_id))
    return result.scalar_one_or_none()


def _blogger_display_name(blogger: Blogger | None) -> str:
    if blogger is None or not blogger.channel_title:
        return "канал"
    return blogger.channel_title


def _outcome_reply(
    outcome: str, price: int, blogger_name: str, invite_link: str | None
) -> tuple[str, InlineKeyboardMarkup | None]:
    if outcome == "ok":
        text = _PROVISIONAL_GRANT_TEMPLATE.format(blogger_name=blogger_name)
        if invite_link:
            # ACCESS-01: single-use invite link, as an inline button per
            # 02-UI-SPEC.md's exact copy "Перейти в канал →".
            keyboard = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="Перейти в канал →", url=invite_link)]
                ]
            )
            return text, keyboard
        # ACCESS-02 (already a member) or ACCESS-03 (grant failed -- the
        # blogger was already DMed by channel_access) -- still queued for
        # review, just no new link to show.
        return text, None
    if outcome == "unreadable":
        return _INVALID_FILE_MESSAGE, None
    template = _VIOLATION_MESSAGES.get(outcome)
    if template:
        return template.format(price=price), None
    return _INVALID_FILE_MESSAGE, None


async def _send_review_dm(
    chat_id: int,
    file_bytes: bytes,
    content_type: str,
    kind: str,
    caption: str,
    reply_markup: InlineKeyboardMarkup,
) -> None:
    """Sends the blogger's review-queue DM with the actual receipt file
    attached (02-UAT.md Gaps §3), always via the PLATFORM bot (D-11 --
    review DM is blogger-facing, but this call site must never assume the
    receipt arrived on the same bot the review DM goes out on now that
    Phase 5 introduces a second, per-blogger bot).

    Takes the already-downloaded receipt bytes (not a Telegram file_id) and
    re-uploads them as a BufferedInputFile: a file_id obtained by the
    blogger's OWN bot is bot-scoped and invalid for the platform bot, so
    reusing it here would silently fail and fall through to the text-only
    fallback below, losing the receipt image for review (05-RESEARCH.md
    Pitfall 1).

    Screenshot kind -> send_photo, pdf kind -> send_document, both carrying
    the exact _review_queue_text caption and build_review_keyboard
    reply_markup so the review buttons live on the media message itself.
    Falls back to the original text-only send_message if the media send
    fails (bad bytes, Telegram API error) so the blogger still gets a
    reviewable item."""
    filename = "receipt.pdf" if kind == "pdf" else "receipt.jpg"
    media = BufferedInputFile(file_bytes, filename=filename)
    try:
        if kind == "screenshot":
            await platform_bot.send_photo(
                chat_id, photo=media, caption=caption, reply_markup=reply_markup
            )
        elif kind == "pdf":
            await platform_bot.send_document(
                chat_id, document=media, caption=caption, reply_markup=reply_markup
            )
        else:
            await platform_bot.send_message(chat_id, caption, reply_markup=reply_markup)
    except TelegramAPIError:
        await platform_bot.send_message(chat_id, caption, reply_markup=reply_markup)


async def _handle_incoming_receipt(
    message: Message, bot, *, telegram_file, content_type: str, kind: str
) -> None:
    """Own-session-per-event (matches bot_promoted's convention above)."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session,
            message.from_user.id,
            first_name=message.from_user.first_name,
            last_name=message.from_user.last_name,
            username=message.from_user.username,
        )
        if subscriber.active_blogger_id is None:
            await message.answer(_NO_TARGET_MESSAGE)
            return

        file_bytes_io = await bot.download(telegram_file)
        file_bytes = file_bytes_io.read()

        try:
            outcome = await receipt_service.submit_receipt(
                session,
                bot,
                telegram_user_id=message.from_user.id,
                blogger_slug_or_id=subscriber.active_blogger_id,
                file_bytes=file_bytes,
                content_type=content_type,
                kind=kind,
                message_date=message.date,
            )
        except (
            receipt_service.NoTargetBloggerError,
            receipt_service.NoLinkedChannelError,
        ):
            await message.answer(_NO_TARGET_MESSAGE)
            return
        except receipt_service.InvalidReceiptFileError:
            await message.answer(_INVALID_FILE_MESSAGE)
            return
        except receipt_service.SubscriptionAlreadyActiveError:
            await message.answer(_ALREADY_ACTIVE_MESSAGE)
            return
        except receipt_service.TooManyRejectionsError:
            await message.answer(_TOO_MANY_REJECTIONS_MESSAGE)
            return

        blogger = await _blogger_row(session, subscriber.active_blogger_id)
        blogger_name = _blogger_display_name(blogger)
        text, keyboard = _outcome_reply(
            outcome.outcome, outcome.price, blogger_name, outcome.invite_link
        )
        await message.answer(text, reply_markup=keyboard)

        # D-01 (PAY-05): every submitted receipt is unconditionally queued
        # for the blogger's manual review, regardless of the auto-check
        # outcome -- a Payment row now exists for every reachable `outcome`
        # value here (unreadable/no-target/invalid-file all returned above
        # before a Payment was ever inserted, per receipt_service.py).
        if blogger is not None:
            await _send_review_dm(
                blogger.telegram_user_id,
                file_bytes,
                content_type,
                kind,
                _review_queue_text(
                    message.from_user.username,
                    outcome.price,
                    kind,
                    message.date,
                    outcome.receipt_date,
                ),
                build_review_keyboard(outcome.payment_id),
            )


@receipt_router.message(F.document)
async def on_receipt_document(message: Message, bot) -> None:
    content_type = message.document.mime_type or "application/octet-stream"
    await _handle_incoming_receipt(
        message, bot, telegram_file=message.document, content_type=content_type, kind="pdf"
    )


@receipt_router.message(F.photo)
async def on_receipt_photo(message: Message, bot) -> None:
    largest = message.photo[-1]
    await _handle_incoming_receipt(
        message, bot, telegram_file=largest, content_type="image/jpeg", kind="screenshot"
    )


# --- Support relay reply intake (SUPP-01, D-04, Phase 4 Plan 02) -----------
#
# A blogger's native reply-to-message on the forwarded support DM is the
# ONLY way a reply is relayed back to a subscriber -- one-way relay, no
# Mini App inbox screen (D-04). Registered BEFORE receipt_router in
# app/main.py so a blogger's reply-to-message is always claimed here first
# and never mis-routed into receipt intake (a reply carries
# reply_to_message; a fresh receipt never does) -- the F.reply_to_message
# filter itself lets every non-reply message fall through unaffected to the
# receipt-intake/other handlers below.

support_reply_router = Router(name="support_reply")


@support_reply_router.message(F.reply_to_message)
async def on_support_reply(message: Message, bot) -> None:
    """Own-session-per-event (matches _handle_incoming_receipt's
    convention). Looks up the SupportMessage by the replied-to message's
    id; if none is tracked OR the replying user is not that message's
    owning blogger, this is a silent no-op (mirrors _handle_review_action's
    mandatory ownership re-check, T-02-03-01 -- a reply can never leak to
    the wrong subscriber). Otherwise relays the reply text to the original
    subscriber and stamps replied_at. This path is never subject to
    support_service's subscriber rate limit (D-05) -- it doesn't call
    submit_support_message at all.

    260721-lsr: this is the ONLY aiogram-registered F.reply_to_message
    handler (see the ROUTER / FILTER DISAMBIGUATION section of
    260721-lsr-PLAN.md for why a second registered handler would be
    silently shadowed). It CLAIMS the message only on a positive subscriber
    match; on any miss (no tracked SupportMessage, or ownership mismatch)
    it falls out of this session block and delegates to
    on_blogger_support_reply, which does the equivalent lookup/relay one
    level up the chain (admin -> blogger) without ever being separately
    registered with aiogram."""
    async with async_session_maker() as session:
        support_msg = await support_service.get_by_forwarded_message_id(
            session, message.reply_to_message.message_id, message.from_user.id
        )
        if support_msg is not None and support_msg.blogger.telegram_user_id == message.from_user.id:
            reply_text = message.text or message.caption
            if reply_text is None:
                return

            blogger_name = _blogger_display_name(support_msg.blogger)
            text = support_service.REPLY_RELAY_TEMPLATE.format(
                blogger_name=blogger_name, reply_text=reply_text
            )
            await bot.send_message(support_msg.subscriber.telegram_user_id, text)

            support_msg.replied_at = datetime.now(timezone.utc)
            session.add(support_msg)
            await session.commit()
            return

    await on_blogger_support_reply(message, bot)


async def on_blogger_support_reply(message: Message, bot) -> None:
    """260721-lsr: the blogger<->admin reply-relay, one level up the chain
    from on_support_reply above. Delegated to by on_support_reply on a
    subscriber-lookup miss -- deliberately NOT decorated / NOT registered
    with aiogram (a second independently-registered F.reply_to_message
    handler would be silently shadowed whenever on_support_reply's own
    lookup misses and returns early, since aiogram treats an early `return`
    as handled, not UNHANDLED; see the ROUTER / FILTER DISAMBIGUATION
    section of 260721-lsr-PLAN.md, verified against the installed aiogram
    3.29.1 source). Own-session-per-event, mirroring on_support_reply's
    convention.

    Guard order: cheap admin-identity check first (no DB query) -- only
    settings.platform_admin_telegram_id may trigger this relay, a strictly
    stronger gate than the subscriber path's per-blogger JOIN scoping, per
    the merged-identity safety note in 260721-lsr-PLAN.md. Then the
    forwarded_message_id lookup; then a reply_text presence check. Any miss
    is a silent no-op -- mirrors on_support_reply's ownership-recheck
    discipline, never leaks a relay to the wrong recipient."""
    if message.from_user.id != settings.platform_admin_telegram_id:
        return

    async with async_session_maker() as session:
        blogger_support_msg = await support_service.get_blogger_support_message_by_forwarded_id(
            session, message.reply_to_message.message_id
        )
        if blogger_support_msg is None:
            return

        reply_text = message.text or message.caption
        if reply_text is None:
            return

        text = support_service.BLOGGER_SUPPORT_REPLY_TEMPLATE.format(reply_text=reply_text)
        await bot.send_message(blogger_support_msg.blogger.telegram_user_id, text)

        blogger_support_msg.replied_at = datetime.now(timezone.utc)
        session.add(blogger_support_msg)
        await session.commit()


# --- Platform commission receipt intake (BILL-01/BILL-02, D-02, Phase 4 -----
# Plan 03) -------------------------------------------------------------------
#
# A blogger paying their monthly platform commission sends a receipt as a
# plain document/photo, exactly like a subscriber -- but it must be routed
# to billing_service.submit_commission_receipt, not the subscriber-receipt
# intake above. commission_receipt_router is registered BEFORE receipt_router
# in app/main.py (D-02: retargeted recipient, same reuse discipline as
# support_reply_router) so a blogger with an open commission invoice is
# always claimed here first. Documented MVP routing rule: if a blogger is
# SIMULTANEOUSLY mid-payment as a subscriber elsewhere (a rare edge case --
# a blogger subscribing to another blogger's channel), the open-invoice
# branch below takes precedence for as long as they have an unpaid invoice.

commission_receipt_router = Router(name="commission_receipt_intake")

_NO_OPEN_INVOICE_MESSAGE = (
    "Не нашли открытый счёт на комиссию для вашего аккаунта. Откройте бота "
    "ещё раз после того, как получите счёт."
)


async def _blogger_has_open_commission_invoice(message: Message) -> bool:
    """Custom aiogram filter: True only when the sending Telegram user is a
    Blogger with at least one unpaid PlatformInvoice -- everything else
    (a genuine subscriber, or a blogger with no open invoice) falls through
    unaffected to receipt_router/other handlers below."""
    if message.from_user is None:
        return False
    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice.id)
            .join(Blogger, Blogger.id == PlatformInvoice.blogger_id)
            .where(
                Blogger.telegram_user_id == message.from_user.id,
                PlatformInvoice.status == "unpaid",
            )
        )
        return result.first() is not None


async def _handle_commission_receipt(
    message: Message, bot, *, telegram_file, content_type: str, kind: str
) -> None:
    """Own-session-per-event (matches _handle_incoming_receipt's
    convention)."""
    async with async_session_maker() as session:
        file_bytes_io = await bot.download(telegram_file)
        file_bytes = file_bytes_io.read()

        try:
            await billing_service.submit_commission_receipt(
                session,
                bot,
                blogger_telegram_id=message.from_user.id,
                file_bytes=file_bytes,
                content_type=content_type,
                kind=kind,
                message_date=message.date,
            )
        except billing_service.NoBloggerError:
            await message.answer(_NO_OPEN_INVOICE_MESSAGE)
            return
        except billing_service.NoOpenInvoiceError:
            await message.answer(_NO_OPEN_INVOICE_MESSAGE)
            return
        except receipt_service.InvalidReceiptFileError:
            await message.answer(_INVALID_FILE_MESSAGE)
            return

        await message.answer(billing_service.COMMISSION_RECEIPT_ACK_MESSAGE)


@commission_receipt_router.message(F.document, _blogger_has_open_commission_invoice)
async def on_commission_receipt_document(message: Message, bot) -> None:
    content_type = message.document.mime_type or "application/octet-stream"
    await _handle_commission_receipt(
        message, bot, telegram_file=message.document, content_type=content_type, kind="pdf"
    )


@commission_receipt_router.message(F.photo, _blogger_has_open_commission_invoice)
async def on_commission_receipt_photo(message: Message, bot) -> None:
    largest = message.photo[-1]
    await _handle_commission_receipt(
        message, bot, telegram_file=largest, content_type="image/jpeg", kind="screenshot"
    )


# --- Blogger manual-review queue (D-01, PAY-05/PAY-06, RESEARCH.md Pattern 6) -
#
# Every queued payment reaches the blogger as an inline-button DM (sent from
# _handle_incoming_receipt above). The callback handler MUST re-verify that
# the clicking Telegram user (CallbackQuery.from_user.id) actually owns the
# blogger row the payment belongs to BEFORE mutating anything -- a
# payment_id round-tripped through Telegram is, in principle, client
# suppliable, and is never itself proof of authorization (T-02-03-01, the
# same IDOR lesson already fixed once in Phase 1's channel-preview
# ownership check). Copy is the exact 02-UI-SPEC.md Bot Message Components
# text.

review_router = Router(name="payment_review")

_REVIEW_KIND_LABELS = {"pdf": "PDF из «Мой налог»", "screenshot": "скриншот"}

_REVIEW_TZ = ZoneInfo("Europe/Moscow")

_CONFIRM_OUTCOME_MESSAGE = (
    # UI-SPEC's copy carries a "{expiry_date}" placeholder, but Phase 2
    # tracks no renewal/expiry data at all (that's Phase 3 scope) -- per the
    # identical decision already made for Screen 3's Confirmed variant
    # (02-02-SUMMARY.md/Task 3, "do not invent Phase 3 renewal data"), this
    # DM uses a generic line instead of fabricating an expiry date.
    "Оплата подтверждена ✅ Подписка активна."
)

_REJECT_OUTCOME_MESSAGE = (
    "Блогер не подтвердил оплату. У вас есть 24 часа, чтобы прислать "
    "корректный чек — иначе доступ к каналу будет закрыт. Пришлите чек "
    "ещё раз прямо в этот чат."
)

_OWNERSHIP_DENIED_ALERT = "Не найдено или недоступно"

_ALREADY_PROCESSED_ALERT = "Этот чек уже обработан"


class ReviewAction(str, Enum):
    confirm = "confirm"
    reject = "reject"


class ReviewCallback(CallbackData, prefix="rev"):
    action: ReviewAction
    payment_id: int


def build_review_keyboard(payment_id: int) -> InlineKeyboardMarkup:
    """Exact D-01 button labels -- do not paraphrase (02-UI-SPEC.md)."""
    builder = InlineKeyboardBuilder()
    builder.button(
        text="✅ Подтверждаю",
        callback_data=ReviewCallback(action=ReviewAction.confirm, payment_id=payment_id),
    )
    builder.button(
        text="❌ Не вижу оплаты",
        callback_data=ReviewCallback(action=ReviewAction.reject, payment_id=payment_id),
    )
    return builder.as_markup()


def _review_queue_text(
    username: str | None,
    price: int,
    kind: str,
    message_date: datetime,
    receipt_date_extracted: str | None = None,
) -> str:
    handle = f"@{username}" if username else "без username"
    kind_label = _REVIEW_KIND_LABELS.get(kind, kind)
    if message_date.tzinfo is None:
        message_date = message_date.replace(tzinfo=timezone.utc)
    formatted = message_date.astimezone(_REVIEW_TZ).strftime("%d.%m.%Y %H:%M")
    # 260720-rdt: purely informational second date line -- the receipt's OWN
    # printed date/time (best-effort, unlabeled regex extraction, LOW
    # confidence -- see receipt_verification.py), shown only when extracted,
    # explicitly flagged as needing manual comparison. Never gates anything;
    # the blogger already makes the final confirm/reject call regardless.
    receipt_date_line = (
        f"Дата на чеке: {receipt_date_extracted} "
        "(сверьте вручную — автоматическое распознавание даты не гарантировано)\n"
        if receipt_date_extracted
        else ""
    )
    return (
        "Новый чек на проверку\n"
        f"Подписчик: {handle}\n"
        f"Сумма: {price} ₽\n"
        f"Способ: {kind_label}\n"
        f"Дата: {formatted}\n"
        f"{receipt_date_line}\n"
        "Сверьте с банком и подтвердите."
    )


async def _handle_review_action(
    query: CallbackQuery, callback_data: ReviewCallback, bot: Bot, *, action: ReviewAction
) -> None:
    """Own-session-per-callback (matches _handle_incoming_receipt's
    convention). The ownership re-check happens BEFORE any service call --
    a mismatch never reaches confirm_payment/reject_payment (T-02-03-01).

    Phase 4 Plan 03 (D-02, T-04-03-01) branch: when `payment.platform_invoice_id`
    is set, this Payment is a blogger's COMMISSION receipt to the platform,
    not a subscriber's receipt to a blogger -- the ownership check is
    PARALLEL, never a replacement: it authorizes ONLY
    `query.from_user.id == settings.platform_admin_telegram_id` for a
    commission payment, and the paying blogger themselves is refused (the
    existing subscriber-payment blogger-ownership check below is completely
    unchanged for every other payment).

    Idempotency guard (T-02-08-01, 02-UAT.md Gaps §4): runs AFTER the
    ownership check and BEFORE any mutation/subscriber DM. A payment whose
    status is no longer "pending_review" was already decided by a prior
    delivery of this same callback (blogger double-tap, or a Telegram
    webhook retry) -- confirm_payment/reject_payment (and,
    for a commission payment, billing_service.decide_commission_payment)
    move status off "pending_review" on the first successful call, so a
    repeat delivery is a no-op here: just an "already processed" toast, no
    re-mutation, no second DM."""
    async with async_session_maker() as session:
        payment = await subscription_service.get_payment(session, callback_data.payment_id)
        if payment is None:
            await bot.answer_callback_query(
                query.id, text=_OWNERSHIP_DENIED_ALERT, show_alert=True
            )
            return

        is_commission = payment.platform_invoice_id is not None
        if is_commission:
            authorized = query.from_user.id == settings.platform_admin_telegram_id
        else:
            authorized = payment.blogger.telegram_user_id == query.from_user.id

        if not authorized:
            await bot.answer_callback_query(
                query.id, text=_OWNERSHIP_DENIED_ALERT, show_alert=True
            )
            return

        if payment.status != "pending_review":
            await bot.answer_callback_query(query.id, text=_ALREADY_PROCESSED_ALERT)
            return

        if is_commission:
            await billing_service.decide_commission_payment(session, payment, action=action.value)
            await bot.answer_callback_query(
                query.id, text="Подтверждено" if action == ReviewAction.confirm else "Отклонено"
            )
            paying_blogger_telegram_id = payment.blogger.telegram_user_id
            month_year = (
                billing_service.format_month_year(payment.platform_invoice.period_start)
                if payment.platform_invoice is not None
                else ""
            )
            outcome_template = (
                billing_service.COMMISSION_CONFIRMED_MESSAGE
                if action == ReviewAction.confirm
                else billing_service.COMMISSION_REJECTED_MESSAGE
            )
            await bot.send_message(
                paying_blogger_telegram_id, outcome_template.format(month_year=month_year)
            )
        else:
            subscriber_telegram_id = payment.subscriber.telegram_user_id

            if action == ReviewAction.confirm:
                await subscription_service.confirm_payment(session, payment)
                await bot.answer_callback_query(query.id, text="Подтверждено")
                outcome_message = _CONFIRM_OUTCOME_MESSAGE
            else:
                await subscription_service.reject_payment(session, payment)
                await bot.answer_callback_query(query.id, text="Отклонено")
                outcome_message = _REJECT_OUTCOME_MESSAGE

            # D-10: the SUBSCRIBER-facing outcome DM must go through the
            # blogger's OWN bot, not the platform bot this callback tap
            # arrived on (05-05-PLAN.md Task 2, the "most easily-missed"
            # audience mismatch per 05-RESEARCH.md Pattern 4). The state
            # mutation above already happened and is never rolled back if
            # the blogger's bot turns out to be unresolvable -- mirrors the
            # defensive get_blogger_bot pattern in subscription_service.py's
            # sweep helpers: log and skip the DM rather than raise
            # uncaught, so the callback still gets answered.
            try:
                blogger_bot = await blogger_bot_service.get_blogger_bot(
                    session, payment.blogger_id
                )
            except (
                blogger_bot_service.BloggerBotNotConfiguredError,
                blogger_bot_service.CorruptTokenError,
            ) as exc:
                logger.warning(
                    "_handle_review_action: skipping subscriber outcome DM, "
                    "blogger %s bot not resolvable (%s)", payment.blogger_id, exc,
                )
            else:
                await blogger_bot.send_message(subscriber_telegram_id, outcome_message)

        # Remove the inline keyboard so this message can't be re-actioned
        # (belt-and-braces alongside the status guard above). Editing may
        # fail harmlessly if the message is too old, already edited, or
        # inaccessible (query.message is None for an old/deleted message
        # per Bot API) -- never let that raise out of the handler.
        if query.message is not None:
            try:
                await query.message.edit_reply_markup(reply_markup=None)
            except TelegramAPIError:
                pass


@review_router.callback_query(ReviewCallback.filter(F.action == ReviewAction.confirm))
async def on_review_confirm(query: CallbackQuery, callback_data: ReviewCallback, bot: Bot) -> None:
    await _handle_review_action(query, callback_data, bot, action=ReviewAction.confirm)


@review_router.callback_query(ReviewCallback.filter(F.action == ReviewAction.reject))
async def on_review_reject(query: CallbackQuery, callback_data: ReviewCallback, bot: Bot) -> None:
    await _handle_review_action(query, callback_data, bot, action=ReviewAction.reject)


# --- Bot-setup token intake (D-03/D-04/D-05/D-06/D-07/D-09, Phase 5 Plan 03) -
#
# A blogger who armed the flow (Blogger.bot_setup_started_at set via the Mini
# App's POST /api/blogger/bot-setup/arm, Screen A's "Готово, я скопировал
# токен" CTA) sends their own BotFather token as a plain chat message to the
# platform bot. This router recognizes that message via a short-TTL armed
# filter (mirrors _blogger_has_open_commission_invoice's custom-filter shape
# above), validates the token via a throwaway getMe() call -- shape-matching
# alone is never treated as proof (Security V5) -- stores it encrypted
# (D-05), deletes the token message from chat history on BOTH the success
# and failure paths (a secret must never linger in history), and on success
# immediately registers the blogger's own webhook + Mini App menu button
# (D-06) before advancing the blogger to the admin-rights step (D-03: that
# next step targets the blogger's OWN bot, since only it can hold
# channel-admin rights). No migration/opt-in branch exists here (D-07):
# every blogger who arms the flow goes through this exact path.

bot_token_router = Router(name="bot_token_intake")

_BOT_TOKEN_ARM_TTL = timedelta(minutes=30)

_TOKEN_SHAPE_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{30,}$")

_TOKEN_INVALID_MESSAGE = (
    "Токен не подошёл. Проверьте, что скопировали его целиком из сообщения "
    "BotFather, и отправьте ещё раз в этот чат."
)

# D-03: advances the blogger to the admin-rights step targeting THEIR OWN
# bot -- reuses 05-UI-SPEC.md's Screen C body copy verbatim (template
# placeholders filled in, no invented prose beyond what UI-SPEC specifies).
_BOT_TOKEN_ACCEPTED_MESSAGE = (
    "Добавьте @{bot_username} администратором канала «{channel_name}», "
    "чтобы подписчики могли получать доступ."
)

# Quick task 260804-psh: edits the proactive "waiting for your token"
# message (sent on arm, app/api/blogger.py::arm_bot_setup) in place on
# successful token acceptance -- resolves the wait, no second dangling
# message is left in the chat.
_BOT_TOKEN_RECEIVED_EDIT = "✅ Токен получен"


async def _blogger_awaiting_bot_token(message: Message) -> bool:
    """Custom aiogram filter: True only when the sending Telegram user is a
    Blogger whose bot_setup_started_at is set AND within the short TTL
    window -- everything else (a genuine subscriber, an unrelated message, or
    a stale/expired arm) falls through unaffected to other routers. Identity
    is always message.from_user.id -- never a client-supplied blogger id
    (Security Domain V4, T-05-03-03)."""
    if message.from_user is None:
        return False
    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == message.from_user.id)
        )
        blogger = result.scalar_one_or_none()
        if blogger is None or blogger.bot_setup_started_at is None:
            return False
        started_at = blogger.bot_setup_started_at
        if started_at.tzinfo is None:
            started_at = started_at.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - started_at <= _BOT_TOKEN_ARM_TTL


@bot_token_router.message(F.text, _blogger_awaiting_bot_token)
async def on_bot_token(message: Message) -> None:
    """Validates+stores an armed blogger's candidate bot token (D-04/D-05/
    D-06/D-09). Never logs or echoes the candidate token text."""
    candidate = (message.text or "").strip()

    if not _TOKEN_SHAPE_RE.match(candidate):
        # Cheap pre-filter only -- getMe is the authoritative check (V5).
        # Leaves the flow armed so the blogger can resend.
        await message.answer(_TOKEN_INVALID_MESSAGE)
        return

    throwaway_bot = Bot(token=candidate)
    try:
        me = await throwaway_bot.get_me()
    except (TelegramUnauthorizedError, TelegramAPIError):
        # Invalid/garbage token: never leave a secret in chat history even
        # on failure, tell the blogger to resend, leave the flow armed --
        # no BloggerBot row is created.
        try:
            await message.delete()
        except TelegramAPIError:
            pass
        await message.answer(_TOKEN_INVALID_MESSAGE)
        return
    finally:
        await throwaway_bot.session.close()

    async with async_session_maker() as session:
        result = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == message.from_user.id)
        )
        blogger = result.scalar_one_or_none()
        if blogger is None:
            # Defensive only -- the filter above already confirmed this
            # blogger exists at dispatch time.
            return

        # D-09: always a fresh setup, never an in-place patch -- replaces
        # any existing (e.g. revoked) row.
        await blogger_bot_service.create_or_replace_blogger_bot(
            session, blogger.id, token=candidate, bot_username=me.username
        )
        # Quick task 260804-psh: capture the stored wait-message id before
        # clearing it, so it can be edited in place below.
        wait_message_id = blogger.bot_setup_wait_message_id
        blogger.bot_setup_started_at = None
        blogger.bot_setup_wait_message_id = None
        session.add(blogger)
        await session.commit()

        # D-05: delete the token message from chat history now that it has
        # been persisted encrypted -- never left lingering in history.
        try:
            await message.delete()
        except TelegramAPIError:
            pass

        # Quick task 260804-psh: resolve the proactive "waiting for your
        # token" message in place -- edit rather than delete-and-resend, so
        # the blogger does not end up with two consecutive bot messages.
        # chat_id is always message.from_user.id, the same user the id was
        # recorded for. Fail-safe: a message the blogger already deleted
        # must never break token intake.
        if wait_message_id is not None:
            try:
                await platform_bot.edit_message_text(
                    chat_id=message.from_user.id,
                    message_id=wait_message_id,
                    text=_BOT_TOKEN_RECEIVED_EDIT,
                )
            except TelegramAPIError:
                pass

        # D-06: register the blogger's own webhook + Mini App menu button,
        # then flip status to "active" only once that registration call has
        # been made.
        blogger_bot_instance = await blogger_bot_service.get_blogger_bot(session, blogger.id)
        row = await blogger_bot_service.get_row(session, blogger.id)
        await blogger_bot_service.register_webhook(blogger_bot_instance, row.webhook_secret)
        row.status = "active"
        session.add(row)
        await session.commit()

        # Quick Task 260803-5eg: sync the bot's own profile photo to the
        # blogger's currently-cached channel photo at first connect too --
        # without this the bot would keep BotFather's default photo until
        # the channel photo next changes, making the feature invisible on
        # the primary flow. Fail-safe by construction (never raises).
        await blogger_bot_service.sync_profile_photo(session, blogger, blogger.channel_photo)

        channel_name = blogger.channel_title or ""
        bot_username = me.username or ""

    await message.answer(
        _BOT_TOKEN_ACCEPTED_MESSAGE.format(bot_username=bot_username, channel_name=channel_name)
    )
