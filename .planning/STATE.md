---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 04
current_phase_name: blogger-operations-platform-billing
status: executing
stopped_at: "Long live-UAT session (2026-07-16) closed out ALL prior human-verify checkpoints successfully (tr4, u11, u9x, lgf, lmk all confirmed live) and found/fixed 6 MORE issues along the way, all merged to main with tests green: quick-260716-r1d (onboarding photo-skeleton flash), quick-260716-r7d (channel photo/title now live-refreshes on Settings load instead of caching forever — needed because it was permanently stale), quick-260716-rgz (bot-admin-loss banner was fail-safing to 'still admin' on a FULL bot removal from the channel, not just a demotion — fixed to distinguish definitive Telegram errors from transient ones), quick-260716-rtl (r7d's live refresh was re-downloading the full photo on every single Settings load even when unchanged — gated on file_unique_id, Alembic migration e15c7896161f applied), quick-260716-s4i (onboarding Screen 3 title now renders instantly from already-known client data instead of flashing), quick-260716-sbj (Settings screen now paints last-known values instantly from localStorage on fresh open instead of showing '…' every time). 04-UAT.md's 3 live tests (dashboard/support/billing) were NOT reached this session — got sidetracked by the fix-and-verify loop above. **UNRESOLVED, NEEDS INVESTIGATION NEXT SESSION:** intermittently, opening the Mini App from a message's 'Открыть' button (as opposed to the persistent Menu Button in the chat's input bar) hangs on Telegram's own loading spinner and never resolves — reproduced more than once by the user, NOT a one-off (ruled out: server responds 200ms-fast both via the tunnel and locally when tested during a hang, webhook has no last_error_date, so the backend itself is healthy at those moments — the failure is specifically in Telegram's WebView bootstrap for that entry point). Separately, the onboarding channel-picker (GET /api/blogger/channels) was observed showing 'Каналов пока нет' (empty) once, then correctly showing the 'Test' channel on a reopen seconds later — possible race between the Telegram chat_member webhook updating BotChannelMembership and the picker's query, or just another instance of the same WebView flakiness. Leading hypothesis (unconfirmed): trycloudflare's quick-tunnel service is explicitly documented as having 'no uptime guarantee' and can have transient connectivity blips independent of our app/code — this whole class of intermittent symptom may disappear entirely once this ships to a real Railway deployment (a stable HTTPS domain, no tunnel in the loop) rather than being chased further as a code bug. RESUME HERE NEXT SESSION: (1) do NOT immediately assume this is a code bug — first try reproducing several times noting exact entry point (which 'Открыть' trigger) and whether it's still happening at all before investigating further; (2) if still reproducing, check cloudflared's own log for connection drops/errors during a hang (this session never checked cloudflared's own log, only uvicorn's and Telegram's webhook status); (3) strongly consider skipping further tunnel-based debugging and moving straight to a real Railway deploy — Phase 2 UAT test 5 already needs one, and it would eliminate the tunnel as a variable for everything above. Current live tunnel: https://slowly-advert-intermediate-council.trycloudflare.com (webhook registered against it, uvicorn running with all of today's changes as of last restart). Still outstanding regardless: 04-UAT.md's 3 remaining live tests (dashboard/support/billing — PLATFORM_PAYMENT_LINK/PLATFORM_ADMIN_TELEGRAM_ID are now set in .env, so billing's blocker is cleared), Phase 3's deferred human-verify items (03-VERIFICATION.md), and the open product question logged below about multi-channel-per-blogger (undecided, needs Вова)."
last_updated: "2026-07-16T18:30:00.000Z"
last_activity: 2026-07-16
last_activity_desc: Long live-UAT session — closed all 5 prior checkpoints, found/fixed 6 more issues (see stopped_at), hit an unresolved intermittent Mini App WebView loading failure that needs investigation next session (leading hypothesis: trycloudflare tunnel flakiness, not code — consider real Railway deploy instead of chasing further)
progress:
  total_phases: 4
  completed_phases: 2
  total_plans: 19
  completed_plans: 15
  percent: 50
