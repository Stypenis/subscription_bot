# Phase 3: Subscription Lifecycle & Cabinet - Pattern Map

**Mapped:** 2026-07-12
**Files analyzed:** 11 (new/modified, backend + frontend + migration)
**Analogs found:** 10 / 11

## File Classification

| New/Modified File | Role | Data Flow | Closest Analog | Match Quality |
|-------------------|------|-----------|----------------|---------------|
| `app/db/models.py` (add columns to `Subscription`: `expires_at`, `auto_renew`, `grace_deadline`) | model | CRUD | `app/db/models.py::Payment` (`resubmission_deadline` nullable timestamp column) | exact |
| `alembic/versions/xxxx_add_renewal_columns.py` | migration | batch | existing Alembic migrations dir (pattern only, not read — no analog file content needed, follow `alembic revision --autogenerate`) | role-match |
| `app/services/subscription_service.py::sweep_renewal_grace()` (new function, or new module `app/services/renewal_service.py`) | service | event-driven / batch | `app/services/subscription_service.py::sweep_expired_resubmissions()` (lines 95-195) | exact |
| `app/services/subscription_service.py::sweep_renewal_reminders()` (RENEW-01/02, daily reminder + payment-request trigger) | service | event-driven / batch | same file, `sweep_expired_resubmissions()` (query + notify loop shape) | exact |
| `app/services/subscription_service.py::get_cabinet_subscriptions()` / `get_subscription_detail()` (CAB-01, cross-blogger query) | service | CRUD | `app/services/subscriber_service.py::get_subscriber_state()` (existing subscriber-state resolver) — not yet read but named in `app/api/subscriber.py:53`; structurally same "resolve rows -> build a state/view object" shape as `sweep_expired_resubmissions`'s query block | role-match |
| `app/services/subscription_service.py::set_auto_renew()` / `cancel_subscription()` (CAB-03/04) | service | CRUD | `confirm_payment()` / `reject_payment()` (lines 57-86) — flip-a-status-field-and-commit shape | exact |
| `app/jobs/sweep_renewals.py` (new Cron entry-point for RENEW-01/02/03 daily job(s)) | job | batch | `app/jobs/sweep_resubmissions.py` (all 52 lines) | exact |
| `app/api/subscriber.py` (extend: `GET /api/subscriber/cabinet`, `GET /api/subscriber/subscription/{blogger_slug}`, `PATCH .../auto-renew`, `POST .../cancel`, entry-routing extension for D-05) | route/controller | request-response | same file, `get_state()` (lines 39-56) + `_resolve_blogger_by_slug()` (lines 25-36) | exact |
| `app/api/schemas.py` (add `CabinetSubscriptionOut`, `SubscriptionDetailOut`, `AutoRenewIn`, etc.) | model/schema | transform | `app/api/schemas.py::SubscriberStateOut`/`PaymentInfoOut` (existing DTOs, lines ~20-40 area) | exact |
| `frontend/app.js` (add Screens A / A-empty / B / B-cancel: `renderCabinetList()`, `renderSubscriptionDetail()`, toggle handler, `showPopup` cancel flow; extend `initApp()` per D-05) | component | request-response | same file: `STATUS_VARIANTS` + `renderStatusScreen()` (lines 915-964), `loadSubscriberState()`/`initApp()` (lines 1032-1110) | exact |
| `frontend/styles.css` (add `.status-badge--neutral`, `.status-badge--destructive`, `.toggle`, `.toggle__knob`) | style | n/a | same file: `.status-badge`, `.status-badge--warning`, `.status-badge--success` (lines 569-586+), `.checkbox-row` (352-364) as the nearest existing "labeled control row" pattern for the new toggle | role-match |

## Pattern Assignments

### `app/services/subscription_service.py` — grace-period sweep (new function alongside `sweep_expired_resubmissions`)

**Analog:** `app/services/subscription_service.py::sweep_expired_resubmissions()` (lines 95-195)

**Imports pattern** (lines 26-36, already in this file — reuse as-is, add `Subscription.expires_at`/`grace_deadline`/`auto_renew` to the existing import of `Subscription`):
```python
from datetime import datetime, timedelta, timezone
import asyncio
from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.models import Blogger, ChannelLink, Payment, Subscriber, Subscription
from app.services import channel_access
```

