# Architecture Research

**Domain:** Single shared Telegram bot + Mini App serving many independent bloggers (subscription/paywall SaaS, "Tribute-like", RF market, no payment-provider integration in MVP)
**Researched:** 2026-07-10
**Confidence:** MEDIUM overall (Telegram Bot API mechanics: HIGH: official, stable API. Mini App + backend integration pattern: MEDIUM: converging community patterns, no single official reference architecture. "Мой Налог" PDF receipt format specifics: LOW: not verified against a real sample in this research pass, flagged as open risk below.)

## Standard Architecture

### System Overview

```
┌──────────────────────────────────────────────────────────────────────┐
│                         Telegram Clients                              │
│   Subscriber's Telegram app          Blogger's Telegram app           │
│   (opens Mini App via /start)        (opens Mini App via /start)      │
└───────────────┬─────────────────────────────────┬─────────────────────┘
                │ Bot API updates                 │ Mini App (WebApp)
                │ (messages, /start,               │ HTTPS + initData
                │  chat_member events)             │
┌───────────────▼─────────────────────────────────▼─────────────────────┐
│                     ONE Railway service / ONE process                  │
│  ┌────────────────────┐        ┌──────────────────────────────────┐  │
│  │  Bot layer          │        │  Mini App backend (API)           │  │
│  │  (aiogram router)   │        │  - validates Telegram initData    │  │
│  │  - /start → open    │        │  - serves REST endpoints for      │  │
│  │    Mini App button  │        │    subscriber + blogger screens   │  │
│  │  - support forward  │◄──────►│  - receipt upload endpoint        │  │
│  │  - (optional) review│  calls │  - dashboard queries               │  │
│  │    inline buttons   │  same  │                                    │  │
│  └─────────┬───────────┘ services└───────────────┬────────────────────┘  │
│            │                                     │                       │
│  ┌─────────▼─────────────────────────────────────▼────────────────┐    │
│  │                     Service / domain layer                       │    │
│  │  BloggerService · SubscriptionService · ReceiptVerification      │    │
│  │  ChannelAccessManager · BillingService (platform commission)     │    │
│  │  SupportService                                                   │    │
│  └─────────┬──────────────────────┬──────────────────┬─────────────┘    │
│            │                      │                  │                   │
│  ┌─────────▼──────────┐ ┌─────────▼─────────┐ ┌──────▼───────────────┐  │
│  │ Scheduler           │ │ File storage        │ │ Telegram Bot API     │  │
│  │ (APScheduler,       │ │ (uploaded receipts, │ │ client (channel      │  │
│  │  daily + monthly     │ │  local disk/volume  │ │  invite/ban/unban,   │  │
│  │  cron jobs)          │ │  or object storage)  │ │  sendMessage)         │  │
│  └─────────┬────────────┘ └─────────┬───────────┘ └──────┬───────────────┘  │
│            └───────────┬────────────┘                     │                 │
│  ┌─────────────────────▼─────────────────────────────────▼──────────┐    │
│  │              Relational database (single instance)                 │    │
│  │  bloggers · channels · subscribers · subscriptions · payments/     │    │
│  │  receipts · support_messages · platform_invoices                   │    │
│  └──────────────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────────┘
                │                                          │
                ▼                                          ▼
      Blogger's own bank "Самозанятость"          Telegram Channel(s)
      payment link (money flows here directly,     (bot is admin;
      bot never touches it)                         invite/ban/unban)
```

### Component Responsibilities

