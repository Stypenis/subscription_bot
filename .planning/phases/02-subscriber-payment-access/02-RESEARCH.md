# Phase 2: Subscriber Payment & Access - Research

**Researched:** 2026-07-11
**Domain:** Telegram receipt-based payment verification (no payment provider), single-use invite-link channel access grant/revoke, aiogram file-upload handling, blogger manual-review inline UI
**Confidence:** MEDIUM overall — Telegram Bot API mechanics (invite links, ban/unban, chat_member updates) are HIGH confidence (official API semantics, cross-checked); aiogram code patterns (file download, CallbackData factory) are MEDIUM (official docs site, no MCP docs provider available this session); "Мой налог" PDF exact field layout remains LOW confidence — genuinely unverified against a real sample, per D-03.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Blogger reviews pending receipts via inline buttons inside the bot itself (not a separate Mini App screen) — matches Phase 1 research's recommendation, faster to build for MVP.
- **D-02:** Only exact file-hash (`sha256`) dedup for screenshots, as originally decided — no perceptual/similarity hashing. A re-saved/re-compressed copy of the same screenshot would not be caught; this is a known, accepted gap for MVP, not silently dropped.
- **D-03:** Build PDF text-extraction (`pdfplumber` + regex) on best-guess assumptions about "Мой налог" receipt structure — informed by public ФНС documentation and general receipt structure, not a real verified sample. Do not block Phase 2 on obtaining a real receipt; revisit/adjust the regex once a real sample is available.
- **D-04:** Use a placeholder/boilerplate offer text for now — one generic offer shared across all bloggers at launch. Legal wording to be finalized later; does not block development. Not per-blogger custom text in this phase.

### Claude's Discretion

Not explicitly separated into a distinct "discretion" list beyond the D-01..D-04 decisions above. Treat anything not covered by them (exact schema shape for payment/receipt records, exact inline-keyboard callback data layout, exact regex patterns for PDF extraction, exact provisional-access UX copy) as Claude's discretion, informed by this research.

### Deferred Ideas (OUT OF SCOPE)

- Perceptual/similarity hashing for screenshot dedup (D-02) — explicitly deferred, not forgotten. Revisit if exact-hash dedup proves insufficient in practice.
- Real "Мой налог" PDF sample validation (D-03) — get a real sample and adjust the extraction regex in a follow-up, not blocking this phase.
- Per-blogger custom offer text (D-04) — placeholder text only for now.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|-------------------|
| OFFER-01 | Первый экран Mini App — текст оферты; остальные экраны недоступны без принятия | Architecture Patterns Pattern 1 (offer-gate as a boolean on Subscriber, checked server-side); D-04 fixes the text itself as placeholder |
| OFFER-02 | Согласие с офертой сохраняется навсегда, повторно не запрашивается | Same pattern — persisted timestamp on the Subscriber row, never re-prompted once set |
| PAY-01 | Подписчик получает платёжную ссылку блогера и инструкцию | Reuses `Blogger.payment_link` (Phase 1, D-06) + `can_accept_payments()` gate (Phase 1 Plan 04) — Pattern 2 |
| PAY-02 | Подписчик присылает боту чек — PDF или скриншот | Pattern 3 (aiogram file-upload handling), Code Examples "Receiving a receipt upload" |
| PAY-03 | Автоматическая проверка: получатель, сумма, чек/скриншот не использован | Pattern 4 (ReceiptVerification service), PDF field structure (Common Pitfalls #4 — unverified format), sha256 dedup (Code Examples) |
| PAY-04 | Явных нарушений нет → доступ выдаётся сразу; заявка всё равно в очередь | Pattern 5 (provisional-grant-then-queue), Data Flow |
| PAY-05 | Блогер вручную подтверждает/отклоняет через бота | Pattern 6 (CallbackData review queue), Don't Hand-Roll (IDOR-safe callback ownership check) |
| PAY-06 | Если оплата не подтвердилась — сутки на новый чек, потом доступ закрывается | Pattern 7 (resubmission-window state machine) |
| ACCESS-01 | После подтверждения — авто-добавление через разовую ссылку | Pattern 8 (ChannelAccessManager.grant), Common Pitfalls #1/#2 |
| ACCESS-02 | Уже в канале — повторная ссылка не создаётся | Pattern 8, Common Pitfalls #5 (idempotent grant) |
| ACCESS-03 | Сбой добавления — уведомление блогеру, не тихий лог | Pattern 8, Common Pitfalls #6 |
</phase_requirements>

## Summary

This phase has three genuinely hard technical problems and several well-understood ones layered on top of Phase 1's established patterns (initData auth, service-layer-owns-writes, ownership-checked routes).

**Hard problem 1 — receipt intake is a *bot message handler*, not a Mini App HTTP endpoint.** Every other Phase 1 surface is a FastAPI route behind `get_current_blogger`. Receipts arrive as Telegram messages sent directly to the bot (per `payments_research.md` §3 step 4 — "подписчик присылает боту квитанцию"), so this phase's primary new capability lives in `app/bot/handlers.py` as a `Router` with `F.document`/`F.photo` filters, downloading bytes via `bot.download()` and storing them as `bytea` (same pattern Phase 1 already established for `channel_photo`). The identity of "who sent this" comes for free from the Telegram message's `from_user.id` — no initData involved, no HMAC to validate, but the subscriber must still be resolved/created from that `telegram_user_id` exactly like `get_or_create_blogger` does for bloggers.

**Hard problem 2 — `chat_member` updates (needed to auto-revoke an invite link on join) are not delivered by this project's current webhook registration.** Telegram's Bot API excludes `chat_member`, `message_reaction`, and `message_reaction_count` from the default `allowed_updates` set unless explicitly requested `[VERIFIED: web search, cross-checked against aiogram's own auto-detection docs]`. Phase 1's README documents a bare `setWebhook` call with no `allowed_updates` parameter — `my_chat_member` (which Phase 1 needs) is in the default set, so it worked without anyone noticing this gap, but `chat_member` (which Phase 2 needs, to detect a subscriber joining via a specific invite link and revoke it) is not. **This phase must re-register the webhook with an explicit `allowed_updates` list that includes `chat_member` alongside everything already relied on**, or the auto-revoke-on-join handler will silently never fire — this is a concrete, session-verified action item, not a hypothetical.

**Hard problem 3 — the manual-review inline-keyboard callback must not trust a client-suppliable payment ID as authorization.** aiogram's `CallbackData` factory (D-01's chosen mechanism) round-trips a `payment_id` field through Telegram back to the bot — anyone who can construct a callback (in principle, a modified client) could supply an arbitrary ID. The handler MUST independently verify the *blogger acting* (the Telegram user clicking the button, from `CallbackQuery.from_user.id`) actually owns the blogger row that the referenced payment belongs to, mirroring Phase 1's `resolve_own_blogger`-style ownership check — never "the row exists, so the click is authorized."

