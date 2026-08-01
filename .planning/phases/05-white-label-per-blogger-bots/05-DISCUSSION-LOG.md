# Phase 5: White-Label Per-Blogger Bots - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-01
**Phase:** 5-White-Label Per-Blogger Bots
**Areas discussed:** Two-bot split responsibility, Rollout for existing bloggers, Admin-rights hand-off timing, Token failure/reissue handling

---

## Two-bot split responsibility (resolved before this discuss-phase session, in prior chat)

| Option | Description | Selected |
|--------|-------------|----------|
| A — Platform bot stays the control panel, blogger's bot is a subscriber-only pipe | Blogger never really uses their own bot; all management stays in the platform bot's Mini App | ✓ |
| B — Blogger's own bot hosts everything (dashboard included), platform bot only for token handoff | Fuller "this is my bot" feel for the blogger, but duplicates the Mini App entry point per bot | |

**User's choice:** Option A.
**Notes:** User's own reasoning: subscriber bot exists for payment/access, main bot should stay the one place blogger configures things and it "подсасывается" (feeds) into the subscriber bot. Confirmed as sound — avoids duplicating dashboard/settings across N bot instances, and the actual value driver of white-labeling is what the *subscriber* sees, not the blogger.

---

## Rollout for existing bloggers

| Option | Description | Selected |
|--------|-------------|----------|
| Opt-in, old bloggers keep working as-is | Two code paths live in parallel | |
| Mandatory migration for all existing bloggers | One code path, but breaks live subscribers until migrated | |
| Not relevant — no real bloggers yet | Moot question for this project's current state | ✓ |

**User's choice:** "сейчас нет блогеров, все должно быть в новом боту можешь не переживать" (no bloggers right now, everything should be on the new bot, don't worry about it).
**Notes:** Confirms D-07 — no dual-mode / migration path needs to be built. Simplifies the phase significantly: no legacy single-shared-bot code path needs to coexist.

---

## Admin-rights hand-off timing

| Option | Description | Selected |
|--------|-------------|----------|
| Immediately after token, same session | Mini App walks blogger straight from token acceptance into "add bot as admin" then bot config | ✓ |
| Deferred, separate step in Settings whenever | Token saved as draft, admin hand-off done later at blogger's convenience | |

**User's choice:** "сразу после добавления токена нужно добавить бота в админы и настройка бота" (immediately after adding the token, need to add the bot as admin, then bot configuration).
**Notes:** Confirms D-06 — sequential, mandatory continuation in one flow, not split across sessions.

---

## Token failure / reissue handling

| Option | Description | Selected |
|--------|-------------|----------|
| Minimal: detect 401/403, notify blogger via platform bot | Fix is manual — blogger re-supplies a token, treated as fresh setup | ✓ |
| Out of scope for this phase entirely | Documented gap, revisit later | |

**User's choice:** "если блогер перевыпустит токен то ему придет уведомление то что бот не может что-то сделать и если он передобавит то бот нужно будет настроить заного" (if the blogger reissues the token, they get notified the bot can't do something, and if they re-add it, the bot needs to be set up again from scratch).
**Notes:** Confirms D-08/D-09 — detection + notify only, no auto-recovery; re-submission is a fresh setup, not an in-place token swap.

---

## Claude's Discretion

- DB schema shape for blogger bot credentials (new table vs. columns on `Blogger`)
- Token encryption/key management mechanism
- Webhook routing scheme (token-in-path vs. secret lookup) for resolving which blogger a webhook belongs to
- Whether `BotChannelMembership` needs cleanup now that the platform bot is no longer necessarily the channel admin

## Deferred Ideas

None — discussion stayed within phase scope.
