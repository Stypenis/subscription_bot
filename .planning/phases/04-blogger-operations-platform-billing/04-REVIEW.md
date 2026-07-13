---
phase: 04-blogger-operations-platform-billing
reviewed: 2026-07-13T00:00:00Z
depth: standard
files_reviewed: 21
files_reviewed_list:
  - alembic/versions/0d6b01f0aa8d_add_platform_invoices_table_and_payment_.py
  - alembic/versions/cb319b739193_add_support_messages_table.py
  - alembic/versions/ec13a7894b5c_add_subscription_ended_at_column.py
  - app/api/blogger.py
  - app/api/schemas.py
  - app/api/subscriber.py
  - app/bot/handlers.py
  - app/config.py
  - app/db/models.py
  - app/jobs/sweep_billing.py
  - app/main.py
  - app/services/billing_service.py
  - app/services/dashboard_service.py
  - app/services/subscription_service.py
  - app/services/support_service.py
  - frontend/app.js
  - frontend/index.html
  - frontend/styles.css
  - tests/conftest.py
  - tests/test_billing.py
  - tests/test_dashboard.py
  - tests/test_support.py
findings:
  critical: 2
  warning: 5
  info: 2
  total: 9
status: issues_found
---

# Phase 04: Code Review Report

**Reviewed:** 2026-07-13T00:00:00Z
**Depth:** standard
**Files Reviewed:** 21
**Status:** issues_found

## Summary

Reviewed the blogger operations dashboard, platform commission billing, and
subscriber support relay added in Phase 4, plus their supporting migrations,
schemas, frontend screens, and tests. The overall shape follows the
codebase's established conventions well (typed exceptions, ownership checks
before mutation, server-side-source-of-truth gates). Two BLOCKER-level
correctness bugs were found: the dashboard's revenue query does not exclude
a blogger's own platform-commission payments, so a blogger's confirmed
commission payment inflates their own "Выручка" figure; and the support
reply-relay lookup keys off Telegram's `message_id` alone, which is only
unique per-chat, not globally — with more than one blogger using the
support feature this will produce either a crash (`MultipleResultsFound`)
or a misrouted/dropped reply. Several other correctness/quality issues are
listed below as Warnings/Info.

## Critical Issues

### CR-01: Support reply relay resolves the wrong (or a colliding) SupportMessage row — crash/misroute risk across bloggers

**File:** `app/services/support_service.py:144-156`, used from `app/bot/handlers.py:333-359`

**Issue:** `SupportMessage.forwarded_message_id` stores the bare Telegram
`message_id` of the DM forwarded to a blogger's private chat with the bot
(`app/db/models.py:359-365`), with **no uniqueness constraint** and **no
`blogger_id` scoping** in either the column or the lookup query:

```python
async def get_by_forwarded_message_id(
    session: AsyncSession, forwarded_message_id: int
) -> SupportMessage | None:
    result = await session.execute(
        select(SupportMessage).where(
            SupportMessage.forwarded_message_id == forwarded_message_id
        )
    )
    return result.scalar_one_or_none()
```

Telegram's `message_id` is only unique **within a single chat**, not
globally. Since every blogger has their own separate private chat with the
bot, two different bloggers' forwarded support DMs will very plausibly
share the same `message_id` value (e.g. both are message #12 in their
respective chats — this is close to guaranteed once more than a handful of
bloggers use the feature, not a remote edge case).

When that collision happens:
- `select(...).scalar_one_or_none()` raises `sqlalchemy.exc.MultipleResultsFound` the moment two rows share the same `forwarded_message_id`, crashing `on_support_reply` for every future reply that hits this code path in that webhook update.
- Even before a true collision (only one row currently matches, but it belongs to the wrong blogger due to a stale/reused id), the row picked is not scoped to the replying user's own blogger identity at the SQL level — only caught downstream by the `support_msg.blogger.telegram_user_id != message.from_user.id` check, which works for authorization but still means the *actual* intended reply for the current blogger may be missed entirely (silently swallowed as "not found" or "wrong owner").

This is not covered by `tests/test_support.py` — all reply tests use a
single blogger, so the cross-blogger collision path is never exercised.

**Fix:** Scope the lookup by the replying blogger's identity, and use a
query shape that can't raise on unexpected duplicates:

```python
async def get_by_forwarded_message_id(
    session: AsyncSession, forwarded_message_id: int, blogger_telegram_id: int
) -> SupportMessage | None:
    result = await session.execute(
        select(SupportMessage)
        .join(Blogger, Blogger.id == SupportMessage.blogger_id)
        .where(
            SupportMessage.forwarded_message_id == forwarded_message_id,
            Blogger.telegram_user_id == blogger_telegram_id,
        )
        .order_by(SupportMessage.created_at.desc())
    )
    return result.scalars().first()
```

and update the call site in `app/bot/handlers.py::on_support_reply` to pass
`message.from_user.id`. Consider also adding a
`UniqueConstraint("blogger_id", "forwarded_message_id")` to make the
invariant explicit at the DB level.

