<!-- GSD:project-start source:PROJECT.md -->

## Project

**Subscription Bot**

Единый Telegram-бот платных подписок для блогеров (аудитория — фитнес-блогеры РФ, 10–100 тыс. подписчиков), не отдельный инстанс на каждого блогера. Интерфейс подписчика — Mini App (не переписка сообщениями): оферта, оплата, личный кабинет, поддержка — всё внутри неё. Блогер подключает свой канал за пару шагов и получает готовую подписную страницу с автоматической выдачей/отзывом доступа и дашбордом по выручке и подписчикам.

**Core Value:** Подписчик платит — мгновенно получает доступ к закрытому каналу блогера; перестаёт платить или отменяет — доступ автоматически закрывается. Вся рутина (проверка оплаты, продление, выдача/отзыв доступа) автоматизирована, блогеру не нужно вручную администрировать подписчиков.

### Constraints

- **Юрисдикция**: РФ — модель оплаты MVP опирается на самозанятость и 115-ФЗ (риск блокировки счёта за регулярные переводы физлицам без чеков); не переносится на другие страны без пересмотра
- **Архитектура**: платформенный бот остаётся панелью управления блогера; с Phase 5 (подтверждено с Вовой 2026-08-01) каждый блогер дополнительно подключает собственного, обращённого к подписчикам бота — это уже не единый общий бот на всех блогеров
- **Платежи**: бот не держит и не переводит деньги сам — юридически требует лицензии платёжного агрегатора, которой нет; деньги идут напрямую по платёжной ссылке блогера
- **Комиссия**: платформенная комиссия за подписчика должна быть изменяемым параметром, не захардкожена — прямое требование пользователя (10 июля)
- **Deliverable**: видео/скринкаст + Miro-граф сценариев (не линейный флоу) — формат, которого явно ждёт Вова

<!-- GSD:project-end -->

<!-- GSD:stack-start source:research/STACK.md -->

## Technology Stack

## Recommended Stack

### Core Technologies

| Technology | Version | Purpose | Why Recommended |
|------------|---------|---------|-----------------|
| Python | 3.12 | Runtime | FastAPI 0.139 requires 3.10+ and now supports 3.14, but 3.12 is the mature, widely-supported choice on Railway — avoid being an early adopter on 3.14 for a project with no need for its features. |
| aiogram | 3.29.1 | Telegram Bot API framework (bot logic, webhook handling, admin actions on channels) | Async-only since v3, which matches an async FastAPI + SQLAlchemy 2.0 stack end-to-end (no sync/async impedance mismatch). Critically, aiogram ships built-in `safe_parse_webapp_init_data()` / `check_webapp_signature()` utilities for validating Telegram Mini App `initData` — exactly the auth mechanism this project needs between the Mini App frontend and backend. python-telegram-bot is more widely used overall, but doesn't offer this out of the box and mixes sync/async APIs, which adds friction with an async web framework. |
| FastAPI | 0.139.0 | Mini App backend API (offer acceptance, payment/receipt upload, subscriber cabinet, blogger dashboard, config endpoints) | Async-native, typed via Pydantic v2, and the natural home for validating Mini App `initData` server-side and serving JSON to the Mini App frontend. Same async runtime as aiogram — both can run in one process/event loop, avoiding a second language or framework. |
| Uvicorn | 0.51.0 | ASGI server for FastAPI | Standard production server for FastAPI; run with `--workers 1` initially (see Architecture note on why not to scale workers naively with in-process schedulers/bot state). |
| PostgreSQL | 16+ (Railway managed) | Primary datastore (bloggers, channels, subscribers, subscriptions, payments/receipts, platform invoices) | This is a genuinely multi-tenant relational system (many bloggers × many subscribers × payments × receipts, with foreign keys and cross-table queries for the dashboard). It also has concurrent writers by design: the webhook process, the daily renewal-check job, and blogger manual-review actions all write at the same time. SQLite is fine for single-user pet projects (mood-bot precedent) but is the wrong tool here — file-level locking under concurrent writers, and Railway's ephemeral filesystem means SQLite data disappears on redeploy unless a persistent volume is explicitly attached. Railway provisions Postgres with one click and it's the default expectation for this class of app. |
| SQLAlchemy | 2.0.51 | ORM / async database access | Native async support (`create_async_engine`, `AsyncSession`) pairs directly with FastAPI's async request handlers and with `asyncpg`. Gives typed models for the multi-tenant schema (blogger, channel, subscriber, subscription, payment) instead of hand-written SQL scattered across handlers. |
| asyncpg | 0.31.0 | Async PostgreSQL driver | Required by SQLAlchemy's async engine for Postgres; noticeably faster than `psycopg2` under async load. |
| Alembic | 1.18.5 | Database migrations | Standard companion to SQLAlchemy; needed because the schema will evolve (e.g. adding promo codes, multiple tariffs later per Out of Scope items) without hand-editing production tables. |

