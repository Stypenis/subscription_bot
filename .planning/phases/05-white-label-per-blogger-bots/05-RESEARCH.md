# Phase 5: White-Label Per-Blogger Bots - Research

**Researched:** 2026-08-01
**Domain:** Multi-bot aiogram architecture (per-tenant Bot instances behind one FastAPI webhook process), Postgres-backed encrypted secret storage, Telegram Bot API cross-bot semantics
**Confidence:** MEDIUM-HIGH (core aiogram multi-bot pattern and Telegram file_id/token-error semantics are CITED/VERIFIED against official docs; call-site migration plan is grounded in direct reads of this codebase's actual files)

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Two-bot split, by audience not by feature (resolved in discussion prior to this session)**
- **D-01:** Platform bot (existing, unchanged) stays the blogger's only control panel — onboarding, dashboard, settings, price/description. No dashboard/settings code moves.
- **D-02:** Blogger's own bot (new, provisioned per blogger) is subscriber-facing only — payment instructions, receipt intake, channel invite-link issuance, kick-on-non-payment/expiry.
- **D-03 (Telegram constraint, not a choice):** Channel admin rights must belong to the blogger's own bot, not the platform bot — Telegram permissions are per-bot-token, and only the admin bot can mint invite links or kick members. The existing "add bot as channel admin" onboarding step retargets to the blogger's new bot; the instruction for that step is still shown inside the platform bot's Mini App.

**Token handoff & onboarding sequence**
- **D-04:** Blogger creates their own bot via BotFather, following an in-product instruction shown inside the platform bot, then sends the resulting token to the platform bot as a chat message.
- **D-05:** Platform validates the token via `getMe`, stores it encrypted, and deletes the token message from chat history immediately after reading it (token is a secret, treated like a password — never logged in full).
- **D-06:** Immediately after the token is accepted and validated — same session, no deferral to "do it later in Settings" — the flow proceeds directly through: (a) re-run the "add bot as channel admin" step targeting the new bot, then (b) bot configuration (webhook registration + Mini App menu button setup on the new bot). This is a mandatory, sequential continuation, not an optional later step.
- **D-07:** No existing bloggers are live in production yet. There is no migration or dual-mode concern — every blogger (all future onboarding) goes through the new per-blogger-bot flow from the start. No "opt-in" branch, no legacy single-shared-bot code path needs to be kept alive for old bloggers.

**Token failure handling (MVP scope)**
- **D-08:** If a Telegram API call using a stored blogger bot token fails with 401/403 (token revoked or reissued in BotFather), the platform detects this and notifies the blogger via the platform bot that their subscriber-facing bot can no longer function.
- **D-09:** Recovery is not an update-in-place. If the blogger later sends a new token, the platform treats it as a fresh setup — re-run token validation, the admin-rights step, and webhook registration from scratch — rather than patching the existing bot record.

**Messaging layer split (drives the actual code migration)**
- **D-10:** All subscriber-facing messaging — payment instructions, receipt confirmations, renewal reminders, grace-period notices, invite links, kicks — moves to the blogger's own bot. This is the real rewrite: every current `bot.send_message` call site that targets a subscriber in `app/bot/handlers.py`, `app/services/subscription_service.py`, `app/services/channel_access.py`, plus the cron jobs (`sweep_renewals`, `sweep_billing`, `sweep_resubmissions`), must resolve the correct per-blogger bot instance instead of importing the single global `bot` singleton from `app/bot/bot.py`.
- **D-11:** Blogger-facing messaging (manual-review queue DMs, the subscriber↔blogger support relay, dashboard) keeps using the platform bot unchanged — only the subscriber-facing half moves.

### Claude's Discretion
- Exact DB schema shape for storing a blogger's bot credentials (new table vs. columns on `Blogger`) — implementation detail for planning/research.
- Encryption mechanism/key management for the stored token (e.g. Fernet with an env-held key) — implementation detail, not a product decision the user needs to weigh in on.
- Exact webhook URL/routing scheme for distinguishing which blogger a webhook POST belongs to (token in path vs. secret lookup) — planner/researcher to decide following the existing `WEBHOOK_SECRET` pattern in `app/main.py`.
- Whether `BotChannelMembership` needs any cleanup/dual-tracking now that a blogger's channel-admin bot is no longer necessarily the platform bot — implementation detail for planning.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope. (Migration/dual-mode support for existing bloggers was raised as a question but resolved as not applicable — D-07 — not deferred, moot.)

### Phase Boundary Note
This phase still contradicts the architecture constraint documented in `.claude/CLAUDE.md` / `PROJECT.md` ("один общий бот на всех блогеров — прямое требование ТЗ"). Артём confirmed he discussed and got the go-ahead from Вова, but the verbatim confirmation is not yet logged in `/Users/tema/vova_instructions_log.md`. `PROJECT.md`/`.claude/CLAUDE.md`'s constraint line itself has not been updated to match. This is a known, already-flagged gap (STATE.md Blockers/Concerns) — not something this research needs to re-raise, but the planner should note the doc-update task belongs somewhere in the plan.
</user_constraints>

<phase_requirements>
## Phase Requirements

No REQUIREMENTS.md IDs exist yet for Phase 5 (ROADMAP.md: "Requirements: TBD — not yet broken into REQUIREMENTS.md IDs"). Mapping the ROADMAP.md draft Success Criteria to research support instead:

| Draft Success Criterion | Research Support |
|----|-------------|------------------|
| 1. Blogger follows in-product instruction, creates bot via BotFather, sends token to platform bot | Onboarding sequence pattern (Architecture Patterns §Pattern 1), reuses existing Mini App server-driven-screen convention |
| 2. Platform validates via `getMe`, stores encrypted, deletes token message | Fernet encryption (Standard Stack), `Message.delete()` for token-message cleanup (Code Examples), `BloggerBot` schema (Architecture Patterns §Schema) |
| 3. Platform registers webhook for that token, re-runs admin-rights step against the new bot | Per-blogger webhook route + secret scheme (Architecture Patterns §Pattern 2), reuses `app/main.py`'s existing `_register_webhook`/`ALLOWED_UPDATES` self-registration pattern |
| 4. Blogger continues managing everything from the platform bot, unchanged | D-11 call-site analysis confirms zero changes needed to blogger-facing routers (review queue, support relay, dashboard API) |
| 5. All subscriber-facing messaging + cron jobs resolve the correct per-blogger bot; blogger-facing stays on platform bot | Call-site migration table (Common Pitfalls / Architecture Patterns §Pattern 4) — the concrete file:line-level answer to "which bot does each send go through" |
</phase_requirements>

## Summary

This phase's central technical shift is straightforward at the aiogram-API level (one `Dispatcher`, many `Bot` instances, resolved per incoming webhook — this is aiogram's own documented multi-bot shape, not a workaround) but has three non-obvious correctness traps specific to this codebase's existing structure: (1) several handlers that currently look "already bot-agnostic" because they use aiogram's DI-injected `bot: Bot` parameter are *not* actually going to send through the bot the code currently assumes, once the webhook that feeds them changes which bot is bound to the incoming update; (2) Telegram `file_id` values are bot-scoped and cannot be forwarded across bots, which breaks the existing `_send_review_dm` file-passthrough the instant receipt intake moves to a different bot than the one sending the review DM; (3) the three cron jobs currently pass one shared `Bot` instance for an entire run across every blogger's subscribers — after this phase, each iteration must resolve a different bot per blogger, which also changes the bot-instance lifecycle/session-management story from "one long-lived singleton" to "an in-process cache of N per-blogger `Bot` instances."

