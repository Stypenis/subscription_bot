# Subscription Bot

Единый Telegram-бот платных подписок для блогеров. Подписчик платит — мгновенно
получает доступ к закрытому каналу блогера; перестаёт платить или отменяет —
доступ автоматически закрывается. Блогер подключает канал за пару шагов и
получает готовую подписную страницу (Mini App) с автоматической выдачей/отзывом
доступа.

This repo currently implements Phase 1 Plan 01 — the **Walking Skeleton**:
a blogger adds the bot as channel admin, opens the Mini App, and sees that
channel in a list (or add-admin instructions if the list is empty). See
`.planning/phases/01-blogger-onboarding-subscription-page/SKELETON.md` for
the full architectural contract.

## Stack

Python 3.12 · aiogram 3.29.1 (webhook mode) · FastAPI 0.139.0 · Uvicorn
(single worker) · PostgreSQL 16 + SQLAlchemy 2.0 async + asyncpg · Alembic ·
vanilla HTML/CSS/JS + `telegram-web-app.js` (no frontend framework/build step).

One process serves the Telegram webhook, the Mini App JSON API, and the Mini
App's static frontend — same-origin, no CORS.

## Local development

### 1. Python 3.12 environment

The system default Python may be a newer release; this project targets 3.12
specifically (see `.claude/CLAUDE.md`). On macOS with Homebrew:

```bash
brew install python@3.12
/opt/homebrew/bin/python3.12 -m venv .venv
source .venv/bin/activate
python --version   # should print 3.12.x
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Postgres (local dev)

Run Postgres 16 via Docker (no local server required):

```bash
docker run -d --name subscription_bot_pg \
  -e POSTGRES_USER=subbot -e POSTGRES_PASSWORD=subbot -e POSTGRES_DB=subbot \
  -p 5432:5432 postgres:16

docker exec subscription_bot_pg psql -U subbot -d subbot -c "CREATE DATABASE subbot_dev;"
```

Alternatively, point `DATABASE_URL` at a Railway-provisioned dev database
(Railway dashboard -> Postgres plugin -> Connect -> copy the connection
string, then change the scheme to `postgresql+asyncpg://`).

### 4. Configure environment variables

```bash
cp .env.example .env
```

Fill in `.env`:

| Variable | Where to get it |
|---|---|
| `BOT_TOKEN` | BotFather -> your bot -> API Token |
| `BOT_USERNAME` | BotFather -> your bot -> username (no `@`) |
| `WEBHOOK_SECRET` | Generate locally: `python -c "import secrets;print(secrets.token_urlsafe(32))"` |
| `DATABASE_URL` | `postgresql+asyncpg://subbot:subbot@localhost:5432/subbot_dev` (local Docker Postgres above), or the Railway connection string |
| `PLATFORM_COMMISSION` | e.g. `10` — configurable per-confirmed-subscriber commission rate (₽), never hardcoded (BILL-01) |
| `PLATFORM_PAYMENT_LINK` | The platform's own payment link (same scheme a blogger's own payment link uses — a link + receipt, no payment-provider integration). Carried verbatim in the monthly commission invoice DM (BILL-02). |
| `PLATFORM_ADMIN_TELEGRAM_ID` | The platform admin's Telegram user id (a plain integer, e.g. from `@userinfobot`). Receives the retargeted commission-receipt review-queue DM instead of a blogger (D-02) — required for that DM to be sent at all; the app boots fine without it, but a commission receipt then has no reviewer to notify. |
| `PUBLIC_BASE_URL` | Optional. Your app's own public HTTPS base URL, no trailing slash (e.g. the Railway domain in production). When set, the app self-registers the Telegram webhook — with the correct `allowed_updates` (see step 7) — at every startup, so a redeploy can never silently drift back to the wrong update set. Leave unset locally if you're using a tunnel whose URL changes every run; step 7's manual curl is the fallback in that case. |

### 5. Apply database migrations

```bash
alembic upgrade head
```

`alembic revision --autogenerate` is used after any model change in
`app/db/models.py` — always review the generated migration before applying it.

### 6. Run the app

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

Single worker is intentional (see SKELETON.md) — bot state and future
in-process scheduling assume one process.