### Supporting Libraries

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pdfplumber | 0.11.10 | Extract text from "Мой налог" PDF receipts | «Мой налог» PDF receipts are text-based, not scanned images — `pdfplumber` (built on `pdfminer.six`) pulls text directly without OCR. Use it to regex out получатель, сумма, номер чека for the automatic checks in `payments_research.md` §4. |
| Pillow | 12.3.0 | Open/validate uploaded screenshot images | Needed to confirm an uploaded file is actually a readable image before processing, and as a dependency for any future image handling (e.g. dashboard charts export). Not for OCR — screenshots aren't parsed for text per the spec (message timestamp is used instead of a date on the image). |
| `hashlib` (stdlib) | — | Exact reuse detection for screenshot receipts | The spec explicitly wants literal-reuse detection ("хэш файла") for screenshots, not similarity detection. `hashlib.sha256(file_bytes).hexdigest()` stored per subscriber/blogger is sufficient and deterministic. **Do not reach for `imagehash`/perceptual hashing here** — see "What NOT to Use". |
| APScheduler | 3.11.3 | Local/dev-time scheduling, or fallback if not using Railway Cron | Useful for running the daily renewal-check loop locally without needing a second Railway service. In production, prefer Railway's native Cron Jobs (see Architecture below) so the check doesn't depend on a long-lived process staying up. |
| Jinja2 (via `fastapi.templating` / Starlette) | bundled with FastAPI | Server-render the Mini App's `index.html` shell if any per-blogger dynamic values are needed at load time (e.g. Telegram `og:` meta, blogger name in the page title) | Only needed if the Mini App entry page must be personalized before JS runs; otherwise serve it as a static file via `StaticFiles`. |
| httpx | 0.28.1 | Any outbound HTTP calls outside of aiogram's own Telegram API client | Not core to MVP (no external payment provider), but keep it available for lightweight future needs (e.g. calling FNS/ФНС receipt-verification APIs if that's ever added) rather than adding `requests` (sync) into an async codebase. |
| python-dotenv | 1.2.2 | Local `.env` loading for dev | Matches the pattern already used in `idea_bot`/mood-bot; production config comes from Railway environment variables, not `.env`. |
| pydantic | 2.13.4 | Request/response schemas, config validation | Ships with FastAPI; use `BaseSettings` (via `pydantic-settings`) for typed environment config (bot token, DB URL, platform commission %). |
| pytest + pytest-asyncio | latest | Test suite for bot handlers, FastAPI routes, receipt-parsing logic | Matches the `idea_bot` precedent of a dedicated mocked test suite (`test_server.py`) run after every change — do the same here, mocking Telegram Bot API calls so tests don't hit real chats/channels. |

### Development Tools

| Tool | Purpose | Notes |
|------|---------|-------|
| Railway | Hosting (web service + Postgres + Cron Job) | Same platform as prior projects (`idea_bot`, mood-bot) — team already knows the deploy flow. Railway Cron Jobs have a 5-minute minimum granularity and must exit on completion; fine for a once-daily renewal check. |
| Railway Postgres plugin | Managed database | One-click provisioning, connection string injected as env var automatically. |
| ngrok / Cloudflare Tunnel (dev only) | Expose local FastAPI server for Telegram webhook testing | Telegram webhooks require a public HTTPS URL even in development; use a tunnel locally instead of switching to polling mode, so dev behavior matches production. |
| Alembic CLI | Generate/apply migrations | `alembic revision --autogenerate` after each model change, review the generated migration before applying. |

## Installation

# Core

# Supporting

# Dev dependencies

## Alternatives Considered