---

# Project State

## Project Reference

See: .planning/PROJECT.md (updated 2026-07-10)

**Core value:** Подписчик платит — мгновенно получает доступ к закрытому каналу блогера; перестаёт платить или отменяет — доступ автоматически закрывается.
**Current focus:** Phase 04 — blogger-operations-platform-billing

## Current Position

Phase: 04 (blogger-operations-platform-billing) — EXECUTING
Plan: 1 of 3
Status: Executing Phase 04
Last activity: 2026-07-13 — Phase 04 execution started

Progress: [░░░░░░░░░░] 0%

## Performance Metrics

**Velocity:**

- Total plans completed: 0
- Average duration: - min
- Total execution time: 0 hours

**By Phase:**

| Phase | Plans | Total | Avg/Plan |
|-------|-------|-------|----------|
| - | - | - | - |

**Recent Trend:**

- Last 5 plans: -
- Trend: -

*Updated after each plan completion*
| Phase 02 P06 | 25min | 2 tasks | 3 files |
| Phase 02 P07 | 5min | 1 tasks | 2 files |
| Phase 02 P08 | 10min | 2 tasks | 3 files |

## Accumulated Context

### Decisions

Decisions are logged in PROJECT.md Key Decisions table.
Recent decisions affecting current work:

- Pre-roadmap: MVP payment model uses blogger's own payment link + receipt upload, no payment-provider integration (payments_research.md supersedes earlier ЮKassa-in-app design)
- Pre-roadmap: Platform commission is a configurable parameter, never hardcoded
- Pre-roadmap: Manual ban/kick of a subscriber is explicitly out of scope for this MVP
- [Phase 02]: normalize_payment_link() prepends https:// only when no http(s):// scheme is present; never alters an existing scheme (T-02-06-01)
- [Phase 02]: Updated the pre-existing 'stored verbatim' payment_link test to match corrected normalization behavior rather than leaving it failing
- [Phase 02]: check_pdf() now requires positive evidence (чек number AND amount extracted, amount matching price) before returning ok; the gate sits after recipient_mismatch and before amount_mismatch so existing violation precedence is unchanged — Closes 02-UAT.md Gaps #2 (severity blocker): a field-less PDF previously fell through to an unconditional ok and granted provisional channel access
- [Phase 02]: Idempotency guard on payment.status placed strictly after the existing IDOR ownership check, never before, so it cannot weaken authorization
- [Quick 260712-jjp]: Returning-blogger routing fix reuses showScreen("settings") verbatim (same path as the existing Настройки link handler) rather than a new settings-loading path — closes 01-UAT.md test 5
- [Quick 260712-q9x]: goBack()'s settings/published branch keeps showScreen("channels") and adds loadChannels() after it, rather than replacing it as 01-UAT.md's originally-logged test-7 diagnosis wrongly suggested — loadChannels() alone never calls showScreen(), so a straight swap would have left Settings/Published visible underneath the channel list — closes 01-UAT.md test 7
- [Phase 01]: 01-VERIFICATION.md's status frontmatter must be the literal value "passed" (not "verified") to satisfy gsd-core's VERIFICATION_ROUTING_TABLE — closes Phase 1 human verification (7/7 UAT tests), uat_passed now true with no blockers
- [Quick 260712-sij]: mint_invite_link() reuses channel_access.grant() verbatim rather than a parallel invite-creation path; POST /api/subscriber/invite-link takes no subscriber/subscription id parameter at all (identity from initData only) so cross-user leakage is structurally impossible, not just runtime-checked — closes new 02-UAT.md gap (confirmed subscriber's invite link always dead on repeat tap, found live 2026-07-12)
- [Operational]: The dev uvicorn process must be restarted after ANY backend (Python) code change to take effect — it does not run with --reload. Frontend (app.js/styles.css/index.html) changes ARE picked up live since StaticFiles reads from disk on each request; only Python module changes require a restart. Discovered 2026-07-12 when a process running since 3:13am silently served stale backend code (404 on a brand-new route) through an entire afternoon/evening of "already fixed" backend work.
- [Quick 260712-t7k]: t.me/+HASH invite links must be opened via tg.openTelegramLink(url), never tg.openLink(url) — per Telegram's WebApp JS API docs, openLink() is for arbitrary external URLs (correct for openPaymentLink's blogger payment link) and mishandles t.me links (confirmed live: hostname-not-found error even though the backend returned a correct full URL) — closes new 02-UAT.md gap found 2026-07-12