**Window constant pattern** (line 38) — D-02 mandates the exact same 24h constant, literally reuse or alias it rather than re-declaring a second literal:
```python
RESUBMISSION_WINDOW = timedelta(hours=24)
# add: RENEWAL_GRACE_WINDOW = timedelta(hours=24)  # D-02: same duration, kept as a
# separate named constant (not just aliased) since it gates a different column
# (Subscription.grace_deadline vs Payment.resubmission_deadline).
```

**Core sweep pattern — "query lapsed rows -> check no later valid activity -> revoke + notify -> commit"** (lines 95-195), the exact shape the new grace-sweep must mirror per canonical_refs:
```python
async def sweep_expired_resubmissions(
    session: AsyncSession, bot: Bot, *, now: datetime | None = None
) -> list[int]:
    now = now or datetime.now(timezone.utc)
    result = await session.execute(
        select(Payment).where(
            Payment.status == "rejected",
            Payment.resubmission_deadline.isnot(None),
            Payment.resubmission_deadline < now,
        )
    )
    lapsed_payments = result.scalars().all()
    revoked_subscription_ids: list[int] = []
    for payment in lapsed_payments:
        # ... "no later valid activity" re-check (lines 128-137) ...
        # ... resolve ChannelLink/Blogger/Subscriber (lines 149-160) ...
        # ... channel_access.revoke + notify with TelegramRetryAfter retry-once (lines 162-188) ...
        subscription.status = "revoked"
        session.add(subscription)
        revoked_subscription_ids.append(subscription.id)
    await session.commit()
    return revoked_subscription_ids
```
The new `sweep_renewal_grace()` replaces the `Payment.resubmission_deadline` predicate with `Subscription.grace_deadline < now AND Subscription.status == "grace"`, replaces the "no later valid activity" re-check with "no confirmed renewal Payment created after grace started," and reuses the identical `channel_access.revoke` + `TelegramRetryAfter`-retry-once + `TelegramAPIError`-swallow notify block verbatim (do not re-derive the retry logic).

**Notification copy constant pattern** (lines 40-45) — same "module-level `_XXX_MESSAGE` string with `.format(blogger_name=...)`" convention, reuse `_blogger_display_name()` (lines 89-92) as-is:
```python
_RESUBMISSION_LAPSED_MESSAGE = (
    "Доступ к каналу «{blogger_name}» закрыт: чек не был подтверждён "
    "вовремя. Чтобы оформить подписку заново, откройте бота ещё раз."
)
```
New messages (grace-start, grace-lapsed, 3-day reminder, renewal-payment-request) must follow this exact same module-level-constant + `.format()` shape, using `03-UI-SPEC.md`'s Bot Message Components table copy verbatim, not paraphrased (same discipline the existing docstring calls out for the resubmission message).

**Status-flip mutation pattern** (lines 57-76, `confirm_payment`) — direct analog for `set_auto_renew()`/`cancel_subscription()`:
```python
async def confirm_payment(session: AsyncSession, payment: Payment) -> None:
    payment.status = "confirmed"
    session.add(payment)
    result = await session.execute(
        select(Subscription).where(
            Subscription.blogger_id == payment.blogger_id,
            Subscription.subscriber_id == payment.subscriber_id,
        )
    )
    subscription = result.scalar_one_or_none()
    if subscription is not None:
        subscription.status = "active"
        session.add(subscription)
    await session.commit()
```
`set_auto_renew(session, subscription, enabled: bool)` and `cancel_subscription(session, subscription)` (CAB-03/04) should follow this exact "mutate field(s) on an already-resolved row, `session.add`, single `session.commit()`" shape — no new transaction pattern needed.

---

### `app/jobs/sweep_renewals.py` (new)

**Analog:** `app/jobs/sweep_resubmissions.py` (full file, 52 lines)