| Component | Responsibility | Typical Implementation |
|-----------|----------------|------------------------|
| Bot layer | Entry point (`/start`), opens Mini App button, forwards support messages to blogger, optional inline-keyboard review UI | `aiogram` 3 `Router`, thin — no business logic, calls service layer |
| Mini App backend (API) | Validates every request's Telegram `initData`, exposes REST endpoints consumed by the Mini App frontend, receives receipt uploads | `FastAPI` (or `aiohttp`) app in the same process as the bot |
| Mini App frontend | Renders subscriber and blogger screens, single SPA that branches by role after backend tells it who the caller is | Static HTML/JS using the Telegram `WebApp` JS SDK; served from the same backend or a static host (GitHub Pages, as in the author's `idea_bot` precedent) |
| Service / domain layer | Single source of business logic, called identically by bot handlers, API routes, and the scheduler — this is the boundary that prevents "the bot does X one way and the Mini App does X another way" drift | Plain Python modules/classes (`BloggerService`, `SubscriptionService`, `ReceiptVerification`, `ChannelAccessManager`, `BillingService`, `SupportService`) |
| Receipt verification | PDF text extraction + regex match (recipient/amount/receipt number) for "Мой Налог" PDFs; SHA-256 file-hash dedup for screenshots; routes result into auto-approve-and-queue-for-review vs. auto-reject | `pdfplumber` for PDF; stdlib `hashlib` for screenshots |
| Channel access manager | Wraps all Telegram channel membership calls: create single-use time-limited invite link, ban (revoke), unban (restore), verify bot is still channel admin | Thin wrapper around Bot API `createChatInviteLink` / `banChatMember` / `unbanChatMember` / `getChatMember` |
| Scheduler | Daily sweep: 3-day-out reminders, grace-period tracking, revocation; monthly sweep: platform commission invoicing | `APScheduler` `run_daily`-style job inside the same long-running process |
| Database | Single relational store of record for every entity | SQLite (simplest, needs a persistent Railway volume) or Postgres (Railway-managed, no volume-mount risk) — final pick belongs in STACK.md, but architecturally: **one** datastore, no per-blogger sharding, no separate microservice databases |
| File storage | Holds uploaded PDF/screenshot receipts for audit trail and blogger's manual review screen | Local disk under a persistent volume at this scale; object storage (S3-compatible) only becomes worth the complexity well past MVP |

## Recommended Project Structure

```
subscription_bot/
├── app/
│   ├── main.py              # process entrypoint: builds FastAPI app, starts aiogram
│   │                         # bot (polling — see Pattern 1), registers scheduler jobs
│   ├── bot/
│   │   ├── handlers.py       # /start, support text handler, optional review inline UI
│   │   └── webapp_button.py  # builds the Mini App launch keyboard
│   ├── api/
│   │   ├── auth.py           # initData HMAC validation dependency
│   │   ├── subscriber.py     # /api/subscriber/* routes (offer, pay, cabinet, support)
│   │   └── blogger.py        # /api/blogger/* routes (onboarding, settings, dashboard, review)
│   ├── services/
│   │   ├── blogger_service.py
│   │   ├── subscription_service.py
│   │   ├── receipt_verification.py
│   │   ├── channel_access.py
│   │   ├── billing_service.py
│   │   └── support_service.py
│   ├── scheduler/
│   │   ├── daily_job.py      # reminders / grace-period / revocation sweep
│   │   └── monthly_job.py    # platform commission invoicing sweep
│   ├── db/
│   │   ├── models.py
│   │   └── session.py
│   └── config.py             # bot token, commission rate (NOT hardcoded), env-driven
├── webapp/                   # Mini App static frontend (subscriber + blogger screens)
│   ├── index.html
│   └── src/                  # oferta, offer/pay, cabinet, support, onboarding,
│                              # settings, dashboard, review-queue screens
└── tests/
```

### Structure Rationale

- **`services/` is the load-bearing folder.** Both `bot/handlers.py` and `api/*.py` call into it — never straight into `db/`. This is what keeps "approve via bot inline button" and "approve via Mini App review screen" (if you build both) from silently diverging, and it's what lets the daily scheduler call `channel_access.revoke(...)` using the exact same code path a manual blogger rejection uses.
- **`scheduler/` is separate from `services/`** because it's a caller, not a capability — it decides *when*, services decide *how*.
- **One `webapp/` for both roles**, not two separate frontends — the backend already knows (from `initData` + a DB lookup) whether the caller is a blogger or a subscriber; branching in one SPA avoids duplicating the Telegram WebApp bootstrapping code.

## Architectural Patterns

### Pattern 1: Single process, single Railway service (bot + API + scheduler together)

**What:** Run the aiogram bot, the Mini App REST API, and the APScheduler jobs inside one Python process, sharing one DB connection pool.

**When to use:** Exactly this project's situation — solo developer, MVP, deploying straight to production with no staging environment. The realistic load (a handful of bloggers, each with up to ~100k *channel members* but a much smaller number of *actively paying subscribers* hitting the bot) does not justify a multi-service architecture.

**Trade-offs:** A bug in the scheduler can theoretically block the event loop and delay bot/API responses if not written carefully (use `async` jobs, not blocking calls). In exchange: one Dockerfile, one deploy, one set of logs, one thing that can be down — which matters a lot when there's no staging to catch mistakes before they hit real bloggers.

### Pattern 2: Bot runs via polling, not webhook, for MVP

**What:** Start the bot with `start_polling()` inside the same process (background asyncio task) rather than registering a Telegram webhook URL.

**When to use:** MVP with no staging, low message volume, and a developer who wants to avoid webhook-specific failure modes (wrong public URL after a Railway redeploy, TLS/routing edge cases, webhook secret token management, Telegram silently queuing/dropping updates if the webhook briefly 5xxs during a deploy).

**Trade-offs:** Polling adds a small constant latency and a slightly higher idle request rate to Telegram's servers — irrelevant at this project's scale. Webhook is the documented production-grade choice once volume or responsiveness genuinely demands it (see Scaling Considerations) — treat that migration as a one-file change (`start_polling` → webhook route registration) if it's ever needed, not something to build now.

**Example:**
```python
# app/main.py (conceptual)
async def on_startup():
    asyncio.create_task(dp.start_polling(bot))
    scheduler.add_job(daily_job.run, "cron", hour=9, minute=0)
    scheduler.add_job(monthly_job.run, "cron", day=1, hour=9, minute=0)
    scheduler.start()
```

### Pattern 3: Service layer as the only writer to the database

**What:** `bot/handlers.py` and `api/*.py` never call the DB directly — they call `services/*.py`, which own transactions and enforce invariants (e.g. "never grant access twice for the same payment", "commission rate is read from config, never hardcoded").

**When to use:** Always, in this project — it's the one pattern that pays for itself immediately given three independent entry points call the same domain logic: the bot (support forwarding, maybe review buttons), the Mini App API (everything else), and the scheduler (renewal sweep).

**Trade-offs:** Slightly more ceremony than calling the ORM directly from a route handler. Worth it here specifically because "grant/revoke channel access" and "record a confirmed payment" are exactly the kind of logic that must never have two implementations.

## Data Flow

### Key Data Flow 1 — Blogger onboarding

```
Blogger opens Mini App (via /start)
  → Mini App calls POST /api/blogger/onboard with initData
  → backend validates initData, creates blogger row
  → blogger picks their channel (must have added the bot as admin first —
    backend calls getChatMember(bot_id) to confirm, clear error if not admin yet)
  → blogger sets "about" text + price
  → backend generates unique subscription page slug
  → blogger sends their own bank "Самозанятость" payment link (bot never
    touches the money — see Constraints in PROJECT.md)
  → onboarding complete; subscription page is live
```

### Key Data Flow 2 — Subscriber payment → verification → access grant

```
Subscriber opens Mini App via blogger's unique link
  → accepts oferta (stored once, never re-asked)
  → sees price + "Оплатить" → gets blogger's payment link + instructions
  → subscriber pays DIRECTLY to blogger (money bypasses the bot entirely)
  → subscriber uploads receipt (PDF or screenshot) via Mini App
  → POST /api/subscriber/receipt → ReceiptVerification service:
        PDF  → pdfplumber.extract_text() → regex match recipient/amount/
               receipt number → dedup check on receipt_number
        image→ sha256(file bytes) → dedup check on file_hash
               (recipient/amount CANNOT be automatically verified for
               screenshots — see "Open Architectural Question" below)
  → if no explicit violation found → ChannelAccessManager.grant():
        createChatInviteLink(member_limit=1, expire_date=+24h)
        → sent to subscriber
  → regardless of outcome above, the payment record is queued into the
    blogger's manual review list (blogger has final say, cross-checking
    their own bank)
```

### Key Data Flow 3 — Blogger manual review (approve/reject)

```
Blogger opens review queue (Mini App tab, or bot inline buttons — pick one,
see Pattern 3 rationale for why both must call the same service either way)
  → "Подтверждаю" → SubscriptionService marks payment confirmed
                     (this is the row counted for monthly platform billing)
  → "Не вижу оплаты" → SubscriptionService starts a 24h resubmission window;
                        access is NOT revoked immediately (see PROJECT.md
                        requirement — false positives from bad photos
                        shouldn't punish honest subscribers)
                        → daily scheduler later revokes if window lapses
                        with no valid resubmission
```

### Key Data Flow 4 — Daily scheduler sweep

```
Cron fires once/day
  → find subscriptions expiring in 3 days → send reminder
        (copy differs by autorenew flag — see Open Architectural Question 2)
  → find subscriptions past expiry + past grace period (24-48h) → 
        ChannelAccessManager.revoke() → banChatMember
  → find pending-review payments whose 24h resubmission window lapsed →
        ChannelAccessManager.revoke()
```

### Key Data Flow 5 — Support message

```
Subscriber types message in Mini App "Поддержка" screen
  → POST /api/subscriber/support (rate-limited: reject if < N minutes since
    last message from this subscriber)
  → SupportService.forward() → Bot API sendMessage to blogger's Telegram DM,
    tagged with subscriber identity
```

### Key Data Flow 6 — Monthly platform commission billing (recursive reuse of Flow 2)

```
Cron fires monthly
  → BillingService counts CONFIRMED subscribers per blogger for the month
    × commission rate (config value, never hardcoded)
  → generates platform_invoice row, sends blogger a message with the
    PLATFORM's own payment link + amount owed
  → blogger pays directly, uploads their own receipt
  → re-enters Flow 2's verification pipeline, with "platform" as payee
    instead of a blogger — same ReceiptVerification code, same dedup logic
```

## Open Architectural Questions (flag for roadmap/planning, not resolved here)

1. **Screenshot receipts cannot be automatically checked for recipient or amount** — only PDF receipts have extractable text. `payments_research.md` §4 lists "сумма должна быть видна" as an automatic screenshot check but does not specify a mechanism (this would require OCR, which the same document elsewhere treats as explicitly out of scope for MVP simplicity). **Architectural implication:** for screenshots, the "automatic verification" stage effectively degrades to dedup-only (file-hash reuse check); recipient/amount confidence for screenshots rests entirely on the blogger's manual review step. This should be confirmed as an accepted MVP limitation before planning the receipt-verification phase, not silently built around.
2. **"Автопродление" (auto-renew) has no actual charge mechanism in the MVP payment model.** `tz_bot.md` flow 4 was written against the now-superseded "card-in-Mini-App" model (`payments_research.md` supersedes it per PROJECT.md's explicit Key Decision) and mentions "saving a payment method" — this doesn't exist in the receipt-link model. In the current model, "autorenew: on" can only mean *the bot proactively asks for a fresh receipt at renewal time*, not an automatic charge. Build the daily-reminder copy and toggle around this reality, not around card-on-file semantics.
3. **Where does the blogger's manual review UI live — Mini App screen or bot inline buttons?** Both are legitimate; `payments_research.md` §5 sketches a bot command (`/проверить`) with inline "Подтверждаю"/"Не вижу оплаты" buttons, which is *faster to build* than a Mini App queue screen and fits the bot-first admin-action pattern common in this space. The requirements doc frames blogger Mini App screens as "onboarding, settings, dashboard" — review queue isn't explicitly listed among them. **Recommendation:** start with bot inline buttons for review (cheapest to build, and it's an admin action not a subscriber-facing surface), revisit as a Mini App tab only if usage shows it's needed.

## Scaling Considerations

| Scale | Architecture Adjustments |
|-------|--------------------------|
| MVP / first bloggers (single-digit bloggers, low hundreds of paying subscribers) | Exactly the architecture above: one process, polling, SQLite-on-a-volume or small managed Postgres, local disk for receipt files. This is not premature — it's correctly sized. |
| Growth (dozens of bloggers, thousands of paying subscribers) | Switch bot from polling to webhook (Pattern 2's documented upgrade path) for responsiveness; move receipt files to object storage if disk volume becomes a deploy/backup headache; keep everything else as one service — there is still no reason to split processes at this size. |
| Scale-out territory (this product's realistic ceiling given "fitness bloggers RF, 10-100k audience each" — the bottleneck is business growth, not technical load) | Only then consider splitting the scheduler into its own worker (so a long-running monthly billing sweep can't block bot responsiveness), and revisit the "no payment provider" decision per `payments_research.md` Part 2 (split payments become worthwhile once manual review is the actual bottleneck, not the architecture). |

### Scaling Priorities

1. **First likely bottleneck: manual review queue, not infrastructure.** The blogger has to eyeball every payment against their own bank app. This is a product/process bottleneck baked into the MVP's legal/payment model (Constraints in PROJECT.md), not something more servers fix. Worth surfacing to the roadmap early: dashboard and review-queue UX quality matter more than throughput engineering at this stage.
2. **Second: SQLite-on-ephemeral-filesystem risk if that's the DB choice.** Railway containers don't persist local disk across redeploys unless a volume is explicitly mounted — this is an easy MVP mistake (silently losing all subscriber/payment data on the next deploy) worth calling out regardless of which datastore STACK.md ultimately picks.

## Anti-Patterns

### Anti-Pattern 1: Per-blogger bot instances or tokens

**What people do:** Spin up a separate bot (own BotFather token) per blogger, the way many hobby Telegram-subscription scripts work.
**Why it's wrong:** Directly contradicts the project's hard constraint ("один общий бот на всех блогеров... прямое требование ТЗ") — also multiplies deployment/ops surface for a solo developer with no staging, for zero benefit.
**Do this instead:** One bot, one webhook/polling loop, blogger identity resolved from DB by channel/telegram user id.

### Anti-Pattern 2: Bot/backend holding or moving subscriber money

**What people do:** Route payment through a bot-owned account "just to simplify reconciliation," or store card details for auto-charging.
**Why it's wrong:** Requires a payment-aggregator license the project explicitly doesn't have (PROJECT.md Constraints); this is a legal blocker, not a style preference.
**Do this instead:** Money always moves directly subscriber → blogger's own "Самозанятость" link; the bot only verifies evidence of that transfer.

### Anti-Pattern 3: Building OCR / full automated screenshot verification for MVP

**What people do:** Reach for Tesseract or a vision model to extract amount/recipient from screenshots to match the PDF-verification bar.
**Why it's wrong:** `payments_research.md` explicitly chose the simpler file-hash-dedup approach for screenshots to avoid this complexity at MVP stage; OCR adds a real accuracy/false-positive surface for a solo developer to maintain with no staging to test it against.
**Do this instead:** File-hash dedup only for screenshots; lean on the blogger's manual review for recipient/amount confidence (see Open Architectural Question 1). Revisit OCR only if manual review volume becomes the bottleneck.

### Anti-Pattern 4: Duplicating "grant/revoke access" logic between the bot handler and the scheduler

**What people do:** Write the ban/unban calls inline inside the Telegram handler for manual review, then write a *second*, slightly different version inline inside the daily cron job.
**Why it's wrong:** These two code paths WILL drift (e.g. one remembers `only_if_banned=true`, the other forgets it and force-kicks an active member) — exactly the kind of bug that's expensive to debug in production with no staging.
**Do this instead:** Both call `ChannelAccessManager.grant()` / `.revoke()` from the shared service layer (Pattern 3).

## Integration Points

### External Services

| Service | Integration Pattern | Notes |
|---------|---------------------|-------|
| Telegram Bot API | `aiogram` 3 client; polling for MVP (Pattern 2) | Bot must be added as **admin** of each blogger's channel — this is a manual one-time step by the blogger (unavoidable per Telegram's own model), verify with `getChatMember` during onboarding and again defensively before any grant/revoke call |
| Telegram Mini App (WebApp) | Frontend uses `window.Telegram.WebApp.initData`; backend validates the HMAC signature against the bot token on **every** API call, not just once at login | This is the entire authentication mechanism for the Mini App — do not trust `initDataUnsafe` client-side data for anything security-relevant |
| "Мой Налог" self-employment app | No API — subscriber exports a PDF receipt manually and uploads it | **LOW confidence / unverified in this research pass**: the exact text layout/fields of a real "Мой Налог" PDF were not sourced here. Get a real sample receipt early (first implementation phase) and build the `pdfplumber` regex against actual output, not assumptions — this is the single highest-uncertainty integration point in the whole system |
| Blogger's bank "Самозанятость" payment link | No integration at all — it's just a URL/QR the blogger pastes in during onboarding, bot never calls out to it | By design (Constraints in PROJECT.md) |

### Internal Boundaries

| Boundary | Communication | Notes |
|----------|---------------|-------|
| Bot handlers ↔ Service layer | Direct in-process function calls (same Python process) | No message queue needed at this scale — keep it simple |
| Mini App API routes ↔ Service layer | Direct in-process function calls | Same service layer as bot handlers — this is the boundary that must stay a single source of truth (Pattern 3) |
| Scheduler ↔ Service layer | Direct in-process function calls, triggered by APScheduler cron | Must be careful these are non-blocking/async so they don't stall bot responsiveness during a large daily sweep |
| Service layer ↔ Database | ORM/query layer, transactions owned here | Never bypassed by handlers/routes directly |
| Service layer ↔ Telegram Bot API (channel ops) | `ChannelAccessManager` wraps `createChatInviteLink` / `banChatMember` / `unbanChatMember` / `getChatMember` | Single wrapper so both manual-review and scheduler revocation paths are guaranteed identical (Anti-Pattern 4) |

## Sources

- [ChatInviteLink — python-telegram-bot v21.9](https://docs.python-telegram-bot.org/en/v21.9/telegram.chatinvitelink.html) — MEDIUM confidence (cross-checked across multiple search results)
- [banChatMember — aiogram 3.24.0 documentation](https://docs.aiogram.dev/en/dev-3.x/api/methods/ban_chat_member.html) — MEDIUM confidence
- [Telegram Bot API official reference](https://core.telegram.org/bots/api) — HIGH confidence (official docs)
- [WebApp — aiogram documentation](https://docs.aiogram.dev/en/latest/utils/web_app.html) — MEDIUM confidence
- [taiga-labs/telegram-miniapp-template (aiogram3 + FastAPI + Vanilla JS)](https://github.com/taiga-labs/telegram-miniapp-template) — MEDIUM confidence, reference pattern for combined bot+Mini-App-backend structure
- [MrConsoleka/aiogram-miniapp-template](https://github.com/MrConsoleka/aiogram-miniapp-template) — MEDIUM confidence, reference pattern
- [iCodeCraft/telegram-init-data (Python initData validation library)](https://github.com/iCodeCraft/telegram-init-data) — MEDIUM confidence
- [pdfplumber (jsvine)](https://github.com/jsvine/pdfplumber) — MEDIUM confidence (official repo)
- [Duplicate image detection with perceptual hashing in Python](https://benhoyt.com/writings/duplicate-image-detection/) — MEDIUM confidence
- Project source docs (read directly, not web research): `/Users/tema/Desktop/payments_research.md`, `/Users/tema/Desktop/tz_bot.md`, `/Users/tema/Desktop/feature_table_subscription_bot.md`, `/Users/tema/Desktop/subscription_bot/.planning/PROJECT.md` — HIGH confidence (primary source of truth for this project's actual requirements/decisions)

---
*Architecture research for: Telegram subscription bot + Mini App (multi-blogger platform)*
*Researched: 2026-07-10*