The encryption and DB-schema questions are low-risk, well-trodden ground: `cryptography`'s `Fernet` (symmetric, authenticated encryption, one env-held key) is the standard low-complexity choice for this project's scale, and a new `BloggerBot` table (not new `Blogger` columns) is the better shape given the existing model's precedent of purpose-built one-per-relationship tables (`ChannelLink`, `BotChannelMembership`, `SupportMessage`) and this data's own nullable/lifecycle-heavy nature (a blogger starts with no bot, then pending, then active, then possibly revoked).

**Primary recommendation:** Keep one `Dispatcher`, add a `BloggerBot` table (encrypted token + per-blogger webhook secret + status), add a second webhook route `POST /webhook/telegram/blogger/{webhook_secret}` that resolves and caches a `Bot` instance per blogger via a new `app/services/blogger_bot.py` module, and audit every `bot.send_message`/`channel_access.*` call site individually against the D-10/D-11 split rather than assuming "subscriber code" and "blogger code" cleanly separate by file — several call sites currently mix both in the same function (see Common Pitfalls).

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Token handoff onboarding (BotFather instruction, token intake, `getMe` validation) | API / Backend (aiogram handler + FastAPI-adjacent service) | Browser/Client (Mini App shows the instruction screen) | The actual token validation and encryption must happen server-side; the Mini App only displays static instructions — no client-side secret handling. |
| Encrypted token storage | Database / Storage | API / Backend (encrypt/decrypt at the app layer) | Fernet encryption happens in Python before the value ever reaches Postgres — Postgres just stores opaque bytes (see Standard Stack rationale for app-layer vs. pgcrypto). |
| Per-blogger webhook routing | API / Backend | — | This is pure backend routing logic (FastAPI route → Dispatcher.feed_update); no client or DB-tier involvement beyond the lookup query. |
| Subscriber-facing messaging (payment, receipts, renewals, kicks) | API / Backend | — | Sends originate from aiogram handlers/service functions/cron jobs — never client-triggered directly. |
| Blogger-facing messaging (review queue, support relay, dashboard) | API / Backend | — | Unchanged by this phase (D-11) — stays on the existing platform-bot code path. |
| Bot-added-as-admin detection (my_chat_member) | API / Backend | Telegram (external event source) | Existing `my_chat_member` router handles this regardless of which Bot instance received the event — no tier change, just a second bot now emitting the same event shape. |
| 401/403 revoked-token detection + blogger notification | API / Backend | — | Best centralized via an aiogram client-session request middleware attached to each blogger's `Bot` instance (see Architecture Patterns §Pattern 5) — a cross-cutting backend concern, not spread across call sites. |

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| aiogram | 3.29.1 (already installed, unchanged) | Multi-`Bot`-instance webhook dispatch | Already the project's Telegram framework (`.claude/CLAUDE.md`). aiogram 3.x is explicitly designed to support many `Bot` instances sharing one `Dispatcher` — `Dispatcher.feed_update(bot=<any Bot>, update=update)` accepts a different `Bot` object per call; this is the documented mechanism, not an unsupported workaround [CITED: docs.aiogram.dev/en/latest/dispatcher/webhook.html]. |
| cryptography | 50.0.0 (new dependency) [VERIFIED: PyPI `pip index versions cryptography` → 50.0.0 current, 2026-08-01] | Fernet symmetric encryption for the stored blogger bot token | `cryptography.fernet.Fernet` provides authenticated symmetric encryption (`generate_key()`, `Fernet(key).encrypt/decrypt(bytes)`) with a single env-held key — the standard, minimal-complexity choice for "one secret, one key, no per-record key derivation needed" at this project's scale [CITED: cryptography.io/en/latest/fernet/]. **Package Legitimacy note:** the project's automated legitimacy checker flagged `cryptography` `SUS` (signals: `publishedAt` very recent, `weeklyDownloads: null`, `repoUrl: null`) — this is very likely the checker's PyPI-metadata query returning incomplete/latest-release-only data for a very old, extremely widely used package (maintained by the Python Cryptographic Authority, `github.com/pyca/cryptography`, one of the most-depended-on packages in the Python ecosystem), not a real slopsquatting signal. See Package Legitimacy Audit below — still gated behind a `checkpoint:human-verify` per protocol, but this is expected to pass trivially. |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| (none new) | — | — | No other new runtime dependency is needed. `BufferedInputFile` (already used by `app/bot/handlers.py`'s `/start` banner and `app/services/billing_service.py`'s commission-receipt flow) is the existing precedent for re-uploading raw bytes across a bot boundary — reused, not newly introduced, for the file_id-portability fix (see Common Pitfalls). |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Fernet (app-layer encryption in Python) | Postgres `pgcrypto` extension (`pgp_sym_encrypt`/`pgp_sym_decrypt`) | `pgcrypto` keeps the plaintext key inside the DB connection/query text at encrypt/decrypt time (visible in query logs unless carefully parameterized) and requires a Postgres extension to be enabled on the managed Railway instance — extra ops surface for no real benefit here, since the app already has a typed `pydantic-settings` config for exactly this kind of secret. Fernet keeps the key exclusively in the app process's env, never touching SQL text. |
| aiogram's own `TokenBasedRequestHandler` | Hand-rolled `Bot` resolution + `Dispatcher.feed_update(bot=..., update=...)` inside a plain FastAPI route (this research's recommendation) | `TokenBasedRequestHandler` is aiohttp-web-specific (registers directly against an `aiohttp.web.Application`), not directly usable inside this project's FastAPI/Starlette route — and aiogram's own docs explicitly discourage it because it embeds the raw bot token in the URL path, which reverse proxies and other middleware can log [CITED: docs.aiogram.dev/en/latest/dispatcher/webhook.html]. This project already has a proven pattern for exactly this problem (`WEBHOOK_SECRET` in the path, compared via `hmac.compare_digest`, `app/main.py`) — extending it with a per-blogger *secret* (not the bot token itself) in the path avoids both problems. |
| Per-blogger secret in webhook path | Blogger's bot token itself in webhook path | The token is Telegram's own credential for calling the Bot API on that bot's behalf — leaking it via URL/proxy logs is materially worse than leaking a platform-generated, single-purpose webhook secret (D-05 already treats the token "like a password, never logged in full"; reusing it as a URL path component directly contradicts that). Generate an independent, unguessable `webhook_secret` per `BloggerBot` row instead (e.g. `secrets.token_urlsafe(32)`), exactly mirroring `settings.webhook_secret`'s existing role for the platform route. |
| One process-lifetime cache of `Bot` instances (keyed by `blogger_id`) | Construct a fresh `Bot(token=...)` object per incoming webhook request | A fresh `Bot` object creates a new underlying `aiohttp.ClientSession` (and, per `AiohttpSession`, a fresh connector) on first use — doing this on every webhook POST is wasteful and, at any real subscriber traffic volume, leaks connections/sessions never explicitly closed. Caching one long-lived `Bot` instance per blogger (built lazily on first use, evicted on token revocation, closed on app shutdown) is the same lifecycle discipline the project's existing `dp`/`bot` singletons already follow — just parameterized by blogger. |

