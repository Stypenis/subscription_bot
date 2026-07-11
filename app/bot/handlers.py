"""my_chat_member event handlers — channel discovery (D-04/D-05) — and the
receipt-intake router (PAY-02, Plan 02).

Registered unconditionally at app startup (not scoped to any onboarding
state machine): this event stream is the *only* source of truth for "which
channels is this bot admin in" (01-RESEARCH.md Pattern 1). Gaps in listening
create permanent, unrecoverable-without-a-manual-recheck gaps in D-04's list
(Pitfall 1) — so this router must be live from the very first deploy.
"""
from aiogram import F, Router
from aiogram.filters.chat_member_updated import (
    ADMINISTRATOR,
    IS_NOT_MEMBER,
    KICKED,
    LEFT,
    MEMBER,
    ChatMemberUpdatedFilter,
)
from aiogram.types import ChatMemberUpdated, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy import select

from app.db.models import Blogger
from app.db.session import async_session_maker
from app.services import channel_service, receipt_service, subscriber_service

router = Router(name="channel_membership")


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

_PROVISIONAL_GRANT_TEMPLATE = (
    "Чек получен ✅ Доступ уже открыт — добро пожаловать в канал «{blogger_name}»! "
    "Финальную проверку блогер завершит в течение 24 часов; если что-то не "
    "сойдётся — мы сообщим и попросим прислать чек ещё раз."
)


async def _blogger_display_name(session, blogger_id: int) -> str:
    result = await session.execute(select(Blogger).where(Blogger.id == blogger_id))
    blogger = result.scalar_one_or_none()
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


async def _handle_incoming_receipt(
    message: Message, bot, *, telegram_file, content_type: str, kind: str
) -> None:
    """Own-session-per-event (matches bot_promoted's convention above)."""
    async with async_session_maker() as session:
        subscriber = await subscriber_service.get_or_create_subscriber(
            session, message.from_user.id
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

        blogger_name = await _blogger_display_name(session, subscriber.active_blogger_id)
        text, keyboard = _outcome_reply(
            outcome.outcome, outcome.price, blogger_name, outcome.invite_link
        )
        await message.answer(text, reply_markup=keyboard)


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
