# Phase 2: Subscriber Payment & Access - Pattern Map

**Mapped:** 2026-07-11
**Files analyzed:** 10
**Analogs found:** 10 / 10 (all role-match or exact against real Phase 1 code)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/db/models.py` (extend: `Subscriber`, `Payment`, extend `Subscription`) | model | CRUD | `app/db/models.py` (`Blogger`, `Subscription`, `ChannelLink`) | exact (same file, extend in place) |
| `app/api/subscriber.py` (new) | controller/route | request-response | `app/api/blogger.py` | exact |
| `app/api/schemas.py` (extend: offer/payment-info DTOs) | model (DTO) | request-response | `app/api/schemas.py` | exact (same file, extend in place) |
| `app/services/subscriber_service.py` (new) | service | CRUD | `app/services/blogger_service.py` | exact |
| `app/services/receipt_service.py` (new) | service | event-driven (orchestrates verify+grant+queue) | `app/services/blogger_service.py` (`publish()`, transaction-owning shape) | role-match |
| `app/services/receipt_verification.py` (new) | service (pure logic) | transform | `app/services/channel_service.py` (`is_still_admin` — pure Bot-API-wrapping check) | role-match |
| `app/services/channel_access.py` (new) | service | event-driven | `app/services/channel_service.py` | exact |
| `app/bot/handlers.py` (extend: receipt intake router, review-queue callbacks, `chat_member` join handler) | bot handler / controller | event-driven | `app/bot/handlers.py` (`router`, `my_chat_member` handlers) | exact (same file, extend/add routers) |
| `app/main.py` (extend: register new router(s), `allowed_updates` webhook fix) | config/wiring | request-response | `app/main.py` | exact (same file, extend in place) |
| `app/api/deps.py` (no change expected; reused as-is) | middleware | request-response | `app/api/deps.py` | exact (reuse, not modify) |

## Pattern Assignments

### `app/db/models.py` (model, CRUD) — add `Subscriber`, `Payment`, extend `Subscription`

**Analog:** `app/db/models.py` — `Blogger` (identity-by-telegram_user_id pattern), `ChannelLink` (uniqueness-guard pattern), `Subscription` (price-snapshot reserved shape, lines 84-104)

**Identity-row pattern to copy for `Subscriber`** (mirrors `Blogger`, lines 26-59):
```python
class Blogger(Base):
    __tablename__ = "bloggers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    ...
    __table_args__ = (UniqueConstraint("telegram_user_id", name="uq_bloggers_telegram_user_id"),)