**Installation:**
```bash
pip install cryptography==50.0.0
# add to requirements.txt
```

**Version verification:** `cryptography` confirmed on PyPI via `python3 -m pip index versions cryptography` → current release `50.0.0` [VERIFIED: PyPI registry, checked 2026-08-01]. `aiogram` stays at the already-pinned `3.29.1` — no version bump needed; the multi-bot pattern used here (`Dispatcher.feed_update(bot=<per-request Bot>, update=update)`) has been stable aiogram 3.x API since early 3.0 releases.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| cryptography | PyPI | Checker reported only latest-release date (2026-07-31); actual package has been maintained since ~2013 (PyCA project) | Checker returned `null` (metadata gap, not zero) — independently known to be one of the most-downloaded packages on PyPI (tens of millions/week) | `github.com/pyca/cryptography` (checker returned `null` — metadata gap; repo independently confirmed to exist and be the canonical PyCA project) | SUS (per automated seam) | Flagged — planner must add `checkpoint:human-verify` before `pip install cryptography` per protocol, even though this is very likely a metadata-completeness artifact of the checker rather than a real slopsquatting signal |

**Packages removed due to [SLOP] verdict:** none
**Packages flagged as suspicious [SUS]:** `cryptography` — see note above; the checker's own signals (`too-new`, `unknown-downloads`, `no-repository`) look like incomplete PyPI JSON metadata for this package's *latest release entry* rather than genuine risk signals, but per the Package Legitimacy Protocol the verdict is still honored as SUS, not silently overridden.

## Architecture Patterns

### System Architecture Diagram

```
Blogger (Telegram)                         Subscriber (Telegram)
       |                                            |
       | (1) DM: BotFather token                    | (4) payment / receipt / renewal
       v                                            v
+-------------------------+          +----------------------------------+
| POST /webhook/telegram/ |          | POST /webhook/telegram/blogger/  |
|   {platform_secret}     |          |   {blogger_webhook_secret}       |
| (existing route,        |          | (NEW route)                      |
|  unchanged secret)      |          +----------------------------------+
+-------------------------+                          |
       |                                              | (5) lookup BloggerBot by
       | (2) feed_update(bot=PLATFORM_BOT, update)    |     webhook_secret -> blogger_id
       v                                              v
+----------------------------------------------------------------+
|                     One aiogram Dispatcher (dp)                 |
|   routers unchanged: start / channel_membership / receipt /     |
|   review / support_reply / commission_receipt                   |
+----------------------------------------------------------------+
       |                                              |
       | (3) blogger-facing handlers run,              | (6) feed_update(bot=BLOGGER_BOT,
       |     always send via PLATFORM_BOT               |     update) -- subscriber-facing
       |     (D-11, unchanged)                          |     handlers run, must resolve +
       v                                                |     send via THIS blogger's bot
+-------------------+                                   v
| app/bot/bot.py     |                    +---------------------------------+
| bot (singleton,    |                    | app/services/blogger_bot.py NEW |
| platform-only)     |                    | get_blogger_bot(session,        |
+-------------------+                    |   blogger_id) -> Bot (cached)   |
                                          |  - decrypt token (Fernet)       |
                                          |  - build/reuse Bot instance     |
                                          |  - attach 401-detection         |
                                          |    session middleware (D-08)    |
                                          +---------------------------------+
                                                        |
                     cron jobs (sweep_renewals,          | per-subscription loop:
                     sweep_resubmissions) --------------> resolve blogger's bot
                     iterate MANY bloggers'                before send/revoke
                     subscriptions in one run
```

### Recommended Project Structure
```
app/
├── bot/
│   └── bot.py               # UNCHANGED: platform bot singleton (dp, bot)
├── services/
│   ├── blogger_bot.py       # NEW: BloggerBot CRUD, token encrypt/decrypt,
│   │                         #      get_blogger_bot() cache+resolver,
│   │                         #      mark_token_revoked() (D-08/D-09)
│   ├── channel_access.py    # UNCHANGED internally (already bot-agnostic,
│   │                         #      takes `bot: Bot` as a param)
│   └── subscription_service.py  # sweeps updated to resolve per-blogger bot
│                                  #      inside each iteration (not passed in once)
├── db/
│   └── models.py            # + BloggerBot table
├── api/
│   └── blogger.py           # + token-submission endpoint/handler wiring
├── bot/
│   └── handlers.py          # + onboarding-continuation router (D-06:
│                              #   admin-recheck + webhook/menu-button setup),
│                              #   existing routers get call-site fixes only
├── config.py                 # + blogger_bot_token_encryption_key setting
└── main.py                   # + POST /webhook/telegram/blogger/{secret} route
alembic/versions/
└── <new>_add_blogger_bots_table.py
```

