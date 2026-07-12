# Phase 3: Subscription Lifecycle & Cabinet - Context

**Gathered:** 2026-07-12
**Status:** Ready for planning

<domain>
## Phase Boundary

Subscriber-facing subscription lifecycle: a cross-blogger "Мои подписки" cabinet, renewal reminders (3-day, day-of), self-service renew/cancel/re-enable-autorenew, and automated grace-period revocation when a renewal doesn't complete in time. Covers RENEW-01..03, CAB-01..05.

</domain>

<decisions>
## Implementation Decisions

### Renewal mechanism reality-check (RENEW-02, carried forward from Phase 1/2 payment model)
- **D-01:** "Автопродление" does NOT mean automatic charging — there is no stored payment method in this MVP's payment model (blogger's own payment link + manual receipt, no provider). "Auto-renew ON" means the system proactively prompts the subscriber to pay again and submit a new receipt the day before expiry (reusing the existing Phase 2 receipt-intake flow). "Auto-renew OFF" means the subscriber is only informed 3 days out that the subscription is ending and must manually trigger renewal from the cabinet. Neither case ever silently charges anything. This corrects `tz_bot.md` §4's original "списание" (charge) language, which assumed the superseded card-in-app payment model (see PROJECT.md Key Decisions).

### Grace period duration (RENEW-03)
- **D-02:** Grace period is a fixed **24 hours**, not the ROADMAP's "24-48h" range. Matches Phase 2's PAY-06 resubmission-window precedent (same 24h pattern already built and tested) — one consistent duration across the product rather than two different windows for a similar "give the user one more chance" mechanic.

### Access during grace period (RENEW-03)
- **D-03:** Channel access is NOT paused when a renewal fails to complete — it continues uninterrupted through the full 24h grace window, exactly like Phase 2's PAY-06 rejected-payment behavior (access is not pulled immediately; the sweep job revokes only after the window lapses with no valid resubmission). Revocation only happens if the grace period fully expires with no successful renewal receipt.

### Cabinet scope (CAB-01, revised during discussion)
- **D-04:** The "Мои подписки" cabinet is **cross-blogger**, not scoped to a single blogger's `startapp` slug. It lists every active/lapsing/rejected subscription the subscriber has across all bloggers on the shared bot (querying `Subscription` by `subscriber_id` alone, not filtered by `blogger_id`) — avoids requiring the subscriber to re-find/re-open each individual blogger's link to check status. Per-subscription actions (renew/cancel/toggle auto-renew) still act on one blogger's subscription at a time, opened from within this list.

### Entry routing for non-blogger subscribers (new, follows from D-04)
- **D-05:** Opening the Mini App via the bot's Menu Button (no `start_param`) currently always resolves to the blogger flow (channel picker or Settings, per the Phase-1-quick-task fix). This phase extends that entry check: if the opening Telegram user is NOT a blogger (no row in `Blogger`) but HAS at least one `Subscription` row, route to "Мои подписки" instead of the blogger onboarding/channel-picker flow. If they are neither a blogger nor have any subscription, show a "У вас пока нет подписок" empty state explaining subscriptions are reached via a blogger's shared link (CAB-05). If the user IS a blogger (has a `Blogger` row), the existing blogger-flow routing takes priority unchanged — this phase does not need to resolve the blogger-who-is-also-a-subscriber case beyond "blogger flow wins," since that's already the shipped Phase 1 behavior and no user has raised it as a problem.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec / scope
- `.planning/PROJECT.md` — project context, constraints, key decisions (see the documented `tz_bot.md`-vs-`payments_research.md` payment-model divergence resolution, directly relevant to D-01)
- `.planning/REQUIREMENTS.md` — full v1 requirement list; this phase covers RENEW-01..03, CAB-01..05
- `.planning/ROADMAP.md` — phase boundaries and success criteria (note: success criterion 5's "24-48h" is narrowed to 24h by D-02)

### Original Discovery documents (source of truth for product behavior)
- `/Users/tema/Desktop/tz_bot.md` §4 (автопродление — read alongside D-01's correction of its "списание" language), §6 (личный кабинет: статус подписки), §7 (продление из кабинета), §8 (отмена подписки)

### Prior phase context (carried forward)
- `.planning/phases/02-subscriber-payment-access/02-CONTEXT.md` — D-01 (manual review via bot inline buttons), receipt-intake flow this phase's renewal reuses
- `.planning/phases/01-blogger-onboarding-subscription-page/01-CONTEXT.md` — D-08 (Telegram-only deep-link subscription pages)
- `app/services/subscription_service.py` — `sweep_expired_resubmissions()` (Phase 2's PAY-06 sweep) is the direct pattern precedent for this phase's grace-period revocation sweep; per D-02/D-03 the new renewal-grace sweep should mirror its structure (query lapsed rows, check no later valid activity, revoke + notify) rather than inventing a new one
- `frontend/app.js` — `initApp()`'s entry-routing branch (already extended once by the `260712-jjp` quick task to check blogger settings) is the exact function D-05 extends further

### Research (technical)
- `.planning/research/STACK.md` — APScheduler (dev) vs Railway Cron Job (prod) for the daily renewal/grace check, same pattern as Phase 2's resubmission sweep

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app/db/models.py::Subscription` — already has `subscriber_id`, `blogger_id`, `status`, `price_paid`; this phase adds expiry-date and auto-renew-flag columns rather than creating a parallel table.
- `app/services/subscription_service.py::sweep_expired_resubmissions()` — direct structural precedent for the new grace-period revocation sweep (D-02/D-03): same "query lapsed rows -> check no later valid activity -> revoke via channel_access + notify" shape.
- `app/jobs/sweep_resubmissions.py` — Railway Cron Job entry-point pattern to replicate for the daily renewal-reminder + grace-sweep job(s).
- Phase 2's receipt-intake flow (`receipt_service.submit_receipt`, review-queue DM) is reused as-is for renewal payments — a renewal receipt is not a new code path, just a new Payment tied to an existing Subscription.
- `frontend/app.js::initApp()` — entry-routing branch to extend per D-05.

### Established Patterns
- 24h fixed-window + sweep-job revocation (Pattern from PAY-06) — now reused for grace period per D-02/D-03.
- Server-driven screen routing (`GET /api/subscriber/state` returning a `screen` field the client blindly renders) — the cabinet list and per-subscription detail screens should follow the same client-never-decides pattern established in Phase 2.

### Integration Points
- Daily cron job count: Phase 2 already has one Railway Cron Job (resubmission sweep). This phase likely needs its own daily job(s) for reminders + grace-sweep — decide during planning whether to combine into one daily job or keep separate, not a user-facing gray area.

</code_context>

<specifics>
## Specific Ideas

- Cabinet list item per blogger: status badge (Активна / Истекает / Грейс-период / Отменена), expiry date, auto-renew toggle — mirrors the badge/variant pattern already built for the subscriber status screen in Phase 2 (`STATUS_VARIANTS` in app.js).

</specifics>

<deferred>
## Deferred Ideas

- Resolving "blogger who is also a subscriber elsewhere" entry-routing precedence beyond "blogger flow wins" — not raised as a real problem, deferred until it actually comes up.

</deferred>

---

*Phase: 3-Subscription Lifecycle & Cabinet*
*Context gathered: 2026-07-12*