### 7. Expose it over HTTPS and register the Telegram webhook

Telegram webhooks require a public HTTPS URL even in development — use a
tunnel instead of switching to polling mode, so dev behavior matches
production:

```bash
# in a separate terminal
ngrok http 8000
# or: cloudflared tunnel --url http://localhost:8000
```

Then register the webhook (replace `<TUNNEL_HOST>` and the values from `.env`):

```bash
curl -X POST "https://api.telegram.org/bot<BOT_TOKEN>/setWebhook" \
  -d "url=https://<TUNNEL_HOST>/webhook/telegram/<WEBHOOK_SECRET>" \
  -d "allowed_updates=[\"message\",\"my_chat_member\",\"chat_member\",\"callback_query\"]"
```

**Important — always pass `allowed_updates` explicitly.** Telegram's default
`allowed_updates` set (used whenever `setWebhook` is called without this
parameter) excludes `chat_member` — only `my_chat_member` is delivered by
default. `chat_member` is what the join-detection handler
(`app/bot/handlers.py::on_subscriber_joined`) needs to auto-revoke a
subscriber's single-use invite link the instant they join; omitting
`allowed_updates` silently disables that (no error, the handler is
registered correctly in code, it just never receives events — this was a
real, previously-undetected bug, fixed in Phase 2 Plan 04). The app also
self-registers this same webhook (with the same `allowed_updates`) at
startup whenever `PUBLIC_BASE_URL` is set (see step 4/Railway deployment
below) — this manual curl is the fallback / one-time local-dev bootstrap for
when that env var isn't configured (e.g. a tunnel URL that changes every
run).

Verify it registered correctly:

```bash
curl "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
```

### 8. One-time BotFather setup (Mini App menu button)

In BotFather -> `/mybots` -> your bot -> **Bot Settings** -> **Menu Button /
Configure Mini App**, point it at your deployed base URL (the tunnel URL
locally, the Railway URL in production) so tapping the Menu Button launches
the Mini App.

This Menu Button step alone is **not** enough for bare `t.me/<bot>?startapp=<slug>`
links (the published subscription page URL) to launch the Mini App — those
links additionally require enabling the bot's **Main Mini App**: BotFather ->
`/mybots` -> your bot -> **Bot Settings** -> **Configure Mini App** -> **Enable
Mini App**. Without this second sub-step, a bare `startapp` link silently
falls back to opening a plain chat with the bot instead of the Mini App.

### 9. Try it

1. Open your bot in Telegram, tap the Menu Button to launch the Mini App.
2. Add the bot as admin to a test channel (Telegram channel settings ->
   Administrators -> Add Administrator -> your bot).
3. Reopen the Mini App — the channel should appear in the list with a
   checkmark.
4. Remove the bot's admin rights, reopen — the channel disappears.
5. With no admin channels at all, the Mini App shows "Каналов пока нет" and
   the add-admin instructions instead of a blank list (D-05).

## Running tests

Tests use a disposable local Postgres database (`subbot_test`) and mock all
Telegram Bot API calls — they never hit real Telegram or your dev database.

```bash
docker exec subscription_bot_pg psql -U subbot -d subbot -c "CREATE DATABASE subbot_test;"
python -m pytest tests/ -q
```

`tests/conftest.py` sets `BOT_TOKEN`/`DATABASE_URL`/etc. to test-only values
before importing any `app.*` module, and signs Telegram WebApp `initData`
using the same HMAC scheme `aiogram.utils.web_app.safe_parse_webapp_init_data`
validates against.

## Railway deployment

1. Create a new Railway project, add a **Postgres** plugin (connection string
   injected automatically as an env var — convert its scheme to
   `postgresql+asyncpg://` for `DATABASE_URL`).
2. Add a **web service** from this repo:
   - Start command: `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`
   - Env vars: `BOT_TOKEN`, `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`, `PLATFORM_COMMISSION`, `PLATFORM_PAYMENT_LINK`, `PLATFORM_ADMIN_TELEGRAM_ID`, `PUBLIC_BASE_URL` (set this to the Railway-assigned HTTPS domain, e.g. `https://<project>.up.railway.app` — enables the self-healing webhook registration below)
