# Deploying to Railway

Step-by-step checklist for a human to run. Nothing here has been executed —
`railway` CLI is not logged in on this machine yet, and none of this should
run unattended against a real Railway project.

This complements the high-level "Railway deployment" section already in
`README.md`; this file gives the exact commands in order, including the
`railway login`/`railway init` bootstrap steps README doesn't cover.

## 0. Prerequisites

- Railway CLI installed (`railway --version` — confirmed present locally,
  v5.23.3).
- A Telegram bot created via BotFather (bot token + username already in
  hand, or create one now).

## 1. Log in

```bash
railway login
```

Opens a browser window for auth. This is the step that needed a human —
everything below can be scripted once this succeeds.

## 2. Create or link the Railway project

New project:

```bash
railway init
```

Follow the interactive prompt for a project name (e.g. `subscription-bot`).

Or, if a Railway project already exists for this app, link to it instead:

```bash
railway link
```

## 3. Add a Postgres plugin

Easiest done from the Railway dashboard (railway.app -> your project ->
**New** -> **Database** -> **Add PostgreSQL**) — this is the most reliable
path across CLI versions. The CLI also exposes this interactively:

```bash
railway add
```

(select **PostgreSQL** from the prompted list of plugins).

Either way, Railway provisions the database and injects its own connection
variables (`DATABASE_URL`, `PGHOST`, etc.) into that Postgres plugin's own
variable set — note it down, you'll re-map it in step 4 below with the
`postgresql+asyncpg://` scheme this app's SQLAlchemy async engine requires.

## 4. Set environment variables for the web service

Every variable below is read by `app/config.py` (`pydantic-settings`
`Settings`) — see `.env.example` for the authoritative list with comments.
Run from the repo root, with the web service selected as the active service
(`railway service` to check/switch if you have more than one):

```bash
railway variables --set "BOT_TOKEN=<your-botfather-token>"
railway variables --set "BOT_USERNAME=<your_bot_username_without_at>"
railway variables --set "WEBHOOK_SECRET=$(python3 -c "import secrets;print(secrets.token_urlsafe(32))")"
railway variables --set "DATABASE_URL=postgresql+asyncpg://<user>:<password>@<host>:<port>/<database>"
railway variables --set "PLATFORM_COMMISSION=10"
railway variables --set "PUBLIC_BASE_URL=https://<your-project>.up.railway.app"
```

Notes:

- `DATABASE_URL`: take the connection string Railway generated for the
  Postgres plugin in step 3 and change its scheme from `postgresql://` to
  `postgresql+asyncpg://` — the async SQLAlchemy engine requires the
  `asyncpg` dialect explicitly (see `.claude/CLAUDE.md` Version Compatibility
  table). Copy it from the plugin's **Connect** tab in the dashboard.
- `PUBLIC_BASE_URL`: you won't have the real Railway domain until after the
  first deploy (step 6 generates it). Set it as soon as you know the domain,
  then redeploy — `app/main.py`'s `_register_webhook()` only self-registers
  the Telegram webhook when this is set, and it re-asserts the correct
  `allowed_updates` (including `chat_member`) on every startup.
- `WEBHOOK_SECRET`: the command above generates a fresh random value inline;
  you can also generate it once locally and paste it in.
- Verify what actually landed with `railway variables` (no flags — lists the
  current service's variables).

## 5. Deploy the web service

If the project is connected to a GitHub repo, Railway auto-deploys on push
to the configured branch and reads `railway.json` (created alongside this
file) for the build/deploy config:

```json
{
  "deploy": {
    "startCommand": "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1"
  }
}
```

`--workers 1` is intentional (not a placeholder) — see `.claude/CLAUDE.md`'s
Architecture note: bot state and any in-process scheduling assume a single
process, and running multiple Uvicorn workers here would duplicate the
`_register_webhook()` self-registration and split bot state across
processes.

To deploy directly from the CLI instead of a git push:

```bash
railway up
```

Once deployed, generate/attach a public domain if one wasn't auto-assigned:

```bash
railway domain
```

Copy that domain into `PUBLIC_BASE_URL` (step 4) if you hadn't set the real
value yet, then redeploy (`railway up` again, or push) so the app
self-registers the webhook against the correct domain.

## 6. Verify the webhook registered correctly

The app self-registers the Telegram webhook at startup (with
`allowed_updates` including `chat_member` — see `app/main.py`
`_register_webhook()` and the README's step 7 explanation of why
`chat_member` matters). Confirm it took effect:

```bash
curl "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
```

Expect `"url"` to match
`https://<your-project>.up.railway.app/webhook/telegram/<WEBHOOK_SECRET>`
and `"allowed_updates"` to include `chat_member`. If it's missing or wrong,
re-run the manual `setWebhook` curl from README.md step 7 with the Railway
domain, keeping the `allowed_updates` parameter explicit.

If it didn't self-register (e.g. `PUBLIC_BASE_URL` wasn't set at deploy
time), the same manual curl is the fallback.