### Pattern 1: Token handoff as a plain-message state machine (no FSM library needed)
**What:** The blogger sends the BotFather token as a normal Telegram message to the platform bot. A new router (registered on the *platform* `dp`, alongside `receipt_router`/`commission_receipt_router`) recognizes "this sender is a Blogger with no active `BloggerBot` row (or an explicit 'add bot' flow flag)" and treats the next plain-text message from them as a candidate token.
**When to use:** This mirrors the existing `_blogger_has_open_commission_invoice` custom-filter pattern (`app/bot/handlers.py`) exactly — a router-scoped async filter function that queries the DB to decide whether THIS message belongs to this flow, letting every other message type fall through unaffected. No aiogram FSM (`StatesGroup`) is needed for a one-shot "send token → validate → done" exchange; the existing codebase has never used aiogram's FSM machinery, and introducing it for a single-step flow would be inconsistent with the project's established DB-row-as-state-machine convention (`Payment.status`, `Subscription.status`, `PlatformInvoice.status`).
**Example:**
```python
# Precedent already in app/bot/handlers.py — mirror this shape for token intake
async def _blogger_awaiting_bot_token(message: Message) -> bool:
    """Custom filter: True only when the sending Telegram user is a Blogger
    with no BloggerBot row yet (or one in a state that permits resubmission,
    D-09: a fresh token always re-runs setup from scratch)."""
    if message.from_user is None:
        return False
    async with async_session_maker() as session:
        blogger = await session.execute(
            select(Blogger).where(Blogger.telegram_user_id == message.from_user.id)
        )
        blogger = blogger.scalar_one_or_none()
        if blogger is None:
            return False
        existing = await session.execute(
            select(BloggerBot).where(BloggerBot.blogger_id == blogger.id)
        )
        existing_row = existing.scalar_one_or_none()
        # D-09: no update-in-place -- a blogger with an existing row can still
        # resubmit; existing_row's presence never blocks this filter.
        return True  # further gated by an explicit "awaiting token" UI-driven flag if needed
```

### Pattern 2: Per-blogger webhook route with secret-in-path (not token-in-path)
**What:** A second FastAPI route, `POST /webhook/telegram/blogger/{webhook_secret}`, structurally identical to the existing `POST /webhook/telegram/{secret}` (`app/main.py`) but comparing against a per-`BloggerBot`-row secret (looked up from the DB) instead of the single `settings.webhook_secret`.
**When to use:** Always — this is the concrete answer to research question 2 (routing/lookup scheme). `webhook_secret` should be a fresh `secrets.token_urlsafe(32)` generated at `BloggerBot` row creation time, unique-indexed, looked up via `hmac.compare_digest`-safe equality (constant-time comparison isn't strictly needed for a DB-indexed lookup the way it is for the existing single-value compare, but keep the same discipline for consistency and because a timing side-channel on "does this secret exist at all" is still worth closing).
**Example:**
```python
# app/main.py -- new route, mirrors telegram_webhook() above almost exactly
@app.post("/webhook/telegram/blogger/{webhook_secret}")
async def blogger_telegram_webhook(webhook_secret: str, request: Request) -> dict:
    async with async_session_maker() as session:
        blogger_bot_row = await blogger_bot_service.get_by_webhook_secret(
            session, webhook_secret
        )
        if blogger_bot_row is None or blogger_bot_row.status != "active":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                                 detail="Invalid webhook secret")
        bot_instance = await blogger_bot_service.get_blogger_bot(
            session, blogger_bot_row.blogger_id
        )
    update_data = await request.json()
    update = Update.model_validate(update_data, context={"bot": bot_instance})
    await dp.feed_update(bot=bot_instance, update=update)
    return {"ok": True}
```
Note the `context={"bot": bot_instance}` passed into `Update.model_validate` — the existing platform route (`app/main.py` line 135) omits this context today; aiogram's docs show it as part of the documented pattern [CITED: docs.aiogram.dev/en/latest/dispatcher/webhook.html] and it lets aiogram's Pydantic models resolve bot-bound helper methods correctly during deserialization. Worth adding to both routes for consistency, though the existing single-bot route has worked without it so far (low-risk, additive fix, not a blocker).

### Pattern 3: Self-registering webhook, extended per-blogger
**What:** `app/main.py`'s existing `_register_webhook()` (calls `bot.set_webhook(...)` with the fixed `ALLOWED_UPDATES` list at app startup, only when `settings.public_base_url` is set) is the direct precedent for D-06's "register webhook + Mini App menu button" continuation step — just invoked once per blogger, at token-acceptance time, rather than once at app startup.
**When to use:** Immediately after `getMe()` validates the token (D-05) and the `BloggerBot` row is persisted.
**Example:**
```python
# app/services/blogger_bot.py
async def register_webhook(bot_instance: Bot, webhook_secret: str) -> None:
    url = f"{settings.public_base_url}/webhook/telegram/blogger/{webhook_secret}"
    await bot_instance.set_webhook(url=url, allowed_updates=ALLOWED_UPDATES)
    # Menu button (D-06b): mirrors the existing /start "Открыть" WebAppInfo button,
    # but as the persistent Mini App menu button on the blogger's OWN bot.
    await bot_instance.set_chat_menu_button(
        menu_button=MenuButtonWebApp(text="Открыть", web_app=WebAppInfo(url=settings.public_base_url))
    )
```
Reuses the same `ALLOWED_UPDATES = ["message", "my_chat_member", "chat_member", "callback_query"]` constant `app/main.py` already defines — the blogger's own bot needs `chat_member` too, since the join-detection revoke-on-join handler (`on_subscriber_joined`) fires on ITS channel-admin events now, not the platform bot's.

### Pattern 4: Bot resolution at each call site — the concrete file-by-file answer
**What:** Research question 5's answer. This is NOT a uniform "swap `bot` for `resolved_bot` everywhere" — several call sites are more subtle than they look because of *how* the bot gets bound to a handler in aiogram (either implicitly, via which webhook route fed the update, or explicitly, via a parameter passed by the caller).

| Call site | Current behavior | Bot after migration | Action needed |
|---|---|---|---|
| `handlers.py::_handle_incoming_receipt` → `message.answer(text, reply_markup=keyboard)` (outcome reply to the subscriber who just sent a receipt) | Implicitly bound to whichever bot the incoming `Message` arrived on | Blogger's own bot (receipt intake is subscriber-facing, D-10, and now arrives via the blogger's webhook route) | **No code change** — `message.answer()` automatically replies through the bot the update came from. This is a real simplification, not just a coincidence: once the blogger's bot's webhook feeds this router, every `message.answer(...)`/reply-in-same-chat call already "just works." |
| `handlers.py::_send_review_dm` → `bot.send_photo`/`send_document`/`send_message(chat_id=blogger.telegram_user_id, ...)` | Receives `bot` as a parameter passed through from `_handle_incoming_receipt` — today that's the single global platform bot, so it's already correct by accident | Must explicitly be the **platform** bot (D-11: review-queue DMs are blogger-facing) regardless of which bot the receipt arrived on | **Code change required.** Stop passing the per-request `bot` through; import `app.bot.bot.bot` (the platform singleton) directly inside `_send_review_dm`, or have the caller pass it explicitly and rename the parameter to make the distinction unmissable (`platform_bot` vs. `blogger_bot`). |
| `handlers.py::_send_review_dm`'s reuse of `telegram_file.file_id` | Forwards the Telegram `file_id` obtained when the subscriber's photo/document was received | **Breaks.** `file_id` is scoped to the bot that received the file — a `file_id` obtained by the blogger's bot cannot be sent via the platform bot [VERIFIED: multiple independent sources confirm file_id is bot-specific; only `file_unique_id` is portable, and it cannot be used to send/download] | **Code change required.** `_handle_incoming_receipt` already calls `bot.download(telegram_file)` to get `file_bytes` (for hashing) — reuse those same bytes to build a `BufferedInputFile` and pass that to the platform bot's `send_photo`/`send_document` instead of the `file_id`. Precedent already exists in this codebase: `app/bot/handlers.py`'s `/start` banner and `app/services/billing_service.py`'s commission-receipt flow both already use `BufferedInputFile` for exactly this reason. |
| `handlers.py::_handle_review_action` → `bot.send_message(subscriber_telegram_id, _CONFIRM_OUTCOME_MESSAGE or _REJECT_OUTCOME_MESSAGE)` | `bot: Bot` is aiogram-DI-injected, bound to whichever bot the *callback query* arrived on — since the review buttons live in the platform bot's DM (D-11), this is the platform bot | Must resolve and use the **blogger's own bot** (D-10 explicitly lists "receipt confirmations" as subscriber-facing messaging that moves) | **Code change required — this is the most easily-missed call site.** The callback handler is triggered by the BLOGGER tapping a button in the PLATFORM bot, but the resulting message must go to the SUBSCRIBER via the BLOGGER's bot. Resolve via `payment.blogger_id` (already eager-loaded on the `Payment` row) → `blogger_bot_service.get_blogger_bot(session, payment.blogger_id)` before sending. |
| `handlers.py::on_subscriber_joined` → `channel_access.revoke_invite_link(bot, ...)` | `bot: Bot` DI-injected, bound to whichever bot received the `chat_member` update | Blogger's own bot — correct automatically, since the join event fires on the channel where the blogger's bot is now the admin (D-03) | **No code change.** |
| `handlers.py::on_support_reply` → `bot.send_message(support_msg.subscriber.telegram_user_id, text)` (blogger's reply relayed to the subscriber) | `bot: Bot` DI-injected, bound to the platform bot (the blogger replies inside the platform bot's forwarded DM) | **Stays platform bot** — D-11 explicitly lists "the subscriber↔blogger support relay" (both directions) as unchanged | **No code change.** |
| `channel_access.py::grant/revoke/revoke_invite_link/re_grant` | Already take `bot: Bot` as an explicit function parameter — this module has no global-bot import at all | No internal change | **No code change inside this module** — it was already written bot-agnostic (its own docstring even calls this out as "the single wrapper for every Bot-API channel-membership call"). Only its *callers* need to pass the resolved blogger bot. |
| `subscription_service.py`'s five sweep functions (`sweep_expired_resubmissions`, `sweep_three_day_reminders`, `sweep_renewal_requests`, `sweep_expiry_to_grace`, `sweep_renewal_grace`) → `_send_with_retry_once(bot, ...)` / `channel_access.revoke(bot, ...)` | Each function takes ONE `bot: Bot` parameter for the entire sweep run, passed in once by the cron job's `run_sweep()` (the global platform singleton) | Each function iterates subscriptions across MANY bloggers in one run — must resolve a **different bot per subscription/blogger** inside the loop | **Code change required, and the biggest one.** Change each sweep's signature to stop taking a single `bot` and instead resolve `blogger_bot_service.get_blogger_bot(session, blogger.id)` right after each iteration's `blogger` row is loaded (all five functions already load `blogger` per-iteration for message templating — the resolution point already exists, it just isn't producing a `Bot` object yet). |
| `jobs/sweep_billing.py` → `billing_service.sweep_monthly_commission(session, bot)` | Sends the monthly commission invoice DM to the **blogger** | **Stays platform bot** — this is the platform billing the blogger, not subscriber-facing messaging; D-10's list (payment instructions, receipts, renewals, invite links, kicks) does not include platform→blogger billing | **No code change.** |
| `jobs/sweep_renewals.py`, `jobs/sweep_resubmissions.py` → `from app.bot.bot import bot`, passed into `subscription_service.sweep_*` | Imports and passes the single global bot | Once the sweep functions resolve their own per-blogger bot internally (see above), these job entry points no longer need to pass a `bot` argument at all for the subscriber-facing sweeps | **Code change required** — drop the `bot` parameter from these two jobs' calls into `subscription_service`, and reconsider the `finally: await bot.session.close()` pattern (see Common Pitfalls — closing sessions after every run doesn't fit a persistent per-blogger `Bot` cache the way it fit one global singleton). |

