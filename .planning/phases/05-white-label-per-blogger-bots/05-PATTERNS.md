# Phase 5: White-Label Per-Blogger Bots - Pattern Map

**Mapped:** 2026-08-01
**Files analyzed:** 14 (new + modified)
**Analogs found:** 14 / 14 (all have at least a role-match analog; several are pure modifications of files that are their own best precedent)

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `app/db/models.py` (+`BloggerBot` class) | model | CRUD | `app/db/models.py::BotChannelMembership` (lines 81-100) | exact (same file, sibling table with the same "one purpose-built table per relationship, lifecycle-heavy `status` column" shape) |
| `alembic/versions/<new>_add_blogger_bots_table.py` | migration | batch | `alembic/versions/3428ab6581a4_add_blogger_and_bot_channel_membership_.py` | exact |
| `app/services/blogger_bot.py` (NEW) | service | CRUD + event-driven (session middleware) | `app/services/channel_access.py` (whole file) for the "bot: Bot passed explicitly, one wrapper per Bot-API concern, TelegramAPIError caught + notify" shape; `app/config.py` for settings-driven secrets | role-match |
| `app/main.py` (+`POST /webhook/telegram/blogger/{webhook_secret}` route, +shutdown hook) | route | request-response | `app/main.py::telegram_webhook` (lines 121-137) — same file, direct sibling route | exact |
| `app/bot/bot.py` | config/singleton | — | itself (12-line file; no structural analog needed, only referenced as the pattern this phase must NOT keep doing for subscriber sends) | exact (unchanged; platform bot stays as-is) |
| `app/bot/handlers.py` (+onboarding-continuation router; call-site fixes) | controller (aiogram Router) | event-driven | `app/bot/handlers.py::_blogger_has_open_commission_invoice` + `commission_receipt_router` (lines 504-576) for the new token-intake filter/router shape; `_send_review_dm`/`_handle_incoming_receipt` (lines 271-373) and `_handle_review_action` (lines 675-763) for the call sites being fixed | exact (same file, established custom-filter convention) |
| `app/services/subscription_service.py` (5 sweep functions: bot-resolution-per-iteration) | service | batch | itself — `sweep_three_day_reminders`/`sweep_renewal_requests`/`sweep_expiry_to_grace`/`sweep_renewal_grace`/`sweep_expired_resubmissions` (existing per-blogger-loop functions) | exact (same file; refactor in place, not a new file) |
| `app/services/channel_access.py` | service | request-response | itself — already bot-agnostic (`bot: Bot` param on every function); no internal change needed, only callers change | exact (no-op reference) |
| `app/jobs/sweep_renewals.py` | route/cron entrypoint | batch | `app/jobs/sweep_billing.py` (43 lines, sibling job that correctly STAYS on the platform bot — contrast case) | exact structural sibling |
| `app/jobs/sweep_resubmissions.py` | route/cron entrypoint | batch | `app/jobs/sweep_renewals.py` (68 lines) — explicitly documents itself as copying this file's skeleton | exact |
| `app/jobs/sweep_billing.py` | route/cron entrypoint | batch | unchanged (D-11: platform→blogger billing stays on platform bot) — no analog needed, reference only | n/a — no change |
| `app/config.py` (+`blogger_bot_token_encryption_key` setting) | config | — | itself — existing `webhook_secret`/`platform_admin_telegram_id` optional-settings pattern (lines 12-33) | exact |
| `app/api/blogger.py` (+token-submission-status endpoint for Mini App poll, e.g. `GET /api/blogger/bot-setup-status`) | controller (FastAPI route) | request-response | `app/api/blogger.py::get_settings` (lines 246-265) + `_live_bot_is_admin` (lines 203-227) for the "fail-safe live Telegram re-check, timeout-wrapped" pattern | exact |
| `frontend/app.js` (+Settings row entry, +Screens A-D state machine, +poll loop) | component/script | request-response (poll) | `frontend/app.js::loadSettings`/`channelAdminBanner` toggle (lines 923-999) for the live-status-poll-and-cache shape; existing `showScreen(...)` screen-router convention | exact |
| `frontend/styles.css` (+`--color-tile-bot-bg` token, reuse of `.list-row`, `.status-badge--warning/success/destructive`, `.instruction-list`, success-hero) | config/styles | — | itself — all classes reused verbatim per UI-SPEC; only one new custom-property token added | exact |