## 7. Verify the app itself responds

There is no dedicated `/health` route in this codebase yet. Use the static
frontend mount as a smoke test instead — it should return the Mini App's
`index.html` (HTTP 200):

```bash
curl -I "https://<your-project>.up.railway.app/"
```

And exercise the Telegram side: open the bot in Telegram, tap the Menu
Button (after the BotFather Mini App URL is set to the Railway domain —
README.md step 8), confirm the Mini App loads.

## 8. Create the two Railway Cron Job services

Both cron entry points already exist in the codebase
(`app/jobs/sweep_resubmissions.py`, `app/jobs/sweep_renewals.py`) — each runs
its sweep exactly once and exits, per Railway's must-exit-on-completion
constraint for Cron Jobs (5-minute minimum schedule granularity, UTC).

Railway Cron Jobs are configured as a **service** with a **Cron Schedule**,
which is most reliably set from the dashboard (the CLI's cron-schedule
support varies by version — verify with `railway service --help` /
`railway help` before assuming a flag exists). Dashboard steps, repeated for
each of the two jobs:

1. In the Railway project -> **New** -> **GitHub Repo** (same repo as the
   web service, or **Empty Service** + `railway up` from the CLI to push
   this same codebase to it).
2. Service **Settings** tab:
   - **Deploy** -> **Custom Start Command**:
     - Resubmission sweep: `python -m app.jobs.sweep_resubmissions`
     - Renewal sweep: `python -m app.jobs.sweep_renewals`
   - **Cron Schedule** (same Settings tab):
     - Resubmission sweep: `0 * * * *` (hourly, UTC — comfortably above the
       5-minute minimum; enforces PAY-06's 24h resubmission window)
     - Renewal sweep: `0 6 * * *` (once daily at 06:00 UTC — runs all four
       RENEW-01/02/03 sweeps in order; pick any single UTC time that isn't
       peak traffic for your bloggers' timezone)
3. **Variables** tab: copy the same six variables from step 4
   (`BOT_TOKEN`, `BOT_USERNAME`, `WEBHOOK_SECRET`, `DATABASE_URL`,
   `PLATFORM_COMMISSION`, `PUBLIC_BASE_URL`) so the cron job shares the same
   database and bot identity as the web service. `PUBLIC_BASE_URL` isn't
   used by the jobs themselves but is harmless to include for consistency.

Equivalent CLI push once a service exists and is linked
(`railway service` to select it):

```bash
railway up
```

(uploads this same repo's code to whichever service is currently selected —
the Custom Start Command and Cron Schedule set in the dashboard determine
what actually runs, not anything in `railway.json`, since that file's
`startCommand` only applies to the service it's deployed against by
default; Railway associates one `railway.json` per service context).

### Verifying the cron jobs

Cron Jobs don't run on deploy — only on their schedule. To sanity-check the
command works before waiting for the schedule:

```bash
railway run python -m app.jobs.sweep_resubmissions
railway run python -m app.jobs.sweep_renewals
```

`railway run` executes locally with the linked service's environment
variables injected, so it hits the real Railway Postgres — safe to run,
since both sweeps are idempotent no-ops when there's nothing due (see their
docstrings in `app/jobs/`). After the cron schedule fires for real, check
**Deployments** -> the job's run history in the dashboard for exit code 0
and the log line each module emits (`"Resubmission sweep revoked %d
subscription(s)"` / `"Renewal sweep: ..."`).

## Summary of required variables

See `.env.example` for the full list with comments. All six are required by
`app/config.py`'s `Settings` except `PUBLIC_BASE_URL`, which is optional but
strongly recommended in production (enables self-healing webhook
registration):

| Variable | Required | Used by |
|---|---|---|
| `BOT_TOKEN` | yes | web service + both cron jobs |
| `BOT_USERNAME` | yes | web service + both cron jobs |
| `WEBHOOK_SECRET` | yes | web service (webhook path secret) |
| `DATABASE_URL` | yes | web service + both cron jobs |
| `PLATFORM_COMMISSION` | yes (has a default of `10.0` in code, but set it explicitly) | web service + both cron jobs (unused until Phase 4 billing) |
| `PUBLIC_BASE_URL` | optional | web service only (self-registers webhook) |
