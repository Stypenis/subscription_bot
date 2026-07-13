# Phase 4: Blogger Operations & Platform Billing - Pattern Map

**Mapped:** 2026-07-13
**Files analyzed:** 14
**Analogs found:** 14 / 14

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|---|---|---|---|---|
| `app/services/dashboard_service.py` (new) | service | CRUD (read-only aggregation) | `app/services/subscription_service.py` (`get_cabinet_subscriptions`, `_resolve_cabinet_state`) | role-match |
| `app/api/blogger.py` (add `GET /api/blogger/dashboard`) | route/controller | request-response | `app/api/blogger.py::get_settings` + `_resolve_owned_blogger` | exact |
| `app/api/schemas.py` (add `DashboardOut`, `SupportMessageIn`, etc.) | model (Pydantic schema) | transform | existing `SettingsOut`/`CabinetOut` in `app/api/schemas.py` | exact |
| `app/services/support_service.py` (new) | service | event-driven (relay) | `app/services/receipt_service.py::submit_receipt` (validate → persist → notify) | role-match |
| `app/db/models.py` (add `SupportMessage` mapping table) | model | CRUD | `app/db/models.py::Payment` (subscriber/blogger FK + status field) | role-match |
| `app/api/subscriber.py` (add `POST /api/subscriber/support`) | route/controller | request-response | `app/api/subscriber.py::accept_offer`/`get_cabinet` | exact |
| `app/bot/handlers.py` (add support-forward send + `message.reply_to_message` handler) | controller (bot handler) | event-driven | `app/bot/handlers.py::_handle_incoming_receipt` + `review_router`/`ReviewCallback` block | exact |
| `app/services/billing_service.py` (new) | service | CRUD + batch | `app/services/subscription_service.py` (sweep_* functions) combined with `app/services/receipt_service.py::submit_receipt` | role-match |
| `app/jobs/sweep_billing.py` (new) | job (cron entry point) | batch | `app/jobs/sweep_renewals.py` | exact |
| `app/bot/handlers.py` (add commission receipt intake + admin review router, retargeted recipient) | controller (bot handler) | event-driven | `app/bot/handlers.py::_handle_incoming_receipt`, `_send_review_dm`, `review_router`/`build_review_keyboard`/`_handle_review_action` | exact |
| `frontend/app.js` (Dashboard screen: month switcher, range picker, revenue card, 3 list sections) | component (vanilla JS view) | request-response | `frontend/app.js` cabinet list block (`STATUS_VARIANTS`/`CABINET_BADGE_VARIANTS`, `renderCabinetCard`/`renderCabinetList`) + settings screen loader (`loadSettings`) | exact |
| `frontend/app.js` (Support screen: textarea + counter + submit) | component (vanilla JS view) | request-response | `frontend/app.js::attachAboutLimit` + About-text screen submit block (`aboutContinueButton`/`settingsAboutSave`) | exact |
| `frontend/index.html` (new Dashboard + Support screen markup) | component (markup) | — | existing screen `<section>` blocks for Settings/Cabinet/About in `frontend/index.html` | exact |
| `frontend/styles.css` (month-switcher `‹`/`›` buttons, date-range row) | config/style | — | existing `.cta-button:disabled`, `.text-input`, `.field-label` rules in `frontend/styles.css` | role-match |

## Pattern Assignments

### `app/services/dashboard_service.py` (service, CRUD/aggregation)

**Analog:** `app/services/subscription_service.py`

**Imports pattern:**
```python
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Blogger, Payment, Subscriber, Subscription
```

**Core aggregation pattern** (model on `get_cabinet_subscriptions`, `app/services/subscription_service.py` lines 708-749): resolve rows scoped to the caller's `blogger.id` (never a client-supplied id), derive display fields with a small pure helper (mirrors `_resolve_cabinet_state`), return a `@dataclass(frozen=True)` result shape — e.g. `DashboardSummary` with `revenue`, `confirmed_count`, `joined: list[...]`, `left: list[...]`, `expiring_soon: list[...]`.