## Pattern Assignments

### `app/db/models.py` — add `BloggerBot` (model, CRUD)

**Analog:** `BotChannelMembership` (lines 81-100) for shape; `Blogger`/`Payment`/`PlatformInvoice` for FK + `UniqueConstraint` + lifecycle-`status`-column conventions.

**Imports pattern** (already present at top of file, lines 9-23):
```python
from datetime import datetime
from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey, LargeBinary, String,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base
```

**Core pattern to copy** (`BotChannelMembership`, lines 81-100 — new-table shape with `status` + `updated_at` onupdate):
```python
class BotChannelMembership(Base):
    __tablename__ = "bot_channel_memberships"

    id: Mapped[int] = mapped_column(primary_key=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    added_by_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,
    )

    __table_args__ = (
        UniqueConstraint("chat_id", "added_by_user_id", name="uq_bot_channel_memberships_chat_added_by"),
    )
```
`BloggerBot` should follow this shape: `blogger_id: Mapped[int] = mapped_column(ForeignKey("bloggers.id"), nullable=False)` (copy `Payment.blogger_id`'s exact FK style, line ~280), `encrypted_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)` (mirrors `channel_photo: Mapped[bytes | None]`, line 47, and `background_image`, line 75 — bytea-in-Postgres is this project's established secret/binary storage precedent, no S3), `webhook_secret: Mapped[str]` (unique), `bot_username: Mapped[str | None]`, `status: Mapped[str]` (`"pending"|"active"|"revoked"`, mirrors `Payment.status`/`Subscription.status`/`PlatformInvoice.status` string-state-machine convention — no enum type used anywhere else in this codebase, stay consistent), plus `created_at`/`updated_at` timestamps exactly like `BotChannelMembership`. Two `UniqueConstraint`s: `blogger_id` (one bot per blogger) and `webhook_secret`.

---

### `alembic/versions/<new>_add_blogger_bots_table.py` (migration, batch)

**Analog:** `alembic/versions/3428ab6581a4_add_blogger_and_bot_channel_membership_.py` (full file, 56 lines) — copy this shape verbatim, generate via `alembic revision --autogenerate` then review, per `.claude/CLAUDE.md`'s established workflow. Uses `op.create_table(...)` + `sa.PrimaryKeyConstraint`/`UniqueConstraint`, plus `op.create_index` for FK/lookup columns, with a matching `downgrade()` that drops indexes then the table in reverse order. RESEARCH.md already drafted the exact migration body (see RESEARCH.md "Alembic migration shape" code example) — use that as the starting content, cross-checked against this analog's exact `op.*` call signatures.

---

### `app/services/blogger_bot.py` (NEW service, CRUD + event-driven)

**Analog:** `app/services/channel_access.py` (whole file, 193 lines) for the "one wrapper module per Bot-API concern, explicit `bot: Bot` param never a global import, `TelegramAPIError` caught and surfaced via DM, narrow single-purpose async functions with invariant-documenting docstrings" style. `app/config.py` for the settings-driven-secret precedent.

**Module docstring convention to copy** (`channel_access.py` lines 1-10):
```python
"""Channel access grant/revoke (ACCESS-01/02/03, RESEARCH.md Pattern 8).

Single wrapper for every Bot-API channel-membership call this project makes
-- mirrors channel_service's narrow-function + invariant-docstring style.
Any Bot API failure is caught here and surfaced via a DM to the blogger
(ACCESS-03) -- never a bare `except: pass`.
"""
```

**Error-handling / notify pattern to copy** (`channel_access.py::grant`, lines 86-123 — try/except `TelegramAPIError`, `_notify_blogger` helper, never bare except):
```python
async def grant(bot: Bot, chat_id: int, subscriber_user_id: int, blogger_telegram_id: int) -> str | None:
    try:
        ...
        return link.invite_link
    except TelegramAPIError as exc:
        await _notify_blogger(bot, blogger_telegram_id, ACCESS_FAILURE_TEMPLATE,
                               chat_id=chat_id, subscriber_user_id=subscriber_user_id, exc=exc)
        return None
```
Apply this same discipline to `get_blogger_bot()`/`register_webhook()`/`mark_token_revoked()`: catch specific aiogram exceptions (`TelegramUnauthorizedError` for D-08, per RESEARCH.md Pattern 5), never swallow silently, always notify the blogger via the PLATFORM bot (import `from app.bot.bot import bot as platform_bot`, same style as `channel_access._notify_blogger`).

