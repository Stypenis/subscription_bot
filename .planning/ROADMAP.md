# Roadmap: Subscription Bot

## Overview

A single shared Telegram bot + Mini App takes a blogger from zero to a live, priced subscription page (Phase 1), lets a subscriber pay via the blogger's own payment link and get instant provisional channel access with fraud-checked receipts (Phase 2), keeps that subscription alive or correctly winds it down through self-service cancel/renew and automated reminders/grace-period/revocation (Phase 3), and gives the blogger visibility and platform revenue collection on top of the same payment pipeline (Phase 4). Each phase is a complete, user-observable vertical slice — by the end of Phase 2 the core value proposition ("pay → instant access") is fully real for a single blogger and subscriber; Phases 3-4 make that loop durable and operable across many bloggers.

## Phases

**Phase Numbering:**

- Integer phases (1, 2, 3): Planned milestone work
- Decimal phases (2.1, 2.2): Urgent insertions (marked with INSERTED)

Decimal phases appear between their surrounding integers in numeric order.

- [x] **Phase 1: Blogger Onboarding & Subscription Page** - Blogger connects a channel, sets price/description, clears compliance, and gets a live subscription page (completed 2026-07-11)
- [x] **Phase 2: Subscriber Payment & Access** - Subscriber accepts the offer, pays via the blogger's link, submits a receipt, and gets automatic (provisional + reviewed) channel access (completed 2026-07-11)
- [x] **Phase 3: Subscription Lifecycle & Cabinet** - Subscriber self-manages their subscription; renewal reminders, grace period, and revocation run automatically (completed 2026-07-12)
- [x] **Phase 4: Blogger Operations & Platform Billing** - Blogger sees revenue/churn dashboard and gets support messages; platform bills its own commission monthly (completed 2026-07-13)
- [x] **Phase 5: White-Label Per-Blogger Bots** *(exploratory, not confirmed with Вова)* - Blogger runs their own branded bot instead of sharing the platform bot (completed 2026-08-02)

## Phase Details

### Phase 1: Blogger Onboarding & Subscription Page

**Goal**: A blogger can go from "nothing set up" to a live, priced subscription page they can share, entirely self-service.
**Mode:** mvp
**Depends on**: Nothing (first phase)
**Requirements**: ONBD-01, ONBD-02, ONBD-03, ONBD-04, ONBD-05, COMP-01, PRICE-01, PRICE-02
**Success Criteria** (what must be TRUE):

  1. Blogger connects their channel to the shared bot by adding it as admin or picking it from a list — no separate BotFather setup required.
  2. Blogger enters an "about" description and sets a subscription price (defaulting to 500₽/mo if left unset).
  3. Blogger completes a one-time INN/self-employment check before the page is allowed to accept payments.
  4. After publishing, the blogger receives a unique subscription page URL that automatically shows the channel's name/photo without manual entry.
  5. Blogger can change the subscription price at any time from their cabinet; the change applies only to new payments/renewals, never to already-paid periods.

**Plans**: 4/4 plans complete
Plans:
**Wave 1**

- [x] 01-01-PLAN.md — Walking Skeleton: blogger opens Mini App, sees bot-admin channels (ONBD-01) + full-stack scaffold/deploy

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 01-02-PLAN.md — About text + price (default 500) + live channel name/photo preview (ONBD-02, ONBD-03, ONBD-05)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 01-03-PLAN.md — Payment link + ИНН self-attestation + publish to a shareable t.me deep link (ONBD-04, COMP-01 capture)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 01-04-PLAN.md — Settings, price editing, compliance payment-gate (PRICE-01, PRICE-02, COMP-01 gate)

**Gap closure** *(from real-device UAT — 01-UAT.md)*

- [x] 01-05-PLAN.md — Fix about paste-clamp + settings about-edit screen (ONBD-02)

**UI hint**: yes

### Phase 2: Subscriber Payment & Access

**Goal**: A subscriber can pay through the blogger's existing payment link and be granted working channel access automatically, with a manual-review safety net.
**Mode:** mvp
**Depends on**: Phase 1
**Requirements**: OFFER-01, OFFER-02, PAY-01, PAY-02, PAY-03, PAY-04, PAY-05, PAY-06, ACCESS-01, ACCESS-02, ACCESS-03
**Success Criteria** (what must be TRUE):

  1. Subscriber must accept the offer on the Mini App's first screen before any other screen is reachable; acceptance is remembered and never re-asked.
  2. Subscriber sees the blogger's payment link and instructions, then submits a payment receipt (PDF from "Мой налог" or a screenshot) to the bot.
  3. The system automatically checks the receipt (recipient matches blogger, amount matches price, receipt/screenshot not already used) and grants channel access immediately via a single-use invite link when no violation is found — while still queuing the payment in the blogger's manual-review list.
  4. Blogger can manually approve or reject a queued payment by comparing it against their own bank; a rejected subscriber has 24 hours to resubmit a valid receipt before access is revoked.
  5. Access handling is correct at the edges: an already-joined subscriber never gets a duplicate invite link, and any failure adding a subscriber to the channel notifies the blogger instead of failing silently.

