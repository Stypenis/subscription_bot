# Phase 1: Blogger Onboarding & Subscription Page - Context

**Gathered:** 2026-07-10
**Status:** Ready for planning

<domain>
## Phase Boundary

Blogger self-service onboarding: connect a Telegram channel, set price/about text/payment link, complete a one-time self-employment self-attestation, and get a live subscription page with auto-populated channel name/photo. Covers ONBD-01..05, COMP-01, PRICE-01, PRICE-02.

</domain>

<decisions>
## Implementation Decisions

### Compliance check (COMP-01)
- **D-01:** Self-attestation, not external verification. Blogger types their ИНН and confirms via checkbox that they are self-employed/ИП — no call to an external registry (e.g. ФНС) in MVP.
- **D-02:** The compliance check does NOT block page creation/publishing. The blogger's subscription page (channel name/photo, about text, price) is created and published immediately during onboarding regardless of compliance status.
- **D-03:** The compliance check DOES block payment acceptance. Until the blogger completes the self-attestation step, the page is live and viewable, but the "Оплатить" flow for subscribers is not active for that blogger.

### Channel connection flow (ONBD-01)
- **D-04:** On first bot entry, the bot proactively checks which channels it's already an admin in (via Telegram Bot API) and shows that list first if non-empty.
- **D-05:** If the bot finds no channels where it's already admin, it shows the "add the bot as admin to your channel" instruction instead — no empty list is shown.

### Payment link entry (PRICE-adjacent, feeds Phase 2 PAY-01)
- **D-06:** The blogger's payment link (existing self-employment payment link/QR, per `payments_research.md` §10) is entered during Phase 1 onboarding, in the same flow as channel/price/about — not deferred to Phase 2. Phase 2 (payment/verification) consumes this stored link; it does not collect it.
- **D-07:** No format validation on the payment-link field beyond non-empty — matches `payments_research.md`'s explicit simplicity stance (§10: "не делать инструкции/кнопки под конкретные банки").

### Subscription page URL type (resolved from 01-RESEARCH.md Open Question 1)
- **D-08:** The blogger's subscription page is a Telegram-only deep link (`t.me/<bot>?startapp=<slug>`), opened as a Mini App inside Telegram — not a standalone public webpage reachable from any browser. No static HTML fallback page is built in this phase.

### Compliance/payment-link screen mandatoriness (resolved from 01-UI-SPEC.md discretion call)
- **D-09:** The payment-link + ИНН self-attestation screen (Screen 3.5, inserted by the UI researcher between price and publish since the original prototype predates D-06/COMP-01) is always shown — no "skip this screen" action. However its fields (ИНН, checkbox, payment link) are all optional and do NOT gate the "Опубликовать" CTA — leaving them empty still proceeds to the published-confirmation screen, per D-02/D-03 (publishing is never blocked by compliance status). Incomplete state is surfaced later via a settings-screen banner.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec / scope
- `.planning/PROJECT.md` — project context, constraints, key decisions
- `.planning/REQUIREMENTS.md` — full v1 requirement list, this phase covers ONBD-01..05, COMP-01, PRICE-01, PRICE-02
- `.planning/ROADMAP.md` — phase boundaries and success criteria

### Original Discovery documents (source of truth for product behavior)
- `/Users/tema/Desktop/tz_bot.md` §0 (подключение блогера), §2 (цена подписки), §10 (проверка ИНН/самозанятости) — original flow language this phase implements
- `/Users/tema/Desktop/payments_research.md` §10 (подключение автора к продукту — payment link entry, "общий алгоритм, не инструкция под конкретный банк") — informs how the payment-link field is presented
- `/Users/tema/Desktop/prototype_bot.html` — visual reference for onboarding screens (Шаг 1-4, "Категория 1: Блогер — Подключение")

### Research (technical)
- `.planning/research/STACK.md` — aiogram `initData` validation, FastAPI/Postgres stack
- `.planning/research/ARCHITECTURE.md` — component boundaries, suggested build order (onboarding is step 1)

</canonical_refs>

<code_context>
## Existing Code Insights

Greenfield — no existing code in this repository (prior draft `bot.py`/`db.py` was deleted 2026-07-10 as not matching the final architecture, see PROJECT.md Key Decisions).

### Reusable Assets
- None yet — this is the first phase of a new codebase.

### Established Patterns
- None yet.

### Integration Points
- N/A for this phase — nothing to integrate with yet.

</code_context>

<specifics>
## Specific Ideas

- Compliance gate is UX-only in MVP: page always publishes, only the payment button is gated behind self-attestation completion.
- Channel picker should feel like "one click if already admin", per the prototype's Шаг 1 screen (list with a checkmark for already-connected, "+" row for "add bot as admin").

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 1-Blogger Onboarding & Subscription Page*
*Context gathered: 2026-07-10*
