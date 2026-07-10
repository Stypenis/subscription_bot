# Project Research Summary

**Project:** subscription_bot — shared Telegram subscription/paywall bot + Mini App for content creators (RU/RF market)
**Domain:** Telegram-native paid subscription platform, MVP payment via blogger's own existing payment link + manual receipt verification (no payment-provider integration)
**Researched:** 2026-07-10
**Confidence:** MEDIUM-HIGH overall — library versions and Telegram Bot API mechanics are HIGH confidence (official sources); architectural integration patterns, fraud reasoning, and RU legal risk are MEDIUM (converging community/domain sources, no single authoritative reference for this exact combination)

## Executive Summary

This is a two-sided Telegram subscription SaaS: one shared bot + Mini App serving many independent bloggers, each with their own channel, price, and subscriber base. The closest market analog is Tribute (self-service onboarding, no per-creator bot setup), but this product's core bet is structurally novel: instead of integrating a payment provider (illegal without a payment-aggregator license per RF law), money flows directly from subscriber to blogger's own existing "Самозанятость" payment link, and the bot verifies payment via uploaded receipts (PDF from "Мой Налог", or screenshots) rather than provider webhooks. Research confirms the MVP scope in PROJECT.md already matches or exceeds table-stakes features in the competitive set (Tribute/Toolsy/PaidSub), with two genuine differentiators worth protecting: shared-bot self-service onboarding, and immediate provisional access before manual review completes.

The recommended technical approach is a single Python process on Railway: `aiogram` 3.x for the bot (chosen specifically because it ships built-in Telegram Mini App `initData` validation), `FastAPI` for the Mini App backend API in the same event loop, `PostgreSQL` (not SQLite — this is genuinely multi-tenant with concurrent writers) via async SQLAlchemy 2.0, and `pdfplumber`/`hashlib` for receipt verification. A shared service layer must be the only writer to the database, called identically by bot handlers, API routes, and the daily scheduler — this is the single most important architectural discipline, since three independent entry points (bot, Mini App, cron) all need to grant/revoke channel access identically.

The primary risks are not infrastructure but trust and fraud: the receipt-based payment model has no real backstop against a subscriber submitting a forged screenshot, and the "grant access immediately, review later" UX is a deliberate trade that only holds if manual review actually happens promptly — this should be designed as a first-class provisional-access UX pattern, not a bug. Telegram's `banChatMember`/`unbanChatMember`/invite-link semantics are also a well-documented footgun (unban does not restore membership; unrevoked invite links become permanent backdoors) that must be handled correctly from the first access-granting phase. RU 115-FZ banking-pattern risk applies to both bloggers and the platform's own commission-collection flow and should be flagged as a standing concern, not a one-time solved item.

## Key Findings

### Recommended Stack

Core stack: Python 3.12, `aiogram` 3.29.1 (async bot framework with built-in Mini App `initData` validation — the deciding factor over python-telegram-bot), `FastAPI` 0.139.0 + `Uvicorn` (Mini App backend, same async runtime and same process as the bot), `PostgreSQL` 16+ via `SQLAlchemy` 2.0.51 (async) + `asyncpg` + `Alembic` migrations — Postgres specifically because this is multi-tenant with concurrent writers (webhook/polling handler, daily scheduler, blogger review actions), unlike the SQLite-based mood-bot precedent. Receipt verification uses `pdfplumber` for "Мой Налог" PDF text extraction and stdlib `hashlib.sha256` for exact screenshot-reuse detection. Scheduling uses `APScheduler` in-process for MVP (Railway Cron Job as the documented production upgrade if ever running multiple replicas). No message broker (Celery/Redis) — explicitly overkill for one daily job on one database.

**Core technologies:**
- `aiogram` 3.29.1: Telegram bot framework — chosen over python-telegram-bot specifically for built-in `initData` HMAC validation utilities
- `FastAPI` 0.139.0: Mini App backend API — same async runtime as aiogram, one process, one deploy
- `PostgreSQL` (Railway managed) + `SQLAlchemy` 2.0.51 async: multi-tenant relational store with concurrent writers — SQLite explicitly rejected for this project (unlike prior single-user pet projects)
- `pdfplumber` + `hashlib`: receipt verification — PDF text-match for "Мой Налог" receipts (higher-trust, cross-checkable), file-hash dedup for screenshots (lower-trust, defense-in-depth only)

### Expected Features

MVP scope in PROJECT.md was independently validated against Tribute/Toolsy/PaidSub and confirmed complete — no table-stakes feature is missing. One gap was identified and should be pulled into Active scope before the roadmap freezes: blogger manual ban/kick of a specific subscriber, independent of payment state (already assumed to exist by a corner-case note in tz_bot.md, but not listed as its own requirement — LOW complexity, recommend adding now).

