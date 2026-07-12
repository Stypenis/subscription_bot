---
status: issues_found
files_reviewed: 15
findings:
  critical: 1
  warning: 2
  info: 3
  total: 6
---

# Phase 3 Code Review — Subscription Lifecycle & Cabinet

Reviewed: alembic migration `991716356d41`, `app/api/schemas.py`, `app/api/subscriber.py`,
`app/db/models.py`, `app/jobs/sweep_renewals.py`, `app/services/receipt_service.py`,
`app/services/subscription_service.py`, `frontend/app.js`, `frontend/index.html`,
`frontend/styles.css`, `tests/test_cabinet.py`, `tests/test_cabinet_detail.py`,
`tests/test_renewals.py`, `tests/test_sweep_renewals_job.py`, `README.md`.

IDOR scoping (`get_owned_subscription`, `get_cabinet_subscriptions`, the three
subscriber-mutation routes) was checked carefully given the two prior IDOR
incidents — all subscriber routes resolve identity solely from validated
`initData` and re-verify ownership via `get_owned_subscription` before any
mutation. No IDOR issue found in this phase's new surface.

---

### CR-01

**File:** `app/services/subscription_service.py:474-484` (`sweep_renewal_grace`)

**Description:** The grace-lapse sweep only treats a **`confirmed`** Payment
created after `grace_started_at` as proof that a renewal is in flight; a
Payment still sitting in `pending_review` is not enough to skip the revoke:

```python
later_result = await session.execute(
    select(Payment.id).where(
        Payment.subscriber_id == subscription.subscriber_id,
        Payment.blogger_id == subscription.blogger_id,
        Payment.created_at > grace_started_at,
        Payment.status == "confirmed",
    )
)
if later_result.first() is not None:
    continue  # a confirmed renewal landed after grace started
```

This is inconsistent with the sibling PAY-06 sweep this function's own
docstring says it "mirrors exactly" — `sweep_expired_resubmissions`
(lines 213-222) explicitly accepts **either** `"pending_review"` **or**
`"confirmed"` as sufficient to skip revoke:

```python
Payment.status.in_(("pending_review", "confirmed")),
```

**Failure scenario:** A subscriber sees the grace-start message
("пришлите чек, чтобы не потерять канал"), does exactly that — sends a
renewal receipt via the bot within the 24h window — and access is
provisionally re-granted per Pattern 5. If the blogger hasn't clicked
"Подтверждаю" by the time the next daily cron run evaluates
`grace_deadline < now` (review is a manual, unbounded-latency step — the
UI even tells subscribers review can take "up to 24 hours", which is the
*entire* grace window), the sweep revokes access and marks the
subscription `"revoked"` even though the subscriber did exactly what was
asked of them in time. This defeats the stated purpose of the grace
period and directly contradicts the UI copy's promise.

**Suggested fix:** Change the status filter to
`Payment.status.in_(("pending_review", "confirmed"))`, matching
`sweep_expired_resubmissions`'s established pattern, so a timely
resubmission (reviewed or not) protects the subscriber from an automatic
revoke.

---

### WR-01

**File:** `app/services/subscription_service.py:405-448` (`sweep_expiry_to_grace`); `app/jobs/sweep_renewals.py:10-17` (docstring)

**Description:** `sweep_expiry_to_grace` always stamps
`grace_deadline = now + RENEWAL_GRACE_WINDOW` — "now" being the moment the
cron run executes, not the subscription's actual `expires_at`:

```python
subscription.status = "grace"
subscription.grace_deadline = now + RENEWAL_GRACE_WINDOW
```

`sweep_renewals.py`'s module docstring claims this is intentionally safe
for a missed-cron-day gap: "a subscription that crosses two thresholds in
a single missed-cron-day (e.g. expiry-to-grace AND immediately
grace-lapse, only possible with a multi-day gap) is still handled
correctly in one pass." That claim does not hold: because the freshly
computed `grace_deadline` is always `now + 24h` (i.e. in the future
relative to the very run that just set it), `sweep_renewal_grace`'s query
(`grace_deadline < now`) can never match it in the same pass — the two
thresholds are never actually both resolved in one run.

**Failure scenario:** If the Railway Cron Job doesn't run for, say, 5
days (outage, misconfiguration, etc.), a subscription that expired on day
1 should — per the documented 24h grace policy — have already been
revoked on day 2. Instead, when the sweep finally catches up on day 5, it
grants a brand-new full 24h grace window starting from day 5, effectively
giving that subscriber ~4 bonus days of free access beyond the documented
policy, and revoke is deferred to the *next* run instead of firing
immediately as the docstring claims.

