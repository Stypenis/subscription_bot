# Phase 5: White-Label Per-Blogger Bots - Context

**Gathered:** 2026-08-01
**Status:** Ready for planning

<domain>
## Phase Boundary

A subscriber pays and gets/loses channel access through a bot branded to their blogger, not the shared platform bot. The blogger keeps managing everything (dashboard, settings, price) from the one platform bot they already know — only the subscriber-facing side moves to a bot the blogger provisions themselves via BotFather. Covers: token handoff onboarding, encrypted token storage, per-blogger webhook routing, and migrating every subscriber-facing `bot.send_message` call site and cron job from the single global bot singleton to a per-blogger lookup.

**Note:** This phase still contradicts the architecture constraint documented in `.claude/CLAUDE.md` / `PROJECT.md` ("один общий бот на всех блогеров — прямое требование ТЗ"). Артём confirmed he discussed and got the go-ahead from Вова, but the verbatim confirmation is not yet logged in `/Users/tema/vova_instructions_log.md` per the project's usual practice — worth doing before/while executing, since paraphrased asks have caused scope misreads on this project before. `PROJECT.md`/`.claude/CLAUDE.md`'s constraint line itself has not been updated to match.

</domain>

<decisions>
## Implementation Decisions

### Two-bot split, by audience not by feature (resolved in discussion prior to this session)
- **D-01:** Platform bot (existing, unchanged) stays the blogger's only control panel — onboarding, dashboard, settings, price/description. No dashboard/settings code moves.
- **D-02:** Blogger's own bot (new, provisioned per blogger) is subscriber-facing only — payment instructions, receipt intake, channel invite-link issuance, kick-on-non-payment/expiry.
- **D-03 (Telegram constraint, not a choice):** Channel admin rights must belong to the blogger's own bot, not the platform bot — Telegram permissions are per-bot-token, and only the admin bot can mint invite links or kick members. The existing "add bot as channel admin" onboarding step retargets to the blogger's new bot; the instruction for that step is still shown inside the platform bot's Mini App.

### Token handoff & onboarding sequence
- **D-04:** Blogger creates their own bot via BotFather, following an in-product instruction shown inside the platform bot, then sends the resulting token to the platform bot as a chat message.
- **D-05:** Platform validates the token via `getMe`, stores it encrypted, and deletes the token message from chat history immediately after reading it (token is a secret, treated like a password — never logged in full).
- **D-06:** Immediately after the token is accepted and validated — same session, no deferral to "do it later in Settings" — the flow proceeds directly through: (a) re-run the "add bot as channel admin" step targeting the new bot, then (b) bot configuration (webhook registration + Mini App menu button setup on the new bot). This is a mandatory, sequential continuation, not an optional later step.
- **D-07:** No existing bloggers are live in production yet. There is no migration or dual-mode concern — every blogger (all future onboarding) goes through the new per-blogger-bot flow from the start. No "opt-in" branch, no legacy single-shared-bot code path needs to be kept alive for old bloggers.

### Token failure handling (MVP scope)
- **D-08:** If a Telegram API call using a stored blogger bot token fails with 401/403 (token revoked or reissued in BotFather), the platform detects this and notifies the blogger via the platform bot that their subscriber-facing bot can no longer function.
- **D-09:** Recovery is not an update-in-place. If the blogger later sends a new token, the platform treats it as a fresh setup — re-run token validation, the admin-rights step, and webhook registration from scratch — rather than patching the existing bot record.

### Messaging layer split (drives the actual code migration)
- **D-10:** All subscriber-facing messaging — payment instructions, receipt confirmations, renewal reminders, grace-period notices, invite links, kicks — moves to the blogger's own bot. This is the real rewrite: every current `bot.send_message` call site that targets a subscriber in `app/bot/handlers.py`, `app/services/subscription_service.py`, `app/services/channel_access.py`, plus the cron jobs (`sweep_renewals`, `sweep_billing`, `sweep_resubmissions`), must resolve the correct per-blogger bot instance instead of importing the single global `bot` singleton from `app/bot/bot.py`.
- **D-11:** Blogger-facing messaging (manual-review queue DMs, the subscriber↔blogger support relay, dashboard) keeps using the platform bot unchanged — only the subscriber-facing half moves.