**Plans**: 6/8 plans executed
Plans:

- [x] 02-05-PLAN.md

**Wave 1**

- [x] 02-01-PLAN.md — Offer-acceptance gate + Payment-instructions screen (OFFER-01, OFFER-02, PAY-01)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 02-02-PLAN.md — Receipt intake + auto-verification + provisional channel access grant (PAY-02, PAY-03, PAY-04, ACCESS-01, ACCESS-02, ACCESS-03)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 02-03-PLAN.md — Blogger manual review inline buttons + reject→24h resubmission window (PAY-05, PAY-06)

**Wave 4** *(blocked on Wave 3 completion)*

- [x] 02-04-PLAN.md — Join-detection revoke-on-join + allowed_updates webhook fix + resubmission-lapse revoke (ACCESS-01, ACCESS-02, PAY-06)

**Gap closure** *(from real-device UAT — 02-UAT.md, all Wave 1, independent)*

- [x] 02-06-PLAN.md — Normalize payment_link scheme at save time + frontend URL-parse guard (PAY-01)
- [x] 02-07-PLAN.md — check_pdf() require positive evidence before granting (PAY-03)
- [x] 02-08-PLAN.md — Attach receipt to review DM + idempotent review callback (PAY-05, PAY-06)

**UI hint**: yes

### Phase 3: Subscription Lifecycle & Cabinet

**Goal**: A subscriber can see and control their subscription at any time, and the system keeps active subscriptions honest — reminding, re-billing, and revoking automatically as the period turns over.
**Mode:** mvp
**Depends on**: Phase 2
**Requirements**: RENEW-01, RENEW-02, RENEW-03, CAB-01, CAB-02, CAB-03, CAB-04, CAB-05
**Success Criteria** (what must be TRUE):

  1. Subscriber sees a "My Subscription" screen with plan, status, expiry date, and an auto-renew toggle — or, if they have no active subscription, a dedicated screen with a path to subscribe.
  2. Subscriber gets a reminder 3 days before expiry, with wording that differs based on whether auto-renewal is on or off.
  3. The day before expiry, the system automatically requests a new renewal payment/receipt; the subscriber can also trigger renewal manually from the cabinet at the current price.
  4. Subscriber can cancel with confirmation (access continues until the paid period ends, auto-renew turns off) and can re-enable auto-renewal any time before expiry.
  5. A renewal that doesn't complete enters a 24-48h grace period with notification before access is finally revoked.

**Plans**: 3/3 plans complete
Plans:

**Wave 1**

- [x] 03-01-PLAN.md — Cabinet list + CAB-05 empty state + D-05 entry routing + subscription-lifecycle schema (CAB-01 list, CAB-05)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 03-02-PLAN.md — Subscription detail + auto-renew toggle + cancel/re-enable + manual renew CTA (CAB-01 detail, CAB-02, CAB-03, CAB-04)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 03-03-PLAN.md — Renewal automation: 3-day reminders + day-before request + 24h grace + revoke sweep (RENEW-01, RENEW-02, RENEW-03)

**UI hint**: yes

### Phase 4: Blogger Operations & Platform Billing

**Goal**: A blogger can see how their subscription business is performing and reach support, while the platform collects its own commission using the same trusted payment pipeline.
**Mode:** mvp
**Depends on**: Phase 2, Phase 3
**Requirements**: DASH-01, DASH-02, DASH-03, DASH-04, SUPP-01, SUPP-02, BILL-01, BILL-02
**Success Criteria** (what must be TRUE):

  1. Blogger sees a dashboard with revenue for a period computed from actual confirmed payments, not subscriber count × price.
  2. Blogger sees who joined/left and who is expiring soon in the same dashboard; requests to view it from anyone other than the blogger are silently ignored.
  3. Subscriber support messages sent from the Mini App are forwarded directly to the blogger with the sender identified, rate-limited so one subscriber can't spam support.
  4. Once a month, the platform tallies each blogger's confirmed subscribers for the period and bills them a commission (a configurable parameter, never hardcoded) through the same payment-link-plus-receipt flow used for subscriber payments.

**Plans**: 3/3 plans complete
Plans:

**Wave 1**