**Revenue query pattern** — reuse the "confirmed payments in period" idea directly from `subscription_service.confirm_payment`'s status filtering (`Payment.status == "confirmed"`) plus a `Payment.blogger_id == blogger.id` filter and a `created_at`/`message_date` BETWEEN range for whichever period (month or custom range) is selected — do not multiply subscriber_count × price (DASH-01 explicit).

**Period-boundary helper**: follow the constants-at-module-top convention (`EXPIRING_WINDOW`, `SUBSCRIPTION_PERIOD` in `subscription_service.py` lines 46-71) — declare a `DASHBOARD_EXPIRING_WINDOW = timedelta(days=3)` (per UI-SPEC's "ближайшие 3 дня") rather than reusing `EXPIRING_WINDOW` directly if the dashboard's window should stay independently tunable.

**Access control**: DASH-04 is enforced the same way `blogger.py::_resolve_owned_blogger` enforces settings ownership — call `blogger_service.resolve_own_blogger(session, auth.telegram_user_id, auth.start_param)` in the route, never inside the service layer (keeps the service pure/testable, matches `get_settings`'s split).

---

### `app/api/blogger.py` — add `GET /api/blogger/dashboard`

**Analog:** `app/api/blogger.py::get_settings` (lines 156-164) + `_resolve_owned_blogger` (lines 135-153)

```python
@blogger_router.get("/dashboard", response_model=DashboardOut)
async def get_dashboard(
    period_start: datetime | None = None,
    period_end: datetime | None = None,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> DashboardOut:
    blogger = await _resolve_owned_blogger(session, auth)
    summary = await dashboard_service.get_dashboard(session, blogger, period_start, period_end)
    return DashboardOut(**...)
```
Query-param based period selection (month switcher passes computed month bounds; custom range passes `period_start`/`period_end` directly) keeps the route thin, matching every other route in this file (resolve ownership → call one service function → map to schema).

---

### `app/services/support_service.py` (service, event-driven relay)

**Analog:** `app/services/receipt_service.py::submit_receipt` (validate → persist → notify orchestration) + its typed-exception shape (`NoTargetBloggerError`, etc.)

**Core pattern** — mirror `submit_receipt`'s shape exactly:
```python
class SupportRateLimitedError(Exception):
    def __init__(self, minutes_remaining: int):
        self.minutes_remaining = minutes_remaining

async def submit_support_message(
    session: AsyncSession, bot: Bot, *, telegram_user_id: int,
    blogger_slug: str, message_text: str,
) -> SupportMessage:
    # resolve blogger (mirrors receipt_service._resolve_blogger)
    # rate-limit check: query the subscriber's most recent SupportMessage
    #   created_at for this blogger; if < 10 min old, raise SupportRateLimitedError
    # persist SupportMessage row (subscriber_id, blogger_id, message_text, forwarded_message_id)
    # bot.send_message(blogger.telegram_user_id, ..., mirrors _send_review_dm's
    #   try/except TelegramAPIError-falls-back-to-plain-text discipline)
```

**Rate-limit pattern** — no direct analog exists yet; nearest precedent is the idempotency-guard style already used in `subscription_service.sweep_three_day_reminders` (`reminder_sent_at.is_(None)` IS-NULL guard) — apply the same "query most recent timestamp, compare against `now`" style rather than inventing a new mechanism (e.g. Redis).

**Reply-mapping**: store the bot's `sent_message.message_id` from the forward DM on the `SupportMessage` row so the blogger's `message.reply_to_message.message_id` in the bot handler can look the row back up — same FK-based mapping style as `Payment.blogger_id`/`Payment.subscriber_id`.

---

### `app/db/models.py` — new `SupportMessage` model

**Analog:** `Payment` model (subscriber/blogger FK pair + status-ish lifecycle field) — copy the FK/relationship declaration style verbatim (`subscriber_id`, `blogger_id`, `created_at` server_default `func.now()`), add `message_text: str`, `forwarded_message_id: int | None` (Telegram message id of the DM sent to the blogger, used to match the reply), and `replied_at: datetime | None`.

---

### `app/api/subscriber.py` — add `POST /api/subscriber/support`

**Analog:** `app/api/subscriber.py::accept_offer` (lines 68-79, simplest POST with `AuthenticatedBlogger`+session, calls one service function) combined with `payment_info`'s HTTPException-on-domain-error pattern.

```python
@subscriber_router.post("/support", response_model=SupportMessageOut)
async def post_support_message(
    body: SupportMessageIn,
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SupportMessageOut:
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(session, auth.telegram_user_id)
    try:
        await support_service.submit_support_message(
            session, bot, telegram_user_id=auth.telegram_user_id,
            blogger_slug=blogger_slug, message_text=body.message_text,
        )
    except support_service.SupportRateLimitedError as exc:
        raise HTTPException(status_code=429, detail=f"Подождите {exc.minutes_remaining} минут...") from exc
    return SupportMessageOut(sent=True)
```

---

### `app/bot/handlers.py` — support-reply relay handler

**Analog:** `_handle_incoming_receipt` (event-driven message handler, own-session-per-event) + `review_router`'s callback-based re-verification-before-mutation discipline (lines 388-413).

**Core pattern**: register a new `Router` (mirrors `review_router = Router(name="payment_review")`) filtered on `F.reply_to_message` to catch a blogger's native reply:
```python
support_reply_router = Router(name="support_reply")

@support_reply_router.message(F.reply_to_message)
async def on_support_reply(message: Message, bot: Bot) -> None:
    async with async_session_maker() as session:
        support_msg = await support_service.get_by_forwarded_message_id(
            session, message.reply_to_message.message_id
        )
        if support_msg is None or support_msg.blogger.telegram_user_id != message.from_user.id:
            return  # not a tracked support forward, or not the owning blogger — silent no-op
        await bot.send_message(
            support_msg.subscriber.telegram_user_id,
            f"Ответ от блогера {blogger_name}: {message.text}",
        )
```
Ownership re-check (`.telegram_user_id != message.from_user.id`) mirrors `_handle_review_action`'s mandatory re-verification-before-mutation (T-02-03-01 IDOR lesson) — never trust that a reply arrived from the "right" chat without checking the sender against the stored blogger id.

---

### `app/services/billing_service.py` + `app/jobs/sweep_billing.py` (BILL-01/02)

**Analog:** `app/jobs/sweep_renewals.py` (combined Cron entry-point skeleton) driving `app/services/subscription_service.py`'s sweep functions, PLUS `app/services/receipt_service.py::submit_receipt`'s verify→persist→route-to-review-queue flow reused **verbatim** (D-02) for the commission receipt intake itself (no new file needed there — see next section).

**Job skeleton** (copy `app/jobs/sweep_renewals.py` lines 29-68 almost verbatim):
```python
async def run_billing_sweep() -> dict[str, list[int]]:
    try:
        async with async_session_maker() as session:
            invoiced = await billing_service.sweep_monthly_commission(session, bot)
    finally:
        await bot.session.close()
    logger.info("Billing sweep: %d invoice(s) sent", len(invoiced))
    return {"invoiced": invoiced}

def main() -> None:
    asyncio.run(run_billing_sweep())
```

**`sweep_monthly_commission` pattern** — query confirmed `Payment` rows per blogger for the prior period (same "count confirmed payments in a date range" query as `dashboard_service`), compute `commission_amount = confirmed_count * commission_rate` where `commission_rate` is a **configurable setting** (env var / DB config row per `BILL-01` — never hardcoded, matches this project's `.claude/CLAUDE.md` constraint), then `bot.send_message` the blogger the invoice copy from `04-UI-SPEC.md`'s Bot Message Components table, using the same `_send_with_retry_once`-style `TelegramRetryAfter` handling already defined in `subscription_service.py` (lines 298-312) — import/reuse that helper rather than re-writing it.

---

### `app/bot/handlers.py` — platform commission receipt intake + admin review (D-02, retargeted recipient)

**Analog:** `_handle_incoming_receipt` / `_send_review_dm` / `review_router` + `build_review_keyboard` + `_handle_review_action` (lines 212-445) — reused **byte-for-byte** per D-02, only the recipient of the review DM changes.

**Exact reuse strategy**: rather than duplicating this ~230-line block, parametrize the existing flow with a `review_recipient_telegram_id` (defaults to `blogger.telegram_user_id`; for a commission receipt it resolves to the platform admin's Telegram id, e.g. an env var `PLATFORM_ADMIN_TELEGRAM_ID`). Concretely:
- `receipt_service.submit_receipt` already accepts `blogger_slug_or_id` — for platform billing, resolve a synthetic "platform" pseudo-blogger row (or a dedicated `PlatformInvoice`/commission-payment path in `billing_service`) so the exact same `Payment`-shaped dedup/verification code path runs unchanged.
- `_send_review_dm(bot, chat_id, ...)` — call with `chat_id=PLATFORM_ADMIN_TELEGRAM_ID` instead of `blogger.telegram_user_id` when the payment is a commission payment (distinguish via a `payment.kind`/`payment.payment_type` discriminator or a separate `blogger_id is None` sentinel — planner should pick one, but must not fork `_send_review_dm` itself).
- `build_review_keyboard`/`ReviewCallback`/`_handle_review_action` stay untouched — the ownership check (`payment.blogger.telegram_user_id != query.from_user.id`) needs a parallel branch for `query.from_user.id == PLATFORM_ADMIN_TELEGRAM_ID` when the payment is a commission payment, mirroring the existing single `if` at line 405.
- Callback labels **"✅ Подтверждаю" / "❌ Не вижу оплаты"** (lines 366-371) are reused verbatim — do not create new ones (D-02 explicit).

---

### `frontend/app.js` — Dashboard screen (month switcher, range picker, revenue, 3 lists)

**Analog:** cabinet list rendering block (`STATUS_VARIANTS`/`CABINET_BADGE_VARIANTS`, `renderCabinetCard`, `renderCabinetList`, lines 1055-1272) + `loadSettings`/`loadChannels` fetch-and-render pattern (lines 472-481, 705-727).

**List-section render pattern** — copy `renderCabinetCard`'s DOM-building shape (create `li.card-white cabinet-card`, name span `.list-row__name`, badge span `.status-badge <variant>`, meta span) verbatim for each of the three dashboard sections (Joined/Left/Expiring), reusing `CABINET_BADGE_VARIANTS`'s existing `warning`/`neutral`/`destructive` entries — DASH-03's "Expiring soon" section is explicitly "the blogger-side mirror of Phase 3's subscriber cabinet list" per UI-SPEC, so this is a near-literal copy with a different data source.

**Fetch pattern** (mirror `loadSettings`, lines 705-727):
```javascript
function loadDashboard(periodParams) {
  apiFetch("/api/blogger/dashboard" + toQueryString(periodParams))
    .then(function (response) { return response.json(); })
    .then(renderDashboard)
    .catch(function () { /* generic failure copy, matches loadSettings's catch */ });
}
```

**Month switcher** — no existing segmented-control analog (UI-SPEC explicitly says none exists); nearest precedent for a stateful toggle is `attachAboutLimit`'s event-listener-registration style (`inputEl.addEventListener("input", ...)`) — wire `‹`/`›` buttons the same way, re-calling `loadDashboard()` with the new month's computed bounds and updating the header subtitle (mirrors how `showScreen`'s header-subtitle updates work elsewhere, e.g. Payment/Status screens).

**Disabled-state pattern** — reuse `.cta-button:disabled`'s existing opacity-0.4 rule (already referenced by `publishButton`'s disabled toggling logic) for the `›` button when viewing the current month.

---

### `frontend/app.js` — Support screen (textarea + counter + submit)

**Analog:** `attachAboutLimit` (lines 496-511) + the About-text screen's submit block (`aboutContinueButton`/`settingsAboutSave`, lines 514-538, 853-874).

```javascript
attachAboutLimit(supportInput, supportCounter, supportError); // same helper, new 500-char max
// attachAboutLimit's internal max needs to become a parameter, or a
// sibling function attachTextLimit(inputEl, counterEl, errorEl, maxLen)
// generalized from it (500 for Support vs 300 for About) — check
// attachAboutLimit's current signature before assuming a hardcoded 300.

supportSubmitButton.addEventListener("click", function () {
  apiFetch("/api/subscriber/support?blogger_slug=" + slug, {
    method: "POST",
    body: JSON.stringify({ message_text: supportInput.value }),
  })
    .then(function (response) {
      if (response.status === 429) { /* inline .field-error, rate-limit copy */ return; }
      if (!response.ok) { throw new Error(); }
      return response.json();
    })
    .then(function () {
      if (tg && tg.showAlert) {
        tg.showAlert("Сообщение отправлено. Блогер ответит вам в этом чате.");
      }
      goBack();
    })
    .catch(function () {
      if (tg && tg.showAlert) {
        tg.showAlert("Не удалось отправить сообщение. Попробуйте ещё раз.");
      }
    });
});
```
`goBack()` reuses the existing back-navigation function (line 353) exactly as UI-SPEC specifies ("consistent with the existing back-navigation convention").

---

### `frontend/index.html` — new Dashboard/Support `<section>` markup

**Analog:** existing Settings/About/Cabinet `<section>` blocks — copy the `.miniapp-bar` header markup verbatim (back chevron + centered title/subtitle), reuse `.card-white`, `.about-textarea`, `.char-counter`, `.screen__label`, `.empty-state` classes exactly as declared in `frontend/styles.css`; add no new classes beyond the two new structural primitives UI-SPEC calls out (month-switcher row, date-range row).

---

## Shared Patterns

### Ownership resolution (blogger-owned resources)
**Source:** `app/api/blogger.py::_resolve_owned_blogger` (lines 135-153), backed by `blogger_service.resolve_own_blogger`
**Apply to:** `GET /api/blogger/dashboard` (DASH-04) — never build a separate "Access Denied" UI screen (UI-SPEC explicit); a non-owner gets the same 403/404 this helper already raises.

### Own-session-per-event bot handlers
**Source:** `app/bot/handlers.py::_handle_incoming_receipt` (`async with async_session_maker() as session:`)
**Apply to:** the new support-reply handler and any new commission-receipt intake code — every bot event handler in this codebase opens its own session rather than sharing one across the dispatcher.

### Telegram flood-control retry-once-then-swallow
**Source:** `app/services/subscription_service.py::_send_with_retry_once` (lines 298-312)
**Apply to:** the monthly commission invoice DM (`billing_service.sweep_monthly_commission`) and the support-message forward DM (`support_service.submit_support_message`) — import/call this existing helper instead of re-implementing the `TelegramRetryAfter`/`TelegramAPIError` try/except twice more.

### Review-queue inline-button DM (verbatim reuse, D-02)
**Source:** `app/bot/handlers.py::_send_review_dm`, `build_review_keyboard`, `ReviewCallback`, `_handle_review_action` (lines 212-445)
**Apply to:** platform commission receipt review — reused as-is with a parametrized recipient; do not fork into a second copy of this code.

### Server-driven screen state (never client-decided)
**Source:** `app/api/subscriber.py::get_state` (lines 48-65), consumed in `frontend/app.js` around line 1605 (`if (data.screen === "status") ...`)
**Apply to:** the Dashboard's period-scoped data endpoint and any future Support-screen bootstrap — client always reflects a server-computed shape, never infers state locally (already the established rule this codebase does not deviate from).

### Fetch-then-render with generic failure copy
**Source:** `frontend/app.js::loadSettings`/`loadChannels` (lines 472-481, 705-727) — `apiFetch(...).then(json).then(render).catch(genericFailureAlert)`
**Apply to:** `loadDashboard()` and the Support screen's submit handler.

## No Analog Found

None — every new file in this phase has at least a role-match precedent already in the codebase; this phase is explicitly designed (per 04-CONTEXT.md D-02/D-04) to reuse existing mechanisms rather than introduce new ones.

## Metadata

**Analog search scope:** `app/services/`, `app/api/`, `app/bot/`, `app/jobs/`, `app/db/models.py`, `frontend/`
**Files scanned:** `receipt_service.py`, `subscription_service.py`, `blogger_service.py` (via `blogger.py` usage), `sweep_renewals.py`, `sweep_resubmissions.py` (referenced), `handlers.py`, `blogger.py`, `subscriber.py`, `app.js`, `index.html`/`styles.css` (referenced via UI-SPEC)
**Pattern extraction date:** 2026-07-13