### Pattern 5: 401-detection via a client-session request middleware, not per-call-site try/except
**What:** aiogram's `Bot.session` supports request middleware — a decorator/callable that wraps *every* outbound API call made through that specific `Bot` instance, regardless of which code called it [CITED: docs.aiogram.dev/en/latest/api/session/middleware.html]. Attaching one middleware per blogger `Bot` instance at construction time (inside `get_blogger_bot()`) centralizes D-08's 401/403 detection in exactly one place, instead of wrapping try/except around dozens of scattered `bot.send_message`/`channel_access.*` calls.
**When to use:** Every blogger `Bot` instance, attached once at cache-construction time.
**Example:**
```python
# app/services/blogger_bot.py
from aiogram.exceptions import TelegramUnauthorizedError

async def _revocation_detecting_middleware(make_request, bot_instance, method):
    try:
        return await make_request(bot_instance, method)
    except TelegramUnauthorizedError:
        # D-08: definitive signal the token was revoked/reissued in BotFather.
        # mark_token_revoked() flips BloggerBot.status="revoked" and DMs the
        # blogger via the PLATFORM bot (D-08's notification always goes
        # through the platform bot, mirroring D-11's blogger-facing rule).
        await mark_token_revoked(bot_instance_blogger_id)
        raise

def _build_bot(token: str, blogger_id: int) -> Bot:
    bot_instance = Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot_instance.session.middleware(
        functools.partial(_revocation_detecting_middleware, blogger_id=blogger_id)
    )
    return bot_instance
```
`TelegramUnauthorizedError` (aiogram's dedicated exception for Telegram's HTTP 401 response, "invalid/revoked bot token") [CITED: docs.aiogram.dev/en/latest/dispatcher/errors.html] is the correct, precise signal for D-08 — it is a distinct exception type from the `TelegramForbiddenError`/`TelegramNotFound`/`TelegramBadRequest` set the existing quick-task 260716-rgz precedent (`app/api/blogger.py::_live_bot_is_admin`) already uses. That precedent solves a *different* problem ("is the bot still admin in THIS chat" — a 403/404/400 on a specific `get_chat_member` call) and should NOT be reused verbatim for token-revocation detection; the *pattern* it establishes (match on exception TYPE, not message substring; keep a broad fail-safe `except Exception` for genuinely transient/ambiguous errors) is what's reusable, not the exact exception tuple.