### Pending Todos

None yet.

### Blockers/Concerns

- Phase 2 planning: "Мой Налог" PDF receipt format is unverified against a real sample — get one before building extraction logic (research/SUMMARY.md gap)
- Phase 2 planning: exact file-hash dedup alone is insufficient for screenshot fraud (defeated by re-save/re-compress) — decide during discuss-phase whether to add perceptual hashing now or ship as a documented gap
- Phase 2 planning: decide blogger manual-review UI location — bot inline buttons (research recommendation, cheaper) vs. a Mini App review queue screen
- Standing practice from Phase 2 onward: use a throwaway test bot/channel to walk through payment→access→revoke→renew before any deploy touching that code (no separate staging environment planned)
- **Open question (found during 2026-07-16 live UAT session, undecided):** the data model assumes one channel per blogger permanently (`Blogger.channel_chat_id` is a single field, set once via onboarding's channel-preview step and never re-editable afterward — a returning/published blogger is always routed straight to Settings, with no UI path back to the channel picker). Confirmed live: connecting a different channel after first publish does not update Settings/Dashboard, which keep showing the original channel. Not listed in PROJECT.md's Out of Scope section — appears to be an unstated assumption, not a deliberate cut. Needs a decision (with Вова) on whether multi-channel-per-blogger belongs in this MVP or a later phase; if yes, it's a real schema change (channel becomes a one-to-many entity, not fields on Blogger), not a quick fix.
- **Deferred (2026-07-17):** `app.jobs.sweep_renewals` (daily) and `app.jobs.sweep_billing` (monthly) are fully implemented and tested but not yet scheduled anywhere in production — the Railway services `renewals-cron`/`billing-cron` exist with matching env vars, but Railway's Cron Schedule + Custom Start Command fields are dashboard-only (no CLI/API path found — confirmed by inspecting the `railway` npm IaC SDK's types directly; its declarative `config apply` also manages the *entire* project state, so applying it without declaring `web`/`Postgres` too would delete them — too risky to use for just this). User needs to set both fields manually in the Railway dashboard for each of the two services (Settings → Deploy): start command `python -m app.jobs.sweep_renewals` / `python -m app.jobs.sweep_billing`, cron `0 6 * * *` / `0 7 1 * *`.
- **Deferred (2026-07-17):** Dashboard screen (04) visual redesign requested — reference is `prototype_bot.html`'s "Дашборд · /stats" screen (dark gradient header, revenue card, colored subscriber avatars), to replace the current deliberately-plain implementation from 04-UI-SPEC.md ("no new mockup was requested" — now superseded by this new ask). Not started.
- `PLATFORM_ADMIN_TELEGRAM_ID`/`PLATFORM_PAYMENT_LINK` currently point at test values (placeholder link, and a personal test account shared with subscriber-role testing) — set on `web`, `renewals-cron`, `billing-cron`. Replace with real values before any non-test billing sweep runs.

### Quick Tasks Completed