**Encryption pattern** (RESEARCH.md's own code example, follows `app/config.py`'s typed-settings-secret convention):
```python
from cryptography.fernet import Fernet, InvalidToken
from app.config import settings

_fernet = Fernet(settings.blogger_bot_token_encryption_key.encode())

def encrypt_token(token: str) -> bytes:
    return _fernet.encrypt(token.encode())

def decrypt_token(encrypted: bytes) -> str:
    try:
        return _fernet.decrypt(encrypted).decode()
    except InvalidToken as exc:
        raise CorruptTokenError() from exc
```

**Config settings pattern to copy** (`app/config.py` lines 25-33, optional-secret-with-docstring convention):
```python
platform_admin_telegram_id: int | None = None
public_base_url: str | None = None
```
Add `blogger_bot_token_encryption_key: str` (required, not optional — unlike `public_base_url`, this must be present for the app to boot once this phase ships, mirroring `bot_token`'s required status, not `platform_payment_link`'s optional one).

---

### `app/main.py` — new `POST /webhook/telegram/blogger/{webhook_secret}` route (route, request-response)

**Analog:** `app/main.py::telegram_webhook` (lines 121-137), same file, direct sibling.

**Full pattern to copy:**
```python
@app.post("/webhook/telegram/{secret}")
async def telegram_webhook(secret: str, request: Request) -> dict:
    """The path secret gates who may post updates — mismatches are rejected so
    arbitrary posters cannot inject fake Telegram updates. Compared with
    hmac.compare_digest (constant-time) rather than != to avoid a timing
    side-channel on the secret."""
    if not hmac.compare_digest(secret, settings.webhook_secret):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook secret")
    update_data = await request.json()
    update = Update.model_validate(update_data)
    await dp.feed_update(bot=bot, update=update)
    return {"ok": True}
```
New route swaps the fixed `settings.webhook_secret` compare for a DB lookup (`blogger_bot_service.get_by_webhook_secret`), resolves the cached per-blogger `Bot` via `blogger_bot_service.get_blogger_bot(...)`, and otherwise keeps the exact same `hmac.compare_digest`-style discipline note (even though a DB-indexed lookup doesn't strictly need constant-time compare, RESEARCH.md Pattern 2 says keep the same discipline). See RESEARCH.md Architecture Patterns §Pattern 2 for the drafted full route body — grounded directly in this analog.

**`_register_webhook()` self-registration pattern to copy/extend** (`app/main.py` lines 76-93):
```python
async def _register_webhook() -> None:
    if not settings.public_base_url:
        return
    url = f"{settings.public_base_url}/webhook/telegram/{settings.webhook_secret}"
    try:
        await bot.set_webhook(url=url, allowed_updates=ALLOWED_UPDATES)
    except TelegramAPIError:
        logger.exception("Failed to self-register Telegram webhook at startup")
```
Reuse the same `ALLOWED_UPDATES = ["message", "my_chat_member", "chat_member", "callback_query"]` constant (line 73) for the blogger bot's `set_webhook` call inside `blogger_bot_service.register_webhook()` (D-06b) — same try/except-and-log-never-raise discipline.

**Lifespan shutdown-hook pattern to extend** (`app/main.py` lines 96-112 — add closing of cached blogger `Bot` sessions here, alongside `scheduler.shutdown()`):
```python
@asynccontextmanager
async def lifespan(_: FastAPI):
    await _register_webhook()
    scheduler = build_scheduler()
    scheduler.start()
    log_schedule(scheduler)
    yield
    try:
        scheduler.shutdown(wait=False)
    except Exception:
        logger.exception("Error shutting down scheduler")
```

---

### `app/bot/handlers.py` — new token-intake router + call-site fixes (controller, event-driven)

**Analog for the new router:** `_blogger_has_open_commission_invoice` custom filter + `commission_receipt_router` (lines 504-576) — mirror this shape exactly for the token-intake flow (per RESEARCH.md Pattern 1 and UI-SPEC Open Question 1's resolution: explicit trigger flag, not passive regex-sniffing).

```python
async def _blogger_has_open_commission_invoice(message: Message) -> bool:
    """Custom aiogram filter: True only when the sending Telegram user is a
    Blogger with at least one unpaid PlatformInvoice -- everything else
    falls through unaffected to receipt_router/other handlers below."""
    if message.from_user is None:
        return False
    async with async_session_maker() as session:
        result = await session.execute(
            select(PlatformInvoice.id)
            .join(Blogger, Blogger.id == PlatformInvoice.blogger_id)
            .where(Blogger.telegram_user_id == message.from_user.id, PlatformInvoice.status == "unpaid")
        )
        return result.first() is not None
```
New filter `_blogger_awaiting_bot_token(message)` should follow this identical shape: query `Blogger` by `telegram_user_id`, then check the short-lived "awaiting token" flag (UI-SPEC Screen A's CTA arms it) rather than unconditionally-true. Register the new router (`bot_token_router = Router(name="bot_token_intake")`) in `app/main.py`'s `dp.include_router(...)` sequence — insert it BEFORE `commission_receipt_router` and `receipt_router` (same "more specific flow must claim first" ordering discipline already documented at `app/main.py` lines 54-63).

**Call-site fix analog 1 — `_send_review_dm` must move to explicit platform-bot + `BufferedInputFile`** (currently lines 271-297, `bot` param passed through implicitly):
```python
async def _send_review_dm(bot, chat_id, file_id, kind, caption, reply_markup) -> None:
    try:
        if kind == "screenshot":
            await bot.send_photo(chat_id, photo=file_id, caption=caption, reply_markup=reply_markup)
        elif kind == "pdf":
            await bot.send_document(chat_id, document=file_id, caption=caption, reply_markup=reply_markup)
        else:
            await bot.send_message(chat_id, caption, reply_markup=reply_markup)
    except TelegramAPIError:
        await bot.send_message(chat_id, caption, reply_markup=reply_markup)
```
Fix: stop passing `file_id` (bot-scoped, breaks cross-bot per RESEARCH.md Pitfall 1) — pass the already-downloaded `file_bytes` from `_handle_incoming_receipt` (line 316-317: `file_bytes_io = await bot.download(telegram_file); file_bytes = file_bytes_io.read()`) as a `BufferedInputFile`, and hardcode the platform bot import (`from app.bot.bot import bot as platform_bot`) instead of accepting `bot` as a parameter — precedent for `BufferedInputFile` already exists in this same file's `/start` banner (line 91: `banner = BufferedInputFile(banner_bytes, filename="start_banner.jpg")`).

**Call-site fix analog 2 — `_handle_review_action`** (lines 675-753): the `bot: Bot` DI parameter (platform bot, since the callback fires inside the platform bot's DM) must NOT be reused for `bot.send_message(subscriber_telegram_id, ...)` at lines 749/753 — resolve `blogger_bot_service.get_blogger_bot(session, payment.blogger_id)` first (mirrors how `payment.blogger` is already eager-loaded here) and send through that instead. The commission-branch send at line 740-742 (`bot.send_message(paying_blogger_telegram_id, ...)`) is correct as-is (blogger-facing, D-11, stays on `bot` = platform).

**No-change call sites (reference only, do not modify):** `on_subscriber_joined` (`channel_access.revoke_invite_link(bot, ...)` — DI-bound bot is already the blogger's bot once its webhook feeds this handler); `on_support_reply` (`bot.send_message(support_msg.subscriber..., text)` — stays platform bot, D-11); `_handle_incoming_receipt`'s `message.answer(...)` calls (lines 313, 334, 337, 340, 343, 351 — auto-correct once fed by the blogger's webhook, aiogram binds `message.answer` to the receiving bot).

---

### `app/services/subscription_service.py` — 5 sweep functions gain per-iteration bot resolution (service, batch)

**Analog:** itself. Current shape (per RESEARCH.md's direct read) takes one `bot: Bot` parameter for the whole sweep and already loads `blogger` per-iteration for message templating. Change signature to drop the single `bot` param; inside each iteration, right after `blogger` loads, call `blogger_bot = await blogger_bot_service.get_blogger_bot(session, blogger.id)` and pass THAT into `_send_with_retry_once(blogger_bot, ...)` / `channel_access.revoke(blogger_bot, ...)`. Mirrors this same file's existing "load blogger row, then use it for templating" loop shape — the resolution point already exists per iteration, it just needs to also produce a `Bot` object.

---

### `app/jobs/sweep_renewals.py` / `sweep_resubmissions.py` (cron entrypoint, batch)

**Analog:** `app/jobs/sweep_renewals.py` itself (68 lines) — `sweep_resubmissions.py` already explicitly documents copying this file's skeleton verbatim. Current pattern (lines 29-42):
```python
async def run_sweep() -> dict[str, list[int]]:
    try:
        async with async_session_maker() as session:
            reminded = await subscription_service.sweep_three_day_reminders(session, bot)
            requested = await subscription_service.sweep_renewal_requests(session, bot)
            started_grace = await subscription_service.sweep_expiry_to_grace(session, bot)
            revoked = await subscription_service.sweep_renewal_grace(session, bot)
    finally:
        await bot.session.close()
```
Fix: drop the `bot` argument from each `subscription_service.sweep_*` call (functions resolve their own per-blogger bot internally now); drop the `finally: await bot.session.close()` entirely for these two jobs — per RESEARCH.md Pitfall 3, closing the process-lifetime per-blogger `Bot` cache after every sweep run doesn't fit the new cache lifecycle (only close on app shutdown, via `app/main.py`'s `lifespan()`). **Contrast case — `app/jobs/sweep_billing.py` stays completely unchanged** (D-11: platform→blogger billing never touches a per-blogger bot; its `finally: await bot.session.close()` pattern at lines 25-29 remains correct and untouched — this is the reference for "what NOT to change").

---

### `app/api/blogger.py` — new bot-setup-status polling endpoint (controller, request-response)

**Analog:** `_live_bot_is_admin` (lines 203-227) + `get_settings` (lines 246-265) for the "fail-safe, timeout-wrapped live Telegram re-check surfaced as a poll-able field" shape.

```python
async def _live_bot_is_admin(chat_id: int) -> bool:
    try:
        return await asyncio.wait_for(channel_service.is_still_admin(bot, chat_id), timeout=3.0)
    except (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest):
        return False
    except Exception:
        return True
```
New `bot-setup-status` endpoint (backing UI-SPEC Screens B/C's poll) should follow the same shape: read `BloggerBot.status` from the DB (cheap, no live Telegram call needed for token-validated/pending state — `getMe` already ran once at submission time) and, for the admin-recheck step (Screen C), reuse `_live_bot_is_admin`'s exact timeout-wrapped fail-safe pattern but pointed at the blogger's own bot instance instead of the platform bot. `get_settings`'s ownership resolution (`_resolve_owned_blogger`, lines 182-200) is the precedent for gating this endpoint to the authenticated blogger only (Security Domain V4 in RESEARCH.md).

---

### `frontend/app.js` — Settings row + Screens A-D + poll loop (component, request-response/poll)

**Analog:** `loadSettings()`'s `channelAdminBanner` toggle-on-poll shape (lines 923-999).

```javascript
apiFetch("/api/blogger/settings")
  .then(function (response) {
    if (!response.ok) { throw new Error("Request failed: " + response.status); }
    return response.json();
  })
  .then(function (data) {
    lastSettings = data;
    ...
    if (channelAdminBanner) {
      channelAdminBanner.classList.toggle("hidden", data.channel_bot_is_admin !== false);
    }
    ...
  })
  .catch(function () { ... });
```
Screen B's "poll until `getMe` succeeds" and Screen C's "poll until admin detected" should follow this exact `apiFetch(...).then(...)` shape, wrapped in a `setInterval`/recursive-`setTimeout` poll (no existing `setInterval` precedent in this codebase for a *short* poll — this is the first one; keep the interval short, e.g. 2-3s, and clear it on `showScreen()` navigation away, mirroring the general defensive "never leak a timer across screen navigation" discipline implied by this codebase's `.hidden`-class screen-toggling convention). `showScreen("settings")` (line 919) is the existing screen-router entry point to extend with the 4 new screen ids.

---

## Shared Patterns

### TelegramAPIError handling — catch specific, never bare except
**Source:** `app/services/channel_access.py` (every function), `app/api/blogger.py::_live_bot_is_admin`
**Apply to:** `app/services/blogger_bot.py` (401/403 detection middleware), all migrated call sites in `handlers.py`/`subscription_service.py`
```python
except TelegramAPIError as exc:
    await _notify_blogger(bot, blogger_telegram_id, TEMPLATE, chat_id=chat_id, subscriber_user_id=subscriber_user_id, exc=exc)
```
For D-08 specifically, catch the narrower `TelegramUnauthorizedError` (not the broad `TelegramAPIError`) — see RESEARCH.md Pattern 5, and note `_live_bot_is_admin`'s bucket-by-exception-type discipline (definitive vs. transient) is the right *style* to reuse, not its exact exception tuple (it solves a different problem).

### Custom async filter functions for DB-state-driven routing
**Source:** `app/bot/handlers.py::_blogger_has_open_commission_invoice` (lines 512-528)
**Apply to:** New token-intake router's `_blogger_awaiting_bot_token` filter
No aiogram FSM (`StatesGroup`) is used anywhere in this codebase — DB-row-as-state-machine (`Payment.status`, `Subscription.status`, `PlatformInvoice.status`, and now `BloggerBot.status`) is the established convention. Don't introduce FSM for this one-shot flow.

### Ownership/authorization check before any mutation
**Source:** `app/api/blogger.py::_resolve_owned_blogger` (lines 182-200); `app/bot/handlers.py::_handle_review_action`'s ownership re-check (lines 700-718)
**Apply to:** Token-intake filter (only the owning `Blogger.telegram_user_id == message.from_user.id` can submit a token for that blogger — never accept a client-supplied `blogger_id`), new `bot-setup-status` endpoint
```python
if payment.blogger.telegram_user_id != query.from_user.id:
    await bot.answer_callback_query(query.id, text=_OWNERSHIP_DENIED_ALERT, show_alert=True)
    return
```

### Bytea-in-Postgres for secrets/binary, never S3
**Source:** `app/db/models.py::Blogger.channel_photo`/`background_image` (`LargeBinary`), `Payment.file_bytes`
**Apply to:** `BloggerBot.encrypted_token` (`LargeBinary`) — matches this project's established MVP storage precedent per `.claude/CLAUDE.md`.

### Fail-safe, timeout-wrapped live Telegram re-checks (never stall/500)
**Source:** `app/api/blogger.py::_live_bot_is_admin` / `_refresh_channel_cache` (lines 203-244)
**Apply to:** Any live Telegram Bot API check driving the Mini App poll (Screen C's admin-recheck).
```python
try:
    return await asyncio.wait_for(some_check(...), timeout=3.0)
except (TelegramForbiddenError, TelegramNotFound, TelegramBadRequest):
    return False
except Exception:
    return True
```

### Alembic migration shape
**Source:** `alembic/versions/3428ab6581a4_add_blogger_and_bot_channel_membership_.py` (full file)
**Apply to:** New `blogger_bots` table migration — `op.create_table` + `UniqueConstraint`s + `op.create_index` for FK/lookup columns, matching `downgrade()` in reverse order, generated via `alembic revision --autogenerate` then hand-reviewed.

## No Analog Found

None — every file in scope has at least a role-match analog within the existing codebase. The one genuinely novel piece of infrastructure (a per-blogger `Bot` instance cache + aiogram session request middleware for 401 detection) has no direct precedent in this codebase but is fully specified with cited external sources in `05-RESEARCH.md` Pattern 5 and the "Recommended Project Structure" section — planner should treat that RESEARCH.md content as the primary source for `app/services/blogger_bot.py`'s caching/middleware internals, using `channel_access.py` only for its error-handling *style*.

## Metadata

**Analog search scope:** `app/`, `alembic/versions/`, `frontend/` (whole project — this is the only relevant tree; no `tests/` directory found to establish a test-file convention, so no test analog is claimed here)
**Files scanned:** `app/main.py`, `app/bot/bot.py`, `app/bot/handlers.py`, `app/services/subscription_service.py`, `app/services/channel_access.py`, `app/db/models.py`, `app/config.py`, `app/api/blogger.py`, `app/jobs/sweep_renewals.py`, `app/jobs/sweep_billing.py`, `app/jobs/sweep_resubmissions.py`, `alembic/versions/3428ab6581a4_...py`, `frontend/app.js` (lines 900-1000, 130-220), `frontend/styles.css` (referenced via UI-SPEC, not independently re-read — UI-SPEC already cites exact class names)
**Pattern extraction date:** 2026-08-01