### Anti-Patterns to Avoid
- **Constructing a fresh `Bot(token=...)` per incoming webhook request:** Creates a new `aiohttp.ClientSession` every time, never cleaned up — connection/session leak under real traffic. Cache one `Bot` instance per `blogger_id` for the process lifetime instead.
- **Reusing `telegram_file.file_id` across the blogger-bot / platform-bot boundary:** Will fail outright (Telegram rejects it as an unrecognized file_id for that bot) the moment `_send_review_dm` and receipt intake run on different bots. Download bytes once, re-upload via `BufferedInputFile`.
- **Treating "subscriber-facing code lives in subscriber-only files" as true:** `handlers.py::_handle_review_action` is triggered by a BLOGGER action (tapping a review button) but sends a SUBSCRIBER-facing message as its side effect — the router/file boundary does not match the D-10/D-11 audience split. Audit by *message recipient*, not by which router/file the code lives in.
- **Embedding the raw bot token in the webhook URL path (aiogram's `TokenBasedRequestHandler` approach):** Explicitly discouraged by aiogram's own docs due to reverse-proxy/middleware logging exposure. Use an independently-generated `webhook_secret`, never the token itself, in the URL.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|--------------|-----|
| Symmetric encryption of the stored bot token | A custom XOR/rolled cipher, or manual AES mode selection | `cryptography.fernet.Fernet` | Fernet bundles AES-128-CBC + HMAC-SHA256 authentication + a timestamp in one audited, hard-to-misuse API (`encrypt`/`decrypt`) — exactly the same "don't hand-roll crypto" rationale `.claude/CLAUDE.md` already applies to Telegram `initData` HMAC validation in this project. |
| Multi-bot webhook dispatch | A custom router that inspects the update's `chat`/`from` fields to guess which bot it belongs to | The webhook URL/path secret itself (Pattern 2) — Telegram already tells you unambiguously which bot a webhook POST is for, by virtue of which URL it was configured to hit | Guessing from update contents is unreliable (a subscriber could theoretically interact with multiple bloggers' bots) and reinvents what the URL routing already solves for free. |
| 401/detecting a revoked token at every send call site | Wrapping every individual `bot.send_message`/`channel_access.*` call in its own try/except `TelegramUnauthorizedError` | A single client-session request middleware attached once per `Bot` instance (Pattern 5) | aiogram ships this exact extension point; duplicating the same try/except across a dozen-plus call sites (and inevitably missing one on the next new feature) is the kind of drift this project has already hit once before with `_live_bot_is_admin`'s original blanket `except Exception` bug (fixed by 260716-rgz). |

**Key insight:** This phase's risk is concentrated in *auditing existing call sites correctly*, not in adopting new infrastructure — aiogram, Postgres, and Fernet are all already-standard tools doing exactly what they're designed for. The actual hard problem is that this codebase's bot-parameter-passing conventions (some implicit via DI, some explicit via function args) were all written under the assumption of exactly one bot, and several of them look bot-agnostic without being audience-correct once a second bot exists.

## Common Pitfalls