For the receipt-verification pipeline itself (PAY-03), the actual field layout of a real "Мой налог" PDF chek remains unverified in this research pass, same gap Phase 1's research flagged and D-03 explicitly accepts. Public ФНС documentation does confirm the *mandatory* fields any such чек must contain: дата/время, seller's ФИО + "Самозанятый" status, service description, tax rate, buyer type, a unique чек number + FNS-verification QR, and the amount (`[CITED: nalog.gov.ru, cleverence.ru, gazprombank.ru — cross-checked across 3 independent RU sources]`) — this is enough to build a best-effort regex targeting seller name/ФИО-or-ИНН, "Итого"/amount, and чек number, but the exact label text and layout must be treated as a placeholder to revisit once a real sample exists, exactly as D-03 says.

**Primary recommendation:** Extend `app/bot/handlers.py` with a receipt-intake router (document/photo handlers → `receipt_service`), build `ReceiptVerification`/`ChannelAccessManager` as new service modules following Phase 1's `blogger_service` conventions (session-taking functions, service owns transactions), add a `chat_member`-filtered join-detection handler paired with immediate `revokeChatInviteLink`, and re-register the Telegram webhook with an explicit `allowed_updates` list before this phase's join-detection logic can work at all.

## Architectural Responsibility Map

| Capability | Primary Tier | Secondary Tier | Rationale |
|------------|-------------|----------------|-----------|
| Offer acceptance gate (OFFER-01/02) | API/Backend | Frontend/Mini App | Backend is source of truth for "has this subscriber accepted"; Mini App just blocks navigation client-side as UX, never as the actual gate |
| Payment link + instructions display (PAY-01) | API/Backend | Frontend/Mini App | Reuses `can_accept_payments()` gate (Phase 1) + `Blogger.payment_link`; Mini App renders what backend returns |
| Receipt upload intake (PAY-02) | Bot layer (aiogram message handler) | Database/Storage | Receipts arrive as Telegram messages to the bot, not Mini App HTTP requests — this is the one subscriber-facing capability that is NOT a FastAPI route in this project |
| Automatic receipt checks (PAY-03) | API/Backend (service layer) | Database/Storage | `ReceiptVerification` service, called from the bot handler; pure business logic, no Telegram/HTTP concerns leak into it (Pattern 3 in ARCHITECTURE.md) |
| Provisional grant + review queue (PAY-04/05) | API/Backend (service layer) | Bot layer (inline UI) | Grant/queue decision is backend logic; bot only renders `Router`+`CallbackData` UI and calls the same service functions a future Mini App review screen would call |
| Resubmission window / revocation timing (PAY-06) | API/Backend (service layer) | Scheduler (Phase 3+) | This phase implements the state and the immediate transitions; the 24h timeout sweep itself is a scheduler concern that belongs with Phase 3's renewal/grace-period scheduler, not duplicated here |
| Channel access grant/revoke (ACCESS-01/02/03) | API/Backend (service layer) | Telegram Bot API (channel ops) | `ChannelAccessManager` wraps `createChatInviteLink`/`revokeChatInviteLink`/`banChatMember`, called identically from the receipt-check path and (later) the scheduler — never duplicated per ARCHITECTURE.md Anti-Pattern 4 |
| Join detection (for auto-revoke) | Bot layer (aiogram `chat_member` handler) | Database/Storage | Telegram delivers this as a bot-layer event, same shape as Phase 1's `my_chat_member` handler, but requires the webhook `allowed_updates` fix (Hard problem 2 above) |

## Standard Stack

### Core

This phase adds no new core technologies beyond what `.planning/research/STACK.md` and Phase 1 already locked in and installed (aiogram 3.29.1, FastAPI 0.139.0, SQLAlchemy 2.0.51 + asyncpg, Alembic, pydantic 2.13.4). Reuse as-is; do not re-derive.

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| aiogram | 3.29.1 (already pinned, already installed) | Message handlers for receipt intake (`F.document`/`F.photo`), `CallbackData` factory for review-queue buttons, `chat_member` filter for join detection | Already the project's bot framework; this phase is the first to exercise its file-download and inline-callback surfaces |
| `hashlib` (stdlib) | Python 3.12 stdlib | Exact-hash dedup for screenshot receipts (D-02) | Already selected at project level in STACK.md; zero new dependency |

### Supporting (new installs this phase)

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| pdfplumber | 0.11.10 `[VERIFIED: PyPI registry — 79 historical releases back to 0.0.0, confirmed via \`pip index versions\` 2026-07-11]` | Extract text from "Мой налог" PDF receipts, no OCR | PDF branch of `ReceiptVerification.check_pdf()` |
| Pillow | 12.3.0 `[VERIFIED: PyPI registry — releases back to 1.0/PIL-era, confirmed via \`pip index versions\` 2026-07-11]` | Open/validate an uploaded screenshot is actually a readable image before hashing/storing | Screenshot branch of `ReceiptVerification.check_screenshot()`, defensive validation before hashing |

Neither package is currently installed in the project's `.venv`/`requirements.txt` (Phase 1 never needed them) — this phase's plan must include the install step.

**Installation:**
```bash
pip install pdfplumber==0.11.10 pillow==12.3.0
```

### Alternatives Considered

| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| `pdfplumber` for PDF text extraction | `PyPDF2`/`pypdf` | `pdfplumber` (built on `pdfminer.six`) has better layout-aware text extraction, which matters for a receipt whose exact label positions are unverified (D-03) — already the project-level pick in STACK.md, no reason to deviate |
| `hashlib.sha256` for screenshot dedup | `imagehash` (perceptual hashing) | Explicitly rejected by D-02; would catch re-saved/re-compressed duplicates but risks false-positives on genuinely different receipts that look visually similar — deferred, not adopted |
| Inline bot buttons for review (D-01) | Mini App review-queue screen | D-01 already locked; a Mini App screen would be a legitimate alternative later if review volume/UX outgrows inline buttons, per ARCHITECTURE.md Open Question 3 |
| Storing receipt files as Postgres `bytea` | Object storage (S3-compatible) | STACK.md already defers this to a later scale threshold; MVP volume (a few receipts per subscriber per month) doesn't justify it yet |