### Claude's Discretion
- Exact DB schema shape for storing a blogger's bot credentials (new table vs. columns on `Blogger`) — implementation detail for planning/research.
- Encryption mechanism/key management for the stored token (e.g. Fernet with an env-held key) — implementation detail, not a product decision the user needs to weigh in on.
- Exact webhook URL/routing scheme for distinguishing which blogger a webhook POST belongs to (token in path vs. secret lookup) — planner/researcher to decide following the existing `WEBHOOK_SECRET` pattern in `app/main.py`.
- Whether `BotChannelMembership` needs any cleanup/dual-tracking now that a blogger's channel-admin bot is no longer necessarily the platform bot — implementation detail for planning.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Product spec / scope
- `.planning/PROJECT.md` — contains the "один общий бот" constraint that this phase intentionally supersedes (not yet edited to reflect that — flag during planning)
- `.planning/ROADMAP.md` Phase 5 section — goal, resolved two-bot design note, success criteria
- `.planning/STATE.md` — Roadmap Evolution entry and Blockers/Concerns entry for Phase 5 (unlogged Вова confirmation)
- `.claude/CLAUDE.md` — same "один общий бот" constraint line, also not yet updated

### Prior phase context (direct precedent)
- `.planning/phases/02-subscriber-payment-access/02-CONTEXT.md` — payment/receipt/access flow this phase's messaging migration must preserve behaviorally, just re-target the bot instance
- `.planning/phases/03-subscription-lifecycle-cabinet/03-CONTEXT.md` — renewal/grace-period sweep jobs that need per-blogger bot resolution (D-10)
- `.planning/phases/04-blogger-operations-platform-billing/04-CONTEXT.md` — D-04/D-05 support-relay pattern that stays on the platform bot (D-11)

### Existing code (direct precedent / call sites to change)
- `app/bot/bot.py` — current single global `bot = Bot(token=settings.bot_token)` singleton to replace with per-blogger resolution
- `app/bot/handlers.py` — subscriber-facing `bot.send_message` call sites (lines ~295, 297, 439, 740, 749, 753 per earlier grep)
- `app/services/subscription_service.py` — subscriber-facing `bot.send_message` call sites (~285, 297, 333, 337)
- `app/services/channel_access.py` — subscriber-facing `bot.send_message` call site (~74), invite-link/kick logic
- `app/jobs/sweep_renewals.py`, `app/jobs/sweep_billing.py`, `app/jobs/sweep_resubmissions.py` — cron jobs needing per-blogger bot resolution
- `app/main.py` — webhook route, `PUBLIC_BASE_URL` self-registration pattern, `WEBHOOK_SECRET` handling — direct precedent for the new per-blogger webhook routing
- `app/config.py` — env config pattern (pydantic-settings) — precedent for how encryption key/new settings would be added
- `app/db/models.py` — `Blogger`, `BotChannelMembership` — where new bot-credential fields/table attach

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `app/bot/handlers.py`'s existing `my_chat_member` Router pattern — precedent for handling the new "bot added as admin" detection re-run against the blogger's new bot (D-06).
- `app/main.py`'s self-registering webhook pattern (`PUBLIC_BASE_URL` set → app calls `setWebhook` with correct `allowed_updates` at startup) — direct precedent to extend to per-blogger webhook registration at token-acceptance time (D-05/D-06).
- aiogram's webhook-mode design already separates `Bot` instance from `Dispatcher.feed_webhook_update()` — the multi-bot pattern (one `Dispatcher`, many `Bot` instances resolved per incoming token/secret) is a natural extension of the existing shape, not a foreign pattern.

### Established Patterns
- Every existing cron job (`sweep_renewals`, `sweep_billing`, `sweep_resubmissions`) already queries per-blogger data (subscriptions/payments joined to `Blogger`) — extending each to also resolve `blogger`'s own `Bot` instance before sending is a natural extension of a loop that already iterates per-blogger.
- Server-driven Mini App screen routing (client never decides) — the token-submission → admin-step → bot-config sequence (D-06) should follow the same pattern: backend decides which screen/step comes next, not the frontend.

### Integration Points
- New DB table/columns needed for blogger bot credentials (encrypted token, webhook secret, bot username) — first schema addition since Phase 4; needs an Alembic migration like every prior phase.
- First real per-request "which Bot instance do I use" resolution logic in the codebase — everything until now assumed exactly one `Bot` for the whole process lifetime.

</code_context>

<specifics>
## Specific Ideas

No specific UI mockups or exact copy were requested for the token-submission/admin-step instruction screens — follow the existing onboarding Mini App conventions from Phase 1.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope. (Migration/dual-mode support for existing bloggers was raised as a question but resolved as not applicable — D-07 — not deferred, moot.)

</deferred>

---

*Phase: 5-White-Label Per-Blogger Bots*
*Context gathered: 2026-08-01*