**Suggested fix:** Either (a) update the docstring to accurately describe
current behavior (grace always restarts fresh from the run time, it does
not "catch up" instantly), or (b) if the intended policy is a hard 24h
cap from the original `expires_at` regardless of cron delay, compute
`grace_deadline = expires_at + RENEWAL_GRACE_WINDOW` instead of
`now + RENEWAL_GRACE_WINDOW`, and let `sweep_renewal_grace` catch already-lapsed
rows in the same pass.

---

### WR-02

**File:** `app/services/subscription_service.py:118-161` (`confirm_payment`)

**Description:** The Plan 03 renewal-extension branch flips
`subscription.status` back to `"active"` and extends `expires_at` by a
full `SUBSCRIPTION_PERIOD` for *any* subscription that is currently
`"grace"` or within `EXPIRING_WINDOW` of its `expires_at` (including
arbitrarily far in the **past**, since the check `expires_at - now <=
EXPIRING_WINDOW` has no lower bound) — but it never calls
`channel_access.grant`/mints a fresh invite link. Access is only granted
at receipt-**intake** time in `receipt_service.submit_receipt`, never at
confirm time.

**Failure scenario:** A subscriber's renewal Payment sits in
`pending_review` past the grace deadline (see CR-01, or simply a slow
blogger). The daily sweep revokes the Subscription
(`channel_access.revoke` → `ban_chat_member`, status → `"revoked"`). Days
later the blogger finally opens the review queue and clicks "Подтверждаю"
on that still-pending Payment. `confirm_payment` sees
`expires_at - now <= EXPIRING_WINDOW` (deeply negative, still satisfies
`<=`), treats it as a renewal, sets `expires_at = now + 30d` and
`status = "active"` — the cabinet and any blogger dashboard now report a
healthy, paid-through subscription, while the subscriber is still banned
from the channel and holds no valid invite link. The DB and reality
diverge with no automated repair path.

**Suggested fix:** In the renewal-extension branch, also re-grant access
(mirror `receipt_service`'s `channel_access.grant` + invite-link mint)
whenever the subscription's prior `status` was `"revoked"`, or reject
confirming a payment against an already-revoked subscription and require
a fresh receipt through the normal intake path instead.

---

### IN-01

**File:** `frontend/app.js:1447`

**Description:** The cancel-subscription (`POST .../cancel`) failure
handler shows the same alert text used for the *auto-renew toggle*
failure path: `"Не удалось изменить автопродление. Попробуйте ещё раз."`
("Failed to change auto-renew"). For the cancel action this copy is
misleading — the user tapped "Отменить подписку", not the toggle.

**Failure scenario:** Network error while cancelling → subscriber sees
an error message about "auto-renew" instead of "cancelling the
subscription", which is confusing but not functionally harmful (the
subscription state is simply left unchanged, matching the message's
implied "nothing changed" outcome).

**Suggested fix:** Use a cancel-specific message, e.g.
`"Не удалось отменить подписку. Попробуйте ещё раз."`

---

### IN-02

**File:** `frontend/app.js:1091-1102` (`formatCabinetExpiryDate`)

**Description:** `expires_at` is a UTC ISO-8601 timestamp from the
server. `formatCabinetExpiryDate` builds the displayed calendar date with
`date.getDate()`/`getMonth()`/`getFullYear()`, which use the **browser's
local timezone**, not UTC.

**Failure scenario:** For a subscriber whose device is set to a
negative-UTC-offset timezone, an `expires_at` stored as e.g.
`2026-07-14T02:00:00Z` renders as local time July 13 (for offsets ≤ -3h),
so the cabinet/detail screen shows "до 13.07" instead of the server's
intended "до 14.07" — an off-by-one-day display bug driven by client
timezone, not the actual expiry instant used for all server-side date
math (which is correctly UTC-aware throughout `subscription_service.py`).

**Suggested fix:** Use the UTC getters (`getUTCDate()`/`getUTCMonth()`/
`getUTCFullYear()`) so the displayed day matches the server's stored
instant regardless of the viewer's local timezone.

---

### IN-03

**File:** `README.md:9-13`, `README.md:224-245`

**Description:** The README's opening description still says "This repo
currently implements Phase 1 Plan 01 — the **Walking Skeleton**" and the
"Project layout" tree only lists Phase 1 files (`app/api/blogger.py`,
`app/services/channel_service.py`, etc.) — it doesn't mention
`app/api/subscriber.py`, `app/services/subscription_service.py`,
`app/services/receipt_service.py`, `app/jobs/`, or the cabinet/detail
frontend screens that Phases 2 and 3 added. (The Railway deployment
section further down *does* correctly describe the Plan 03 Cron Job, so
the doc is internally inconsistent, not just outdated.)

**Failure scenario:** Not a runtime bug, but a new contributor reading
only the top of the README (or the layout tree) would get an inaccurate
picture of the current codebase.

**Suggested fix:** Update the intro paragraph and project-layout tree to
reflect the current phase/file set, or remove the phase-specific claim
entirely in favor of a description that doesn't need updating every
phase.