### CR-02: Dashboard revenue/confirmed_count includes the blogger's own confirmed platform-commission payments

**File:** `app/services/dashboard_service.py:105-116`

**Issue:** `get_dashboard`'s revenue query sums `Payment.price_snapshot`
for every confirmed `Payment` scoped to `blogger.id` in the period, with no
filter excluding commission payments:

```python
revenue_result = await session.execute(
    select(
        func.coalesce(func.sum(Payment.price_snapshot), 0),
        func.count(Payment.id),
    ).where(
        Payment.blogger_id == blogger.id,
        Payment.status == "confirmed",
        Payment.created_at >= resolved_start,
        Payment.created_at < resolved_end,
    )
)
```

A blogger's own commission `Payment` (created by
`billing_service.submit_commission_receipt`, confirmed by
`billing_service.decide_commission_payment` when the platform admin taps
"Подтверждаю") is stored with the **same `blogger_id`** as that blogger's
subscriber-facing payments (`platform_invoice_id` is the only
distinguishing field — see `app/db/models.py:290-303`). Once that
commission payment is confirmed, its `price_snapshot`
(`invoice.commission_amount`) gets summed into this SAME blogger's own
"Выручка за период" figure and its count into "N подтверждённых оплат" —
i.e. money the blogger *paid to the platform* is displayed back to them as
if it were subscriber revenue they *received*.

`billing_service.sweep_monthly_commission` already guards against the
mirror-image mistake with `Payment.platform_invoice_id.is_(None)`
(`app/services/billing_service.py:189`) when tallying confirmed subscriber
payments for invoicing — this same filter was not applied here. No test in
`tests/test_dashboard.py` seeds a commission-type `Payment`, so this gap is
untested.

**Fix:**

```python
revenue_result = await session.execute(
    select(
        func.coalesce(func.sum(Payment.price_snapshot), 0),
        func.count(Payment.id),
    ).where(
        Payment.blogger_id == blogger.id,
        Payment.status == "confirmed",
        Payment.platform_invoice_id.is_(None),
        Payment.created_at >= resolved_start,
        Payment.created_at < resolved_end,
    )
)
```

## Warnings

### WR-01: Blogger's non-text reply relays the literal string "None" to the subscriber

**File:** `app/bot/handlers.py:333-359`

**Issue:** `on_support_reply` is registered on `F.reply_to_message` with no
further content-type filter, then unconditionally does:

```python
text = support_service.REPLY_RELAY_TEMPLATE.format(
    blogger_name=blogger_name, reply_text=message.text
)
```

`aiogram`'s `Message.text` is `None` for any non-text reply (a photo,
sticker, voice note, or a photo-with-caption — captions live on
`.caption`, not `.text`). A blogger replying to the forwarded support DM
with anything other than a plain text message will send the subscriber a
message reading `"Ответ от блогера <name>: None"`. Not covered by
`tests/test_support.py` (all reply tests use plain-text `Message` objects).

**Fix:** Fall back to `.caption`, and skip/ack gracefully when there is no
text at all:

```python
reply_text = message.text or message.caption
if reply_text is None:
    return  # or: notify the blogger that only text replies are relayed
text = support_service.REPLY_RELAY_TEMPLATE.format(
    blogger_name=blogger_name, reply_text=reply_text
)
```

### WR-02: Commission-receipt dedup shares the same (blogger_id, chek_number/file_hash) uniqueness bucket as that blogger's subscriber-facing payments

**File:** `app/services/billing_service.py:305-314` (calls
`receipt_service._existing_chek_numbers` / `_existing_file_hashes`), backed
by `app/db/models.py:305-308`'s `UniqueConstraint("blogger_id",
"chek_number"...)` / `UniqueConstraint("blogger_id", "file_hash"...)`

**Issue:** `submit_commission_receipt` reuses
`receipt_service._existing_chek_numbers(session, blogger.id)` /
`_existing_file_hashes(session, blogger.id)` to dedup a blogger's
commission receipt. Those helpers (and the underlying DB unique
constraints) filter only by `blogger_id`, with no distinction between "a
subscriber's receipt paid to this blogger" and "this blogger's own
commission receipt paid to the platform" — both share the identical
`blogger_id` value and therefore the identical dedup namespace. If a
subscriber's receipt to this blogger's channel and this same blogger's
later commission receipt to the platform ever produce the same
`chek_number` (PDF) or `file_hash` (screenshot) — plausible if the same
file is mistakenly resent, or in testing with fixture bytes reused across
contexts — the legitimate second submission is misclassified `"duplicate"`
purely because it collides with an unrelated payment type, not an actual
resubmission of the same payment.

**Fix:** Scope the dedup lookup (and ideally the DB constraint) by payment
context, e.g. filter `_existing_chek_numbers`/`_existing_file_hashes` (or
add a parallel commission-specific pair of helpers/constraints) on
`Payment.platform_invoice_id.is_(None)` vs `.is_not(None)` so a
subscriber-payment dedup key and a commission-payment dedup key for the
same blogger never collide.

### WR-03: `_resolve_period` silently discards a partially-specified custom range

**File:** `app/services/dashboard_service.py:66-80`

**Issue:**

```python
def _resolve_period(period_start, period_end, now):
    if period_start is not None and period_end is not None:
        return period_start, period_end
    # ... default to current month