## Package Legitimacy Audit

| Package | Registry | Age | Downloads | Source Repo | Verdict | Disposition |
|---------|----------|-----|-----------|-------------|---------|-------------|
| pdfplumber | pypi | 79 releases, earliest 0.0.0 (long-established; latest 0.11.10 published 2026-06-15) | Unknown to automated checker (`unknown-downloads` signal) | github.com/jsvine/pdfplumber (linked from PyPI metadata) | SUS (automated: "too-new", "unknown-downloads") | Approved — automated "too-new" signal is a false positive keyed to the *latest release date*, not package inception; manual inspection confirms 79 historical releases spanning over a decade and a live, well-known GitHub repo (same package already reviewed and adopted at project level in `.planning/research/STACK.md`) |
| pillow | pypi | 122 releases, earliest 1.0 (PIL-era; latest 12.3.0 published 2026-07-01) | Unknown to automated checker (`unknown-downloads` signal) | github.com/python-pillow/Pillow (linked from PyPI metadata) | SUS (automated: "too-new", "unknown-downloads") | Approved — Pillow is the de-facto standard Python imaging library (PIL fork), release history goes back to version 1.0; the "too-new" signal is again a false positive on latest-release timestamp, not package age |

**Packages removed due to `[SLOP]` verdict:** none
**Packages flagged as suspicious `[SUS]`:** `pdfplumber`, `pillow` — both flagged only by the automated checker's "too-new"/"unknown-downloads" heuristic (which appears to key off the latest release's publish date rather than the package's registration date). Manual `pip index versions` inspection for both shows deep, continuous release histories (pdfplumber to 0.0.0, Pillow to 1.0) and both are already the project's own STACK.md-level picks, reviewed there with the same reasoning. Per protocol these are still flagged inline; the planner may add a `checkpoint:human-verify` before the install step if it wants an extra confirmation gate, but there is no `[ASSUMED]`-level package-name risk here (unlike an unfamiliar package discovered only via web search) — the fetched-via-registry version numbers themselves are `[VERIFIED: PyPI registry]`, while the *decision to use these specific packages* traces to STACK.md's prior research pass and is tagged there.

## Architecture Patterns

### System Architecture Diagram

```
Subscriber's Telegram client
      │
      │ (A) opens Mini App via blogger's t.me/<bot>?startapp=<slug> link
      ▼
┌─────────────────────────────┐
│ Screen: Offer (OFFER-01)     │  GET /api/subscriber/offer-status
│  gates all other screens     │──────────────────────────────────▶ backend checks
└──────────┬────────────────────┘                                   Subscriber.offer_accepted_at
           │ accepts (once, OFFER-02)         POST /api/subscriber/accept-offer
           ▼
┌─────────────────────────────┐
│ Screen: Pay (PAY-01)         │  GET /api/subscriber/payment-info
│  shows blogger's payment      │──────────────────────────────────▶ checks
│  link + instructions          │◀───────────── 403 if ──────────── can_accept_payments(blogger)
└──────────┬────────────────────┘               not compliant       (Phase 1, reused verbatim)
           │
           │ (B) subscriber pays DIRECTLY to blogger's own bank link
           │     (money bypasses the bot entirely — no callback, no webhook)
           │
           │ (C) subscriber sends receipt (PDF or screenshot) AS A MESSAGE
           │     to the bot — NOT a Mini App HTTP request
           ▼
┌───────────────────────────────────────────────────────────────────┐
│ aiogram Router (app/bot/handlers.py) — receipt intake               │
│ @router.message(F.document) / @router.message(F.photo)              │
│  → bot.download() → bytes                                           │
│  → receipt_service.submit_receipt(subscriber, file_bytes, kind)     │
└───────────────────────────────┬─────────────────────────────────────┘
                                 ▼
                  ┌──────────────────────────────────────────┐
                  │ ReceiptVerification service                │
                  │  PDF  → pdfplumber.extract_text() → regex   │
                  │         match seller name/ИНН, amount,      │
                  │         чек number → dedup on чек number    │
                  │  image→ Pillow.verify() → sha256(bytes) →   │
                  │         dedup on file_hash (D-02)            │
                  └───────────────┬──────────────────────────────┘
                                  │ no explicit violation found
                                  ▼
                  ┌──────────────────────────────────────────┐
                  │ ChannelAccessManager.grant()                │
                  │  createChatInviteLink(member_limit=1,       │
                  │    expire_date=+24-48h) → DM to subscriber   │
                  └───────────────┬──────────────────────────────┘
                                  │ regardless of grant outcome,
                                  ▼ payment row queued for review
                  ┌──────────────────────────────────────────┐
                  │ Blogger's bot inline review (D-01)           │
                  │  /проверить or auto-pushed messages          │
                  │  "Подтверждаю" / "Не вижу оплаты"             │
                  │  CallbackData(prefix="rev", payment_id, act) │
                  └───────────────┬──────────────────────────────┘
                    confirm ──────┤────── reject
                                  ▼                ▼
                     payment.status=confirmed   payment.status=rejected
                     (counted for billing)       resubmission_deadline=+24h
                                                  (access NOT pulled yet)
                                                          │
                                       subscriber resends │ 24h lapses, no
                                       a receipt          │ valid resubmission
                                       (loops back to     ▼
                                        intake above)    ChannelAccessManager.revoke()
                                                          banChatMember (ACCESS gate)

Subscriber joins the channel via the invite link
      │ Telegram delivers a `chat_member` update
      │ (requires webhook allowed_updates fix — see Common Pitfalls #3)
      ▼
┌───────────────────────────────────────────────────────────────────┐
│ aiogram Router — join detection                                     │
│ @router.chat_member(ChatMemberUpdatedFilter(IS_NOT_MEMBER>>MEMBER)) │
│  → revokeChatInviteLink(the specific link issued for this payment)  │
│  → mark Subscription.joined_at                                      │
└───────────────────────────────────────────────────────────────────┘
```

### Recommended Project Structure

Extends the structure Phase 1 already established — this phase adds new modules, does not restructure existing ones:

```
app/
├── bot/
│   └── handlers.py           # add: receipt intake router (F.document/F.photo),
│                              #      review-queue CallbackData handlers,
│                              #      chat_member join-detection handler
├── api/
│   └── subscriber.py         # NEW: /api/subscriber/offer-status, /accept-offer,
│                              #      /payment-info routes (offer gate + pay screen)
├── services/
│   ├── receipt_service.py    # NEW: submit_receipt(), orchestrates verification + grant + queue
│   ├── receipt_verification.py  # NEW: check_pdf(), check_screenshot(), dedup checks
│   └── channel_access.py     # NEW: grant(), revoke(), is_member() — wraps Bot API channel ops
├── db/
│   └── models.py             # add: Subscriber, Payment/Receipt, extend Subscription
│                              #      (Phase 1's Subscription table is a deliberately
│                              #       minimal reserved shape — extend, don't replace)
```