| # | Description | Date | Commit | Directory |
|---|-------------|------|--------|-----------|
| 260716-r1d | Onboarding Screen 3 channel preview photo-skeleton flash (mirrors quick-260713-tr4 for loadChannelPreview) | 2026-07-16 | 8984fa6 | [260716-r1d-onboarding-screen-3-channel-preview-show](./quick/260716-r1d-onboarding-screen-3-channel-preview-show/) |
| 260716-r7d | Live-refresh channel title/photo on every Settings load (was permanent cache-once; mirrors quick-260715-lgf's fail-safe pattern) | 2026-07-16 | ad50191 | [260716-r7d-currently-blogger-service-fetch-and-cach](./quick/260716-r7d-currently-blogger-service-fetch-and-cach/) |
| 260716-rgz | Fix channel-admin-banner fail-safe masking a full bot removal (distinguishes definitive TelegramForbiddenError/NotFound/BadRequest from transient errors) | 2026-07-16 | bb45845 | [260716-rgz-live-bot-is-admin-in-app-api-blogger-py-](./quick/260716-rgz-live-bot-is-admin-in-app-api-blogger-py-/) |
| 260716-rtl | Skip redundant channel photo re-download on Settings load — gate on big_file_unique_id, only refetch when it actually changed (Alembic migration e15c7896161f, applied) | 2026-07-16 | 02c4201 | [260716-rtl-refresh-channel-cache-app-services-blogg](./quick/260716-rtl-refresh-channel-cache-app-services-blogg/) |
| 260716-s4i | Onboarding Screen 3 channel title renders instantly from already-known client data, no more title-skeleton flash | 2026-07-16 | 4dbab66 | [260716-s4i-onboarding-screen-3-channel-preview-load](./quick/260716-s4i-onboarding-screen-3-channel-preview-load/) |
| 260716-sbj | Settings screen paints last-known price/about/link/banners instantly from localStorage on fresh open (stale-while-revalidate), no more "…" flash on the first screen a returning blogger sees | 2026-07-16 | aa5102e | [260716-sbj-settings-screen-screen-5-loadsettings-in](./quick/260716-sbj-settings-screen-screen-5-loadsettings-in/) |
| 260717-0jf | Fix payments_ready compliance gate to require payment_link (was inn+attested only — found live on Railway prod during Phase 04 dashboard UAT: a blogger could show "ready to accept payments" with no working payment link) | 2026-07-17 | 58e228b | [260717-0jf-fix-payments-ready-compliance-gate-to-in](./quick/260717-0jf-fix-payments-ready-compliance-gate-to-in/) |
| 260717-0ud | Add "Дата: DD.MM.YYYY HH:MM" (Moscow local) line to the review-queue DM so the blogger has a timestamp to check against their bank statement — message_date was already stored but never shown | 2026-07-17 | 1cff8ed | [260717-0ud-add-receipt-message-date-to-review-queue](./quick/260717-0ud-add-receipt-message-date-to-review-queue/) |
| 260717-0sr | Fix Mini App entry routing: GET /settings always returned 200 (auto-creates a blank blogger for anyone), so tapping the persistent Menu Button silently onboarded every subscriber as a blogger. Added server-computed `published` flag; frontend now routes on it instead of response.ok | 2026-07-17 | 4612041 | [260717-0sr-fix-mini-app-entry-routing-opening-via-t](./quick/260717-0sr-fix-mini-app-entry-routing-opening-via-t/) |

## Deferred Items

Items acknowledged and carried forward from previous milestone close:

| Category | Item | Status | Deferred At |
|----------|------|--------|-------------|
| *(none — this is the first milestone)* | | | |

## Session Continuity

Last session: 2026-07-16T18:30:00.000Z
Stopped at: see frontmatter `stopped_at` above for the full picture — short version: all 5 old UAT checkpoints closed + 6 new fixes shipped, but session ended on an unresolved intermittent Mini App loading failure (Menu Button works, some 'Открыть' entry points sometimes hang on Telegram's own spinner). Plan for next session:
1. Try to reproduce again first — note exact trigger, check if still happening
2. If yes, check cloudflared's own log during a hang (not checked yet this session)
3. If still unclear, stop debugging the tunnel and do a real Railway deploy instead — removes the tunnel as a variable entirely, and Phase 2 UAT test 5 needs one anyway
4. Once resolved (or deployed to Railway): finish 04-UAT.md's 3 remaining live tests (dashboard/support/billing)
Resume file: .planning/phases/04-blogger-operations-platform-billing/04-UI-SPEC.md