**Must have (table stakes, all already scoped):**
- Offer acceptance gate, blogger price setting/changing, self-service onboarding (no BotFather), auto-renewal with pre-expiry notice, automatic access grant/revoke, subscriber self-service status/cancel, blogger revenue dashboard, support message forwarding, payment verification before access

**Should have (differentiators, already scoped — protect these from scope-cutting):**
- Single shared bot with self-service onboarding (parity with Tribute, ahead of Toolsy/PaidSub which require manual per-creator setup)
- Payment via blogger's own link + receipt, no provider integration (genuinely novel in the competitive set, the product's core bet)
- Immediate provisional access + parallel manual review (faster than Toolsy's fully-manual flow)
- Revenue dashboard computed from actual confirmed payments, not naive multiplication

**Defer (v2+, confirmed correctly out of scope):**
- Trial periods, promo codes, broadcasts, gift subscriptions, referral program, multiple tariffs, other payment methods, public API — and specifically: payment provider integration (Robokassa split-payments) deferred as an explicit trigger-based Phase 2, once manual-review volume becomes the bottleneck, not calendar-based

### Architecture Approach

Single Railway service, single Python process: aiogram bot (polling for MVP, webhook is a documented one-file upgrade later) + FastAPI Mini App backend + APScheduler jobs all share one event loop and one DB connection pool. The load-bearing pattern is a **service layer that is the only writer to the database** — bot handlers, API routes, and the scheduler all call into `services/*.py` (BloggerService, SubscriptionService, ReceiptVerification, ChannelAccessManager, BillingService, SupportService), never the ORM directly. This is what prevents "approve via bot button" and "approve via Mini App" (or the scheduler's automated revoke) from silently diverging.

**Major components:**
1. **Bot layer** (aiogram router) — thin entry point: `/start`, opens Mini App, forwards support messages, optional inline review buttons
2. **Mini App backend (FastAPI)** — validates `initData` on every request, serves subscriber/blogger REST screens, receives receipt uploads
3. **Service/domain layer** — single source of business logic; the boundary all three entry points (bot, API, scheduler) must share
4. **ChannelAccessManager** — wraps all Telegram membership calls (invite link create/revoke, ban/unban) so grant/revoke logic is never duplicated between the manual-review path and the scheduler's automated revoke path
5. **Scheduler (APScheduler → Railway Cron later)** — daily reminder/grace-period/revocation sweep, monthly platform commission invoicing (reuses the exact same payment-verification pipeline as subscriber→blogger payments, one level up)

Open architectural questions flagged for roadmap: (1) screenshot receipts cannot be automatically checked for recipient/amount, only dedup — this is an accepted MVP limitation, not a gap to silently build around; (2) "auto-renewal" has no real charge mechanism in this payment model — it means "proactively re-request a receipt," not a Stripe-style silent charge; (3) blogger manual review UI — recommend starting with bot inline buttons (cheaper) over a Mini App queue screen.

### Critical Pitfalls

1. **Invite links become permanent backdoors if not revoked after use** — set `member_limit=1` and call `revokeChatInviteLink` immediately on join (detected via `chat_member` update), plus a short `expire_date` as backup. Build this into the initial grant flow, not as later hardening.
2. **`unbanChatMember` does not restore channel membership** — it only lifts the ban; a renewed subscriber needs a fresh invite link issued in the same code path, or they stay locked out despite the DB saying "active."
3. **Screenshot fraud is trivial and the auto-checks don't catch a deliberately-edited image** — treat auto-grant as explicitly provisional in UX/copy, push the blogger manual-review queue hard (already correctly the highest-RICE dashboard priority), and don't let the review SLA slip.
4. **File-hash dedup for screenshots is defeated by a simple re-save/re-compress** — add perceptual hashing (pHash/dHash) as defense-in-depth on top of manual review; document this as a known MVP gap, not a solved problem.
5. **RU 115-FZ banking-pattern risk applies to the platform's own commission-collection flow too, not just bloggers** — the platform's monthly batched transfers from many bloggers look exactly like the pattern regulators flag; budget for the platform's own account getting flagged as a real operational risk, and revisit before scaling past a handful of bloggers.
6. **No staging + real payment/access logic is a dangerous combination once the first real blogger goes live** — practical minimum fix is a throwaway test bot/channel used to exercise the full payment→access→revoke→renew cycle before any deploy touching that code, not a formal staging environment.

## Implications for Roadmap

Based on combined research, suggested phase structure:

### Phase 1: Foundation — bot + Mini App skeleton, auth, blogger onboarding
**Rationale:** Everything else depends on a working bot+API scaffold and a real blogger row to attach subscriptions to; `initData` validation is the entire security boundary and must exist before any privileged screen is built.
**Delivers:** aiogram bot running (polling), FastAPI serving Mini App static files + `initData`-validated API, DB schema (bloggers, channels) + Alembic migrations, blogger self-onboarding flow (channel connect via `getChatMember` admin check, set about/price, INN/self-employment check gating "publish").
**Addresses:** Blogger self-onboarding, offer acceptance gate, INN/self-employment check (FEATURES.md P1 items)
**Avoids:** Hand-rolled `initData` HMAC validation (use aiogram's built-in utilities) — PITFALLS security section

### Phase 2: Access management — invite links, grant/revoke, ChannelAccessManager
**Rationale:** This is the highest-risk, best-documented pitfall area (Pitfalls 1 & 2) — build it once, correctly, as a shared service before anything else calls it, since the manual-review path and the scheduler's automated revoke path must never diverge.
**Delivers:** `ChannelAccessManager` service (single-use invite link issuance + immediate revoke-on-join, ban/unban with `only_if_banned`, always-pair-unban-with-new-invite-link), subscription state machine skeleton (active/expiring/grace/revoked).
**Uses:** aiogram Bot API client (`createChatInviteLink`, `banChatMember`, `unbanChatMember`, `getChatMember`)
**Implements:** ChannelAccessManager component, Pattern 3 (service layer as only DB writer)

### Phase 3: Payment & receipt verification
**Rationale:** Depends on Phase 1 (blogger has a price/payment link) and Phase 2 (grant/revoke exists to call). This is the product's core novel bet and its highest-fraud-risk area — needs the provisional-access UX framing designed in from the start, not patched later.
**Delivers:** Receipt upload endpoint, `ReceiptVerification` service (pdfplumber text-match for PDFs incl. receipt-number dedup; sha256 + recommend perceptual hash for screenshots), immediate provisional grant + manual review queue (bot inline buttons per architecture recommendation), 24h resubmission window on rejection.
**Addresses:** Payment via blogger's own link + receipt, immediate provisional access, manual review (FEATURES.md P1 items)
**Avoids:** Pitfalls 3 & 4 (screenshot fraud, hash-only dedup) — design provisional-grant UX copy explicitly, log auto-granted-then-rejected cases

### Phase 4: Subscriber dashboard, self-renew/cancel, auto-renewal + grace period
**Rationale:** Depends on Phases 2+3 existing (access + payment pipeline). This is a genuine state machine with combinatorial edge cases (Pitfall 6) — model it explicitly before writing renewal logic.
**Delivers:** Subscriber cabinet (status/expiry/auto-renew toggle), self-cancel, daily scheduler sweep (3-day reminder, grace period, revoke), explicit state diagram covering price-change-mid-cycle and receipt-in-review-during-grace edge cases.
**Addresses:** Subscriber dashboard, self-renew/cancel, auto-renewal (FEATURES.md P1 items)
**Avoids:** Pitfall 6 (state machine edge cases) — write the state diagram first

### Phase 5: Blogger dashboard, platform commission billing, support
**Rationale:** Reuses the exact same payment-verification pipeline built in Phase 3 (one level up, per ARCHITECTURE.md Flow 6) — should not be built as a separate implementation. Dashboard is highest-RICE priority per Discovery but technically depends on payment data existing (Phase 3) to be meaningful.
**Delivers:** Blogger revenue/churn dashboard (computed from confirmed payments, not naive multiplication), monthly commission invoicing reusing ReceiptVerification, support message forwarding (rate-limited), blogger manual ban/kick (recommend pulling into this phase per FEATURES.md gap).
**Addresses:** Blogger dashboard, platform commission billing, support forwarding, manual ban/kick (FEATURES.md P1 items)
**Avoids:** Building a second payment-verification implementation for platform billing — reuse Phase 3's pipeline

### Phase Ordering Rationale

- Access management (Phase 2) is placed before payment (Phase 3) despite payment being conceptually "upstream," because the shared `ChannelAccessManager` service is what the payment phase's grant/revoke calls depend on, and it's independently the highest-pitfall-density area — safer to get it right in isolation first.
- Platform commission billing is deliberately the last core phase because it's explicitly a reuse of the subscriber-payment pipeline (ARCHITECTURE.md Flow 6) — building it earlier would mean building the verification pipeline twice.
- A standing practice (not a phase): from Phase 2 onward (first payment/access-touching code), use a throwaway test bot/channel for manual walkthroughs before any deploy — call this out once in the roadmap as a working agreement (Pitfall 7).

### Research Flags

Phases likely needing deeper research during planning:
- **Phase 3 (Payment & receipt verification):** "Мой Налог" PDF receipt format is explicitly LOW confidence/unverified in this research pass — get a real sample receipt before building the pdfplumber regex against assumptions. Also revisit perceptual-hash library choice for screenshot dedup.
- **Phase 5 (Platform commission billing):** RU 115-FZ risk is explicitly flagged as needing deeper legal research before scaling past a handful of bloggers — rules changed materially between the two source documents in ~40 days; not fully closeable by engineering alone.

Phases with standard patterns (skip research-phase):
- **Phase 1 (Foundation):** Well-documented aiogram+FastAPI+initData patterns, multiple reference templates found (taiga-labs, MrConsoleka)
- **Phase 2 (Access management):** Telegram Bot API mechanics are HIGH confidence, official docs cover ban/unban/invite-link semantics precisely
- **Phase 4 (Dashboard/renewal):** Standard CRUD + state machine, no external integration risk

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Stack | HIGH | Library versions verified directly against PyPI; architectural/comparative recommendations MEDIUM (cross-checked web sources, no single authoritative doc for this exact combination) |
| Features | HIGH | Table stakes/anti-features validated against first-party Discovery research (competitor walkthroughs, RICE-scored) plus public market cross-checks; a few edge-case gaps flagged (MEDIUM) |
| Architecture | MEDIUM | Telegram Bot API mechanics HIGH (official docs); Mini App + backend integration pattern MEDIUM (converging community patterns, no single official reference architecture); "Мой Налог" PDF format specifics LOW — flagged as open risk |
| Pitfalls | MEDIUM | Telegram Bot API mechanics and RU 115-FZ risk cross-checked across multiple independent sources; project-specific fraud/UX reasoning is informed domain synthesis, not externally verified fact |

**Overall confidence:** MEDIUM-HIGH — strong on library/API mechanics, appropriately cautious on the two genuinely novel/unverified areas (receipt-based payment fraud model, "Мой Налог" PDF format).

### Gaps to Address

- **"Мой Налог" PDF receipt format:** not verified against a real sample in this research pass — treat as the single highest-uncertainty integration point; get a real sample receipt in Phase 3 before building extraction regex against assumptions.
- **Perceptual-hash dedup for screenshots:** MVP plan (exact file-hash only) is confirmed insufficient by research (Pitfall 4) — decide during Phase 3 planning whether to include a perceptual-hash library from the start or explicitly ship the known gap with a documented caveat.
- **Blogger manual review UI location (bot inline buttons vs Mini App tab):** architecture research recommends starting with bot buttons (cheaper), but this isn't explicitly decided in PROJECT.md — confirm during Phase 3 discuss-phase.
- **115-FZ risk to platform's own commission-collection account:** flagged as needing deeper legal research before scaling past a handful of bloggers — not an engineering problem, needs explicit owner/decision before Phase 5, and a documented fallback plan if the platform's own account gets flagged.
- **Blogger manual ban/kick of a subscriber:** referenced as an assumed capability in existing corner-case docs but missing from PROJECT.md Active requirements — confirm this gets added before roadmap freeze (recommended above, Phase 5).

## Sources

### Primary (HIGH confidence)
- PyPI JSON API — direct version lookups for all core/supporting libraries (STACK.md)
- Telegram Bot API official reference (core.telegram.org/bots/api) — channel membership/invite-link mechanics
- `/Users/tema/Desktop/subscription_bot/.planning/PROJECT.md` — project requirements and constraints, primary source of truth

### Secondary (MEDIUM confidence)
- aiogram official docs (docs.aiogram.dev) — WebApp `initData` utilities, webhook/polling patterns
- FastAPI official release notes — version/Pydantic compatibility
- Railway official docs — Cron Job constraints, service model
- `~/Desktop/feature_table_subscription_bot.md`, `~/Desktop/payments_research.md`, `~/Desktop/tz_bot.md` — first-party Discovery-phase research (treated as HIGH within their own domain, cross-checked here against public sources)
- Tribute public docs/wiki/blog — corroborating, not contradicting, the first-party competitor walkthrough
- taiga-labs/telegram-miniapp-template, MrConsoleka/aiogram-miniapp-template — reference architecture patterns
- RU fintech/legal sources on 115-FZ (Prodamus, 26-2.ru, pod-ft.ru) — multiple independent sources corroborate, but rules noted as changing materially within 2025-2026

### Tertiary (LOW confidence)
- "Мой Налог" PDF receipt exact format/layout — not sourced against a real sample, flagged as the single highest-uncertainty item, needs validation in Phase 3
- Klippa/Cashfree receipt-fraud pattern sources — general e-commerce/UPI context, not RU-Telegram-specific, applied via domain reasoning only

---
*Research completed: 2026-07-10*
*Ready for roadmap: yes*
