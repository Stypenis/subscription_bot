# Phase 1: Blogger Onboarding & Subscription Page - Pattern Map

**Mapped:** 2026-07-11
**Files analyzed:** 9 (new)
**Analogs found:** 0 / 9 (greenfield repository — no prior source code exists)

## Greenfield Notice

This repository currently contains **zero application source code**. `git status`/filesystem scan shows only `.planning/` (docs), `.claude/` (config), and `.gitignore`. A prior draft `bot.py`/`db.py` was intentionally deleted 2026-07-10 as not matching the final architecture (per `01-CONTEXT.md` `<code_context>` and `PROJECT.md` Key Decisions) — there is nothing left to treat as an analog, and no other local project (`idea_bot`, mood-bot) shares this project's stack closely enough to copy structurally (idea_bot uses Flask + GitHub Pages + long-polling; this project uses FastAPI + aiogram-webhook-in-one-process + authenticated Mini App, a deliberate deviation documented in `.claude/CLAUDE.md`).

Because there is no in-repo precedent, this PATTERNS.md instead pins each new file to the **specific RESEARCH.md pattern/code example** the planner must implement it against, plus the **exact project structure** already declared in `.planning/research/ARCHITECTURE.md` (extended by `01-RESEARCH.md`'s "Recommended Project Structure"). Treat RESEARCH.md as the analog source for this phase only; from Phase 2 onward, Phase 1's own files become the real analogs (e.g. Phase 2's payment endpoints should copy Phase 1's `api/blogger.py` request/response/error shape once it exists).

## File Classification

| New File | Role | Data Flow | Analog | Source of Pattern |
|----------|------|-----------|--------|--------------------|
| `app/bot/handlers.py` (add `my_chat_member` handler) | event-handler (bot) | event-driven | none in-repo | RESEARCH.md Pattern 1 + "Code Examples: Detecting bot promoted to channel admin" |
| `app/services/channel_service.py` | service | CRUD (upsert) | none in-repo | RESEARCH.md Pattern 1 (`upsert_membership`) + Pitfall 2 (uniqueness) |
| `app/db/models.py` (add `Blogger`, `BotChannelMembership`, `Channel`) | model | CRUD | none in-repo | RESEARCH.md Pattern 4 (price snapshot fields), Pitfall 2 (unique constraint), Architecture diagram table shape |
| `app/api/blogger.py` (`GET /api/blogger/channels`, `POST /api/blogger/onboard`, settings routes) | controller/route | request-response | none in-repo | RESEARCH.md System Architecture Diagram + Security Domain V2/V4 (initData auth + ownership check) |
| `app/services/blogger_service.py` | service | request-response + file-I/O (photo caching) | none in-repo | RESEARCH.md Pattern 3 (slug/deep-link), "Fetching channel name + photo bytes" code example, Pitfall 3 |
| `app/bot/init_data.py` or equivalent auth dependency | middleware | request-response | none in-repo | RESEARCH.md "Reading it back server-side" code example (`safe_parse_webapp_init_data`), Security Domain V2 |
| `app/api/schemas.py` (Pydantic request/response models for onboarding) | model (DTO) | request-response | none in-repo | `.claude/CLAUDE.md` stack table: pydantic 2.13.4 for request/response schemas; Security Domain V5 |
| `alembic/versions/xxxx_add_blogger_channel_tables.py` | migration | batch | none in-repo | Standard Alembic autogenerate workflow per `.claude/CLAUDE.md` Development Tools table |
| `tests/test_blogger_onboarding.py` | test | request-response (mocked) | none in-repo | `.claude/CLAUDE.md` "pytest + pytest-asyncio... mocking Telegram Bot API calls" (idea_bot's `test_server.py` cited as the precedent *pattern*, not a reusable file — different framework) |

## Pattern Assignments

### `app/bot/handlers.py` (event-handler, event-driven)

**No in-repo analog.** Use RESEARCH.md Pattern 1 verbatim as the implementation template:

```python
# 01-RESEARCH.md lines 194-226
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

Register this router unconditionally at app startup (not gated behind any onboarding state) — see RESEARCH.md Pitfall 1: missed events are unrecoverable without a manual re-check.

**Defensive re-check pattern** (use before ever trusting a stored "administrator" row in the channel-picker UI, per Pattern 2):
```python
# 01-RESEARCH.md lines 236-241
from aiogram.types import ChatMemberAdministrator, ChatMemberOwner

async def is_still_admin(bot, chat_id: int) -> bool:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=bot.id)
    return isinstance(member, (ChatMemberAdministrator, ChatMemberOwner))
```

---

### `app/services/channel_service.py` (service, CRUD/upsert)

**No in-repo analog.** Responsibilities per RESEARCH.md:
- `upsert_membership(chat_id, title, added_by_user_id, status)` — raw Telegram-state tracking table, no uniqueness constraint here (Pitfall 2 explicitly says enforce uniqueness at the *link-to-blogger* step, not this raw upsert).
- `is_still_admin(bot, chat_id)` — Pattern 2 wrapper, call before returning a channel as "connectable" in the picker.

Error handling: no explicit try/except pattern exists yet in-repo; follow FastAPI/aiogram idiom — let unexpected exceptions propagate to a global exception handler (to be established in this same phase, since none exists), do not swallow errors silently in the service layer.

---

### `app/db/models.py` (model, CRUD)

**No in-repo analog.** Two things RESEARCH.md is explicit about that the planner must encode in the schema:

1. **Uniqueness at the link step, not the raw event table** (Pitfall 2):
```
# conceptual shape, not literal source code (schema is planner's decision)
BotChannelMembership: chat_id (not unique), title, added_by_user_id, status, updated_at
Channel: chat_id (UNIQUE, FK constraint enforced when a blogger links it), blogger_id
```

2. **Price snapshot, never a live reference** (Pattern 4, lines 269-273):
> "The blogger's `price` column is the *current* asking price, freely mutable (PRICE-01). Every subscription/payment row copies the price into its own `price_paid` (or equivalent) column at creation time."

This phase only needs to lay the `price` column on `Blogger` plus reserve the shape for a future `price_paid` snapshot column on Phase 2's subscription/payment table — do not let a price edit cascade anywhere in this phase's code.

---

### `app/api/blogger.py` (controller/route, request-response)

**No in-repo analog.** Route list per RESEARCH.md's System Architecture Diagram:
- `GET /api/blogger/channels` — filtered by `added_by == this telegram user`, `status == administrator`, `chat_id not already linked elsewhere`
- `POST /api/blogger/onboard` — validates, creates blogger row, triggers `getChat()`+`getFile()` photo caching
- settings routes (price change, compliance/payment-link update)

**Auth pattern (mandatory on every route in this file):**
```python
# 01-RESEARCH.md lines 359-364
from aiogram.utils.web_app import safe_parse_webapp_init_data

init_data = safe_parse_webapp_init_data(token=bot_token, init_data=raw_init_data_header)
blogger_slug = init_data.start_param  # or telegram user id for authenticated blogger routes
```
Per Security Domain V4 (line 416): blogger-only endpoints must check `init_data`'s authenticated Telegram user ID against the blogger row's `telegram_user_id` — never trust `start_param` presence alone as authorization (Pitfall 4).

**Compliance gate must be server-side** (D-03, Security Domain "Known Threat Patterns" row 4): the endpoint that would enable payment acceptance must itself check the compliance boolean; do not rely on the Mini App merely hiding the "Оплатить" button.

---

### `app/services/blogger_service.py` (service, request-response + file-I/O)

**No in-repo analog.** Two RESEARCH.md code examples apply directly:

**Slug/deep-link generation** (Pattern 3, lines 251-257):
```python
import secrets
slug = secrets.token_urlsafe(9)  # ~12 url-safe chars, alphabet already startapp-compatible
page_url = f"https://t.me/{bot_username}?startapp={slug}"
```

**Channel photo caching — must proxy, never expose raw Telegram file URL** (lines 340-350, Pitfall 3):
```python
chat = await bot.get_chat(chat_id)
title = chat.title
if chat.photo:
    file = await bot.get_file(chat.photo.big_file_id)
    file_bytes_io = await bot.download_file(file.file_path)
    # store file_bytes_io.read() in own storage (bytea, per CLAUDE.md's receipt-storage pattern);
    # never hand file.file_path or api.telegram.org/file/... to the client
```

---

### `app/api/schemas.py` (Pydantic DTOs, request-response)

**No in-repo analog.** No existing schema file to copy from; follow `.claude/CLAUDE.md`'s stated convention of Pydantic v2 `BaseModel`/`BaseSettings` request/response models on every FastAPI route (Security Domain V5): price bounds, about-text length (300 chars per prototype), ИНН format (10/12 digit string), payment link (non-empty string, no further validation per D-07).

---

### `alembic/versions/xxxx_add_blogger_channel_tables.py` (migration, batch)

**No in-repo analog** (no `alembic/` directory exists yet — `alembic init` is itself part of this phase's setup work). Standard workflow per `.claude/CLAUDE.md`: `alembic revision --autogenerate` after defining models in `app/db/models.py`, review the generated migration before applying.

---

### `tests/test_blogger_onboarding.py` (test, request-response/mocked)

**No in-repo analog for this stack.** `~/Desktop/idea_bot/test_server.py` is cited in the user's global CLAUDE.md as the *precedent pattern* (mock external API, don't burn real quota/hit real chats) but is Flask-based and not directly portable. For this project, mock aiogram's `Bot` methods (`get_chat`, `get_file`, `download_file`, `get_chat_member`) and FastAPI's `initData` dependency rather than hitting real Telegram endpoints, per `.claude/CLAUDE.md`'s "pytest + pytest-asyncio... mocking Telegram Bot API calls" line.

---

## Shared Patterns

### Telegram `initData` authentication (applies to every route in `app/api/blogger.py`, and any future API file)
**Source:** RESEARCH.md lines 359-364, 414 (Security Domain V2); library already pinned in STACK.md (`aiogram.utils.web_app.safe_parse_webapp_init_data`)
```python
from aiogram.utils.web_app import safe_parse_webapp_init_data
init_data = safe_parse_webapp_init_data(token=bot_token, init_data=raw_init_data_header)
```
Never fall back to `initDataUnsafe`. Reject on validation failure. This is the *only* auth mechanism in the app (no sessions/cookies, per Security Domain V3 "N/A").

### Ownership check on blogger-only actions
**Source:** RESEARCH.md line 416, Pitfall 4
Apply to: settings, price-change, onboarding-completion, any future blogger-dashboard endpoint. Compare the authenticated `init_data` Telegram user ID against `blogger.telegram_user_id`; `start_param`/slug alone is never sufficient authorization.

### No raw Telegram file URLs to the client
**Source:** RESEARCH.md Pitfall 3 (lines 306-310)
Apply to: any endpoint or Mini App-facing JSON that includes a channel/blogger photo. Backend must fetch-and-store bytes (bytea, per CLAUDE.md's receipt-storage precedent) and serve from an app-controlled path.

### Price snapshot, never live reference
**Source:** RESEARCH.md Pattern 4 (lines 269-273)
Apply to: `app/db/models.py` schema design in this phase (lay the columns), and to Phase 2's payment/subscription-creation code (consumes them). No application-layer "check timestamp" logic — snapshot at write time only.

## No Analog Found

All 9 files above have no in-repo analog — this is expected and correctly reflects the greenfield state. RESEARCH.md substitutes as the pattern source for this phase; from Phase 2 onward the planner/pattern-mapper should treat Phase 1's completed `app/api/blogger.py`, `app/services/*.py`, and `app/db/models.py` as the real in-repo analogs for the same roles.

## Metadata

**Analog search scope:** entire repository (`/Users/tema/Desktop/subscription_bot`, excluding `.git/`)
**Files scanned:** full non-`.git` filesystem listing — 5 files total, all `.planning/`/`.claude/`/`.gitignore` docs/config, zero source code
**Pattern extraction date:** 2026-07-11
</content>
</invoke>
