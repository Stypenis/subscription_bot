# Phase 4: Blogger Operations & Platform Billing - Context

**Gathered:** 2026-07-13
**Status:** Ready for planning

<domain>
## Phase Boundary

A blogger can see how their subscription business is performing (revenue, joins/leaves, expiring-soon) and reach a lightweight support channel for their subscribers, while the platform collects its own monthly commission from each blogger using the exact same trusted payment-link-plus-receipt pipeline already built for subscriber payments. Covers DASH-01..04, SUPP-01..02, BILL-01..02.

</domain>

<decisions>
## Implementation Decisions

### Dashboard period selection (DASH-01..03)
- **D-01:** The dashboard supports both a month switcher (prev/next buttons, defaulting to the current month) AND a custom date-range picker — not just a single fixed period. Revenue, joined/left lists, and expiring-soon list are all scoped to whichever period is currently selected.

### Platform commission billing mechanism (BILL-01, BILL-02)
- **D-02:** Platform commission billing reuses Phase 2's `receipt_service` flow verbatim — same PDF auto-check (recipient/amount/dedup via `pdfplumber`), same screenshot manual-review path. The only difference from the subscriber→blogger flow is the *recipient of the review queue*: for a blogger's commission payment to the platform, the review-queue DM (same inline-button UI already built) goes to the platform admin (Artem) instead of to a blogger. No new verification logic, no new UI — this is a "who reviews" parameter, not a new mechanism.
- **D-03 (resolved, not a gray area):** The RU 115-FZ regular-P2P-transfer risk flagged during Phase 2/3 planning does NOT need a separate mitigation for platform billing. The platform (Artem) is self-employed and issues/receives a receipt for every blogger's commission payment — structurally identical to the blogger↔subscriber pattern already accepted as sufficiently documented for MVP. This retires the STATE.md blocker "Phase 4 planning: RU 115-FZ banking-pattern risk applies to the platform's own monthly commission collection" — same protection already in place, no new decision required.

### Subscriber↔blogger support relay (SUPP-01, SUPP-02)
- **D-04:** Support is a one-way relay, not an in-app chat inbox. Subscriber writes ONE message describing their whole problem in the Mini App's "Поддержка" screen. The bot forwards it to the blogger's own chat with the bot (never revealing the subscriber's direct contact). The blogger replies using Telegram's native reply-to-message on that forwarded message; the bot detects the reply via `message.reply_to_message`, matches it back to the original subscriber via a stored mapping, and relays the reply text to the subscriber as a normal bot chat message ("Ответ от блогера {name}: ...") — no Mini App screen needed to receive the reply, consistent with how renewal/grace notifications are already delivered as chat messages, not Mini App screens.
- **D-05:** Rate limit is 1 new subscriber-initiated support message per 10 minutes. Exceeding it: the bot replies directly to the subscriber ("подождите N минут") and does NOT forward to the blogger. The limit applies only to new subscriber-initiated messages — it never blocks or delays the blogger's replies.

### Claude's Discretion
- Exact wording of the "Ответ от блогера" relay message and the rate-limit wait message — follow the existing bot-message copy conventions from `02-UI-SPEC.md`/`03-UI-SPEC.md` (direct, no filler).
- Whether the reply-mapping table is a new DB table or reuses an existing message-tracking mechanism — implementation detail for planning/research.
- Exact dashboard chart/number layout — no specific mockup was requested; follow the existing vanilla HTML/CSS/JS Mini App conventions from Phases 1-3.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec / scope
- `.planning/PROJECT.md` — project context, constraints (commission must be a configurable parameter, never hardcoded), key decisions
- `.planning/REQUIREMENTS.md` — full v1 requirement list; this phase covers DASH-01..04, SUPP-01..02, BILL-01..02
- `.planning/ROADMAP.md` — Phase 4 boundary and success criteria

### Prior phase context (carried forward, direct precedent for this phase)
- `.planning/phases/02-subscriber-payment-access/02-CONTEXT.md` and `02-SUMMARY.md` files — the `receipt_service.submit_receipt` PDF/screenshot auto-check + manual-review-queue flow that D-02 reuses verbatim for platform billing
- `.planning/phases/03-subscription-lifecycle-cabinet/03-SUMMARY.md` files — `sweep_renewals.py` combined daily Cron Job pattern (likely precedent for a monthly billing sweep, BILL-02)
- `app/services/receipt_service.py` — direct code precedent for D-02's reused verification/review logic
- `app/jobs/sweep_renewals.py` — direct code precedent for a monthly platform-billing Cron Job (BILL-02)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app/services/receipt_service.py::submit_receipt()` (and its PDF/screenshot check helpers) — D-02 reuses this as-is; only the review-queue recipient changes.
- `app/jobs/sweep_renewals.py` — structural precedent for a new monthly billing sweep job (query confirmed subscribers per blogger for the period, generate/send platform invoice).
- Bot-message notification pattern established in Phase 3 (chat messages, not Mini App screens) — D-04's support-reply relay follows the same pattern.

### Established Patterns
- Server-driven screen routing (`GET .../state` returns a `screen` field, client never decides) — the dashboard and support screens should follow this same pattern.
- Review-queue inline-button DM pattern (Phase 2) — reused verbatim by D-02, just re-targeted to the platform admin's chat.

### Integration Points
- Dashboard queries will read from the same `Payment`/`Subscription` tables Phases 2-3 already populate — no new core tables expected beyond whatever tracks the platform's own monthly invoices to bloggers (BILL-02) and the support-message reply-mapping (D-04).

</code_context>

<specifics>
## Specific Ideas

No specific UI mockups or exact copy were requested this discussion — decisions above are the concrete constraints; visual/interaction detail is deferred to `/gsd-ui-phase 4`.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope.

</deferred>

---

*Phase: 4-Blogger Operations & Platform Billing*
*Context gathered: 2026-07-13*
