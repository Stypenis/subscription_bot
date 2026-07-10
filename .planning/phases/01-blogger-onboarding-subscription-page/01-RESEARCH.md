# Phase 1: Blogger Onboarding & Subscription Page - Research

**Researched:** 2026-07-10
**Domain:** Telegram Bot API channel-admin discovery, aiogram 3 event handling, Mini App deep-linking, subscription pricing data model
**Confidence:** MEDIUM overall — Telegram Bot API mechanics are HIGH confidence (official docs, cross-checked); aiogram code patterns are MEDIUM (community/doc-site sourced, no Context7/MCP docs provider available this session); pricing-versioning pattern is MEDIUM (converged from multiple platform docs, not project-specific).

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Self-attestation, not external verification. Blogger types their ИНН and confirms via checkbox that they are self-employed/ИП — no call to an external registry (e.g. ФНС) in MVP.
- **D-02:** The compliance check does NOT block page creation/publishing. The blogger's subscription page (channel name/photo, about text, price) is created and published immediately during onboarding regardless of compliance status.
- **D-03:** The compliance check DOES block payment acceptance. Until the blogger completes the self-attestation step, the page is live and viewable, but the "Оплатить" flow for subscribers is not active for that blogger.
- **D-04:** On first bot entry, the bot proactively checks which channels it's already an admin in (via Telegram Bot API) and shows that list first if non-empty.
- **D-05:** If the bot finds no channels where it's already admin, it shows the "add the bot as admin to your channel" instruction instead — no empty list is shown.
- **D-06:** The blogger's payment link (existing self-employment payment link/QR, per `payments_research.md` §10) is entered during Phase 1 onboarding, in the same flow as channel/price/about — not deferred to Phase 2. Phase 2 (payment/verification) consumes this stored link; it does not collect it.

### Claude's Discretion

Not explicitly separated into a distinct "discretion" list in CONTEXT.md beyond the above locked decisions. Treat anything not covered by D-01..D-06 above (e.g., exact schema shape for the channel-membership tracking table, exact slug length/format, whether to build a plain public HTML fallback page alongside the Telegram deep link — see Open Question 1) as Claude's discretion, informed by this research.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope (per CONTEXT.md `<deferred>` section).

### Specific Ideas (from CONTEXT.md `<specifics>`)

- Compliance gate is UX-only in MVP: page always publishes, only the payment button is gated behind self-attestation completion.
- Channel picker should feel like "one click if already admin," per the prototype's Шаг 1 screen (list with a checkmark for already-connected, "+" row for "add bot as admin").
</user_constraints>

## Summary

This phase has one genuinely hard technical problem (D-04/D-05: "show channels the bot is already admin in") and several well-understood ones. The hard problem has a definitive answer: **the Telegram Bot API has no method to enumerate all chats where a bot is an admin.** `getChatAdministrators` requires a `chat_id` you already know, and there is no `listAdministeredChats`-style call. The only sanctioned mechanism is to listen for `my_chat_member` updates — which Telegram sends to the bot every time its own membership status changes in any chat (added, promoted, demoted, removed) — and persist those events in your own database from the moment the bot starts receiving updates. This means the "already admin" list in D-04 is only ever as good as what the bot has *itself observed*, not a live query against Telegram; if the bot was offline (not polling/webhook-listening) when a blogger added it as admin, that event is gone after 24 hours and won't appear until the blogger re-triggers it (e.g., by removing and re-adding, or the bot proactively re-verifying known channels with `getChatMember`).

For ONBD-05 (auto-populate channel name/photo), `getChat` returns `title` directly and an optional `photo` object (`small_file_id`/`big_file_id`); actual image bytes require a second call to `getFile` and then a direct HTTPS download from Telegram's file server — critically, that download URL embeds the raw bot token, so it must never be exposed to the browser/Mini App directly; the backend must fetch-and-proxy or cache the image.

