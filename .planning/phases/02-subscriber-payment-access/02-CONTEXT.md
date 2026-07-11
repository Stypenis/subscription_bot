# Phase 2: Subscriber Payment & Access - Context

**Gathered:** 2026-07-11
**Status:** Ready for planning

<domain>
## Phase Boundary

Subscriber-facing payment flow: offer acceptance, payment via the blogger's own existing payment link, receipt upload (PDF or screenshot) with automatic checks, immediate provisional access grant, blogger manual review, and automatic Telegram channel access grant/revoke. Covers OFFER-01, OFFER-02, PAY-01..06, ACCESS-01..03.

</domain>

<decisions>
## Implementation Decisions

### Manual review location (PAY-05)
- **D-01:** Blogger reviews pending receipts via inline buttons inside the bot itself (not a separate Mini App screen) — matches Phase 1 research's recommendation, faster to build for MVP.

### Screenshot duplicate detection (PAY-03)
- **D-02:** Only exact file-hash (`sha256`) dedup for screenshots, as originally decided by Вова — no perceptual/similarity hashing. A re-saved/re-compressed copy of the same screenshot would not be caught; this is a known, accepted gap for MVP, not silently dropped.

### PDF receipt format (PAY-02/03)
- **D-03:** Build PDF text-extraction (`pdfplumber` + regex) on best-guess assumptions about "Мой налог" receipt structure — informed by public ФНС documentation and general receipt structure, not a real verified sample (01-RESEARCH.md flagged this gap explicitly). Do not block Phase 2 on obtaining a real receipt; revisit/adjust the regex once a real sample is available.

### Offer text (OFFER-01)
- **D-04:** Use a placeholder/boilerplate offer text for now — one generic offer shared across all bloggers at launch. Legal wording to be finalized later; does not block development. Not per-blogger custom text in this phase.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec / scope
- `.planning/PROJECT.md` — project context, constraints, key decisions
- `.planning/REQUIREMENTS.md` — full v1 requirement list; this phase covers OFFER-01, OFFER-02, PAY-01..06, ACCESS-01..03
- `.planning/ROADMAP.md` — phase boundaries and success criteria

### Original Discovery documents (source of truth for product behavior)
- `/Users/tema/Desktop/tz_bot.md` §1 (согласие с офертой), §3 (оплата — superseded by payments_research.md, see Phase 1 D-08), §5 (авто-выдача доступа)
- `/Users/tema/Desktop/payments_research.md` Часть 1 (§3 флоу оплаты, §4 автоматическая проверка, §5 ручная проверка, §6 если оплата не подтвердилась) — the primary spec for this phase's payment/verification logic

### Prior phase context (carried forward)
- `.planning/phases/01-blogger-onboarding-subscription-page/01-CONTEXT.md` — D-06 (payment link collected in Phase 1 onboarding, consumed not re-collected here), D-07 (no format validation on payment link), COMP-01/D-03 (`can_accept_payments()` server-side gate blogger_service already exposes — Phase 2 must consult this before activating the "Оплатить" flow for a given blogger)
- `.planning/phases/01-blogger-onboarding-subscription-page/01-01-SUMMARY.md`, `01-02-SUMMARY.md`, `01-03-SUMMARY.md`, `01-04-SUMMARY.md` — existing code shape (aiogram/FastAPI/Postgres, Blogger/BotChannelMembership/ChannelLink/Subscription models, initData auth pattern, ownership-check pattern)

### Research (technical)
- `.planning/research/STACK.md` — pdfplumber for PDF receipts, hashlib for screenshot dedup (already chosen at project level)
- `.planning/research/ARCHITECTURE.md`, `.planning/research/PITFALLS.md` — receipt verification pipeline design, fraud vectors
- `.planning/phases/01-blogger-onboarding-subscription-page/01-RESEARCH.md` — flagged the PDF-format-unverified gap (D-03 above) and the manual-review-location open question (D-01 above)

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app/api/deps.py::get_current_blogger` — initData auth dependency, now with freshness check; reuse directly for any new subscriber-facing authenticated routes.
- `app/services/blogger_service.py::can_accept_payments()` — the server-side compliance gate from Phase 1; Phase 2's payment flow must check this before allowing a subscriber to pay a given blogger.
- `app/db/models.py::Subscription` — reserved minimal shape (price_paid snapshot) from Phase 1; Phase 2 extends this table (subscriber identity, status, expiry, payment/receipt records) rather than creating a parallel one.
- `app/bot/bot.py`, `app/bot/handlers.py` — existing aiogram Router pattern (`my_chat_member` handlers); Phase 2's manual-review inline buttons (D-01) and channel access grant/revoke logic follow the same Router registration convention.

### Established Patterns
- Ownership/ID0R lesson from Phase 1's security review: any new endpoint taking a resource ID from the client (e.g. a payment/receipt ID) must verify the authenticated user actually owns or is entitled to act on that resource — do not trust ID presence alone.
- Price-snapshot pattern (Pattern 4): payment/subscription rows always copy `Blogger.price` at creation time, never reference it live.

### Integration Points
- Receipt upload endpoints will need file upload handling (PDF/image) — not yet present in the codebase, first use of file uploads in this project.
- Channel invite-link generation/revocation (`createChatInviteLink`, `banChatMember`/`unbanChatMember`) — first use of these Bot API calls; Phase 1 only tracked membership, never granted/revoked access.

</code_context>

<specifics>
## Specific Ideas

- Manual review UX: simple bot message per pending receipt with "Подтверждаю" / "Не вижу оплаты" inline buttons, per `payments_research.md` §5.
- Immediate provisional access + async manual reconciliation is the core trust model (payments_research.md §3-6) — must not regress to "wait for blogger before granting access."

</specifics>

<deferred>
## Deferred Ideas

- Perceptual/similarity hashing for screenshot dedup (D-02) — explicitly deferred, not forgotten. Revisit if exact-hash dedup proves insufficient in practice.
- Real "Мой налог" PDF sample validation (D-03) — get a real sample and adjust the extraction regex in a follow-up, not blocking this phase.
- Per-blogger custom offer text (D-04) — placeholder text only for now.

</deferred>

---

*Phase: 2-Subscriber Payment & Access*
*Context gathered: 2026-07-11*