```

If a caller supplies only `period_start` (or only `period_end`) — e.g. a
malformed client request, or a future frontend change that only sends one
bound — the custom value is silently ignored and the current calendar
month is returned instead, with no error surfaced. `GET
/api/blogger/dashboard` accepts both as fully independent optional query
params (`app/api/blogger.py:208-209`), so this is reachable from the public
API.

**Fix:** Either require both-or-neither at the route/schema level (422 on
a partial pair), or explicitly document/log the silent fallback so it
isn't mistaken for "the requested range had no data."

### WR-04: Dead/tautological assertion in `test_submit_commission_receipt_routes_review_dm_to_platform_admin`

**File:** `tests/test_billing.py:398-401`

**Issue:**

```python
# No stray DM to the blogger from submit_commission_receipt itself
# beyond whatever the bot handler layer sends (not exercised here).
for call in send_message_mock.await_args_list:
    assert call.args[0] != settings.platform_admin_telegram_id or True
```

`X or True` is always `True` regardless of `X`, so this loop can never
fail no matter what `send_message_mock` recorded. The comment claims this
guards against "no stray DM to the blogger", but as written it asserts
nothing — it gives false confidence that this behavior is covered.

**Fix:** Either assert the actual intent (e.g. `assert call.args[0] !=
blogger_tid`) or remove the dead check entirely.

### WR-05: `billing_service` reaches into `receipt_service`'s underscore-prefixed "private" helpers

**File:** `app/services/billing_service.py:294, 306, 311`

**Issue:** `submit_commission_receipt` calls
`receipt_service._validate_file(...)`, `receipt_service._existing_chek_numbers(...)`,
and `receipt_service._existing_file_hashes(...)` directly — all three are
named with a leading underscore in `receipt_service.py`, the codebase's own
convention for "internal, not part of this module's public surface." A
future refactor of `receipt_service`'s internals (rename, signature change,
inlining) will silently break `billing_service` with no import-level
signal that it's a public dependency.

**Fix:** Either drop the leading underscore on the three functions to mark
them as an intentional shared/public surface (matching how
`subscription_service._send_with_retry_once` is already imported
cross-module and separately called out in its own docstring as an
intentional exception), or extract them into a small shared module that
both `receipt_service` and `billing_service` import.

## Info

### IN-01: `PriceChangeIn`/`OnboardingDetailsIn` accept an arbitrary `float` price for an `Integer` DB column

**File:** `app/api/schemas.py:20-21, 68`; `app/db/models.py:39`

**Issue:** `Blogger.price` is `Mapped[int | None]` (an `Integer` column),
but `OnboardingDetailsIn.price` and `PriceChangeIn.price` are typed
`float` with only `gt=0` validation — a value like `499.5` passes schema
validation but the underlying column is an integer. Depending on how the
service layer (not in this phase's file list) assigns it to the ORM
attribute, `asyncpg`/SQLAlchemy may raise a `DataError` on flush, or
silently truncate. Pre-existing from an earlier phase, but worth a
one-line fix (`price: int = Field(gt=0)`, or explicit rounding in the
service layer) since it's user-facing input validation.

### IN-02: `_upsert_provisional_subscription`'s resubmission path never clears `ended_at`/refreshes `joined_at`, which can silently starve the new dashboard's "joined" list and the join-revoke safety net for a returning subscriber

**File:** `app/services/receipt_service.py:115-150` (out of this phase's
file list, but directly called by the in-scope
`app/services/dashboard_service.py`'s data model), cross-referenced with
`app/bot/handlers.py:86-130`'s `on_subscriber_joined`

**Issue:** When a previously-revoked subscriber resubscribes, the existing
`Subscription` row is updated in place
(`subscription.status = "provisional"`) without resetting `joined_at` to
`None` or clearing the old `ended_at`. `on_subscriber_joined`'s query for
"which provisional grant does this join belong to" filters on
`Subscription.joined_at.is_(None)` — so a returning subscriber's fresh
channel join will not match, meaning (a) their new invite link is never
revoked-on-join (the anti-reuse safety net silently no-ops for repeat
subscribers), and (b) Phase 4's dashboard `joined` list
(`dashboard_service.py`'s `Subscription.joined_at` filter) will never show
this person's new join since `joined_at` still holds their original,
possibly long-past, value. Flagged as Info rather than Warning/Blocker
since the originating code is outside this phase's file list and the fix
belongs in `receipt_service.py`, not the reviewed files — but it directly
undermines DASH-02's "joined" list accuracy, a Phase 4 deliverable.

---

_Reviewed: 2026-07-13T00:00:00Z_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
