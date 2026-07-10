# Phase 1: Blogger Onboarding & Subscription Page - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-07-10
**Phase:** 1-Blogger Onboarding & Subscription Page
**Areas discussed:** Compliance check mechanism, Publish/payment gate, Channel connection flow, Payment link timing

---

## Compliance check mechanism (COMP-01)

| Option | Description | Selected |
|--------|-------------|----------|
| Self-attestation | Blogger types INN and confirms via checkbox they're self-employed/ИП — no external verification, fastest for MVP | ✓ |
| Automatic check via ФНС | Query a public self-employment status API — more reliable, but slower to build and needs to confirm such an API exists | |
| Manual check outside the bot | Artem personally verifies each blogger before enabling earning — bot does nothing here, just a flag in the DB | |

**User's choice:** Self-attestation
**Notes:** None.

---

## Publish/payment gate

| Option | Description | Selected |
|--------|-------------|----------|
| Blocks publishing | Without a confirmed compliance checkbox, the page doesn't publish — simpler to reason about, but delays a blogger even seeing their page | |
| Publishes regardless, gate is on payment | Page is a live page right away; the "Оплатить" button/flow is inactive for subscribers until the blogger completes compliance | ✓ |

**User's choice:** Publishes regardless, gate is on payment
**Notes:** User clarified their own reasoning independently: "если у блогера нету самозанятости то он не сможет подключить оплату и получать деньги" — confirms the gate is specifically on earning/payment interaction, not on page existence.

---

## Channel connection flow (ONBD-01)

| Option | Description | Selected |
|--------|-------------|----------|
| List first, then instructions | Bot checks which channels it's already admin in; shows a pick-list if any exist, otherwise shows "add bot as admin" instructions | ✓ |
| Instructions first, no list attempt | Bot always shows "add me as admin" instructions upfront, regardless of whether it's already admin somewhere | |

**User's choice:** List first, then instructions
**Notes:** User confirmed the exact behavior when no admin channel is found: bot explicitly states the bot isn't added yet, then shows the instruction (not a silent/empty list).

---

## Payment link timing

| Option | Description | Selected |
|--------|-------------|----------|
| Phase 1 (onboarding) | Payment link entered in the same onboarding flow as channel/price/about — one pass, everything configured at once | ✓ |
| Phase 2 (payment flow) | Onboarding in Phase 1 stays limited to channel/price/about; payment link added as a separate step when Phase 2 (payment) is built | |

**User's choice:** Phase 1, in onboarding
**Notes:** None.

## Claude's Discretion

None — all four areas were explicitly decided by the user.

## Deferred Ideas

None — discussion stayed within phase scope.