3. Once deployed, the app registers its own webhook at startup (with the
   correct `allowed_updates`, including `chat_member` — see step 7) as long
   as `PUBLIC_BASE_URL` is set. If you'd rather do it manually the first
   time (or `PUBLIC_BASE_URL` isn't set), run the same `setWebhook` curl as
   step 7 above with `<TUNNEL_HOST>` replaced by the Railway domain — just
   remember to keep the `allowed_updates` parameter, or `chat_member` join
   events silently stop being delivered. Also set the BotFather Menu Button /
   Configure Mini App URL to the same domain (step 8).
4. Add a **Cron Job service** from this repo for the PAY-06 resubmission
   sweep:
   - Command: `python -m app.jobs.sweep_resubmissions`
   - Schedule: e.g. `0 * * * *` (hourly — comfortably above Railway Cron
     Jobs' 5-minute minimum granularity; schedule runs in UTC). The command
     runs the sweep once and exits, per Railway's must-exit-on-completion
     constraint for Cron Jobs.
   - Env vars: the same ones the web service uses — `BOT_TOKEN`,
     `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`, `PLATFORM_COMMISSION`
     — so the Cron Job shares the same database and bot identity as the web
     service.
   - This is what actually enforces PAY-06's 24-hour resubmission window in
     production: a rejected subscriber who never resubmits loses channel
     access when this job next runs.
5. Add a second **Cron Job service** from this repo for the RENEW-01/02/03
   daily renewal sweep:
   - Command: `python -m app.jobs.sweep_renewals`
   - Schedule: e.g. `0 6 * * *` (once daily, comfortably above Railway Cron
     Jobs' 5-minute minimum granularity; schedule runs in UTC). The command
     runs all four renewal sweeps once, in order, and exits, per Railway's
     must-exit-on-completion constraint for Cron Jobs.
   - Env vars: the same ones the web service uses — `BOT_TOKEN`,
     `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`, `PLATFORM_COMMISSION`
     — so the Cron Job shares the same database and bot identity as the web
     service.
   - This is what actually sends the 3-day reminder (RENEW-01), sends the
     day-before renewal-payment request for auto-renew-ON subscribers
     (RENEW-02), moves an expired-but-unrenewed subscription into its 24h
     grace period (RENEW-03 start), and revokes access once that grace
     period lapses with no valid renewal receipt (RENEW-03 terminal) in
     production.
6. Add a third **Cron Job service** from this repo for the BILL-01/02
   monthly platform commission billing sweep:
   - Command: `python -m app.jobs.sweep_billing`
   - Schedule: e.g. `0 7 1 * *` (once a month, the 1st at 07:00 UTC —
     comfortably above Railway Cron Jobs' 5-minute minimum granularity).
     The command runs the monthly sweep once and exits, per Railway's
     must-exit-on-completion constraint for Cron Jobs.
   - Env vars: the same ones the web service uses — `BOT_TOKEN`,
     `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`, `PLATFORM_COMMISSION`,
     `PLATFORM_PAYMENT_LINK`, `PLATFORM_ADMIN_TELEGRAM_ID` — so the Cron Job
     shares the same database and bot identity as the web service.
   - This is what actually tallies each blogger's confirmed subscriber
     payments for the prior calendar month and issues a commission invoice
     (BILL-01), idempotently (BILL-02), in production. A blogger's paid
     commission receipt then flows through the ordinary
     `commission_receipt_router`/review-queue path (D-02) — no separate
     Cron Job needed for that half.

## Project layout

```
app/
├── config.py            # pydantic-settings env config
├── db/
│   ├── base.py           # declarative Base
│   ├── session.py        # async engine/session
│   └── models.py         # Blogger, BotChannelMembership
├── bot/
│   ├── bot.py             # aiogram Bot + Dispatcher
│   └── handlers.py        # my_chat_member handlers (channel discovery)
├── api/
│   ├── deps.py            # initData auth dependency
│   └── blogger.py         # GET /api/blogger/channels
├── services/
│   └── channel_service.py # upsert_membership, is_still_admin
└── main.py                 # FastAPI app, webhook route, static mount
frontend/                   # vanilla Mini App (Screen 1: channel picker)
alembic/                    # migrations
tests/                      # pytest + pytest-asyncio, mocked Telegram calls
```