### Pitfall 1: `file_id` is bot-scoped — the review-queue DM breaks silently
**What goes wrong:** `_send_review_dm` in `app/bot/handlers.py` forwards `telegram_file.file_id` (from the subscriber's uploaded receipt) directly into `bot.send_photo`/`send_document`. Once receipt intake happens on the blogger's own bot but the review DM is sent via the platform bot, this `file_id` is meaningless to the platform bot — Telegram will reject it.
**Why it happens:** Telegram Bot API scopes `file_id` values to the bot that originally received the file; only `file_unique_id` (which cannot be used to send/download) is portable across bots [VERIFIED: multiple independent sources].
**How to avoid:** `_handle_incoming_receipt` already downloads the file bytes (`await bot.download(telegram_file)`) to compute the SHA-256 hash for dedup. Pass those same bytes through as a `BufferedInputFile` to `_send_review_dm` instead of the `file_id`/`kind` pair currently used for the media send. This is a strict superset of what the code already does — no new Telegram API call, just reusing bytes that are already in memory.
**Warning signs:** A review-queue DM silently falls back to the existing `except TelegramAPIError: await bot.send_message(chat_id, caption, reply_markup=reply_markup)` text-only fallback in `_send_review_dm` — meaning the blogger would stop receiving the actual receipt image/PDF for review, with no obvious error surfaced anywhere (this failure mode is already partially masked by the existing fallback, which is exactly why it's easy to miss in testing).

### Pitfall 2: DI-bound `bot: Bot` parameters are not audience-neutral
**What goes wrong:** Aiogram injects a `bot: Bot` parameter into handlers automatically, bound to whichever bot the *incoming update* arrived through. Several handlers pass this same `bot` object on to send an *outgoing* message to a *different* audience than the one the update came from (`_handle_review_action` is the clearest example — see Pattern 4 table). A naive "the handler already has `bot`, just use it" pass over the code would silently ship several D-10/D-11-violating call sites.
**Why it happens:** Before this phase, there was only one bot, so `bot` was always correct regardless of audience — the DI convenience masked an implicit assumption that no longer holds.
**How to avoid:** Audit every `bot.send_message`/`send_photo`/`send_document` call site by asking "who receives this specific message" (subscriber → resolve blogger's bot; blogger → platform bot), not "which bot handled the update this handler is reacting to."
**Warning signs:** A message sent from the wrong bot to a Telegram user who has never interacted with that bot before will still succeed (Telegram allows any bot to DM any user who has started it or is reachable in a shared chat) — meaning this class of bug does NOT throw an obvious error, it just quietly sends the wrong-branded message (or fails only for cases where the recipient never started that specific bot, which will be intermittent and confusing to debug).

### Pitfall 3: Bot session lifecycle mismatch between "one global singleton" and "N cached per-blogger bots"
**What goes wrong:** `app/jobs/sweep_renewals.py`/`sweep_resubmissions.py` currently do `finally: await bot.session.close()` after every single sweep run, relying on aiogram's `AiohttpSession` lazily recreating its `aiohttp.ClientSession` on next use [ASSUMED — not independently verified against aiogram 3.29.1 source this session; verify directly before relying on it, per the project's own established practice of source-verifying aiogram internals rather than assuming, precedent: quick task 260721-lsr]. This pattern doesn't translate cleanly to a per-blogger `Bot` cache with potentially many bloggers — closing every cached blogger bot's session after every daily sweep run (rather than keeping them alive across runs) adds needless per-run session-teardown/rebuild overhead multiplied by blogger count.
**Why it happens:** The original pattern was written for exactly one long-lived `Bot` singleton whose session could cheaply be closed/reopened; it wasn't designed with a growing per-tenant cache in mind.
**How to avoid:** Keep the per-blogger `Bot` cache alive for the FastAPI process's full lifetime (mirroring `dp`/`bot`'s existing singleton lifetime), add an explicit shutdown hook in `app/main.py`'s `lifespan()` (alongside the existing `scheduler.shutdown()` call) that closes every cached blogger bot's session on app shutdown, and stop closing individual blogger bot sessions after each sweep run. The platform `bot` singleton's existing close-after-job-run pattern (used by `sweep_billing.py`, which stays platform-bot-only) can remain unchanged.
**Warning signs:** Growing `railway logs` warnings about unclosed aiohttp sessions, or a slow memory/connection-count creep over multiple days of sweep runs if this isn't handled correctly.

## Code Examples

### Fernet encrypt/decrypt at rest
```python
# app/services/blogger_bot.py
from cryptography.fernet import Fernet, InvalidToken
from app.config import settings

_fernet = Fernet(settings.blogger_bot_token_encryption_key.encode())

def encrypt_token(token: str) -> bytes:
    return _fernet.encrypt(token.encode())

def decrypt_token(encrypted: bytes) -> str:
    try:
        return _fernet.decrypt(encrypted).decode()
    except InvalidToken as exc:
        # Wrong/rotated key, or corrupted row -- surface as a clear error,
        # never silently fall back to treating the row as "no bot configured".
        raise CorruptTokenError() from exc
```
Source: `cryptography.io/en/latest/fernet/` [CITED].

### Alembic migration shape (mirrors this project's existing migrations)
```python
def upgrade() -> None:
    op.create_table(
        "blogger_bots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("blogger_id", sa.Integer(), sa.ForeignKey("bloggers.id"), nullable=False),
        sa.Column("encrypted_token", sa.LargeBinary(), nullable=False),
        sa.Column("webhook_secret", sa.String(), nullable=False),
        sa.Column("bot_username", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_unique_constraint("uq_blogger_bots_blogger_id", "blogger_bots", ["blogger_id"])
    op.create_unique_constraint("uq_blogger_bots_webhook_secret", "blogger_bots", ["webhook_secret"])
```
Mirrors the existing convention seen across `alembic/versions/` (e.g. `ebd9f3cf2bd8_add_payments_table_and_extend_.py`, `cb319b739193_add_support_messages_table.py`) — single-purpose table, FK to `bloggers`, generated via `alembic revision --autogenerate` then reviewed, per `.claude/CLAUDE.md`'s established workflow.

## State of the Art

| Old Approach (this codebase, Phases 1-4) | New Approach (this phase) | When Changed | Impact |
|--------------------------------------------|------------------------------|---------------|--------|
| One process-lifetime `Bot` singleton (`app/bot/bot.py`), imported directly everywhere | One `Dispatcher`, N cached `Bot` instances resolved per webhook route/blogger | This phase | Every subscriber-facing send site must resolve a bot instead of importing one; every cron job sweep loop must resolve per-iteration instead of once per run |
| One webhook route (`POST /webhook/telegram/{secret}`) | Two webhook routes — platform (unchanged) + per-blogger (new, secret-per-row) | This phase | `app/main.py` gains a second route; `ALLOWED_UPDATES` reused verbatim for the new route |
| `file_id` passthrough assumed safe within `_send_review_dm` (was safe — single bot, so any `file_id` the process ever saw was valid for the one bot doing the sending) | Must switch to byte re-upload (`BufferedInputFile`) once sender and receiver bots differ | This phase | Direct code change in `_send_review_dm`, not just a "swap the bot variable" refactor |

**Deprecated/outdated:** The `.claude/CLAUDE.md`/`PROJECT.md` "один общий бот" (one shared bot) constraint line is the one piece of project documentation actively contradicted by this phase — already flagged in STATE.md as a known, unresolved doc-update gap, not new information from this research.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | aiogram's `AiohttpSession` lazily recreates its `aiohttp.ClientSession` after `.close()` is called, so closing a cached blogger `Bot`'s session mid-process doesn't permanently break it | Common Pitfalls, Pitfall 3 | If false, closing a cached bot's session anywhere other than final app shutdown would permanently disable that blogger's bot until process restart — verify directly against the installed aiogram 3.29.1 source before relying on this in the plan, mirroring how quick task 260721-lsr source-verified a different aiogram internal rather than assuming |
| A2 | The `cryptography` package's `SUS` verdict from the project's package-legitimacy checker is a metadata-completeness artifact (incomplete PyPI JSON response), not a genuine risk signal | Package Legitimacy Audit | Low — even if wrong, the protocol's own gate (`checkpoint:human-verify` before install) already catches it; this is a well-known package by a well-known maintainer with an unambiguous public track record, so the practical risk of this specific package being malicious is very low regardless |

**If this table is empty:** N/A — two low-risk assumptions logged above; both are independently gated by existing project practice (source-verification precedent, package legitimacy checkpoint) rather than left unverified.

## Open Questions

1. **Should the token-intake flow use an explicit "awaiting token" state flag, or infer it purely from "Blogger has no BloggerBot row yet"?**
   - What we know: D-09 says a resubmission is always treated as a fresh setup, meaning the flow must accept a NEW token even when a `BloggerBot` row already exists (in "revoked" status, say).
   - What's unclear: Whether the platform bot should require the blogger to explicitly tap a "reconnect my bot" button/deep-link before it starts treating their next plain-text message as a candidate token (safer — avoids accidentally treating an unrelated message as a token attempt), or infer intent purely from message shape (looks like a BotFather token: `\d+:[A-Za-z0-9_-]{35}` pattern).
   - Recommendation: Require an explicit trigger (a Settings-screen button/deep-link that sets a short-lived "awaiting token" flag, e.g. a nullable `Blogger.bot_setup_started_at` timestamp with a short TTL) rather than pattern-matching every incoming message against a token-shaped regex — safer, and matches the existing project convention of server-driven explicit screen/flow state (D-06's own framing: "mandatory, sequential continuation, not an optional later step" implies a real flow entry point, not passive message sniffing).

2. **Where exactly does the "add bot as channel admin" re-check for the blogger's NEW bot live — a new Mini App screen, or reuse the existing channel-picker screen?**
   - What we know: D-03/D-06 require this step to retarget the new bot; the existing onboarding flow already has a "channel preview" step (Phase 1) that this could visually mirror.
   - What's unclear: Whether it's cleaner to reuse the exact existing onboarding screen (Phase 1's channel-connect step) pointed at the new bot, or build a dedicated "reconnect admin rights" screen scoped to this phase, since the blogger has ALREADY selected/published a channel once (Phase 1) — this is a re-grant of admin rights on an already-known channel, not a fresh channel selection.
   - Recommendation: Planner should treat this as a UI-SPEC decision (likely warrants a `gsd-ui-phase`/`UI-SPEC.md` pass given the phase touches onboarding flow screens) rather than something this backend-focused research should prescribe.

## Environment Availability

Not applicable — this phase introduces one new Python dependency (`cryptography`, verified available on PyPI above) and one new environment variable (`BLOGGER_BOT_TOKEN_ENCRYPTION_KEY`, generated once via `Fernet.generate_key()` and set on Railway — no external service, no new infrastructure). No new external tool/service dependency exists to audit.

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-----------------|
| V2 Authentication | No (not directly) | The blogger's identity submitting the token is already established via their Telegram `telegram_user_id` on the existing platform-bot session — no new authentication mechanism introduced |
| V3 Session Management | No | No new session concept — Telegram chat identity is the existing "session" |
| V4 Access Control | Yes | Webhook secret comparison via `hmac.compare_digest` (constant-time, mirrors the existing platform route); the token-intake filter must verify the sending Telegram user IS the owning `Blogger` (`Blogger.telegram_user_id == message.from_user.id`) before accepting a token for that blogger's row — reuse the exact ownership-check discipline `T-02-03-01`'s review-callback fix already established in this codebase |
| V5 Input Validation | Yes | Validate the submitted string looks like a plausible bot token shape before calling `getMe` (cheap pre-filter, avoids wasting a Bot API round-trip on obvious garbage), but the REAL validation is `getMe()` itself succeeding — never trust client-side shape-matching alone as proof of a valid token |
| V6 Cryptography | Yes | `cryptography.fernet.Fernet` — never hand-roll; key lives exclusively in `pydantic-settings`-typed env config (`app/config.py`), never hardcoded, never logged (mirrors `.claude/CLAUDE.md`'s existing "never logged" discipline already applied to `bot_token`) |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|---------------------|
| A malicious actor submits a bot token for a bot they don't control, targeting another blogger's row | Spoofing / Tampering | Ownership check: only the `Blogger` row matching `message.from_user.id` can have its `BloggerBot` row created/replaced — never accept a blogger_id from client-supplied data |
| Bot token or webhook secret logged in plaintext (application logs, error traces, reverse-proxy access logs) | Information Disclosure | Never log the raw token (D-05 already states this); never put the token in a URL (Pattern 2's rationale for secret-in-path, not token-in-path); ensure `str(exc)` in any error-notification template does not accidentally interpolate a raw token if a future exception message ever includes request details |
| Encryption key loss (env var lost/rotated without a migration plan) makes every stored token permanently undecryptable | Denial of Service (self-inflicted) | Document the key as a critical, back-up-worthy secret (same tier as `DATABASE_URL`); MVP scope explicitly has no key-rotation mechanism (`MultiFernet` is the documented upgrade path if ever needed) — flag this as an operational runbook item, not a code gap, per D-09's "fresh setup on failure" being the accepted MVP-level recovery story anyway (a lost key would just mean every blogger re-sends their token, same UX as D-08/D-09's existing revoked-token recovery path) |
| Revoked-token detection false-negative (blogger's bot silently stops working, no notification ever fires) | — (availability/reliability, not a STRIDE security category, but flagged since D-08 depends on it) | The centralized session-middleware approach (Pattern 5) reduces the chance of a missed call site compared to per-call-site try/except; still needs a periodic active health-check (e.g. a lightweight `get_me()` probe per active `BloggerBot` in the daily sweep) as a backstop for the case where a blogger's bot never receives ANY outbound send attempt for a long stretch (e.g. an inactive blogger with zero pending renewals) |

## Sources

### Primary (HIGH confidence)
- `docs.aiogram.dev/en/latest/dispatcher/webhook.html` — `Dispatcher.feed_update(bot, update)` multi-bot pattern, `Update.model_validate(..., context={"bot": bot})`, `TokenBasedRequestHandler` and its "not recommended, token logged by proxies" caveat [CITED]
- `docs.aiogram.dev/en/latest/api/session/middleware.html` — client-session request middleware, wraps every outbound API call per `Bot` instance [CITED]
- `docs.aiogram.dev/en/latest/dispatcher/errors.html` — `TelegramUnauthorizedError` (401, invalid/revoked token) [CITED]
- `cryptography.io/en/latest/fernet/` — Fernet API surface (`generate_key`, `encrypt`/`decrypt`, `MultiFernet`, `InvalidToken`) [CITED]
- PyPI registry (`python3 -m pip index versions cryptography`) — confirmed `cryptography` current release `50.0.0`, checked 2026-08-01 [VERIFIED]
- Direct reads of this codebase: `app/main.py`, `app/bot/bot.py`, `app/bot/handlers.py`, `app/services/subscription_service.py`, `app/services/channel_access.py`, `app/jobs/sweep_renewals.py`, `app/jobs/sweep_billing.py`, `app/jobs/sweep_resubmissions.py`, `app/scheduler.py`, `app/config.py`, `app/db/models.py`, `app/api/blogger.py` (lines 180-240, the `_live_bot_is_admin` 401/403-precedent), `.planning/quick/260716-rgz-.../260716-rgz-SUMMARY.md` [VERIFIED — read directly this session]

### Secondary (MEDIUM confidence)
- WebSearch cross-checked across multiple independent sources (grammY docs, tdlib/telegram-bot-api GitHub issues, Telegram Bot API community discussion) confirming `file_id` is bot-scoped and non-portable, `file_unique_id` is the only cross-bot-stable identifier [CITED — consistent across sources, not a single-source claim]
- WebSearch on Fernet key-management best practices (key rotation via `MultiFernet.rotate()`, env-var vs. vault storage tradeoffs) — general cryptography-library guidance, consistent across multiple results [CITED]

### Tertiary (LOW confidence)
- The `AiohttpSession.close()`-then-lazy-reopen claim (Assumption A1) — based on training knowledge of aiogram's source structure, not independently confirmed via WebSearch this session. Flagged in Assumptions Log; verify against the installed 3.29.1 source before the plan relies on it.

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — aiogram multi-bot pattern and Fernet are both directly cited against official docs; `cryptography` version verified against the live PyPI registry
- Architecture: MEDIUM-HIGH — the webhook/routing/caching design is a direct, low-risk extension of this codebase's own existing patterns (`WEBHOOK_SECRET`, `_register_webhook`, `channel_access.py`'s already-bot-agnostic design); the call-site migration table is grounded in direct reads of the actual files, not inference
- Pitfalls: HIGH for the file_id and DI-bound-bot pitfalls (both independently verified/grounded in direct code reads); MEDIUM for the session-lifecycle pitfall (flagged as needing source-verification before the plan finalizes it, per Assumption A1)

**Research date:** 2026-08-01
**Valid until:** 30 days (aiogram 3.x API surface used here has been stable for many releases; re-verify if aiogram is upgraded past 3.29.1 before this phase executes, and re-run the package-legitimacy check on `cryptography` if a significant delay occurs before planning proceeds)