```
Apply the same shape to `Subscriber`: `telegram_user_id` (BigInteger, unique constraint, upserted via `on_conflict_do_nothing` exactly like `get_or_create_blogger`), plus `offer_accepted_at: Mapped[datetime | None]` for OFFER-01/02 (Pattern 1 in RESEARCH.md — server-side timestamp, never a client-only flag).

**Uniqueness-guard pattern to copy for dedup fields on `Payment`** (mirrors `ChannelLink`, lines 106-125 — `chat_id` unique + comment explaining why uniqueness lives here not upstream):
```python
class ChannelLink(Base):
    __tablename__ = "channel_links"
    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, unique=True)
    blogger_id: Mapped[int] = mapped_column(ForeignKey("bloggers.id"), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
```
Apply the same DB-level-uniqueness-as-the-real-guard idea to `Payment.chek_number` (PDF dedup) and `Payment.file_hash` (screenshot dedup, D-02) — a partial/nullable unique index per blogger, not an app-layer "check then insert" race.

**Price-snapshot pattern to extend `Subscription`** (lines 84-104, docstring is explicit that Phase 2 owns extending this table):
```python
class Subscription(Base):
    __tablename__ = "subscriptions"
    id: Mapped[int] = mapped_column(primary_key=True)
    blogger_id: Mapped[int] = mapped_column(ForeignKey("bloggers.id"), nullable=False, index=True)
    price_paid: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
```
Extend with `subscriber_id` (FK), `status` (enum-like string: pending/confirmed/rejected/revoked), `resubmission_deadline` (Pattern 7), `invite_link` (Pattern 8's join-detection needs to know which link belongs to which payment/subscription), `joined_at`. Keep `price_paid` copied at creation time — never re-read `Blogger.price` live (Pattern 4, carried from Phase 1).

**Receipt storage as `bytea`, mirroring `Blogger.channel_photo`/`channel_photo_content_type`** (lines 47-48):
```python
channel_photo: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
channel_photo_content_type: Mapped[str | None] = mapped_column(String, nullable=True)
```
Use the identical `LargeBinary` + `content_type` string pair for `Payment.file_bytes`/`file_content_type` (per CLAUDE.md's explicit "store as bytea" MVP decision).

---

### `app/api/subscriber.py` (controller, request-response) — offer-status, accept-offer, payment-info

**Analog:** `app/api/blogger.py` (entire file, esp. lines 1-24, 89-102, 135-165)

**Router + imports pattern** (lines 1-25):
```python
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import (...)
from app.bot.bot import bot
from app.db.models import Blogger, BotChannelMembership
from app.db.session import get_session
from app.services import blogger_service

blogger_router = APIRouter(prefix="/api/blogger", tags=["blogger"])
```
Copy this shape verbatim for `subscriber_router = APIRouter(prefix="/api/subscriber", tags=["subscriber"])`. Reuse `get_current_blogger`/`AuthenticatedBlogger` from `app/api/deps.py` as-is for the subscriber's own initData auth (the dependency is identity-agnostic — it just resolves a Telegram user, works equally for a subscriber Mini App session; do not fork a parallel `get_current_subscriber` unless a field genuinely differs).

**Get-or-create + persist pattern for offer-status/accept-offer (mirrors lines 89-102 `onboarding_details`)**:
```python
@blogger_router.post("/onboarding-details", response_model=OnboardingDetailsOut)
async def onboarding_details(
    payload: OnboardingDetailsIn,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> OnboardingDetailsOut:
    blogger = await blogger_service.get_or_create_blogger(session, auth.telegram_user_id)
    blogger = await blogger_service.save_onboarding_details(
        session, blogger, about=payload.about, price=payload.price
    )
    return OnboardingDetailsOut(about=blogger.about, price=blogger.price)
```
`POST /api/subscriber/accept-offer` follows this exact shape: `get_or_create_subscriber()` then a service call that is idempotent (setting `offer_accepted_at` again when already set is a no-op — mirror `save_onboarding_details`'s "never overwrite already-chosen price" idempotency comment at lines 176-178).

**Compliance-gate reuse pattern for payment-info (mirrors `can_accept_payments` call site, and settings-screen gate shape lines 156-165)**:
```python
@blogger_router.get("/settings", response_model=SettingsOut)
async def get_settings(
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SettingsOut:
    blogger = await _resolve_owned_blogger(session, auth)
    return SettingsOut(**blogger_service.get_settings(blogger))
```
`GET /api/subscriber/payment-info?blogger_slug=...` must resolve the target `Blogger` by slug, then call `blogger_service.can_accept_payments(blogger)` (Pattern 2, RESEARCH.md) — return 403 if `False`, exactly like `channel_preview`'s ownership-check-then-403 shape (lines 69-80).

**Error-to-HTTP translation pattern (mirrors `_resolve_owned_blogger`, lines 135-153)**:
```python
async def _resolve_owned_blogger(session, auth):
    try:
        return await blogger_service.resolve_own_blogger(session, auth.telegram_user_id, auth.start_param)
    except blogger_service.NoSuchBloggerError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Blogger not found") from exc
    except blogger_service.NotBloggerOwnerError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to act on this blogger") from exc
```
Copy this "service raises typed exception -> route translates to HTTP status" convention for any subscriber-facing error path (e.g. blogger slug not found -> 404; blogger not payment-eligible -> 403).

---

### `app/api/schemas.py` (extend) — offer/payment-info DTOs

**Analog:** `app/api/schemas.py` (whole file, esp. `SettingsOut` lines 82-97, `OnboardingDetailsIn`/`Out` lines 10-25)

**Server-is-source-of-truth DTO comment convention (lines 1-6, repeated per-class)**:
```python
class SettingsOut(BaseModel):
    """... payments_ready is derived from blogger_service.can_accept_payments --
    the single server-side source of truth ... The client receives only this
    boolean, never the raw compliance fields as an authority ..."""
```
Apply identically to a new `OfferStatusOut` (`accepted: bool`) and `PaymentInfoOut` (`payment_link: str | None`, `price: int`, `eligible: bool` — mirrors `payments_ready`'s "boolean only, never raw fields as an authority" framing). Field-level `Field(gt=0)`/`max_length` constraints mirror `PriceChangeIn` (lines 57-66) — apply the same bounded-input style to any new amount fields.

---

### `app/services/subscriber_service.py` (service, CRUD) — offer acceptance, subscriber identity

**Analog:** `app/services/blogger_service.py` (`get_or_create_blogger` lines 68-80, idempotent-set pattern lines 173-189)

**Get-or-create pattern (lines 68-80), copy verbatim shape**:
```python
async def get_or_create_blogger(session: AsyncSession, telegram_user_id: int) -> Blogger:
    await session.execute(
        insert(Blogger)
        .values(telegram_user_id=telegram_user_id)
        .on_conflict_do_nothing(constraint="uq_bloggers_telegram_user_id")
    )
    await session.commit()
    result = await session.execute(select(Blogger).where(Blogger.telegram_user_id == telegram_user_id))
    return result.scalar_one()
```
`subscriber_service.get_or_create_subscriber(session, telegram_user_id)` copies this exactly, targeting the new `Subscriber` model/constraint name.

**Idempotent-set pattern (mirrors `save_onboarding_details`'s "never overwrite" guard, lines 173-189)** — apply to `accept_offer()`: only set `offer_accepted_at` if currently `None`; setting again is a documented no-op (OFFER-02), same style as the price-default-only-once comment.

---

### `app/services/receipt_service.py` (service, event-driven orchestration)

**Analog:** `app/services/blogger_service.py::publish()` (lines 245-286) — closest existing "orchestrates multiple sub-steps + commits + returns a result" service function; also mirrors its exception-based control flow (`ChannelAlreadyClaimedError`).

**Orchestration + typed-exception pattern to copy**:
```python
class ChannelAlreadyClaimedError(Exception):
    def __init__(self, chat_id: int):
        self.chat_id = chat_id
        super().__init__(f"chat_id {chat_id} is already linked to another blogger")

async def publish(session, blogger, *, chat_id, inn, attested, payment_link) -> tuple[str, str]:
    await _link_channel(session, blogger, chat_id)
    ...
    session.add(blogger)
    await session.commit()
    await session.refresh(blogger)
    return page_url, blogger.slug
```
`receipt_service.submit_receipt(session, bot, subscriber, file_bytes, content_type, kind, message_date)` follows the same shape: call `receipt_verification.check_pdf/check_screenshot()` (pure, returns an outcome enum, never raises for a normal fraud-check failure — RESEARCH.md Pattern 4), then unconditionally insert the `Payment` row, then call `channel_access.grant()` if no explicit violation (Pattern 5, RESEARCH.md), committing once per logical step the way `publish()` commits after `_link_channel` and again after the final `blogger` update.

---

### `app/services/receipt_verification.py` (service, transform/pure)

**Analog:** `app/services/channel_service.py::is_still_admin` (lines 45-48) — the one existing example of a pure "wrap an external check, return a bool/result, no DB write" service function.

```python
async def is_still_admin(bot: Bot, chat_id: int) -> bool:
    """Defensive re-check ... never trust a stored row blindly."""
    member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return isinstance(member, (ChatMemberAdministrator, ChatMemberOwner))
```
Copy the "narrow, pure, single-purpose async function with a docstring stating what invariant it defends" shape for `check_pdf(file_bytes, blogger, expected_amount) -> VerificationResult` and `check_screenshot(...)`. No analog exists in this codebase for pdfplumber/Pillow/hashlib usage — build fresh per RESEARCH.md's Pattern 4 and Code Examples sections (no local precedent, first use of file-parsing libs in this project).

---

### `app/services/channel_access.py` (service, event-driven) — grant/revoke/is_member

**Analog:** `app/services/channel_service.py` (whole file) — closest existing "wraps Bot API channel-membership calls, takes a `Bot` + ids, returns/persists a result" module.

**Bot-API-wrapping + docstring convention to copy (lines 1-9, 45-48)**:
```python
"""Channel membership tracking (RESEARCH.md Pattern 1) + defensive re-check (Pattern 2)."""
from aiogram import Bot
...
async def is_still_admin(bot: Bot, chat_id: int) -> bool:
    """Defensive re-check (RESEARCH.md Pattern 2) — never trust a stored row blindly."""
    member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return isinstance(member, (ChatMemberAdministrator, ChatMemberOwner))
```
`channel_access.grant(bot, chat_id, subscriber_telegram_id)` copies this exact `bot.get_chat_member` call shape for its own `is_member()` pre-check (ACCESS-02) before calling `bot.create_chat_invite_link(...)` (RESEARCH.md Pattern 8 / Code Examples). `revoke()`/`re_grant()` follow the same "narrow async function per Bot API operation, docstring states the invariant" style as `upsert_membership`/`is_still_admin`. On any Bot API failure, do NOT follow a bare `except: pass` — there is no existing analog for this in the codebase (Phase 1 never handled a Bot API failure path), so follow RESEARCH.md's explicit ACCESS-03 instruction: catch, then `await bot.send_message(blogger.telegram_user_id, ...)`.

**Idempotent upsert pattern for tracking membership changes (mirrors `upsert_membership`, lines 11-42)** — if `channel_access` needs to persist "which invite link belongs to which payment," reuse the same `insert(...).on_conflict_do_update(...)` shape shown here.

---

### `app/bot/handlers.py` (extend) — receipt intake, review-queue callbacks, `chat_member` join handler

**Analog:** `app/bot/handlers.py` (entire existing file, lines 1-52) — same file, add new `Router`s alongside the existing one.

**Router registration + docstring convention (lines 1-23)**:
```python
"""my_chat_member event handlers — channel discovery (D-04/D-05).
Registered unconditionally at app startup ..."""
from aiogram import Router
from aiogram.filters.chat_member_updated import (
    ADMINISTRATOR, IS_NOT_MEMBER, KICKED, LEFT, MEMBER, ChatMemberUpdatedFilter,
)
from aiogram.types import ChatMemberUpdated

from app.db.session import async_session_maker
from app.services import channel_service

router = Router(name="channel_membership")
```
Add `receipt_router = Router(name="receipt_intake")` and `review_router = Router(name="payment_review")` in the same file (or new modules included the same way in `app/main.py`), each opening its own session per-handler via `async_session_maker()` exactly as below.

**Event handler + own-session-per-event pattern (lines 26-51)**:
```python
@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> ADMINISTRATOR)
)
async def bot_promoted(event: ChatMemberUpdated) -> None:
    async with async_session_maker() as session:
        await channel_service.upsert_membership(
            session, chat_id=event.chat.id, title=event.chat.title,
            added_by_user_id=event.from_user.id, status="administrator",
        )
```
Copy this `async with async_session_maker() as session:` pattern verbatim for `@receipt_router.message(F.document)`/`F.photo` handlers and the `@router.chat_member(ChatMemberUpdatedFilter(...))` join-detection handler (RESEARCH.md Pattern 3 / Code Examples show the aiogram-specific filter shapes; this codebase's own file shows the session-per-event convention that must wrap them). For the review-queue `CallbackData` handlers, follow the ownership-check-then-act shape from RESEARCH.md Pattern 6 (own-session-per-callback identical to the above), re-verifying `CallbackQuery.from_user.id` against the payment's blogger the same way `channel_preview` (app/api/blogger.py lines 69-80) re-verifies membership ownership before acting — never trust the ID alone.

---

### `app/main.py` (extend) — router registration, `allowed_updates` webhook fix

**Analog:** `app/main.py` (whole file, lines 1-22)

**Router-inclusion pattern (lines 13-22)**:
```python
from app.api.blogger import blogger_router, media_router
from app.bot.bot import bot, dp
from app.bot.handlers import router as channel_membership_router
from app.config import settings

dp.include_router(channel_membership_router)

app = FastAPI(title="Subscription Bot")
app.include_router(blogger_router)
app.include_router(media_router)
```
Add `from app.api.subscriber import subscriber_router`, `app.include_router(subscriber_router)`, and `dp.include_router(receipt_router)` / `dp.include_router(review_router)` in the same style. The `allowed_updates` webhook fix (RESEARCH.md Hard Problem 2 / Pitfall 3) has no existing in-repo analog — the webhook is currently registered bare per this file's own docstring/README; add an explicit `allowed_updates=["message", "my_chat_member", "chat_member", "callback_query"]` at whatever point `set_webhook` is called (likely startup, not shown in this file — check README/deploy script per RESEARCH.md A2).

---

## Shared Patterns

### Auth (initData, Mini App routes)
**Source:** `app/api/deps.py` (whole file)
**Apply to:** `app/api/subscriber.py` — all routes. Reuse `get_current_blogger`/`AuthenticatedBlogger` verbatim; the dependency validates HMAC + auth_date freshness regardless of whether the caller is conceptually a "blogger" or "subscriber" (it just resolves a Telegram user). Do not hand-roll a parallel HMAC check (explicit CLAUDE.md "What NOT to Use" rule).

### Auth (bot messages/callbacks)
**Source:** none in-repo yet — first use this phase. Identity comes from `message.from_user.id` / `CallbackQuery.from_user.id` directly (Telegram already authenticates this), no HMAC involved. **Apply to:** receipt intake handlers (resolve/create `Subscriber` the same way `get_or_create_blogger` resolves/creates `Blogger`) and review-queue callbacks (re-verify `CallbackQuery.from_user.id == payment.blogger.telegram_user_id`, mirroring the ownership-check shape in `app/api/blogger.py::channel_preview`, lines 69-80, and `_resolve_owned_blogger`, lines 135-153).

### Ownership / IDOR check
**Source:** `app/api/blogger.py::_resolve_owned_blogger` (lines 135-153) + `blogger_service.resolve_own_blogger` (lines 83-106)
**Apply to:** review-queue callback handlers (Pattern 6) and any subscriber-facing route that takes a blogger slug or payment ID from the client — never trust ID presence alone; resolve, then compare the authenticated identity against the row's actual owner, raising a typed exception the route layer translates to 403/404.

### Idempotent get-or-create by `telegram_user_id`
**Source:** `app/services/blogger_service.py::get_or_create_blogger` (lines 68-80)
**Apply to:** new `subscriber_service.get_or_create_subscriber` — identical `insert(...).on_conflict_do_nothing(constraint=...)` then `select(...).scalar_one()` shape.

### Price/amount-snapshot at row-creation time
**Source:** `app/db/models.py::Subscription.price_paid` (lines 96-100) + docstring (lines 84-93), `blogger_service.change_price` comment (lines 109-115)
**Apply to:** `Payment`/`Subscription` rows this phase creates — always copy `Blogger.price` at creation, never reference it live; a later price change must not retroactively affect an already-created payment row.

### File storage as `bytea` with a paired content-type column
**Source:** `app/db/models.py::Blogger.channel_photo`/`channel_photo_content_type` (lines 47-48), served via `app/api/blogger.py::media_channel_photo` (lines 201-223)
**Apply to:** `Payment.file_bytes`/`file_content_type` — same `LargeBinary` + `String` pair. If receipt bytes ever need to be served back (e.g. blogger review UI wants to view the image), copy `media_channel_photo`'s pattern: auth-gated route, ownership check via the requester's identity, `Response(content=..., media_type=...)`, 404 if missing — never a raw Telegram file URL (Pitfall 3 lesson carried forward).

### Service owns the transaction, route/handler only calls it
**Source:** every `blogger_service` function ends with its own `session.commit()`/`session.refresh()` (e.g. lines 109-119, 173-189, 245-286); routes in `app/api/blogger.py` never call `session.commit()` directly.
**Apply to:** `subscriber_service`, `receipt_service`, `channel_access` — each service function commits its own unit of work; `app/api/subscriber.py` routes and `app/bot/handlers.py` event handlers only call service functions, never touch `session.commit()` themselves.

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `app/services/receipt_verification.py` (pdfplumber/Pillow/hashlib internals) | service | transform | First use of file-parsing libraries in this project; only a structural analog exists (`channel_service.is_still_admin`'s "pure check function" shape), not a content analog. Follow RESEARCH.md Pattern 4 and Code Examples directly. |
| `app/bot/handlers.py` — `CallbackData`/`InlineKeyboardBuilder` review-queue UI | bot handler | event-driven | First use of aiogram's `CallbackData` factory in this project (Phase 1 only used `my_chat_member` filters, no inline keyboards/callbacks). Follow RESEARCH.md Pattern 6's code example directly; only the surrounding session/ownership-check conventions have in-repo analogs (see Shared Patterns above). |
| `app/main.py` — `allowed_updates` webhook registration fix | config | request-response | No existing in-repo code sets `allowed_updates` at all (current registration is bare, per RESEARCH.md Hard Problem 2/Pitfall 3) — this is a net-new fix, not a pattern to copy. |
| Receipt-file upload validation (size/mimetype gate) | middleware/utility | request-response | No existing file-upload validation exists in the project (first file uploads this phase). Follow RESEARCH.md's Security Domain V5 guidance (Pillow `.verify()`, PDF mimetype check, respect the Bot API's 20MB cap) directly. |

## Metadata

**Analog search scope:** `app/` (entire application source: `api/`, `bot/`, `services/`, `db/`)
**Files scanned:** `app/api/deps.py`, `app/api/blogger.py`, `app/api/schemas.py`, `app/services/blogger_service.py`, `app/services/channel_service.py`, `app/bot/handlers.py`, `app/bot/bot.py`, `app/db/models.py`, `app/main.py`
**Pattern extraction date:** 2026-07-11