### Pattern 1: Offer-acceptance gate is a server-side timestamp, never a client-only flag

**What:** Add an `offer_accepted_at: datetime | None` column on the subscriber's identity row (new `Subscriber` model, keyed by `telegram_user_id` like `Blogger`). `GET /api/subscriber/offer-status` returns whether it's set; `POST /api/subscriber/accept-offer` sets it once (idempotent — setting it again when already set is a no-op, never re-prompted per OFFER-02). The Mini App blocks navigation to other screens client-side purely as UX; the actual enforcement is that every other subscriber-facing route also checks this flag server-side before returning anything payment-relevant, mirroring Phase 1's "never trust a client-side flag for a server-enforced gate" lesson (`can_accept_payments()`).

**When to use:** OFFER-01/02, from the very first subscriber-facing route built this phase.

### Pattern 2: Reuse `can_accept_payments()` and `Blogger.payment_link` verbatim — do not re-derive

**What:** `GET /api/subscriber/payment-info` for a given blogger slug must call the exact same `blogger_service.can_accept_payments(blogger)` function Phase 1 built (Plan 04) before returning `payment_link`/price — if it returns `False`, the "Оплатить" flow must not activate (blogger hasn't completed self-attestation yet). This is already noted as a required integration point in 02-CONTEXT.md; the research confirms no new logic is needed, just a new call site.

**When to use:** PAY-01, every time the payment screen or receipt-intake path needs to know if a blogger is payment-eligible.

### Pattern 3: Receipt intake is an aiogram message handler, not a FastAPI route

**What:** Register a `Router` (e.g. `app/bot/handlers.py`'s existing router, or a new `receipt_router` included alongside it) with `@router.message(F.document)` and `@router.message(F.photo)` filters. On match, resolve/create the `Subscriber` from `message.from_user.id` (same shape as `get_or_create_blogger`), download the file via `bot.download()`, and hand bytes + declared mimetype off to `receipt_service.submit_receipt()`. The **message's own `date` field** is the timestamp used for screenshot receipts (payments_research.md §4 — "используем время самого сообщения в Telegram"), not any EXIF/file metadata.

**When to use:** PAY-02, the entry point for every receipt this phase processes.

**Example:**
```python
# Source: docs.aiogram.dev/en/latest/api/download_file.html (WebFetch, 2026-07-11)
from aiogram import F, Router
from aiogram.types import Message

router = Router(name="receipt_intake")

@router.message(F.document)
async def on_receipt_document(message: Message, bot):
    file_bytes_io = await bot.download(message.document)  # BytesIO by default
    await receipt_service.submit_receipt(
        session,
        telegram_user_id=message.from_user.id,
        file_bytes=file_bytes_io.read(),
        content_type=message.document.mime_type,
        kind="pdf",
        message_date=message.date,
    )

@router.message(F.photo)
async def on_receipt_photo(message: Message, bot):
    largest = message.photo[-1]  # Telegram sends multiple resolutions; use the largest
    file_bytes_io = await bot.download(largest)
    await receipt_service.submit_receipt(
        session,
        telegram_user_id=message.from_user.id,
        file_bytes=file_bytes_io.read(),
        content_type="image/jpeg",
        kind="screenshot",
        message_date=message.date,
    )
```

### Pattern 4: `ReceiptVerification` as a pure service, no Telegram/HTTP concerns

**What:** `receipt_verification.py` exposes `check_pdf(file_bytes, blogger, expected_amount) -> VerificationResult` and `check_screenshot(file_bytes, blogger, expected_amount) -> VerificationResult`, each returning an explicit outcome (`ok` / `recipient_mismatch` / `amount_mismatch` / `duplicate`) — never raising for a normal fraud-check failure (those are expected business outcomes, not exceptions). PDF path: `pdfplumber.open(io.BytesIO(file_bytes)).pages[0].extract_text()`, then regex for a чек number, seller identity, and amount; dedup by чек number (per payments_research.md §4 — "надёжнее хэша файла"). Screenshot path: `Pillow.Image.open(...).verify()` to confirm it's a real image, then `hashlib.sha256(file_bytes).hexdigest()` for dedup (D-02) — **recipient/amount for screenshots cannot be automatically verified** (no OCR, per ARCHITECTURE.md Open Architectural Question 1); this degrades to dedup-only automatic checking, with recipient/amount confidence resting entirely on the blogger's manual review.

**When to use:** PAY-03, called from `receipt_service.submit_receipt()` for every incoming receipt.

**PDF field structure (D-03, best-guess — LOW confidence, revisit with a real sample):** Official ФНС documentation confirms every self-employed чек must contain (in some layout): дата/время, seller's ФИО + "Самозанятый" status text, service/product description, tax rate (4% individuals / 6% businesses), buyer type, a unique чек identification number, an FNS-verification QR code, and the payment amount `[CITED: nalog.gov.ru, cleverence.ru, gazprombank.ru — cross-checked across 3 independent sources, 2026-07-11]`. Build the extraction regex to search for amount-like patterns near "Итого"/"сумма" labels, a чек-number-like token (likely near "Чек №" or similar), and the seller's stored ИНН/attested identity string from `Blogger.inn` — but treat exact label text as unverified until a real sample is obtained.

### Pattern 5: Provisional grant, unconditional queue (PAY-04's core trust model)

**What:** `receipt_service.submit_receipt()`, after `ReceiptVerification` returns `ok` (no explicit violation), calls `ChannelAccessManager.grant()` **immediately**, then unconditionally inserts the payment into the review queue regardless of the auto-check outcome (a rejected auto-check still queues, framed differently — see PAY-06). This is the single most important behavior this phase must not regress on (per CONTEXT.md's `<specifics>` section: "must not regress to 'wait for blogger before granting access'"). Frame the grant as explicitly provisional in the subscriber-facing copy ("доступ выдан, окончательное подтверждение в течение 24ч") per PITFALLS.md Pitfall 3's UX recommendation — revocation-after-grant must not feel like a bug to an honest subscriber.

**When to use:** PAY-04, the core state transition on every "no explicit violation" receipt.

### Pattern 6: Review-queue inline UI via `CallbackData`, with mandatory ownership re-check

**What:** D-01's bot-inline-buttons UI, built with aiogram's `CallbackData` factory. Buttons carry a `payment_id`; the callback handler MUST resolve the payment row, then verify `CallbackQuery.from_user.id == payment.blogger.telegram_user_id` before acting — a payment ID alone is not authorization (same IDOR lesson from Phase 1's security review, explicitly called out in 02-CONTEXT.md `<code_context>`). "Подтверждаю" → `SubscriptionService.confirm_payment()`; "Не вижу оплаты" → `SubscriptionService.reject_payment()` (starts the 24h resubmission window, does NOT revoke access yet — Pattern 7).

**When to use:** PAY-05, every blogger review interaction.

**Example:**
```python
# Source: docs.aiogram.dev/en/latest/dispatcher/filters/callback_data.html (WebFetch, 2026-07-11)
from enum import Enum
from aiogram.filters.callback_data import CallbackData
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram import F, Router
from aiogram.types import CallbackQuery

class ReviewAction(str, Enum):
    confirm = "confirm"
    reject = "reject"

class ReviewCallback(CallbackData, prefix="rev"):
    action: ReviewAction
    payment_id: int

def build_review_keyboard(payment_id: int):
    builder = InlineKeyboardBuilder()
    builder.button(text="Подтверждаю", callback_data=ReviewCallback(action=ReviewAction.confirm, payment_id=payment_id))
    builder.button(text="Не вижу оплаты", callback_data=ReviewCallback(action=ReviewAction.reject, payment_id=payment_id))
    return builder.as_markup()

router = Router(name="payment_review")

@router.callback_query(ReviewCallback.filter(F.action == ReviewAction.confirm))
async def confirm_payment(query: CallbackQuery, callback_data: ReviewCallback, session):
    payment = await payment_service.get_payment(session, callback_data.payment_id)
    if payment is None or payment.blogger.telegram_user_id != query.from_user.id:
        await query.answer("Не найдено или недоступно", show_alert=True)
        return
    await payment_service.confirm(session, payment)
    await query.answer("Подтверждено")
```

### Pattern 7: Rejection starts a 24h resubmission window, does not revoke immediately

**What:** `payment_service.reject(payment)` sets `payment.status = "rejected"` and `payment.resubmission_deadline = now() + 24h`; it does **not** call `ChannelAccessManager.revoke()`. A subsequent valid receipt from the same subscriber within the window re-enters Pattern 3/4/5's flow and can move the payment back to confirmed. Only a scheduler sweep (owned by a later phase per this phase's Architectural Responsibility Map, or a minimal same-phase check if the plan chooses to include the timeout enforcement itself) that finds a payment past its `resubmission_deadline` with no valid resubmission calls `ChannelAccessManager.revoke()`.

**When to use:** PAY-06. Note per PITFALLS.md Pitfall 6: the countdown should conceptually *pause* while a fresh resubmission is itself sitting in manual review, not keep ticking — the planner should decide whether the state machine needs an explicit `under_review` sub-state or whether "resubmission received before deadline" is sufficient for MVP (this is a reasonable simplification to make explicitly, not silently).

### Pattern 8: `ChannelAccessManager` — single wrapper for grant/revoke, idempotent grant

**What:** One service module wraps every Telegram channel-membership call:
- `grant(chat_id, subscriber_telegram_id) -> invite_link | None`: **first checks `is_member()` via `getChatMember`** — if the subscriber is already an active member of the channel, do NOT create a new invite link (ACCESS-02); return `None`/skip. Otherwise `createChatInviteLink(chat_id, member_limit=1, expire_date=+24-48h)` and DM the subscriber the link.
- `revoke(chat_id, subscriber_telegram_id)`: `banChatMember` (this is the only method that actually removes a member — see Common Pitfalls #2).
- `re_grant(...)`: on renewal/reinstatement, `unbanChatMember(chat_id, user_id, only_if_banned=True)` **plus** issuing a brand-new invite link — never treat unban alone as sufficient (Common Pitfalls #2).
- Any Bot API call failure (bot no longer admin, `getChatMember`/`createChatInviteLink` raising) is caught and surfaced via `sendMessage` to the blogger (ACCESS-03) — never a silent `except: pass`.

**When to use:** ACCESS-01/02/03, called identically from `receipt_service` (initial grant) and from the review-queue confirm handler and (later) the scheduler — never duplicated (ARCHITECTURE.md Anti-Pattern 4).

### Anti-Patterns to Avoid

- **Creating a new invite link without checking current membership first:** Directly violates ACCESS-02; always call `is_member()`/`getChatMember` before `createChatInviteLink`.
- **Treating `unbanChatMember` as "access restored":** It only lifts a ban — it does not re-add the subscriber to the channel. Every re-grant path must issue a fresh invite link (PITFALLS.md Pitfall 2, carried forward from 01-RESEARCH.md).
- **Building OCR for screenshot amount/recipient extraction:** Explicitly out of scope for this MVP (ARCHITECTURE.md Anti-Pattern 3) — screenshots get dedup-only automatic checking; recipient/amount confidence rests on manual review.
- **Trusting `CallbackData.payment_id` as proof of ownership:** Always re-verify `CallbackQuery.from_user.id` against the payment's actual blogger before mutating (Pattern 6).
- **Revoking access immediately on "Не вижу оплаты":** Violates PAY-06's explicit 24h grace window — a rejected receipt starts a resubmission window, it does not immediately pull access.
- **Registering the receipt/join-detection handlers without fixing `allowed_updates` on the webhook:** The `chat_member` handler will simply never receive events if the webhook registration isn't updated (Common Pitfalls #3) — this is easy to miss because there's no error, just silence.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| PDF text extraction | Custom PDF byte-parsing | `pdfplumber` | Already the project-level pick (STACK.md); layout-aware extraction matters given the unverified receipt format |
| Screenshot reuse detection | Custom byte-comparison loop | `hashlib.sha256(file_bytes).hexdigest()` + a DB uniqueness check | Deterministic, already the project's chosen approach (D-02); do not build a custom near-duplicate detector — that's the explicitly deferred perceptual-hash path |
| Single-use invite link semantics | Custom "mark link used" application-layer tracking on a reusable link | `createChatInviteLink(member_limit=1)` + `revokeChatInviteLink` after join | The Bot API already supports this natively; building app-layer "used" tracking on top of a reusable link is strictly worse (PITFALLS.md Pitfall 1) |
| Review-queue authorization | A new bespoke "is this blogger allowed" check | Reuse the same ownership-check shape as Phase 1's `resolve_own_blogger` (validated identity -> owner match), applied to `CallbackQuery.from_user.id` instead of initData | Consistency with the one ownership pattern already established and tested in this codebase |
| Grant/revoke logic | Two separate implementations (one inline in the review-queue handler, one in a future scheduler) | Single `ChannelAccessManager` service module, called from both | ARCHITECTURE.md Anti-Pattern 4 — this is exactly the kind of logic that silently drifts into two different, subtly-wrong versions |

**Key insight:** Every "hard" problem in this phase (receipt-as-bot-message, chat_member's webhook gap, callback-data ownership) is a Telegram-API-shape problem, not a business-logic problem — the business logic (verify → provisional-grant → queue → resolve) is comparatively straightforward once the underlying Telegram mechanics are handled correctly.

## Common Pitfalls

### Pitfall 1: Invite link becomes a reusable backdoor if revoke-on-join is skipped
**What goes wrong:** `member_limit=1` caps concurrent membership via that link, but the link itself stays valid (re-shareable, screenshot-able) until explicitly revoked.
**Why it happens:** It's easy to generate and send the link and consider the job done, forgetting the explicit `revokeChatInviteLink` call.
**How to avoid:** Pair `grant()` with the `chat_member` join-detection handler (Pattern 8 + the diagram above) that calls `revokeChatInviteLink` the moment the join event fires; also set a short `expire_date` (24-48h) as a second line of defense in case the join handler is ever missed.
**Warning signs:** Channel member count exceeding confirmed-subscriber count.

### Pitfall 2: `unbanChatMember` does not restore membership
**What goes wrong:** Calling `unbanChatMember` on a re-grant "looks" like the inverse of `banChatMember` but does not re-add the user to the channel.
**Why it happens:** The Bot API models membership as ban-list state, not a toggle.
**How to avoid:** Every re-grant path issues a brand-new single-use invite link in the same code path as the unban call — never unban alone (carried forward from 01-RESEARCH.md; directly relevant here since this is the phase that first implements grant/revoke).
**Warning signs:** A confirmed/renewed subscriber reports "I don't have access" after their payment was approved.

### Pitfall 3: `chat_member` updates require an explicit `allowed_updates` registration this project doesn't currently have
**What goes wrong:** The join-detection handler (needed for Pitfall 1's revoke-on-join) is registered correctly in code but never fires, because Telegram's default `allowed_updates` set (used whenever `setWebhook` is called without the parameter) excludes `chat_member` `[VERIFIED: web search, cross-checked against aiogram's own auto-allowed_updates-detection documentation, 2026-07-11]`. Phase 1's README documents exactly this bare call (`setWebhook` with no `allowed_updates`), which happened to work because `my_chat_member` (Phase 1's need) *is* in the default set — this gap was invisible until now.
**Why it happens:** `my_chat_member` and `chat_member` sound like the same thing but have different default-delivery behavior; nothing errors when a handler for an unrequested update type is registered, it just silently never receives events.
**How to avoid:** This phase's plan must include re-registering the webhook (`setWebhook` with an explicit `allowed_updates` array including at minimum `["message", "my_chat_member", "chat_member", "callback_query"]`, preserving everything Phase 1 relies on) as an explicit task — either a one-time manual curl step documented in the README (matching Phase 1's existing pattern) or, more robustly, calling `bot.set_webhook(..., allowed_updates=[...])` from application startup so it's self-healing across redeploys.
**Warning signs:** Invite links never get revoked after a subscriber joins; `bot_channel_memberships`-style silence with no errors anywhere in logs.

### Pitfall 4: Screenshot fraud passes all automatic checks by construction
**What goes wrong:** A screenshot's "recipient" and "amount" are read by a human (during manual review) or not at all automatically — a forged screenshot passes the automatic dedup-only check on its first submission.
**Why it happens:** No payment provider means no ground truth to check screenshots against; OCR was explicitly rejected as MVP scope (ARCHITECTURE.md Anti-Pattern 3).
**How to avoid:** Frame the auto-grant as provisional in subscriber-facing copy (Pattern 5); this is an accepted, documented MVP risk (PITFALLS.md Pitfall 3), not something this phase is expected to solve — the blogger manual review is the actual backstop.
**Warning signs:** N/A for this phase directly — this is a standing residual risk, not a bug to fix here.

### Pitfall 5: `getChatMember` on someone who was never a member throws, doesn't return a clean "not a member" result
**What goes wrong:** Naively calling `getChatMember` to implement `is_member()` (Pattern 8) and treating any exception as "definitely not a member, proceed to grant" can mask real failures (bot lost admin rights, chat_id typo, network error) as false negatives.
**Why it happens:** The Bot API's error surface for "not found" vs. "actually failed" isn't always cleanly distinguishable from a bare exception type.
**How to avoid:** Catch and log the specific Telegram API error; only treat a genuine "user not found in chat" response as `is_member() == False` — any other failure should propagate to the ACCESS-03 "notify blogger" path (Pattern 8), not be silently swallowed as "not a member, proceed."
**Warning signs:** Subscribers who should already have access getting a second invite link generated for them; or, inversely, real failures never surfacing to the blogger.

### Pitfall 6: A grant/revoke Bot API failure disappearing into a log nobody reads
**What goes wrong:** `createChatInviteLink` or `banChatMember` can fail (bot no longer admin, channel deleted, rate limit) — if the failure is only logged, the blogger and subscriber both have no idea access wasn't actually granted/revoked.
**Why it happens:** It's the path of least resistance to wrap a Bot API call in a bare try/except and move on.
**How to avoid:** ACCESS-03 requires this explicitly — any `ChannelAccessManager` failure must trigger `bot.send_message` to the blogger with a clear description of what failed and for which subscriber, not just a log line.
**Warning signs:** Blogger discovers via a subscriber complaint, not via the bot, that someone never got access.

## Code Examples

### Receiving a receipt upload (document or photo)
```python
# Source: docs.aiogram.dev/en/latest/api/download_file.html (WebFetch, 2026-07-11)
from aiogram import F, Router
from aiogram.types import Message

router = Router(name="receipt_intake")

@router.message(F.document)
async def on_receipt_document(message: Message, bot):
    file_bytes_io = await bot.download(message.document)
    # file_bytes_io is a BytesIO by default; .read() for raw bytes to store as bytea
```

### Screenshot dedup via sha256 (D-02)
```python
import hashlib

def compute_file_hash(file_bytes: bytes) -> str:
    return hashlib.sha256(file_bytes).hexdigest()
# store on the Payment/Receipt row; UNIQUE constraint (or explicit query) per blogger
# catches an exact-byte reuse; a re-saved/re-compressed copy defeats this by design (D-02)
```

### Single-use invite link + revoke on join (Pitfalls 1 & 3)
```python
# Source: web search cross-checked (aiogram docs, python-telegram-bot ChatInviteLink docs), 2026-07-11
async def grant(bot, chat_id: int, subscriber_user_id: int) -> str | None:
    member = await bot.get_chat_member(chat_id=chat_id, user_id=subscriber_user_id)
    if member.status in ("member", "administrator", "creator"):
        return None  # ACCESS-02: already a member, no new link
    link = await bot.create_chat_invite_link(
        chat_id=chat_id, member_limit=1, expire_date=<now + 48h>,
    )
    return link.invite_link

# join-detection handler — requires allowed_updates fix (Pitfall 3)
from aiogram.filters.chat_member_updated import ChatMemberUpdatedFilter, IS_NOT_MEMBER, MEMBER

@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=IS_NOT_MEMBER >> MEMBER))
async def on_subscriber_joined(event, bot):
    await bot.revoke_chat_invite_link(chat_id=event.chat.id, invite_link=<the tracked link for this payment>)
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|---------------|--------|
| Polling `getChatMember` to detect joins | `chat_member` push updates (Bot API 5.1+) | 2021 | Real-time join detection, but requires opt-in via `allowed_updates` — this phase's Pitfall 3 |
| `banChatMember` assumed reversible via `unbanChatMember` | Explicit revoke→(grace)→re-grant-with-new-link state machine | Established Bot API semantics, not a recent change | Carried forward from 01-RESEARCH.md; this phase is where it's first actually implemented |

**Deprecated/outdated:** None new to this phase — Telegram's channel-membership and invite-link model has been stable since `my_chat_member`/`chat_member` were introduced.

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | "Мой налог" PDF receipts include the seller's (blogger's) ФИО/self-employed status as visible extractable text, making seller-identity matching against `Blogger.inn`/attested identity feasible — inferred from official ФНС mandatory-field documentation, not a real sample (D-03 already flags this as unverified). | Architecture Patterns Pattern 4, Common Pitfalls (PDF field structure) | If the actual layout differs meaningfully (e.g. seller identity only encoded in the QR code, not as plain text), the regex-based recipient-match check for PDFs would need rework once a real sample is obtained — D-03 already scopes this as a planned follow-up, not a blocker |
| A2 | The project's current webhook registration (bare `setWebhood` with no `allowed_updates`) genuinely omits `chat_member` updates — based on cross-checked web search of Telegram's documented default `allowed_updates` set and confirmed by reading this project's own `README.md`/`app/main.py` webhook registration code directly. | Summary (Hard problem 2), Common Pitfalls #3 | High confidence this is correct (grounded in the project's own committed webhook-registration code, not just external docs) — if somehow wrong, the fix (adding `allowed_updates` explicitly) is harmless to apply regardless, since it's a superset of current behavior |
| A3 | `pdfplumber`'s and `pillow`'s automated `[SUS]` legitimacy verdicts are false positives caused by the checker keying off latest-release date rather than package registration date — based on manual `pip index versions` inspection showing decades-deep release histories for both, consistent with Phase 1's identical handling of `python-stdnum`'s `[SUS]` verdict. | Package Legitimacy Audit | Low risk — both packages were already the project's own STACK.md-level picks prior to this session; if genuinely compromised, blast radius is a well-scoped file-parsing/image-validation code path, not network/credential access |

## Open Questions

1. **Where exactly does the 24h resubmission-deadline sweep (PAY-06) get enforced — a minimal check in this phase, or deferred entirely to Phase 3's scheduler?**
   - What we know: `payments_research.md` and REQUIREMENTS.md both describe the 24h window as part of this phase's scope (PAY-06); Phase 3 owns the broader renewal/grace-period daily scheduler (ROADMAP.md).
   - What's unclear: Whether Phase 2 needs its own minimal scheduled check (even a simple one) to actually *enforce* the 24h revocation, or whether it's acceptable for this phase to build the state (rejected status + deadline field) and leave the actual timeout-triggered revocation call to Phase 3's scheduler infrastructure.
   - Recommendation: The planner should explicitly decide and document this — building the state machine's data model and the resubmission acceptance path in Phase 2, while deferring the actual timer/sweep mechanism to Phase 3, is a defensible split (matches this phase's Architectural Responsibility Map above) as long as it's a stated decision, not an accidental gap.

2. **What exact schema shape should the new `Subscriber`/`Payment` (or `Receipt`) tables take, beyond what Phase 1's minimal `Subscription` table reserves?**
   - What we know: Phase 1's `Subscription` table (`id`, `blogger_id`, `price_paid`, `created_at`) is explicitly a reserved placeholder Phase 2 is meant to extend, per 01-04-SUMMARY.md's "Next Phase Readiness" note.
   - What's unclear: Exact column set for subscriber identity, receipt storage (bytea + hash/чек-number + kind), payment status enum, resubmission-deadline field, and the join-link relationship between `Payment` and the specific `invite_link` string issued for it (needed by the join-detection revoke handler).
   - Recommendation: This is squarely a planner/schema-design decision informed by this research (particularly Pattern 7's resubmission-window fields and Pattern 8's need to track "which invite link belongs to which payment" for the revoke-on-join handler), not something requiring further research.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| pdfplumber | PAY-03 PDF branch | ✗ (not yet installed — expected, first use this phase) | — | `pip install pdfplumber==0.11.10` before starting implementation |
| Pillow | PAY-03 screenshot branch | ✗ (not yet installed — expected, first use this phase) | — | `pip install pillow==12.3.0` before starting implementation |
| Real "Мой налог" PDF sample | PAY-03 regex accuracy | ✗ (none available, D-03 explicitly accepts this gap) | — | Build against best-guess public field documentation (Pattern 4); revisit regex once a sample exists, per D-03 |
| Real Telegram bot token + test channel | Manual verification of grant/revoke/invite-link flow | Unknown — same "User Setup Required" gap Phase 1's summaries flagged, not re-verified this session | — | Per PITFALLS.md Pitfall 7 and STATE.md's standing practice note: use a throwaway test bot/channel to walk through payment→access→revoke→renew before any deploy touching this phase's code |
| PostgreSQL (local dev) | New Subscriber/Payment tables | Assume ✓ (Docker Postgres established in Phase 1, per 01-01-SUMMARY.md) | 16 | — |

**Missing dependencies with no fallback:** none — pdfplumber/Pillow are a simple `pip install`; the PDF-sample gap already has an explicit accepted-risk fallback (D-03).
**Missing dependencies with fallback:** pdfplumber, Pillow (install before implementation); real PDF sample (best-guess regex, revisit later); real bot token for manual E2E verification (test bot/channel per standing practice).

## Security Domain

### Applicable ASVS Categories

| ASVS Category | Applies | Standard Control |
|---------------|---------|-------------------|
| V2 Authentication | yes | Mini App routes (offer, payment-info) reuse `get_current_blogger`-equivalent initData auth for subscribers; bot message/callback handlers derive identity from Telegram's own `from_user.id` (inherently authenticated by Telegram, no separate credential needed) |
| V3 Session Management | no (N/A) | Same as Phase 1 — no server-side session/cookie model |
| V4 Access Control | yes | Review-queue callback handler must verify the acting blogger owns the referenced payment (Pattern 6); offer-gate and payment-info routes must verify the subscriber requesting them is the one whose row is returned |
| V5 Input Validation | yes | Uploaded file size/type validation (Pillow `.verify()` for images; reject non-PDF mimetypes for the document branch), amount/price bounds already established by Phase 1's Pydantic conventions |
| V6 Cryptography | yes (delegated) | `hashlib.sha256` for dedup is not a security-sensitive cryptographic use (integrity/reuse-detection only, not secrecy) — no HMAC/signing concerns introduced this phase beyond what Phase 1 already established for initData |

### Known Threat Patterns for this stack

| Pattern | STRIDE | Standard Mitigation |
|---------|--------|-----------------------|
| Forged/edited screenshot passing automatic checks (no ground-truth to verify against) | Spoofing / Repudiation | Provisional-grant framing (Pattern 5) + mandatory manual review as the real backstop; documented residual risk, not eliminable without a payment provider |
| Callback-data `payment_id` tampering to approve/reject an arbitrary payment | Elevation of Privilege | Server-side ownership re-check on every callback handler (Pattern 6) — never trust that a payment ID's presence implies the clicking user is authorized |
| Reused invite link (never revoked) admitting unauthorized members later | Elevation of Privilege | `member_limit=1` + immediate `revokeChatInviteLink` on join (Pitfall 1), gated correctly by the `allowed_updates` fix (Pitfall 3) |
| Duplicate receipt submission (same файл or чек number) to fraudulently trigger a second grant | Tampering | чек-number dedup for PDFs, sha256 dedup for screenshots (PAY-03); known accepted gap for re-saved screenshots (D-02) |
| Receipt file upload of unexpected type/size crashing or exploiting the parser | Denial of Service | Validate document mimetype is PDF-like and image is a genuine image (Pillow `.verify()`) before handing bytes to `pdfplumber`/storage; respect the Bot API's own 20MB `getFile` cap as a natural upper bound `[VERIFIED: web search, cross-checked, 2026-07-11]` |

## Sources

### Primary (HIGH confidence)
- [Telegram Bot API official reference](https://core.telegram.org/bots/api) — `createChatInviteLink`, `revokeChatInviteLink`, `banChatMember`/`unbanChatMember`, `chat_member`/`allowed_updates` semantics
- Project source docs (read directly): `/Users/tema/Desktop/payments_research.md` Часть 1 (primary spec for this phase's payment/verification flow), `.planning/REQUIREMENTS.md`, `.planning/phases/02-subscriber-payment-access/02-CONTEXT.md`
- This project's own committed code, read directly: `app/main.py`, `app/bot/bot.py`, `README.md` (confirms the current webhook registration omits `allowed_updates`, grounding Assumption A2/Pitfall 3)
- `pip index versions pdfplumber` / `pip index versions pillow` — direct registry checks, 2026-07-11

### Secondary (MEDIUM confidence)
- [aiogram download_file docs](https://docs.aiogram.dev/en/latest/api/download_file.html) (WebFetch, 2026-07-11) — `bot.download()`/`bot.download_file()` patterns
- [aiogram CallbackData factory docs](https://docs.aiogram.dev/en/latest/dispatcher/filters/callback_data.html) (WebFetch, 2026-07-11) — `CallbackData` factory, `InlineKeyboardBuilder`, `.filter()` handler registration
- WebSearch (cross-checked against official docs): Telegram default `allowed_updates` set excluding `chat_member`; `ChatMemberUpdated.invite_link` availability caveats; `createChatInviteLink`/`revokeChatInviteLink` semantics; Bot API 20MB `getFile` cap
- [nalog.gov.ru — ФНС official guidance on self-employed чек requirements](https://www.nalog.gov.ru/rn14/news/tax_doc_news/16400692/), cross-checked with [cleverence.ru](https://www.cleverence.ru/articles/finansy/-kak-sformirovat-chek-v-prilozhenii-moy-nalog-i-ne-poluchit-shtraf/) and [gazprombank.ru](https://www.gazprombank.ru/pro-finance/business/chek-samozanyatogo-v-moy-nalog/) — mandatory чек fields (still no real PDF sample located, D-03 gap remains)
- `.planning/research/STACK.md`, `.planning/research/ARCHITECTURE.md`, `.planning/research/PITFALLS.md`, `.planning/phases/01-blogger-onboarding-subscription-page/01-RESEARCH.md` — project-level and Phase 1 research, carried forward directly

### Tertiary (LOW confidence)
- General WebSearch results on "Мой налог" receipt appearance without a located real PDF sample — used only to establish the mandatory-field list, not the exact text layout (D-03 gap explicitly remains open)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — pdfplumber/Pillow versions directly registry-verified; no new core technology decisions beyond STACK.md's existing picks
- Architecture (receipt intake as bot handler, `allowed_updates` gap, ownership-checked callbacks): MEDIUM-HIGH — Telegram API mechanics are HIGH confidence (official docs, and the `allowed_updates` gap was confirmed against this project's own committed code, not just external docs); aiogram code-pattern specifics are MEDIUM (official docs site via WebFetch, no live MCP docs provider this session)
- PDF receipt format (D-03): LOW — genuinely unverified against a real sample, consistent with Phase 1's identical flag; only the mandatory-field list is CITED, not the actual layout/labels

**Research date:** 2026-07-11
**Valid until:** 30 days (Telegram Bot API and aiogram are stable; re-verify sooner if a real "Мой налог" PDF sample becomes available, since that would upgrade Pattern 4 from LOW to HIGH confidence and likely changes the regex)

---
*Phase 2 research — Subscriber Payment & Access*
*Researched: 2026-07-11*