```python
import asyncio
import logging
from app.bot.bot import bot
from app.db.session import async_session_maker
from app.services import subscription_service

logger = logging.getLogger(__name__)


async def run_sweep() -> list[int]:
    try:
        async with async_session_maker() as session:
            revoked = await subscription_service.sweep_expired_resubmissions(session, bot)
    finally:
        await bot.session.close()
    logger.info("Resubmission sweep revoked %d subscription(s)", len(revoked))
    return revoked


def main() -> None:
    asyncio.run(run_sweep())


if __name__ == "__main__":
    main()
```
Copy this file verbatim as the skeleton for `sweep_renewals.py`, swapping in the new renewal-reminder + grace-sweep service calls. Per `03-CONTEXT.md` Integration Points, decide during planning whether reminders(RENEW-01/02) and grace-revocation(RENEW-03) run as one combined job (one `run_sweep()` calling multiple service functions in sequence, same session/bot lifecycle) or two separate Cron Job entry-point files — either way, each entry point keeps the "open one session, run once, close bot session, log count, exit" shape unchanged, since Railway Cron Jobs must exit on completion (same constraint documented in the analog's docstring lines 10-14).

---

### `app/api/subscriber.py` — new cabinet routes

**Analog:** same file, `get_state()` (lines 39-56) and `_resolve_blogger_by_slug()` (lines 25-36)

**Imports pattern** (lines 11-20, already present — extend with new schema names):
```python
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.api.deps import AuthenticatedBlogger, get_current_blogger
from app.api.schemas import InviteLinkOut, OfferStatusOut, PaymentInfoOut, SubscriberStateOut
from app.bot.bot import bot
from app.db.models import Blogger
from app.db.session import get_session
from app.services import blogger_service, subscriber_service
```

**Auth pattern** — every route depends on `get_current_blogger` (the codebase's identity-agnostic initData auth, reused for subscribers per the module docstring lines 4-6). The new cabinet routes need NO `blogger_slug` resolution for the list endpoint (D-04: cross-blogger, keyed only on `auth.telegram_user_id`) but DO need `_resolve_blogger_by_slug`-style per-blogger resolution for the detail/cancel/auto-renew routes:
```python
@subscriber_router.get("/state", response_model=SubscriberStateOut)
async def get_state(
    blogger_slug: str,
    auth: AuthenticatedBlogger = Depends(get_current_blogger),
    session: AsyncSession = Depends(get_session),
) -> SubscriberStateOut:
    blogger = await _resolve_blogger_by_slug(session, blogger_slug)
    subscriber = await subscriber_service.get_or_create_subscriber(session, auth.telegram_user_id)
    state = await subscriber_service.get_subscriber_state(session, subscriber, blogger)
    return SubscriberStateOut(screen=state.screen, status=state.status, invite_link=state.invite_link)
```
New `GET /api/subscriber/cabinet` mirrors this exactly but calls `subscription_service.get_cabinet_subscriptions(session, subscriber)` with no `blogger_slug` param/resolution step at all (per D-04). New `GET /api/subscriber/subscription/{blogger_slug}`, `PATCH .../auto-renew`, `POST .../cancel` keep `_resolve_blogger_by_slug` unchanged and add the service call.

**Error handling pattern** (lines 34-36, 88-91, 127-130) — `HTTPException` with `status.HTTP_404_NOT_FOUND` / `403_FORBIDDEN`, message inline, no custom exception classes at the route layer (service layer raises typed exceptions like `NoActiveSubscriptionError`, caught and translated at the route — see lines 122-130):
```python
try:
    result = await subscriber_service.mint_invite_link(session, bot, subscriber, blogger)
except (subscriber_service.NoActiveSubscriptionError, subscriber_service.NoLinkedChannelError) as exc:
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active subscription") from exc
```

---

### `frontend/app.js` — cabinet list + detail screens

**Analog:** `STATUS_VARIANTS` + `renderStatusScreen()` (lines 915-964)

**Core variant-table pattern** — the new Screen B state table (Active/Expiring/Grace/Cancelled/Revoked from `03-UI-SPEC.md`) must be encoded as a `SUBSCRIPTION_STATE_VARIANTS` object keyed by state name, following this exact shape (badge text, badgeClass, body copy template, CTA text/action):
```javascript
var STATUS_VARIANTS = {
  provisional: {
    badge: "На проверке",
    badgeClass: "status-badge--warning",
    body: "Доступ уже открыт. Финальную проверку блогер завершит в течение 24 часов.",
    showHero: true,
    ctaText: "Перейти в канал",
    ctaClass: "",
    ctaAction: "open-invite",
  },
  // confirmed / rejected variants ...
};

function renderStatusScreen() {
  var status = (lastSubscriberState && lastSubscriberState.status) || "provisional";
  var variant = STATUS_VARIANTS[status] || STATUS_VARIANTS.provisional;
  statusBadge.textContent = variant.badge;
  statusBadge.className = "status-badge " + variant.badgeClass;
  statusBody.textContent = variant.body;
  statusCtaButton.textContent = variant.ctaText;
  statusCtaButton.className = "cta-button" + (variant.ctaClass ? " " + variant.ctaClass : "");
  statusCtaButton.dataset.action = variant.ctaAction;
}
```
New `renderSubscriptionDetail(state)` should be the direct extension of this — same "badge className swap + body textContent + CTA dataset.action dispatch" shape, adding the new toggle row's own render step. Reuse `.status-badge` base class and add `--neutral` variant per UI-SPEC (currently only `--warning`/`--success` exist in `styles.css`; `--destructive` is named in UI-SPEC as "add the CSS class now since Phase 2 never shipped it").

**Server-driven routing pattern** (lines 1032-1057, `loadSubscriberState`) — the client renders whichever `screen` field the server names, never decides itself:
```javascript
function loadSubscriberState() {
  apiFetch("/api/subscriber/state?blogger_slug=" + encodeURIComponent(subscriberSlug))
    .then(function (response) {
      if (!response.ok) { throw new Error("Request failed: " + response.status); }
      return response.json();
    })
    .then(function (data) {
      lastSubscriberState = data;
      if (data.screen === "status") { showScreen("status"); }
      else if (data.screen === "payment") { showScreen("payment"); }
      else { showScreen("offer"); }
    })
    .catch(function () { showScreen("offer"); });
}
```
New cabinet-list load function follows this identically, adding `"cabinet"` and `"cabinet-empty"` branches.

**Entry-routing extension point (D-05)** — `initApp()` (lines 1066-1110), specifically the no-`start_param` branch (lines 1067-1088) that already checks blogger ownership via `GET /api/blogger/settings`:
```javascript
function initApp() {
  var startParam = tg && tg.initDataUnsafe && tg.initDataUnsafe.start_param;
  if (!startParam) {
    apiFetch("/api/blogger/settings")
      .then(function (response) {
        if (response.ok) {
          showScreen("settings");
        } else {
          loadChannels();
        }
      })
      .catch(function () {
        loadChannels();
      });
    return;
  }
  // ...
}
```
Per D-05, the `else { loadChannels(); }` branch (currently "not a blogger -> fall back to channel picker") must be extended to first check "is not a blogger but HAS ≥1 Subscription" (new `GET /api/subscriber/cabinet` call, or a combined "who-am-I" endpoint) before falling back to `loadChannels()` — only fall back to the blogger flow / empty state if that check also comes back empty. This is the exact function CONTEXT.md names as the extension point; do not invent a new entry function.

**Error/failure copy pattern for mutations** (line 795-796) — same convention every mutation in this file uses, the toggle's failure copy in UI-SPEC line 132 must follow this exact call shape:
```javascript
if (tg && tg.showAlert) {
  tg.showAlert("Не удалось сохранить. Попробуйте ещё раз.");
}
```

**Confirmation dialog — NEW mechanism this phase** (no existing analog in this codebase — `tg.showConfirm`/`tg.showPopup` are not yet used anywhere in `frontend/app.js`; UI-SPEC Open Item #2 resolves this as `tg.showPopup({message, buttons: [...]})`). Follow the existing `tg.showAlert` call-site convention (guard `if (tg && tg.showXxx)`) but this is new surface, not copied from an analog:
```javascript
if (tg && tg.showPopup) {
  tg.showPopup(
    {
      message: "Отменить подписку на канал «" + bloggerName + "»? Доступ сохранится до " + expiryDate + ", но подписка не продлится автоматически.",
      buttons: [
        { id: "confirm", type: "destructive", text: "Отменить подписку" },
        { id: "dismiss", type: "cancel", text: "Не отменять" },
      ],
    },
    function (buttonId) {
      if (buttonId === "confirm") { /* call cancel endpoint */ }
    }
  );
}
```

---

### `frontend/styles.css` — new `.toggle` component and badge variants

**Analog:** `.status-badge--warning`/`.status-badge--success` (lines 569-586+) for the new `--neutral`/`--destructive` variants; `.checkbox-row` (lines 352-364) as the nearest existing "label + control row" layout for the new `.toggle` row.

```css
.checkbox-row {
  /* existing: flex row, label + input, gap var(--space-sm) — read exact
     declaration at styles.css:352-364 before writing .toggle-row, reuse the
     same flex/gap/padding shape */
}
```
New `.status-badge--neutral` follows the exact same declaration shape as `--warning`/`--success` (background + text-color pair, no other property changes), using the UI-SPEC-specified `rgba(60, 60, 67, 0.08)` bg / `var(--color-text-secondary)` text. New `.status-badge--destructive` (badge, distinct from the existing `--color-destructive` CSS variable already used for text on `.checkbox-row .destructive` styling per line 259) uses UI-SPEC's `#FDE8E7` bg / `#B42318` text. New `.toggle`/`.toggle__knob` have no direct analog (first switch-style control in the codebase) — build fresh per UI-SPEC's exact spec (44×24px track, 20px knob, `--color-accent` ON fill, `transition: transform 0.15s ease`), but keep using the existing `--space-*`/`--color-*` custom properties rather than hardcoding new values, per the file's established convention (all measurements route through `var(--space-xs...)` etc.).

## Shared Patterns

### Server-driven screen routing
**Source:** `app/api/subscriber.py::get_state()` + `frontend/app.js::loadSubscriberState()`
**Apply to:** All new cabinet/detail routes and their frontend renderers — the API returns a `screen` (and/or `status`) field; the client `if/else`-dispatches on it verbatim, never computing its own "what should I show" logic (CONTEXT.md's "Established Patterns" section calls this out explicitly as the pattern to reuse).

### Sweep job structure (query lapsed -> re-check no later valid activity -> act + notify -> commit)
**Source:** `app/services/subscription_service.py::sweep_expired_resubmissions()` (lines 95-195)
**Apply to:** `sweep_renewal_grace()` (RENEW-03) and, with a lighter "act" step (send-only, no revoke), `sweep_renewal_reminders()` (RENEW-01/02).

### Cron Job entry-point wrapper
**Source:** `app/jobs/sweep_resubmissions.py` (all 52 lines)
**Apply to:** `app/jobs/sweep_renewals.py` — "open one session, run sweep(s) once, close bot session, log count, exit" shape, unchanged.

### Telegram notification retry-once-then-swallow
**Source:** `app/services/subscription_service.py` lines 166-188 (`TelegramRetryAfter` -> `asyncio.sleep` -> retry once -> `except TelegramAPIError: pass`)
**Apply to:** Every new subscriber-facing bot notification in this phase (3-day reminder, renewal-payment-request, grace-start, grace-lapsed) — do not re-derive a different retry policy per message.

### Module-level notification-copy constants
**Source:** `app/services/subscription_service.py` lines 40-45 (`_RESUBMISSION_LAPSED_MESSAGE`, `.format(blogger_name=...)`, `_blogger_display_name()` helper)
**Apply to:** All five new Bot Message Components rows in `03-UI-SPEC.md` — one module-level `_XXX_MESSAGE` constant per message, exact copy, no paraphrasing, reuse `_blogger_display_name()` as-is rather than re-deriving a fallback string.

### Status-flip service mutation (resolve row -> mutate field(s) -> add -> single commit)
**Source:** `app/services/subscription_service.py::confirm_payment()` (lines 57-76)
**Apply to:** `set_auto_renew()`, `cancel_subscription()` (CAB-03/04).

### `tg.showAlert` failure-copy convention
**Source:** `frontend/app.js` line 795-796 and ~10 other call sites
**Apply to:** Toggle-mutation failure, renew-action-failed-to-open copy (both already specified verbatim in `03-UI-SPEC.md` Copywriting Contract).

## No Analog Found

| File | Role | Data Flow | Reason |
|------|------|-----------|--------|
| `tg.showPopup()` cancel-confirmation call (frontend/app.js, new) | component interaction | request-response | No existing `showConfirm`/`showPopup` usage anywhere in the codebase — this is the first destructive confirmation dialog in the product (per UI-SPEC's own note: "first destructive button in the product"). Use Telegram Mini App's documented `showPopup` API per UI-SPEC Open Item #2; no internal analog to copy structure from, only the surrounding `if (tg && tg.showXxx)` guard convention applies. |

## Metadata

**Analog search scope:** `app/services/`, `app/api/`, `app/jobs/`, `app/db/`, `frontend/`
**Files scanned:** `subscription_service.py`, `sweep_resubmissions.py`, `models.py`, `subscriber.py`, `schemas.py`, `app.js`, `styles.css`, `main.py`
**Pattern extraction date:** 2026-07-12