- [x] 04-01-PLAN.md — Blogger dashboard: revenue from confirmed payments + joined/left/expiring lists + month switcher & custom range + owner-only access (DASH-01, DASH-02, DASH-03, DASH-04)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 04-02-PLAN.md — Subscriber↔blogger support relay: Mini App form → bot forward → native-reply relay, server-side 10-min rate limit (SUPP-01, SUPP-02)

**Wave 3** *(blocked on Wave 2 completion)*

- [x] 04-03-PLAN.md — Platform commission billing: monthly sweep + configurable per-subscriber rate + receipt review retargeted to platform admin (BILL-01, BILL-02)

**UI hint**: yes

### Phase 5: White-Label Per-Blogger Bots

**Confirmed with Вова (2026-08-01, per Артём — verbatim not yet logged in `vova_instructions_log.md`, worth doing before/while planning).** This phase still contradicts the architecture constraint documented earlier in `.claude/CLAUDE.md` ("один общий бот на всех блогеров, не отдельный бот/инстанс на каждого — прямое требование ТЗ") — that line in CLAUDE.md itself has not yet been updated to reflect the new direction.

**Goal**: A subscriber pays and gets/loses channel access through a bot branded to their blogger, not the shared platform bot — while the blogger keeps managing everything (dashboard, settings, price) from the one platform bot they already know.

**Design (resolved 2026-08-01, still unconfirmed with Вова):** two bots, split by audience, not by feature-set duplication.

- **Platform bot (existing, unchanged)** — stays the blogger's only control panel: onboarding, dashboard, settings, price/description. Blogger never needs to learn a second interface.
- **Blogger's own bot (new, per blogger)** — subscriber-facing only: payment flow, receipt intake, channel invite-link issuance, kick-on-non-payment. This is the whole point of white-labeling — the subscriber sees the blogger's brand, not ours.
- **Consequence forced by Telegram, not a design choice:** channel admin rights (needed to mint invite links and kick) must belong to the blogger's own bot, not the platform bot — Telegram permissions are per-bot-token. So the existing onboarding step "add the bot as channel admin" moves to target the blogger's new bot instead of the platform bot, even though the instruction for that step is still shown inside the platform bot's Mini App.

**Mode:** mvp (tentative)
**Depends on**: Phase 4
**Requirements**: TBD — not yet broken into REQUIREMENTS.md IDs
**Success Criteria** (draft, what must be TRUE):

  1. Blogger follows an in-product instruction (shown in the platform bot) to create their own bot via BotFather and sends the resulting token to the platform bot.
  2. Platform validates the token (`getMe`), stores it encrypted, and deletes the token message from chat history.
  3. Platform registers a webhook for that token and re-runs the "add bot as channel admin" step against the blogger's new bot (not the platform bot); once admin, the blogger's bot is live for subscribers.
  4. Blogger continues to manage everything (dashboard, settings, price, support relay) from the platform bot exactly as today — nothing about the blogger-facing Mini App or its screens changes.
  5. All subscriber-facing messaging (payment instructions, receipts, reminders, renewals, invite links, kicks) is sent through that blogger's own bot instead of the shared platform bot — every current `bot.send_message` call site touching a subscriber (`handlers.py`, `subscription_service.py`, `channel_access.py`) and cron job (`sweep_renewals`, `sweep_billing`, `sweep_resubmissions`) resolves the right per-blogger bot instead of the single global singleton. Blogger-facing messages (review-queue DMs, support relay) keep using the platform bot.

**Plans**: 9/9 plans complete
Plans:

**Wave 1**

- [x] 05-01-PLAN.md — Dependency + schema foundation: cryptography, encryption-key config, BloggerBot table + bot_setup_started_at, doc correction (D-05, D-07, D-08, D-09)

**Wave 2** *(blocked on Wave 1)*

- [x] 05-02-PLAN.md — blogger_bot service: Fernet encrypt/decrypt, CRUD, cached per-blogger Bot resolver, 401→revoke middleware, webhook+menu registration, shutdown close-all (D-05, D-06, D-08, D-09)

**Wave 3** *(blocked on Wave 2)*

- [x] 05-03-PLAN.md — Onboarding backend: token-intake router (getMe validate, encrypt/store, delete message), per-blogger webhook route, arm + status API endpoints (D-03, D-04, D-05, D-06, D-07, D-09)
- [x] 05-04-PLAN.md — Sweep migration: 5 renewal/grace/resubmission sweeps resolve per-blogger bot per iteration; jobs drop shared bot; billing unchanged (D-02, D-10, D-11)

**Wave 4** *(blocked on Wave 3)*