For ONBD-04 (unique subscription page URL), the discovery documents (`tz_bot.md` §0's "аналог `web.tribute.tg/<блогер>`") and the prototype screen (`bot.me/anya_fit`) point in slightly different directions, but given this project's Mini App needs Telegram's `initData` for anything auth-relevant (already decided in ARCHITECTURE.md), the shareable "subscription page URL" a blogger gets must actually be a **Telegram deep link** in the form `https://t.me/<bot_username>?startapp=<slug>`, not a bare HTTPS URL to the FastAPI backend — a plain browser URL outside Telegram cannot run the Mini App JS bridge. The `<slug>` travels through Telegram unmodified into `initDataUnsafe.start_param` (and the validated `initData.start_param` server-side), so the backend uses it to look up which blogger's page to render.

For PRICE-01/02 (change price without affecting paid periods), the standard SaaS pattern — confirmed converging across Apple App Store, Google Play, and dedicated subscription-billing platforms — is to store the *current* price on the blogger's own record (mutable, changed anytime) but snapshot/copy the price onto each subscription/payment record at the moment it's created. Never let a price edit cascade to existing rows.

For COMP-01 (self-attestation only, D-01), no external verification call is needed at all; the only technical decision is what "self-attestation" data to store (ИНН string + a boolean/timestamp of confirmation) and how the payment button gates on it. Optional (not required by D-01): validate the ИНН's format/checksum client- or server-side before accepting it, catching typos without ever calling ФНС — a solved problem via `python-stdnum`, not worth hand-rolling the checksum algorithm.

**Primary recommendation:** Build a persistent `bot_channel_memberships`-style table populated exclusively from `my_chat_member` updates (aiogram `ChatMemberUpdatedFilter`), use it (plus a defensive `getChatMember` re-check) to power the "your channels" list; generate subscription-page slugs with `secrets.token_urlsafe()` and expose them as `t.me/<bot>?startapp=<slug>` deep links; snapshot price onto payment/subscription rows rather than referencing the blogger's live price column.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Detecting channels bot is admin in (D-04/05) | API/Backend (bot event handler) | Database/Storage | `my_chat_member` updates arrive at the bot layer; must be persisted immediately since Telegram doesn't replay them after 24h |
| Channel picker UI (list with checkmark / "add admin") | Frontend/Mini App | API/Backend | Mini App renders the list; backend supplies it from the stored memberships table |
| About text + price entry (ONBD-02/03) | API/Backend | Frontend/Mini App | Validation/defaults (500₽) belong server-side; Mini App is just the form |
| Auto channel name/photo (ONBD-05) | API/Backend | CDN/Static (cached image) | `getChat`/`getFile` calls must happen server-side (bot token required); cache/serve the image from the backend, never proxy Telegram's raw file URL to the client |
| Unique subscription page URL (ONBD-04) | API/Backend | — | Slug generation + `t.me/<bot>?startapp=<slug>` construction is a backend concern; "page" itself is Mini App content, not a separate static site |
| Compliance self-attestation (COMP-01) | API/Backend | Database/Storage | Single boolean/timestamp + ИНН string; no external service call (D-01) |
| Payment-button gating on compliance (D-03) | API/Backend | Frontend/Mini App | Backend is source of truth for whether payment is allowed; frontend just reflects it (never trust a client-side flag for this) |
| Price change (PRICE-01) | API/Backend | Database/Storage | Update blogger's current-price column; must never touch historical subscription/payment rows |
| Price immutability for paid periods (PRICE-02) | Database/Storage | — | Achieved by data modeling (snapshot price at payment time), not by application-layer "don't touch old rows" discipline alone |
| Payment link entry (D-06) | API/Backend | Database/Storage | Plain string/URL field, no validation beyond "looks like a URL"; consumed by Phase 2, not processed in Phase 1 |

## Standard Stack

### Core

This phase adds no new core technologies beyond what `.planning/research/STACK.md` already locked in (aiogram 3.29.1, FastAPI 0.139.0, SQLAlchemy 2.0.51 + asyncpg, Alembic). Do not re-derive these; reuse them as-is.

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| aiogram | 3.29.1 (already pinned) | `my_chat_member` event handling via `ChatMemberUpdatedFilter` | Already the project's chosen bot framework; ships the exact filter this phase's hardest problem needs |
| `secrets` (stdlib) | Python 3.12 stdlib | Subscription page slug generation | `secrets.token_urlsafe(n)` output alphabet (`A-Z a-z 0-9 - _`) is exactly the character set Telegram's `startapp` parameter allows — no extra encoding step needed |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| `python-stdnum` | 2.2 (verified on PyPI, 35 releases since 2010, active) | Optional ИНН (10/12-digit) checksum validation | Catches typos in the self-attested ИНН without calling any external registry (stays compliant with D-01). **Flagged `[SUS]` by the automated legitimacy check due to unresolved download-count signal — see Package Legitimacy Audit.** Purely optional; a bare `len(inn) in (10, 12) and inn.isdigit()` format check is a legitimate lighter-weight alternative if the planner wants to avoid the extra dependency. |

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `secrets.token_urlsafe()` slug | `uuid4().hex` | UUID4 guarantees uniqueness, not secrecy/unguessability; also produces a longer, less URL-friendly string. `token_urlsafe` is the stdlib's own recommendation for security/enumeration-resistant tokens. |
| Storing my_chat_member events in their own table | Deriving "admin channels" from a generic "channels" table with a status column | Functionally similar; the distinction that matters is that this table must be populated by the event listener **independently of onboarding ever starting**, so a blogger who adds the bot before opening the Mini App still shows up. Name/shape is a planner/schema decision, not a research finding. |
| Format-only ИНН validation | `python-stdnum` checksum validation | Format-only is zero-dependency and sufficient to satisfy COMP-01 literally; checksum validation is a nice-to-have UX improvement (catches a fat-fingered digit), not a requirement. |

**Installation (only if the optional ИНН checksum library is adopted):**
```bash
pip install python-stdnum==2.2
```

**Version verification:** `python-stdnum` confirmed current at 2.2 via `pip index versions python-stdnum` and PyPI JSON API (35 historical releases, GitHub repo `arthurdejong/python-stdnum` linked from PyPI metadata) — 2026-07-10.

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| python-stdnum | pypi | 35 releases since ~2010, latest 2.2 published 2026-01-04 | Unknown to automated checker (`unknown-downloads` signal) | github.com/arthurdejong/python-stdnum (linked from PyPI metadata) | SUS (automated) | Flagged — planner must add `checkpoint:human-verify` before installing, OR skip it entirely in favor of the zero-dependency format-only ИНН check described above |

**Packages removed due to `[SLOP]` verdict:** none
**Packages flagged as suspicious `[SUS]`:** `python-stdnum` — the automated legitimacy checker could not resolve a download-count signal (tool limitation, not necessarily a real risk signal: manual inspection found a mature package with 35 releases across 16 years and a real, long-standing project homepage/GitHub repo). Still following protocol: gate behind `checkpoint:human-verify` if the planner chooses to include it, or drop it in favor of the simpler format check.

*No other new external packages are needed for this phase — `aiogram`, `fastapi`, `sqlalchemy`, `asyncpg`, `alembic`, `pydantic` were already audited in `.planning/research/STACK.md`.*

## Architecture Patterns

### System Architecture Diagram

```
Blogger's Telegram client
      │
      │ (A) adds @YourBot as admin to their channel  ──────────────┐
      │      (via Telegram's native "Add Admin" UI,                │
      │       NOT via the bot/Mini App)                            │
      │                                                             ▼
      │                                          Telegram sends my_chat_member
      │                                          update to the bot's webhook/
      │                                          polling connection
      │                                                             │
      │                                                             ▼
      │                                          ┌──────────────────────────────┐
      │                                          │ aiogram Router               │
      │                                          │ @router.my_chat_member(      │
      │                                          │   ChatMemberUpdatedFilter)   │
      │                                          └──────────────┬───────────────┘
      │                                                         │ upsert
      │                                                         ▼
      │                                          ┌──────────────────────────────┐
      │                                          │ bot_channel_memberships table │
      │                                          │ (chat_id, title, added_by,    │
      │                                          │  status, updated_at)          │
      │                                          └──────────────┬───────────────┘
      │                                                         │
      │ (B) opens bot → Mini App                                │ queried by
      ▼                                                         │
┌─────────────────────────┐   GET /api/blogger/channels         │
│ Mini App (initData auth)│──────────────────────────────────▶  │
│  Шаг 1: channel picker   │◀─────────── list filtered by ───────┘
└──────────┬───────────────┘   added_by == this telegram user,
           │                    status == administrator,
           │                    chat_id not already linked elsewhere
           │ blogger picks channel / or gets "add bot as admin"
           │ instructions if list is empty (D-05)
           ▼
┌─────────────────────────┐
│ Шаг 2-3: about + price   │  POST /api/blogger/onboard
│  (default 500₽ if unset) │──────────────────────────────────▶ backend validates,
└──────────┬───────────────┘                                    creates blogger row,
           │                                                    calls getChat()+getFile()
           │                                                    to cache channel name/photo
           ▼
┌─────────────────────────┐
│ Шаг 3.5: payment link +  │  (D-06: payment link entered here,
│  ИНН self-attestation    │   consumed later by Phase 2)
└──────────┬───────────────┘
           │ generates slug via secrets.token_urlsafe()
           ▼
┌─────────────────────────┐
│ Шаг 4: "Опубликовано"    │  page is live immediately (D-02);
│  shows t.me/<bot>        │  "Оплатить" gated separately on
│  ?startapp=<slug>        │  compliance (D-03), not on this step
└──────────┬───────────────┘
           │
           ▼
   Shared with subscribers (out of scope for Phase 1,
   consumed by Phase 2's offer/payment flow)
```

### Recommended Project Structure

Extends the structure already defined in `.planning/research/ARCHITECTURE.md` — this phase populates, not redefines, it:

```
app/
├── bot/
│   └── handlers.py           # add: my_chat_member handler (channel discovery)
├── api/
│   └── blogger.py            # add: /api/blogger/channels, /onboard, /settings routes
├── services/
│   └── blogger_service.py    # add: onboarding orchestration, slug generation,
│                               #      getChat/getFile photo caching, price-change logic
├── db/
│   └── models.py             # add: Blogger, Channel/BotChannelMembership,
│                               #      Subscription-price-snapshot fields (used by Phase 2+)
```

### Pattern 1: Persist `my_chat_member` events unconditionally, independent of onboarding state

**What:** Register the `my_chat_member` handler globally (not scoped to an onboarding conversation state machine) and upsert into `bot_channel_memberships` on every event — including demotions/removals (`ADMINISTRATOR >> IS_NOT_MEMBER` and similar transitions), not just promotions.

**When to use:** From the very first deploy — this event stream is the *only* source of truth for "which channels is this bot admin in," so gaps in listening create permanent, unrecoverable-without-a-manual-recheck gaps in D-04's list.

**Example:**
```python
# Source: aiogram docs (docs.aiogram.dev/en/latest/utils/web_app.html,
# ChatMemberUpdatedFilter — see mastergroosha.github.io/aiogram-3-guide/special-updates/)
from aiogram import Router
from aiogram.filters.chat_member_updated import (
    ChatMemberUpdatedFilter, IS_NOT_MEMBER, ADMINISTRATOR, MEMBER, LEFT, KICKED
)
from aiogram.types import ChatMemberUpdated

router = Router()

@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> ADMINISTRATOR)
)
async def bot_promoted(event: ChatMemberUpdated):
    await channel_service.upsert_membership(
        chat_id=event.chat.id,
        title=event.chat.title,
        added_by_user_id=event.from_user.id,
        status="administrator",
    )

@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=ADMINISTRATOR >> (LEFT | KICKED | MEMBER))
)
async def bot_demoted_or_removed(event: ChatMemberUpdated):
    await channel_service.upsert_membership(
        chat_id=event.chat.id,
        title=event.chat.title,
        added_by_user_id=event.from_user.id,
        status="left",
    )
```

### Pattern 2: Defensive re-check before trusting stored admin status

**What:** Before showing a channel as connectable, and again before any grant/revoke operation later, call `bot.get_chat_member(chat_id, user_id=bot.id)` and confirm `isinstance(result, (ChatMemberAdministrator, ChatMemberOwner))` rather than trusting the DB row blindly.

**When to use:** Any time the stored membership status might be stale (blogger removed bot's admin rights without the bot being online to catch the event, channel deleted, etc.).

**Example:**
```python
# Source: aiogram docs (docs.aiogram.dev/en/latest/api/methods/get_chat_member.html)
from aiogram.types import ChatMemberAdministrator, ChatMemberOwner

async def is_still_admin(bot, chat_id: int) -> bool:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return isinstance(member, (ChatMemberAdministrator, ChatMemberOwner))
```

### Pattern 3: Subscription page URL is a Telegram deep link, not a bare HTTPS URL

**What:** Generate `https://t.me/<bot_username>?startapp=<slug>` (main Mini App, configured once via BotFather's Menu Button / "Configure Mini App" — a one-time developer setup step, not per-blogger). The Mini App reads the slug from the *validated* `start_param` field of `initData` server-side (never trust `initDataUnsafe` for anything beyond convenience/UX) to know which blogger's page to render.

**When to use:** Any time you need a per-blogger shareable link, per ONBD-04.

**Example:**
```python
# slug generation — Source: Python stdlib secrets docs (docs.python.org/3/library/secrets.html)
import secrets
slug = secrets.token_urlsafe(9)  # ~12 url-safe chars, alphabet already startapp-compatible

page_url = f"https://t.me/{bot_username}?startapp={slug}"
```
```
# Reading it back server-side — Source: aiogram WebApp utils
# (docs.aiogram.dev/en/latest/utils/web_app.html)
from aiogram.utils.web_app import safe_parse_webapp_init_data

init_data = safe_parse_webapp_init_data(token=bot_token, init_data=raw_init_data_header)
slug = init_data.start_param  # look up blogger by this
```

**Constraint (Telegram-enforced):** `startapp` values are limited to `A-Z a-z 0-9 _ -` and 512 characters max — `secrets.token_urlsafe()`'s output alphabet already satisfies this, no extra encoding required.

### Pattern 4: Snapshot price at payment/subscription-creation time, never reference the live column

**What:** The blogger's `price` column is the *current* asking price, freely mutable (PRICE-01). Every subscription/payment row copies the price into its own `price_paid` (or equivalent) column at creation time. Changing the blogger's `price` column later has zero effect on any existing row — no special-case code needed, it falls out of the data model.

**When to use:** Always, per PRICE-02 — this is a schema decision that must be made in Phase 1's schema even though the actual payment-creation code lands in Phase 2.

### Anti-Patterns to Avoid

- **Trying to poll for "all chats where I'm admin":** No such Bot API call exists (confirmed: `getChatAdministrators` needs a known `chat_id`; there is no bot-scoped equivalent). Don't build retry/polling logic hoping to find one — the only mechanism is the `my_chat_member` event stream.
- **Treating `startapp`/`start_param` as authenticated:** It travels through `initDataUnsafe` unsigned; only the parsed-and-verified `initData` (HMAC-checked via `safe_parse_webapp_init_data`) should be trusted for anything beyond "which page to show." Since the subscription page content itself is public (D-02), this is low-stakes here — but do not let this become a copy-pasted precedent for security-relevant reads elsewhere in the codebase (e.g., payment actions).
- **Exposing Telegram's raw file-download URL to the client:** `https://api.telegram.org/file/bot<TOKEN>/<path>` contains the bot token in plaintext. Never construct this URL in frontend code or return it directly from an API response — the backend must fetch the bytes and serve/cache them itself.
- **Mutating historical payment rows when price changes:** Don't implement PRICE-02 as "check the payment's timestamp is before the price-change timestamp" application logic scattered across the codebase — snapshot the price once, at write time, and every future correctness check becomes free.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Telegram `initData` HMAC validation | Custom HMAC-SHA256 field-ordering/encoding logic | `aiogram.utils.web_app.safe_parse_webapp_init_data()` / `check_webapp_signature()` | Already flagged in STACK.md as an auth-bypass risk if hand-rolled; this phase is the first place `initData` validation is actually exercised (every Mini App API call), so the risk is live starting here |
| Unguessable slug generation | Custom random string generator (e.g., `random.choice` over an alphabet) | `secrets.token_urlsafe()` | `random` module is not cryptographically secure; a guessable slug on a page that (later) gates payment access is a real risk surface |
| ИНН checksum validation (optional) | Hand-rolled Russian ИНН checksum algorithm | `python-stdnum`'s `stdnum.ru.inn` (if adopted — see Package Legitimacy Audit) | The Russian ИНН checksum is a documented but fiddly weighted-modulo algorithm; a maintained library removes an easy off-by-one source, though it is explicitly optional for this phase (D-01 only requires self-attestation, not automatic validation) |

**Key insight:** The channel-discovery problem (D-04) looks like it should be a simple API query and isn't — the entire pattern only works if the event listener has been running continuously since before any blogger interaction. This is the one place in this phase where "hand-rolling" isn't really an option (there's no library to substitute) — the correctness burden is entirely on getting the event-persistence pattern right from day one.

## Common Pitfalls

### Pitfall 1: Missing `my_chat_member` events because the bot wasn't listening yet
**What goes wrong:** A blogger adds the bot as admin to their channel before ever opening the Mini App (or during a deploy window when the bot process is restarting). D-04's "already admin" list comes up empty for that channel even though the bot genuinely has the rights.
**Why it happens:** Telegram only delivers `my_chat_member` updates to a bot that is actively polling or has a working webhook at the moment the event occurs; queued updates are dropped after 24 hours.
**How to avoid:** D-05 already covers the user-facing fallback (show "add bot as admin" instructions when the list is empty) — make sure that fallback path also works for a blogger who *did* add the bot but got missed by the event stream, e.g., by having the "add admin" instructions screen also silently re-check via `getChatMember` for any channel the blogger explicitly names/selects (e.g., forwards a message from the channel, or the flow otherwise learns the chat_id some other way), not just relying purely on the stored table.
**Warning signs:** Support messages like "I added the bot but it's not showing up" with no corresponding `bot_channel_memberships` row.

### Pitfall 2: One channel claimed by multiple bloggers, or a non-owner admin claiming a channel
**What goes wrong:** `my_chat_member.from_user` is whoever performed the "add admin" action in Telegram's UI — for a small fitness-blogger channel this is almost always the actual owner, but nothing in the API guarantees it. Without a uniqueness constraint, two different Telegram accounts could each try to onboard using the same channel.
**Why it happens:** Telegram's admin model doesn't map 1:1 onto "who legitimately owns this monetizable channel" — anyone with rights to add admins could trigger the event.
**How to avoid:** Enforce a DB-level unique constraint on `channel.chat_id` at the point a blogger's onboarding *links* a channel to their blogger row (not at the raw `bot_channel_memberships` upsert stage, which should just track raw Telegram state). First blogger to complete onboarding with that channel wins; reject a second blogger trying to claim an already-linked channel with a clear error.
**Warning signs:** Two blogger rows referencing the same `chat_id`.

### Pitfall 3: Exposing the bot token via the channel-photo URL
**What goes wrong:** Constructing `https://api.telegram.org/file/bot<TOKEN>/<file_path>` and returning it directly to the Mini App frontend (or worse, embedding it in publicly shared page HTML) leaks the bot's auth token to anyone who views source/network tab on the public subscription page.
**Why it happens:** It's the most direct-looking way to "just show the photo," and Telegram's own docs describe the URL shape without loudly flagging the leak risk for public-facing use cases.
**How to avoid:** Backend calls `getFile` + downloads the bytes itself, then serves/caches them from an app-controlled URL (e.g., `/media/channel/<chat_id>.jpg` behind the FastAPI app, or stores in the same `bytea`/object-storage pattern already chosen for receipts in STACK.md).
**Warning signs:** Any string containing `api.telegram.org/file/bot` appearing in frontend JS, network requests visible to end users, or committed HTML.

### Pitfall 4: `startapp` payload identity vs. security assumptions
**What goes wrong:** Treating the presence of a valid `start_param` as proof the requester is entitled to view/act on that blogger's page, when in reality anyone can construct/share the same deep link — that's the whole point of it being a *public* subscription page (D-02).
**Why it happens:** Confusing "this request came from a genuine Telegram Mini App launch" (which `initData` HMAC validation *does* prove) with "this specific user is authorized to see this blogger's private data" (which it does not prove, and isn't meant to for a public page).
**How to avoid:** Keep the distinction explicit in the API layer: public subscription-page content (name/photo/about/price) needs no per-viewer authorization beyond "is this a real Mini App request"; anything blogger-only (settings, price change, dashboard) must additionally check that the authenticated Telegram user ID matches the blogger's own `telegram_user_id`.
**Warning signs:** Any blogger-settings endpoint that only checks `start_param` presence/shape rather than the authenticated caller's identity.

## Code Examples

### Detecting bot promoted to channel admin (aiogram 3)
```python
# Source: docs.aiogram.dev/en/latest/utils/web_app.html +
# mastergroosha.github.io/aiogram-3-guide/special-updates/ (cross-checked)
from aiogram import Router
from aiogram.filters.chat_member_updated import ChatMemberUpdatedFilter, IS_NOT_MEMBER, ADMINISTRATOR
from aiogram.types import ChatMemberUpdated

router = Router()

@router.my_chat_member(
    ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> ADMINISTRATOR)
)
async def on_bot_added_as_admin(event: ChatMemberUpdated):
    chat = event.chat
    added_by = event.from_user
    # persist: chat.id, chat.title, added_by.id, status="administrator"
```

### Fetching channel name + photo bytes
```python
# Source: core.telegram.org/bots/api (getChat, getFile) — cross-checked via
# fineshopdesign.com channel-info walkthrough
chat = await bot.get_chat(chat_id)
title = chat.title
if chat.photo:
    file = await bot.get_file(chat.photo.big_file_id)
    file_bytes_io = await bot.download_file(file.file_path)
    # store file_bytes_io.read() in your own storage; never hand file.file_path
    # or a constructed api.telegram.org/file/... URL to the client
```

### Generating and reading the subscription page deep link
```python
# Slug generation — Source: docs.python.org/3/library/secrets.html
import secrets
slug = secrets.token_urlsafe(9)
page_url = f"https://t.me/{bot_username}?startapp={slug}"

# Reading it back, server-side, from a validated Mini App request —
# Source: docs.aiogram.dev/en/latest/utils/web_app.html
from aiogram.utils.web_app import safe_parse_webapp_init_data

init_data = safe_parse_webapp_init_data(token=bot_token, init_data=raw_header_value)
blogger_slug = init_data.start_param
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| Polling `getChatAdministrators` per known channel to detect bot admin status | Listening to `my_chat_member` updates (Bot API v5.1+) | `my_chat_member`/`chat_member` updates introduced in Bot API 5.1 (2021) | Enables real-time, push-based tracking instead of guessing which chat_ids to poll — but only works going forward from when the bot starts listening, which is the crux of this phase's hardest pitfall |

**Deprecated/outdated:** None specific to this phase — Bot API's channel-admin model has been stable since the `my_chat_member` update was introduced.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | The "unique subscription page URL" (ONBD-04) should be a `t.me/<bot>?startapp=<slug>` deep link rather than a bare HTTPS URL to the FastAPI backend, based on reconciling `tz_bot.md`'s "аналог web.tribute.tg/<блогер>" language with the prototype's `bot.me/anya_fit` mockup and the project's already-locked initData-based Mini App auth model. | Architecture Patterns, Pattern 3; System Architecture Diagram | If wrong (e.g., product actually wants a plain public webpage viewable without Telegram, with payment happening via a separate flow), the URL-generation and page-serving approach in the plan would need rework. This is exactly the kind of ambiguity `/gsd-discuss-phase` or the planner should confirm explicitly before locking in the deep-link approach — it wasn't an explicit CONTEXT.md decision. |
| A2 | `python-stdnum`'s `SUS` verdict (automated legitimacy checker) is a false positive caused by an unresolved download-count signal, not a real risk — based on manual inspection of 35 PyPI releases since ~2010 and a linked GitHub repo. | Package Legitimacy Audit | Low risk either way since this package is optional (format-only ИНН validation is a safe zero-dependency fallback); if genuinely compromised, blast radius is limited to a validation-only code path with no network/file-system side effects expected from the library itself. |
| A3 | A channel can only ever belong to one blogger, enforced via a unique constraint on `chat_id` at the "link to blogger" step (not at raw event-tracking). No explicit product decision covers this multi-claim edge case. | Common Pitfalls, Pitfall 2 | If the product actually wants to allow re-assignment/transfer of a channel between bloggers, a hard unique constraint without a transfer/release flow would incorrectly block legitimate use (e.g., blogger loses access to old Telegram account, sets up a new one). |

## Open Questions

1. **Is the subscription page truly meant to be viewable/shareable outside Telegram (e.g., posted on Instagram bio, a non-Telegram-using audience member clicking it), or is "share it anywhere" scoped only to within Telegram?**
   - What we know: D-02 says the page is "live and viewable" once published, and the prototype shows a "Скопировать ссылку" (copy link) button suggesting external sharing.
   - What's unclear: A Mini App fundamentally cannot render outside a Telegram client. If the product intent is "shareable to a non-Telegram audience who then needs to view content and get instructions," a `t.me/...` link still technically "works" (Telegram prompts app install/open), but the experience differs meaningfully from a normal web page.
   - Recommendation: Confirm with the discovery documents' original intent (`tz_bot.md` explicitly says "аналог web.tribute.tg/<блогер>", i.e., Tribute's actual pattern) before the planner locks in deep-link-only. If Tribute genuinely serves a real webpage at a real domain (not just a t.me redirect), a hybrid — a lightweight public HTML page at `/p/<slug>` on the FastAPI-served domain that shows static info (name/photo/about/price) and a "Открыть в Telegram" button pointing to the `t.me/...` deep link for the actual paying flow — may better match intent. This doesn't block planning (either approach reuses the same slug/data model) but affects whether Phase 1 also builds a plain HTML rendering path.

2. **What exactly counts as "self-employment payment link" validation, if any, for D-06's field (payment link entered in Phase 1, consumed in Phase 2)?**
   - What we know: `payments_research.md` §10 explicitly says no bank-specific instructions/validation — just accept a pasted link/QR string.
   - What's unclear: Whether Phase 1 should do even basic "is this a plausible URL" format validation, or accept literally any string (since a QR code's payload isn't always a browser URL).
   - Recommendation: Accept any non-empty string in Phase 1 (matches `payments_research.md`'s explicit "не делать инструкции под конкретные банки" simplicity stance); defer any stricter validation to Phase 2 if payment-link quality becomes an actual observed problem.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python (project target 3.12) | All backend code | ✓ (but wrong version) | System default 3.14.4 | Use a venv/pyenv pinned to 3.12 per STACK.md's explicit "avoid being an early adopter on 3.14" guidance — do not develop against system 3.14 |
| pip | Package installation | ✓ | 26.0.1 | — |
| PostgreSQL (local dev) | Local testing before Railway deploy | ✗ (no local server; `pg_isready` not found) | — | Run Postgres via Docker (`docker run postgres:16`), or develop directly against a Railway-provisioned dev database |
| Docker | Optional local Postgres | ✓ | 28.4.0 | — |
| aiogram / fastapi / sqlalchemy (Python packages) | All backend code | ✗ (not yet installed — expected for a fresh repo) | — | `pip install` per STACK.md's Installation section before starting Phase 1 implementation |

**Missing dependencies with no fallback:** none — every gap has a viable local-dev fallback (Docker Postgres, or developing directly against Railway).
**Missing dependencies with fallback:** local PostgreSQL server (use Docker or Railway dev DB); Python 3.12 (use venv/pyenv, do not rely on system 3.14).

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-------------------|
| V2 Authentication | yes | Telegram `initData` HMAC-SHA256 validation via `aiogram.utils.web_app.safe_parse_webapp_init_data()` on every Mini App API call — this is the entire authentication mechanism, not just a login step |
| V3 Session Management | no (N/A) | No server-side session/cookie model; every request is independently authenticated via fresh `initData` per Telegram's own model |
| V4 Access Control | yes | Blogger-only endpoints (settings, onboarding completion, price change) must check the authenticated Telegram user ID against the blogger row's `telegram_user_id`, not merely that a valid `initData`/`start_param` was present |
| V5 Input Validation | yes | Price (positive number, reasonable bounds), about-text length limit (prototype shows 300 chars), ИНН format (10 or 12 digits, optionally checksum-validated), payment link (non-empty string) — use Pydantic models on every FastAPI route, per STACK.md's existing pydantic choice |
| V6 Cryptography | yes (delegated) | Never hand-roll the `initData` HMAC check (STACK.md already establishes this); this phase is the first to actually exercise it in every blogger-facing API call |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-----------------------|
| Forged/replayed `initData` to impersonate a blogger and change their price or steal their onboarding flow | Spoofing | Validate HMAC signature server-side on every request via aiogram's utility; reject anything failing validation, don't fall back to `initDataUnsafe` |
| Channel-claim race/collision (two Telegram users both try to link the same `chat_id` to different blogger rows) | Tampering / Elevation of Privilege | DB-level unique constraint on the "channel linked to blogger" relationship (see Pitfall 2), not just application-level checks (races under concurrent onboarding requests) |
| Bot token leakage via constructed Telegram file-download URLs shown to end users (channel photo) | Information Disclosure | Backend-side fetch-and-cache of `getFile` results; never construct/return `api.telegram.org/file/bot<TOKEN>/...` URLs to the client (see Pitfall 3) |
| Blogger bypassing the compliance gate (D-03) by calling a payment-related endpoint directly instead of going through the Mini App UI | Elevation of Privilege | Enforce the compliance check server-side on the endpoint that would enable/activate payment acceptance, not just by hiding the "Оплатить" button client-side |
| Guessable subscription-page slugs allowing enumeration of bloggers' pages | Information Disclosure (low severity here, since pages are intentionally public) | `secrets.token_urlsafe()` rather than sequential IDs or short predictable slugs — low severity since content is meant to be public anyway, but still avoids trivial enumeration of the full blogger list |

## Sources

### Primary (HIGH confidence)
- [Telegram Bot API official reference](https://core.telegram.org/bots/api) — `getChat`, `getFile`, `getChatMember`, `getChatAdministrators`, `my_chat_member` field semantics
- [Telegram Mini Apps official docs](https://core.telegram.org/bots/webapps) — deep-link format, `startapp` parameter constraints (character set, 512-char limit)
- Python stdlib docs (`docs.python.org/3/library/secrets.html`) — `token_urlsafe` recommendation over `uuid`/`random`

### Secondary (MEDIUM confidence)
- [aiogram WebApp utils docs](https://docs.aiogram.dev/en/latest/utils/web_app.html) — `safe_parse_webapp_init_data`, `start_param` access
- [aiogram getChatMember docs](https://docs.aiogram.dev/en/latest/api/methods/get_chat_member.html)
- [ChatMemberUpdatedFilter usage — mastergroosha aiogram-3 guide](https://mastergroosha.github.io/aiogram-3-guide/special-updates/) (community, cross-checked against official docs)
- [Telegram Mini Apps — Start Parameter docs](https://docs.telegram-mini-apps.com/platform/start-parameter) (community-maintained doc site, cross-checked against `core.telegram.org/bots/webapps`)
- [GitHub issue: TelegramBots/Telegram.Bot#445 — "how to get a list of chats which my bot is administrator on them?"](https://github.com/TelegramBots/telegram.bot/issues/445) — confirms no enumeration API exists, cross-checked with official docs
- RevenueCat, Google Play Billing, Apple App Store price-change docs (cross-checked, converging pattern) — pricing-snapshot-at-purchase-time model
- `pypi.org/pypi/python-stdnum/json` — version/release history (direct registry check)

### Tertiary (LOW confidence)
- [fineshopdesign.com — "How to get Channel or Group Information using Telegram Bot API"](https://fineshopdesign.com/2022/03/get-channel-or-group-info-using-telegram-api.html) — WebSearch-sourced walkthrough, used only to corroborate official `getChat`/photo field docs, not as a standalone source

### Project sources (read directly, HIGH confidence for product intent)
- `/Users/tema/Desktop/tz_bot.md` §0, §2, §10
- `/Users/tema/Desktop/payments_research.md` §10
- `/Users/tema/Desktop/prototype_bot.html` (Категория 1 — Блогер: Подключение, Шаг 1-4; Категория 1.5 — Управление каналом)
- `.planning/PROJECT.md`, `.planning/research/STACK.md`, `.planning/research/ARCHITECTURE.md`

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — no new core technology decisions, reuses already-verified STACK.md picks; the one new optional package (`python-stdnum`) was directly registry-checked
- Architecture (channel discovery, deep-link URL): MEDIUM — Telegram API mechanics are HIGH confidence (official docs), but the *product* interpretation of "subscription page URL" (Assumption A1) required reconciling ambiguous/conflicting discovery documents and is not an explicit locked decision
- Pitfalls: MEDIUM-HIGH — grounded in official API constraints (24h update retention, no enumeration method) cross-checked across official docs and a corroborating GitHub issue

**Research date:** 2026-07-10
**Valid until:** 30 days (Telegram Bot API and aiogram are stable; re-verify if aiogram major version changes or Telegram ships a native "list administered chats" method, which would simplify D-04 significantly if it ever appears)

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-------------------|
| ONBD-01 | Блогер выбирает свой канал из списка или добавляет бота администратором вручную | `my_chat_member` event-tracking pattern (Pattern 1), defensive re-check (Pattern 2), Pitfall 1 & 2 |
| ONBD-02 | Блогер вводит текст «о себе» | Covered by standard FastAPI/Pydantic input validation (Security Domain V5); no special research needed beyond the 300-char limit visible in the prototype |
| ONBD-03 | Блогер задаёт цену подписки (default 500₽/мес) | Pattern 4 (price snapshot model) establishes the schema shape this default feeds into |
| ONBD-04 | Готовая подписная страница с уникальным URL | Pattern 3 (deep-link URL construction), Open Question 1 (public-web-vs-Telegram-only ambiguity) |
| ONBD-05 | Автоматическое название/фото канала | `getChat`/`getFile` code example, Pitfall 3 (bot-token leakage risk) |
| COMP-01 | Разовая проверка ИНН/самозанятости | D-01/D-02/D-03 already locked in CONTEXT.md; research adds optional `python-stdnum` checksum validation and the Security Domain's compliance-gate-must-be-server-side note |
| PRICE-01 | Блогер меняет цену из кабинета в любой момент | Pattern 4 |
| PRICE-02 | Изменение цены не влияет на уже оплаченные подписки | Pattern 4, Anti-Patterns (mutating historical rows) |
</phase_requirements>

---
*Phase 1 research — Blogger Onboarding & Subscription Page*
*Researched: 2026-07-10*