| Recommended | Alternative | When to Use Alternative |
|--------------|-------------|--------------------------|
| aiogram 3.x | python-telegram-bot 21.x | If the team is already fluent in PTB, or wants an easier gradual sync→async migration path. It's the more popular library overall and well-maintained, but requires hand-rolling Mini App `initData` validation that aiogram provides out of the box. |
| PostgreSQL | SQLite (+ Litestream for backups) | If this were staying a single-blogger, low-concurrency pet project (like mood-bot) rather than a genuinely multi-tenant product with concurrent writers. Not a good fit here given the stated scale (many bloggers, 10-100k audience each). |
| Railway Cron Job for daily checks | APScheduler running inside the FastAPI process | If deploying somewhere without native cron support, or for local development. In production, an in-process scheduler ties the job to the web process's uptime/restarts and complicates running more than one web replica (duplicate job firing) — a separate Cron Job service avoids that entirely. |
| FastAPI serving the Mini App static files itself | GitHub Pages (as used in `idea_bot`) | GitHub Pages worked for `idea_bot` because its Mini App was stateless/public (no login, no per-user data). This project's Mini App needs authenticated, per-user screens (subscriber cabinet, blogger dashboard) gated by Telegram `initData` — serving from the same FastAPI app avoids CORS complexity and keeps auth same-origin. Two repos/deploys (GitHub Pages + Railway) also means keeping `API_BASE_URL` in sync manually, an extra failure mode not worth it here. |
| Webhook mode for the bot | Long polling (as used in `idea_bot`'s `bot.py` worker) | Long polling is simpler to start locally, but wastes a permanently-open connection per replica and doesn't scale well for a bot meant to serve many bloggers' subscriber traffic. Webhook mode lets the same FastAPI process receive Telegram updates on a route (e.g. `POST /webhook/telegram`) instead of running a second always-on worker process — one Railway service instead of two. |
| `hashlib.sha256` for screenshot dedup | `imagehash` (perceptual hashing) | Only if the anti-fraud requirement changes from "was this exact file already used" to "is this a near-duplicate/edited version of a previously used image" — not what the current spec asks for. |

## What NOT to Use

| Avoid | Why | Use Instead |
|-------|-----|--------------|
| Celery + Redis/RabbitMQ for the daily renewal check | A message-broker-backed distributed task queue is built for high-throughput, multi-worker job dispatch. This project needs one job, once a day, querying one database — Celery adds an entire extra service (broker) and ops surface with no corresponding benefit at this scale. | APScheduler (dev) or Railway Cron Job (prod) |
| SQLite for this project | Multi-tenant relational data with concurrent writers (webhook handler + daily job + blogger manual review) and Railway's ephemeral filesystem make SQLite a liability here, unlike in the single-user mood-bot precedent. | PostgreSQL (Railway managed) |
| `imagehash`/perceptual hashing for receipt-screenshot dedup | Perceptual hashing detects *visual similarity*, which can both false-positive (two different receipts that happen to look alike) and behave unpredictably for the literal "was this exact file reused" anti-fraud check the spec asks for. | `hashlib.sha256` over the raw uploaded bytes |
| Hand-rolled HMAC validation of Telegram `initData` | Telegram's `initData` signature scheme (HMAC-SHA256 keyed by `HMAC-SHA256("WebAppData", bot_token)`) is easy to get subtly wrong (field ordering, encoding), and a wrong implementation is a real auth bypass risk. aiogram already ships tested utilities for this. | `aiogram.utils.web_app.safe_parse_webapp_init_data()` / `check_webapp_signature()` |
| Any payment-provider SDK (ЮKassa, Prodamus, Robokassa) in the MVP | Explicitly out of scope per `PROJECT.md` — MVP pays via the blogger's own existing payment link + manually/programmatically verified receipt, not an integrated payment API. Pulling in a provider SDK now adds unused surface area and signals the wrong architecture to whoever reads the codebase next. | No SDK; store the blogger's payment link as plain text/URL, verify receipts as described above. Revisit Robokassa split-payments (see Phase 2 note below) only when the manual-review model becomes the bottleneck. |
| Long-lived in-process APScheduler as the *only* production scheduling mechanism | Ties job execution to the web process's lifecycle; if you ever run more than one web replica, an in-process scheduler fires the job once per replica (duplicate notifications/renewals) unless you add locking. | Railway Cron Job as a separate, single-instance service |

## Stack Patterns by Variant

- Introduce Robokassa split payments (`CreateV2`) so the platform commission is deducted automatically at transaction time.
- This requires each blogger and the platform to have their own Robokassa "shop"/ShopID and pre-approval from Robokassa for split payments (Beta feature, approval timeline unclear per `payments_research.md`).
- Add the Robokassa SDK/API client only at that point — do not pre-build for it in the MVP schema beyond keeping payment records extensible (e.g. a `payment_method` field that can later hold `"manual_receipt"` vs `"robokassa_split"`).
- MVP: store uploaded receipt files (PDF/screenshot) directly as `bytea` in Postgres — simplest possible option, no third-party storage integration, acceptable at MVP volume (screenshots/PDFs per subscriber per month, not per-request media).
- Later: move to S3-compatible object storage (e.g. Cloudflare R2, Backblaze B2) if the database grows uncomfortably large; keep only the hash/чек-number and a storage key in Postgres.
- Use vanilla HTML/CSS/JS with the official `telegram-web-app.js` script (same approach as `idea_bot`) — no build step, no framework, matches the team's current Python-first skill level and keeps the whole stack in two languages (Python + plain JS) instead of three.
- Do not reach for React/Vue/a bundler unless the dashboard's data-heavy views (charts, tables) genuinely outgrow what vanilla JS + a small charting library can handle cleanly.

## Version Compatibility

| Package A | Compatible With | Notes |
|-----------|------------------|-------|
| fastapi==0.139.0 | pydantic==2.13.4 (bundled) | FastAPI 0.139 requires Pydantic v2; do not pin an older Pydantic v1 unless you also pin an older FastAPI. |
| fastapi==0.139.0 | python>=3.10 | FastAPI dropped Python 3.8 support in recent releases; project should target 3.12. |
| sqlalchemy==2.0.51 | asyncpg==0.31.0 | Use the `postgresql+asyncpg://` dialect URL; do not mix with `psycopg2` (sync) in the same async engine. |
| aiogram==3.29.1 | pydantic v2 | aiogram 3.x types are Pydantic models; use `model_validate()` not the removed `to_object()`/`to_python()` from aiogram 2.x. |
| aiogram (webhook mode) | FastAPI/Starlette route | aiogram doesn't require its own web server for webhooks — feed raw update JSON from a FastAPI `POST` route into `Dispatcher.feed_webhook_update()` (or `feed_update`), letting one Uvicorn process serve both the Telegram webhook and the Mini App API. |

## Sources

- PyPI JSON API (`pypi.org/pypi/<package>/json`) — direct version lookups for aiogram, fastapi, uvicorn, sqlalchemy, alembic, apscheduler, pdfplumber, aiosqlite, asyncpg, pydantic, imagehash, pillow, python-dotenv, httpx. Confidence: HIGH (official registry, live-checked 2026-07-10).
- aiogram official docs (`docs.aiogram.dev`) — WebApp utilities (`safe_parse_webapp_init_data`, `check_webapp_signature`), migration FAQ 2.x→3.0, changelog. Confidence: MEDIUM-HIGH (official project docs via web search).
- FastAPI official release notes (`fastapi.tiangolo.com/release-notes`) — Python version support, Pydantic v1/v2 mixing. Confidence: MEDIUM-HIGH.
- Railway official docs (`docs.railway.com/cron-jobs`, `/guides/cron-workers-queues`, `/services`) — Cron Job constraints (5-min minimum, UTC, must exit on completion), worker vs cron vs persistent service guidance. Confidence: MEDIUM (official docs via web search, not directly fetched).
- Telegram Bot API reference via aiogram/python-telegram-bot doc mirrors — `createChatInviteLink` `member_limit`, `banChatMember`/`unbanChatMember` kick pattern. Confidence: MEDIUM.
- Community comparison articles (Leapcell, various Medium/dev.to posts) on APScheduler vs Celery Beat, SQLite vs Postgres multi-tenancy, SQLAlchemy 2.0 + FastAPI patterns. Confidence: MEDIUM (aggregated, cross-checked across multiple independent sources, consistent conclusions).
- `/Users/tema/Desktop/payments_research.md` — project-specific payment/receipt-verification flow that directly drove the pdfplumber/hashlib recommendations and the Phase 2 Robokassa note. Confidence: HIGH (primary project source, not external).
- `~/Desktop/idea_bot` (prior project, read directly) — precedent for Railway deployment shape (`Procfile`, worker+web split) and vanilla-JS Mini App approach; used as a baseline to explicitly deviate from where this project's requirements differ (webhook vs polling, FastAPI-served vs GitHub-Pages-served frontend).

<!-- GSD:stack-end -->

<!-- GSD:conventions-start source:CONVENTIONS.md -->

## Conventions

Conventions not yet established. Will populate as patterns emerge during development.
<!-- GSD:conventions-end -->

<!-- GSD:architecture-start source:ARCHITECTURE.md -->

## Architecture

Architecture not yet mapped. Follow existing patterns found in the codebase.
<!-- GSD:architecture-end -->

<!-- GSD:skills-start source:skills/ -->

## Project Skills

No project skills found. Add skills to any of: `.claude/skills/`, `.agents/skills/`, `.cursor/skills/`, `.github/skills/`, or `.codex/skills/` with a `SKILL.md` index file.
<!-- GSD:skills-end -->

<!-- GSD:workflow-start source:GSD defaults -->

## GSD Workflow Enforcement

Before using Edit, Write, or other file-changing tools, start work through a GSD command so planning artifacts and execution context stay in sync.

Use these entry points:

- `/gsd-quick` for small fixes, doc updates, and ad-hoc tasks
- `/gsd-debug` for investigation and bug fixing
- `/gsd-execute-phase` for planned phase work

Do not make direct repo edits outside a GSD workflow unless the user explicitly asks to bypass it.
<!-- GSD:workflow-end -->

<!-- GSD:profile-start -->

## Developer Profile

> Profile not yet configured. Run `/gsd-profile-user` to generate your developer profile.
> This section is managed by `generate-claude-profile` -- do not edit manually.
<!-- GSD:profile-end -->
# graphify
- **graphify** (`.claude/skills/graphify/SKILL.md`) - any input to knowledge graph. Trigger: `/graphify`
When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.