- [x] 05-05-PLAN.md — handlers call-site fixes: _send_review_dm (platform bot + BufferedInputFile), _handle_review_action (subscriber DM via blogger bot) (D-01, D-10, D-11)
- [x] 05-06-PLAN.md — Frontend: "Свой бот" Settings row + 4-screen token-handoff flow + status poll (D-01, D-03, D-04, D-06, D-08, D-09)

**Wave 5** *(gap closure — bot-aware Mini App auth; found via real-device testing)*

- [x] 05-07-PLAN.md — Make `get_current_blogger` bot-aware: platform-token fast path + O(n) fallback over active blogger bot tokens, so Mini App sessions opened via a blogger's own bot authenticate (was a silent 401 breaking the whole subscriber-facing white-label path) (D-02, D-05, D-10)

**Wave 6** *(gap closure — bot-aware subscription page link; found via real-device UAT)*

- [x] 05-08-PLAN.md — Make both `page_url` construction sites in `blogger_service.py` resolve the blogger's own active bot username (falling back to the platform bot when unadopted/revoked/pending), so the shared subscription link actually routes subscribers to the blogger's branded bot; plus a code-grounded CHAT_ADMIN_REQUIRED revoke-failure investigation (D-02, D-10)

**Wave 7** *(gap closure — bot-aware invite-link mint; found by 05-08's own CHAT_ADMIN_REQUIRED investigation)*

- [x] 05-09-PLAN.md — Make `app/api/subscriber.py`'s `get_invite_link` route resolve the blogger's own bot via `blogger_bot_service.get_blogger_bot` instead of passing the platform bot singleton into `mint_invite_link`, with an explicit 503 (never a silent platform-bot fallback) when the bot is unresolvable; extends tests/test_invite_link.py (D-02, D-10)

## Progress

**Execution Order:**
Phases execute in numeric order: 1 → 2 → 3 → 4 → 5 (5 is exploratory, pending confirmation with Вова — see note above)

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Blogger Onboarding & Subscription Page | 4/4 | Complete   | 2026-07-11 |
| 2. Subscriber Payment & Access | 6/8 | In Progress|  |
| 3. Subscription Lifecycle & Cabinet | 3/3 | Complete   | 2026-07-12 |
| 4. Blogger Operations & Platform Billing | 3/3 | Complete   | 2026-07-13 |
| 5. White-Label Per-Blogger Bots | 9/9 | Complete   | 2026-08-02 |

**Goal:** A subscriber pays and gets/loses channel access through a bot branded to their blogger, not the shared platform bot — while the blogger keeps managing everything from the one platform bot they already know.
**Requirements**: D-01..D-11 (CONTEXT.md decisions — no REQUIREMENTS.md IDs formalized for this phase)
**Depends on:** Phase 4
**Plans:** 6 plans (4 waves)

Plans:

- [x] 05-01-PLAN.md — Dependency + schema foundation
- [x] 05-02-PLAN.md — blogger_bot service (encryption, cache, 401 middleware, registration)
- [x] 05-03-PLAN.md — Onboarding backend (token intake, webhook route, API)
- [x] 05-04-PLAN.md — Sweep migration (per-blogger bot resolution)
- [x] 05-05-PLAN.md — handlers call-site fixes (D-11 tricky sites)
- [ ] 05-06-PLAN.md — Frontend (Settings row + 4-screen flow)

### Phase 6: Визуальный редизайн Mini App

**Goal:** The Mini App's four in-scope screen groups (onboarding, Settings, Dashboard, subscriber offer) render in a dark terminal/code-editor visual language — grid background, monospaced data and labels, flat editor-window panels with chrome rows, a pulsing live indicator on revenue, and CLI-style status tags — with the shared header restyled on every screen and zero change to `frontend/app.js`'s DOM contract.
**Requirements**: D-01, D-02, D-03, D-04, D-05, D-06, D-07, D-08 (decision IDs from `06-CONTEXT.md` — this phase has no REQUIREMENTS.md IDs, it delivers no functional requirement)
**Depends on:** Phase 5
**Plans:** 2/3 plans executed

Plans:

**Wave 1**

- [x] 06-01-PLAN.md — DOM-contract regression harness, terminal design tokens + JetBrains Mono, `terminal-scope` marker on 19 sections, dark grid canvas and mono/Inter typography split (D-01, D-02, D-07, D-08)

**Wave 2** *(blocked on Wave 1 completion)*

- [x] 06-02-PLAN.md — Header bar restyle on every screen, flat dark editor-window panels, and 17 chrome rows with file-path labels (D-03, D-06, D-07)

**Wave 3** *(blocked on Wave 2 completion)*

- [ ] 06-03-PLAN.md — Bracketed CLI status tags, Dashboard revenue pulse indicator, focused-input accent, regression assertions and build-id bump (D-04, D-05)

**UI hint**: yes
