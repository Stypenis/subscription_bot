# Walking Skeleton — Subscription Bot

**Phase:** 1
**Generated:** 2026-07-11

## Capability Proven End-to-End

A blogger who has added the shared bot as an admin to their Telegram channel can open the Mini App (authenticated via Telegram `initData`) and see that channel in a "your channels" list served by the deployed app — proving the bot receives Telegram events, persists them to Postgres, reads them back through an authenticated FastAPI endpoint, and renders them in the Mini App.

This one capability exercises every layer the rest of the project builds on: aiogram webhook ingestion → Postgres write (`my_chat_member` → `bot_channel_memberships`) → Postgres read → `initData`-authenticated FastAPI route → vanilla-JS Mini App → dev deployment.

## Architectural Decisions

| Decision | Choice | Rationale |
|---|---|---|
| Runtime | Python 3.12 (venv/pyenv, NOT system 3.14) | STACK.md: avoid early-adopting 3.14; FastAPI 0.139 needs ≥3.10. System default is 3.14.4 — pin a 3.12 venv. |
| Bot framework | aiogram 3.29.1 (webhook mode, in-process) | Ships `safe_parse_webapp_init_data()` for Mini App auth; async matches FastAPI. Webhook fed from a FastAPI route — one Railway service, not a separate polling worker. |
| Web framework | FastAPI 0.139.0 + Uvicorn 0.51.0 (`--workers 1`) | Async-native, serves both the Telegram webhook route and the Mini App API/static files same-origin (no CORS). Single worker because bot state + future in-process scheduling assume one process. |
| Data layer | PostgreSQL 16 + SQLAlchemy 2.0.51 async + asyncpg 0.31.0 | Multi-tenant relational data with concurrent writers (webhook + future cron + manual review). SQLite rejected (ephemeral FS, file locking). `postgresql+asyncpg://` dialect. |
| Migrations | Alembic 1.18.5 (`--autogenerate`, reviewed before apply) | Schema will evolve; no hand-editing production tables. `alembic init` is part of Plan 01. |
| Auth | Telegram `initData` HMAC (via aiogram util) — no sessions/cookies | Every Mini App API call independently authenticated from a fresh `initData` header. No server session model (ASVS V3 N/A). Never hand-roll the HMAC (auth-bypass risk); never trust `initDataUnsafe`. |
| Config | pydantic-settings `BaseSettings` from env | Bot token, DB URL, bot username, webhook secret, platform commission — typed env config. `.env` for local (python-dotenv), Railway env vars in prod. |
| Frontend | Vanilla HTML/CSS/JS + official `telegram-web-app.js`, served by FastAPI `StaticFiles`/Jinja2 | No build step, no framework (matches team skill + `.claude/CLAUDE.md` stack lock). Served same-origin from FastAPI so `initData` auth stays same-origin. |
| Deployment | Railway (web service + Postgres plugin); local dev via HTTPS tunnel (ngrok/Cloudflare) + `setWebhook` | Same platform as prior projects. Webhooks need public HTTPS even in dev — use a tunnel, don't switch to polling, so dev matches prod. |
| Directory layout | `app/{bot,api,services,db}/` + `frontend/` static + `alembic/` | Matches `.planning/research/ARCHITECTURE.md` and 01-RESEARCH.md "Recommended Project Structure". Later phases populate, never redefine, this tree. |

## Stack Touched in Phase 1

- [x] Project scaffold — `app/` package tree, `requirements.txt` (pinned), pydantic-settings config, `.env.example`, Alembic init, pytest + pytest-asyncio
- [x] Routing — `POST /webhook/telegram/{secret}` (aiogram), `GET /api/blogger/channels` (Mini App API), static Mini App at `/`
- [x] Database — real write (`my_chat_member` upserts `bot_channel_memberships`) AND real read (`GET /api/blogger/channels` queries it)
- [x] UI — Mini App channel picker (Screen 1) calls the API with `initData` and renders the list / add-admin empty-state
- [x] Deployment — Railway web + Postgres, documented local full-stack run (tunnel + `setWebhook`)

## Out of Scope (Deferred to Later Slices)

Explicit, to prevent re-litigating Phase 1's minimalism:

- About-text, price, live channel-photo preview → Plan 02
- Channel *linking* to a blogger (unique-constraint claim), photo byte-caching, publish, slug/deep-link, self-attestation, payment-link capture → Plan 03
- Settings screen, price editing, compliance payment-gate, ownership-restricted mutations → Plan 04
- Everything subscriber-facing (offer, payment, receipts, access, cabinet, dashboard, billing) → Phases 2–4
- Any external registry (ФНС) call — self-attestation only, forever in MVP (D-01)
- Perceptual/anti-fraud hashing, payment-provider SDKs — not this milestone's model

## Subsequent Slice Plan

Each later plan/phase adds one vertical slice on top of this skeleton without changing the decisions above:

- Plan 02 (Phase 1): blogger enters about + price, sees live channel name/photo preview
- Plan 03 (Phase 1): blogger adds payment link + ИНН self-attestation and publishes → gets a shareable `t.me/<bot>?startapp=<slug>` page
- Plan 04 (Phase 1): blogger edits price from settings; payment acceptance gated server-side on compliance
- Phase 2: subscriber accepts offer, pays via the blogger's link, submits a receipt, gets automatic channel access
- Phase 3: subscriber self-manages subscription; reminders / grace / revocation run automatically
- Phase 4: blogger revenue/churn dashboard + support; platform bills its own commission
