# Phase 4: Blogger Operations & Platform Billing - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-13
**Phase:** 4-Blogger Operations & Platform Billing
**Areas discussed:** Dashboard period, Platform billing review mechanism, RU 115-FZ risk re-check, Subscriber↔blogger support relay + rate limit

---

## Dashboard period selection

| Option | Description | Selected |
|--------|-------------|----------|
| Fixed current month | Single fixed period, no navigation | |
| Custom date range only | Free-form start/end date picker | |
| Month switcher + custom range | Prev/next month buttons (default: current month) AND a custom date-range option | ✓ |

**User's choice:** Both — "можно менять месяца ... можно ставить определенные даты" (able to switch months, and able to set specific dates).
**Notes:** Revenue, joined/left, and expiring-soon lists all scope to whichever period is currently selected.

---

## Platform billing review mechanism (BILL-02) + RU 115-FZ risk

| Option | Description | Selected |
|--------|-------------|----------|
| New review mechanism for platform invoices | Build a separate admin review UI/flow | |
| Reuse Phase 2 receipt_service verbatim, re-target recipient | Same PDF auto-check + screenshot manual-review-queue, just change who the review DM goes to (platform admin instead of blogger) | ✓ |

**User's choice:** Reuse the existing flow — "мы же решили данный вопрос со скриптом бота, он смотрит pdf чека и автоматически отправляет решение, а со скриншотами он передает вроде как атору и он уже сверяет."
**Notes:** Claude initially raised RU 115-FZ as a separate unresolved risk for platform billing (per a STATE.md blocker note from Phase 2/3 planning). User pushed back, correctly pointing out the platform (self-employed, issuing receipts per transfer) is structurally identical to the already-accepted blogger↔subscriber pattern. Claude agreed on reflection and retired the blocker — no separate 115-FZ mitigation decision needed for this phase.

---

## Subscriber↔blogger support relay + rate limit

| Option | Description | Selected |
|--------|-------------|----------|
| In-app two-way chat inbox | New Mini App screen with a full message thread | |
| One-way relay + Telegram-native reply | Bot forwards subscriber's single message to blogger's chat with the bot; blogger replies via Telegram's native reply-to-message; bot relays the reply text back to the subscriber as a normal chat message | ✓ |

**User's choice:** One-way relay via Telegram reply, proposed by Claude and accepted ("да").
**Notes:** User was initially unsure this requirement (SUPP-01/02) existed at all and asked Claude to recommend an approach ("как сам думаешь"). Rate limit set to 1 new subscriber-initiated message per 10 minutes (user's number, after an initial unclear 5-minute proposal was rejected as unclear rather than as wrong). Limit applies only to new subscriber-initiated messages, never to the blogger's replies. Subscriber must describe the whole problem in one message (user's explicit requirement) rather than a back-and-forth thread.

---

## Claude's Discretion

- Exact wording of the "Ответ от блогера" relay message and the rate-limit wait message — follow existing bot-message copy conventions (direct, no filler).
- Whether the reply-mapping mechanism is a new DB table or reuses existing message tracking — implementation detail for planning/research.
- Exact dashboard layout/visual design — no mockup requested, deferred to `/gsd-ui-phase 4`.

## Deferred Ideas

None — discussion stayed within phase scope.
