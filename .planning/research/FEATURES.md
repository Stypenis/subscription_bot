# Feature Research

**Domain:** Telegram-native paid subscription / membership bot for content creators (RU market: Tribute, Toolsy, PaidSub category)
**Researched:** 2026-07-10
**Confidence:** HIGH (table stakes, anti-features) / MEDIUM (a few edge-case gaps flagged below)

## Method Note

This research **validates** MVP scope already decided in `PROJECT.md`, which itself rests on Discovery-phase work already done by the project owner: hands-on competitor walkthroughs of Tribute, Toolsy, and PaidSub (`~/Desktop/feature_table_subscription_bot.md`, RICE-scored) and a dedicated payment-model investigation (`~/Desktop/payments_research.md`). Those are first-party curated sources — treated as HIGH confidence. This pass cross-checks that scope against public market material (Tribute's own docs/wiki, and several Western Telegram-subscription-bot SaaS product pages) to confirm nothing table-stakes is missing and that the deferred list is sound. Cross-checks are MEDIUM confidence (marketing copy, not verified hands-on) but consistent across sources, so no contradictions were found.

## Feature Landscape

### Table Stakes (Users Expect These)

Confirmed present in ≥2 of 3 direct competitors (Tribute/Toolsy/PaidSub) per hands-on walkthrough, and matches public descriptions of the category. **All of these are already in PROJECT.md Active requirements** — this table exists to confirm coverage, not add scope.

| Feature | Why Expected | Complexity | Notes |
|---------|--------------|------------|-------|
| Offer acceptance gate before any other screen | Standard first-run legal gate; Toolsy and PaidSub both have it | LOW | Already scoped. Accept-once, never re-ask (per tz_bot.md). |
| Blogger sets and later changes subscription price | All 3 competitors support this | LOW | Already scoped. Price change must not retroactively affect already-paid periods — this rule is explicit in PROJECT.md, correctly so. |
| Self-service blogger onboarding (channel connect, no manual BotFather) | Tribute's core differentiator vs Toolsy/PaidSub which require manual per-creator bot setup; validated independently via Tribute's own docs (bot added as channel admin, generates invite links) | HIGH | Already scoped. This is simultaneously table-stakes *within the "shared bot" category* and a differentiator *vs the manual-setup competitors* — see Differentiators below. |
| Auto-renewal with pre-expiry notice | All 3 competitors have some form; public SaaS competitors (Metricgram, BotSubscription) list "smart reminders before expiration" as standard | MEDIUM | Already scoped (3-day notice + grace period 24-48h). |
| Automatic access grant on confirmed payment | Standard across category — Tribute auto-adds to channel and confirms to both parties | MEDIUM | Already scoped (one-time invite link). |
| Automatic access revoke on non-renewal/failed payment | Confirmed standard — "bot automatically removes subscribers if not renewed" (Tribute); "removes them instantly" on failure (SaaS competitors) | MEDIUM | Already scoped, with grace period. |
| Subscriber self-service status view (status, expiry, auto-renew toggle) | Toolsy and PaidSub both have this; table stakes for any subscription product | LOW | Already scoped. |
| Subscriber self-cancel | **Gap in all 3 direct competitors** (marked "Нет" for all three in feature_table_subscription_bot.md) but still correctly kept in MVP — self-cancel without contacting support is baseline expectation for *any* paid subscription in 2026, competitors' absence of it is a competitor weakness, not evidence it's optional | LOW | Already scoped. This is a case where "what competitors do" and "what users expect" diverge — correct call to build it anyway. |
| Blogger revenue/subscriber dashboard | Present in some form across all 3; public SaaS competitors treat MRR/churn/subscriber-list as baseline, not premium | LOW–MEDIUM | Already scoped, and correctly prioritized highest (RICE 270) in Discovery — matches market emphasis on analytics as retention driver for the *blogger* side of the two-sided product. |
| Support contact path from subscriber to creator | Toolsy and PaidSub both have it | LOW | Already scoped (forward to blogger, rate-limited). |
| Payment verification before granting access | Universal — every competitor confirms payment before or immediately alongside access grant | MEDIUM–HIGH | Already scoped, adapted to the receipt-based MVP model instead of provider webhooks. |

**Verdict: no table-stakes feature is missing from the Active requirements list.** Two adjacent gaps worth flagging for requirements/roadmap discussion (see Gaps below) — neither is a competitor-confirmed table-stakes feature, but both are structurally implied by the scoped design and will surface as soon as building starts.

### Differentiators (Competitive Advantage)

| Feature | Value Proposition | Complexity | Notes |
|---------|-------------------|------------|-------|
| Single shared bot, self-service onboarding without BotFather | This is Tribute's own core differentiator vs Toolsy/PaidSub (both require the creator to manually stand up their own bot/provider account). Matching it puts the product at parity with the category leader, not just "MVP enough" | HIGH | Already scoped — correctly identified as high-value in the original feature table ("Высокая" value). This is the single feature most worth protecting from scope-cutting under time pressure. |
| Payment via blogger's own existing payment link + receipt, no provider integration | No direct competitor does this — Tribute is itself the merchant-of-record (KYC + payout batching), Toolsy/PaidSub delegate to Prodamus/Payler. This model is unique in the competitive set researched | MEDIUM (bot logic) but genuinely novel — no reference implementation to copy | This is the product's actual bet: near-zero setup friction for the blogger (no KYC with a third party, no waiting for provider approval) at the cost of manual-review overhead. Correctly framed in `payments_research.md` as deliberate and reversible (Phase 2 provider integration stays on the roadmap). |
| Immediate provisional access + parallel manual review queue (not "wait for manual approval") | Toolsy is marked "Нет, вручную" (fully manual, no immediate access) in the competitor table. Granting access immediately on the automatic checks passing, then reconciling manually in parallel, is faster for the honest subscriber than any of the 3 competitors' flows | MEDIUM | Real UX advantage over at least one direct competitor. Depends on the automatic receipt-checks (recipient/amount/reuse) actually working reliably — if those checks are weak, this differentiator becomes a fraud vector instead of an advantage (see Pitfalls). |
| Blogger revenue dashboard computed from actual confirmed payments (not subscriber-count × price) | Correctly called out in tz_bot.md as deliberately more accurate than the naive calculation, because price can change mid-flight | LOW–MEDIUM | Minor but real trust-builder for the blogger side — avoids a dashboard number that visibly doesn't reconcile with their bank. |

### Anti-Features (Commonly Requested, Often Problematic)

| Feature | Why Requested | Why Problematic (at this stage) | Alternative |
|---------|---------------|------------------|-------------|
| Bot custody of funds / bot-as-payment-intermediary | Feels "more automated," matches naive mental model of "the bot handles payment" | Requires a payment-aggregator license under RF law; explicitly called out as illegal without one in PROJECT.md Constraints | Money flows blogger's own already-legal payment link → blogger directly; bot only verifies and gates access (current design, correct) |
| Multiple tariffs/pricing tiers per blogger | Every competitor eventually has this; feels like an obvious "of course we need this" | Multiplies the payment-verification and dashboard logic (which tier was paid?) before the single-tariff flow is even proven; Discovery already fixed this as one-tariff-only | Ship one fixed tariff first; revisit once manual-review volume and payment model are validated |
| Card-in-Mini-App payment (ЮKassa) per the earlier prototype/ТЗ | It's what all 3 competitors visibly do, and it's what the original `tz_bot.md`/`prototype_bot.html` (3 July) described | Explicitly superseded by the later `payments_research.md` (9 July) decision; reintroducing it mid-build would reopen the "who's the merchant of record" legal question this MVP is designed to avoid | Ship the receipt-based model now; revisit provider integration (Robokassa split-payments is the researched candidate) as an explicit Phase 2, once volume makes manual review the bottleneck |
| Auto-detecting receipt authenticity beyond the 3 defined checks (e.g. OCR-parsing screenshot amounts, verifying bank logos) | Feels like it would "close the fraud gap" further | High effort for diminishing returns — screenshots are inherently spoofable, and the manual-review step is the actual fraud backstop, not the automatic pre-check. Building elaborate OCR/anti-forgery logic here is solving a problem the manual review already solves | Keep automatic checks narrow (recipient, amount, reuse) exactly as scoped; treat manual blogger review as the real gate, automatic checks only as an access-latency shortcut for the honest majority |
| Bot-side manual ban/unban command for a specific subscriber | Not requested yet, but structurally implied — tz_bot.md's own corner case text ("если блогер вручную забанил пользователя, оплата не должна автоматически возвращать доступ") assumes this control exists | Not itself problematic to build — flagged here because it is *referenced* as if already in scope but is **not** in the PROJECT.md Active requirements list. Risk is it gets silently skipped, then discovered missing when a blogger needs to kick an abusive paying subscriber or reverse a refund given outside the bot | See Gaps below — recommend adding explicitly to Active requirements before roadmap freezes, it is small (LOW complexity) and closes an already-acknowledged corner case |

## Feature Dependencies

```
Offer acceptance (gate)
    └──requires-nothing, but blocks──> everything else in subscriber Mini App

Blogger self-onboarding (channel connect + price + "about")
    └──requires──> INN/self-employment check (one-time, before blogger can accept payments)
                       └──requires──> Blogger provides own payment link
                                          └──enables──> Subscriber payment flow (link + receipt upload)

Subscriber payment flow (link + receipt upload)
    └──requires──> Automatic receipt verification (recipient/amount/reuse)
                       └──feeds──> Immediate provisional access grant
                       └──feeds──> Manual review queue (blogger accept/reject)
                                       └──on-reject──> 24h re-send window ──> access revoke if unresolved

Automatic access grant/revoke
    └──requires──> Subscription state machine (active/expiring/grace/revoked)
                       └──feeds──> Subscriber dashboard (status, expiry, auto-renew)
                       └──feeds──> Blogger revenue/churn dashboard
                       └──feeds──> Auto-renewal notice (T-3 days) + re-charge attempt

Platform commission billing (blogger → platform)
    └──reuses same mechanism as──> Subscriber payment flow
        (platform's own payment link + receipt upload + auto+manual verification,
         applied one level up: blogger pays platform monthly, not subscriber pays blogger)

Support message forwarding
    └──independent, no dependencies on the above
```

### Dependency Notes

- **Blogger self-onboarding requires INN/self-employment check before accepting real payments:** the check is a one-time legal gate, not a UX nicety — it should block the "publish subscription page" step, not just be a soft reminder, given the 115-FZ risk explicitly named in PROJECT.md Constraints.
- **The payment-verification pipeline (receipt upload → auto-check → manual queue → immediate-access-then-reconcile) is architecturally the same mechanism used twice:** once for subscriber→blogger payments, and once for blogger→platform commission billing (Section 9 of `payments_research.md` is explicit that platform billing "reuses the same pattern one level up"). **Recommend building this as one reusable pipeline, not two separate implementations** — this is a concrete implication for phase/component design in the roadmap, not just a feature note.
- **Auto-renewal depends on the same receipt-verification pipeline, not a separate "recurring billing" system** — because there's no payment provider doing automatic recurring charges in this MVP, "auto-renewal" actually means "automated reminder + re-run of the same manual-ish verification flow each period." This is a meaningfully different (and more manual-review-heavy) shape than "auto-renewal" implies in competitor products that use real payment providers — worth calling out explicitly in requirements so it isn't assumed to be a Stripe-style silent recurring charge.
- **Immediate access grant conflicts with fraud-tightness** if automatic checks are too loose: granting access before manual confirmation is a deliberate trade (speed for the honest majority) that only works if the automatic checks (recipient/amount/duplicate-receipt) are reliable enough that the 24h-then-revoke window is rarely hit. If false-negative rate on the automatic checks is high, this becomes a "free trial via fraud" anti-pattern instead of the intended fast-path.

## MVP Definition

### Launch With (v1) — matches PROJECT.md Active requirements exactly

- [ ] Offer acceptance gate — required before any other Mini App screen
- [ ] Blogger self-onboarding (channel connect, no BotFather, set "about" + price, get unique subscription page)
- [ ] Blogger price change (non-retroactive)
- [ ] Payment via blogger's existing payment link, no provider integration
- [ ] Receipt/screenshot upload with automatic checks (recipient, amount, reuse)
- [ ] Immediate provisional access grant when automatic checks pass, parallel manual review queue
- [ ] Manual review (blogger accept/reject against own bank)
- [ ] 24h re-send window on rejection, then access revoke
- [ ] Auto-renewal: T-3-day notice, charge/re-receipt attempt, 24-48h grace period
- [ ] Automatic access grant/revoke tied to payment/subscription state
- [ ] Subscriber dashboard (status, expiry, auto-renew toggle)
- [ ] Self-renew and self-cancel from subscriber dashboard
- [ ] Blogger revenue/churn dashboard (RICE-highest priority — build early, not last)
- [ ] One-time INN/self-employment check, gating payment acceptance
- [ ] Support message forwarding, rate-limited
- [ ] Configurable platform commission, applied via the same payment-link+receipt mechanism as subscriber payments

### Add After Validation (v1.x) — recommend adding to Active requirements now, small scope

- [ ] **Blogger manual ban/kick of a specific subscriber, independent of payment state** — flagged above as a gap: referenced as an assumed corner case in tz_bot.md ("payment shouldn't auto-restore access if blogger manually banned someone") but not present as its own requirement. LOW complexity, closes an acknowledged corner case, recommend pulling into MVP scope rather than deferring, since the corner-case text already presumes it exists.

### Future Consideration (v2+) — confirmed correctly deferred, validated against competitor set

- [ ] Trial periods — present in Toolsy/PaidSub, absent in Tribute (the closest structural analog to this product); LOW complexity but deliberately cut to avoid subsidizing manual-review load with free/unverified access during MVP
- [ ] Promo codes — only Tribute has it among the 3; MEDIUM value, correctly deferred
- [ ] Broadcasts to subscribers — partial in Tribute/Toolsy, absent in PaidSub; genuinely useful retention tool, good v1.x candidate once core loop is proven, correctly not MVP
- [ ] Gift subscriptions — only Toolsy has it, LOW value confirmed, correctly deferred
- [ ] Referral program — all 3 have it but HIGH complexity, correctly deferred
- [ ] Donations / goals / info-products / physical goods / link-in-bio — different product surface entirely (Tribute treats these as separate feature lines from subscriptions), correctly out of scope as "chужая задача"
- [ ] Other payment methods (crypto, multi-acquiring, Telegram Stars) — LOW value for the RU fitness-blogger audience, HIGH complexity, correctly deferred; also orthogonal to the receipt-based MVP model
- [ ] Public API / webhooks / multi-platform — no external integrators yet, correctly deferred
- [ ] Blogger catalog / verification / content protection — no demand-side discovery need at this stage, correctly deferred
- [ ] Multiple tariffs/periods per blogger — correctly fixed at one tariff for MVP; every competitor eventually has tiers, but adding this before the single-tariff loop is proven multiplies verification/dashboard complexity for no validated benefit yet
- [ ] Payment provider integration (Robokassa split-payments, per `payments_research.md` Part 2 recommendation) — correctly deferred as an explicit "Phase 2," triggered by manual-review volume becoming the bottleneck, not by launch itself

## Feature Prioritization Matrix

| Feature | User Value | Implementation Cost | Priority |
|---------|------------|---------------------|----------|
| Blogger self-onboarding without BotFather | HIGH | HIGH | P1 |
| Receipt-based payment + auto/manual verification | HIGH | HIGH | P1 |
| Automatic access grant/revoke | HIGH | MEDIUM | P1 |
| Blogger revenue/churn dashboard | HIGH | LOW-MEDIUM | P1 |
| Auto-renewal + T-3 notice + grace period | HIGH | MEDIUM | P1 |
| Subscriber dashboard (status/renew/cancel) | HIGH | LOW | P1 |
| INN/self-employment one-time check | HIGH (legal gate) | MEDIUM | P1 |
| Platform commission billing (reused pipeline) | HIGH (monetization) | LOW (if pipeline reused) | P1 |
| Support forwarding | MEDIUM | LOW | P1 |
| Blogger manual ban/kick | MEDIUM | LOW | P1 (recommend pulling in, see Gaps) |
| Broadcasts to subscribers | MEDIUM-HIGH | MEDIUM | P2 |
| Promo codes | MEDIUM | LOW | P2 |
| Trial periods | MEDIUM | LOW | P2 |
| Multiple tariffs | MEDIUM | MEDIUM | P2 |
| Referral program | MEDIUM | HIGH | P3 |
| Gift subscriptions | LOW | MEDIUM | P3 |
| Payment provider integration (Phase 2) | HIGH (long-run) | HIGH | P3 (trigger-based, not calendar-based) |
| Public API/webhooks | LOW | HIGH | P3 |
| Blogger catalog | LOW | MEDIUM-HIGH | P3 |
| Other payment methods (crypto/Stars) | LOW | HIGH | P3 |

**Priority key:**
- P1: Must have for launch (= PROJECT.md Active requirements, plus the one recommended addition)
- P2: Should have, add once core loop is validated
- P3: Nice to have / explicitly trigger-gated (e.g. provider integration triggered by manual-review volume, not by a date)

## Competitor Feature Analysis

Source: hands-on walkthroughs already completed in Discovery (`~/Desktop/feature_table_subscription_bot.md`), cross-checked against public Tribute documentation. Toolsy/PaidSub public docs were not independently re-verified in this pass (original walkthrough remains the source of truth); Tribute's public wiki/marketing pages corroborate the walkthrough findings without contradiction.

| Feature | Tribute | Toolsy | PaidSub | Our Approach |
|---------|---------|--------|---------|--------------|
| Shared bot, no per-creator BotFather | Yes (own model) | No, manual | No, manual | Yes — matches Tribute, ahead of Toolsy/PaidSub |
| Payment model | Platform is merchant-of-record, KYC + batched payouts | Delegates to Prodamus (creator's own provider account) | Delegates to Payler | Neither — blogger's own existing payment link + receipt, no provider relationship at all; most novel approach in the set |
| Immediate access on payment | Partial (webhook-confirmed) | No, manual | Partial | Immediate on automatic-check pass, ahead of Toolsy specifically |
| Self-cancel | No | No | No | Yes — genuine gap-fill vs all 3 |
| Revenue dashboard | Yes, detailed stats "coming soon" per own docs | Partial | Partial | Yes, computed from actual confirmed payments, not naive multiplication |
| Trial period | No | Yes | Yes | No (MVP), correctly matches Tribute not Toolsy/PaidSub |
| Commission model | 10% flat, merchant-of-record | 0% (Prodamus takes separate cut) | 10-12% | Configurable fixed fee per confirmed subscriber/month, not a %, and not hardcoded — distinct from all 3 |

## Sources

- `~/Desktop/feature_table_subscription_bot.md` — hands-on Discovery-phase competitor walkthrough (Tribute/Toolsy/PaidSub), RICE-scored, HIGH confidence (first-party, curated)
- `~/Desktop/payments_research.md` — Discovery-phase payment-model research, RU regulatory context (115-FZ), provider comparison, HIGH confidence
- `~/Desktop/tz_bot.md` — Discovery-phase TZ with flows and corner cases per feature, HIGH confidence
- [Tribute — Telegram Monetization Platform for Creators](https://tribute.top/) — MEDIUM confidence (marketing copy, corroborating not contradicting the walkthrough)
- [Subscriptions | Tribute wiki](https://wiki.tribute.tg/for-content-creators/subscriptions) — MEDIUM confidence
- [Telegram membership bot for paid subscriptions — Tribute blog](https://tribute.top/blog/telegram-membership-bot-for-paid-subscriptions) — MEDIUM confidence
- [Metricgram — Telegram Membership Bot](https://metricgram.com/telegram-membership-bot) — MEDIUM confidence (Western SaaS competitor, used to validate general category table-stakes, not RU-specific)
- [BotSubscription — Telegram & Discord Subscription Bot](https://botsubscription.com/) — MEDIUM confidence, same purpose

---
*Feature research for: Telegram-native paid subscription/membership bot for content creators (RU market)*
*Researched: 2026-07-10*
