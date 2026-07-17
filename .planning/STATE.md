---
gsd_state_version: 1.0
milestone: v1.0
milestone_name: milestone
current_phase: 04
current_phase_name: blogger-operations-platform-billing
status: executing
stopped_at: "MAJOR SESSION (2026-07-16→17): deployed to Railway for real (web + Postgres, boevoy domain web-production-ce857.up.railway.app, webhook off trycloudflare entirely — resolves prior session's unresolved WebView-hang mystery, root cause was tunnel flakiness as suspected, confirmed by cloudflared's own log showing repeated connection drops every 20-40s). Ran ALL 3 of 04-UAT.md's live tests end-to-end for real — ALL PASSED (dashboard math/period-switching, support relay incl. rate-limit, billing sweep incl. commission review/confirm). Found and fixed 3 real bugs live, all merged+deployed: quick-260717-0jf (payments_ready gate ignored payment_link — blogger could look payment-ready with a dead link), quick-260717-0ud (receipt review DM had no date/time for the blogger to check against their bank — added Moscow-local 'Дата:' line), quick-260717-0sr (THE session's big find: GET /api/blogger/settings auto-creates a blank Blogger row for ANY user with no start_param, so it always returned 200 and every subscriber tapping the bot's persistent Menu Button got silently onboarded into blogger Settings instead of their own cabinet — fixed via a server-computed `published` bool the frontend now routes on). Also ran a security review pass (manual code read, not just tests) of all IDOR/auth/ownership logic — clean, no findings. **4 MORE quick tasks dispatched in parallel at session end, plans+executors ALL COMPLETE but NOT YET MERGED to main (still sitting as worktrees, ran out of context to finish the merge+redeploy dance) — RESUME HERE FIRST:** (1) 260717-1te toggle-switch CSS alignment fix, worktree agent-a3c81baf7e772ce24, commit d95e4b7, base d95e4b7350f0c74f2a1ff90ea6d5be8fcb3a5b57 — SUMMARY.md sitting uncommitted in the worktree, needs the usual copy-out+cleanup-wave merge dance (see any earlier quick-task merge in this file's git log for the exact gsd-tools worktree.cleanup-wave manifest pattern). (2) 260717-1tb cabinet list-row alignment fix, worktree agent-a7ccfffbe69500dd6, base 4abcb40309c39630d789acbb66ba687cfc621252 — check if it finished (no completion notification seen before session ended, may still be running or may be done and just unmerged). (3) 260717-1w5 subscriberSlug-not-set support bug (loadSubscriptionDetail via cabinet never set the global subscriberSlug that the support-submit flow reads, so 'Написать в поддержку' silently no-op'd when reached via Мои подписки → tap row — a bug newly REACHABLE only because 0sr's routing fix made that nav path reachable at all), worktree agent-a519d85cb1fbfaee5, base d58a997c72780a065d0c28da4f428400b5f36e8d — dispatched right before session end, check completion. (4) 260717-1t8 blogger Dashboard visual redesign (user's explicit ask, referencing /Users/tema/Library/Containers/ru.keepcoder.Telegram/Data/Downloads/prototype_bot.html's dark-gradient/revenue-card/colored-avatar 'Дашборд · /stats' style — supersedes 04-UI-SPEC.md's original 'no new mockup' decision for this one screen only), worktree agent-aba2f5d092d41b002, base 44d5008c21642016ae34abc3d29485342993c4dd — dispatched last, likely still running, check completion. **After merging all 4: redeploy `railway up --service web --detach` (none of these 4 fixes are live on Railway yet), then live-verify each in Telegram** (toggle knob centered, cabinet card badge/chevron aligned, cabinet→support button works, dashboard looks like the prototype). **User-reported UI polish still queued, not yet planned:** none — all 4 known items are the ones above. **Two more deferred, NOT started, need user's manual action (no CLI/API path exists):** Railway Cron Job services `renewals-cron`/`billing-cron` exist with matching env vars but need their Custom Start Command + Cron Schedule set by hand in the Railway dashboard (Settings→Deploy) — commands `python -m app.jobs.sweep_renewals` (schedule `0 6 * * *`) / `python -m app.jobs.sweep_billing` (`0 7 1 * *`); confirmed via installing Railway's own `railway` npm IaC package and reading its .d.ts directly that `config apply` manages the ENTIRE project (would delete web/Postgres if not declared) — too risky, dashboard is the only safe path. `PLATFORM_ADMIN_TELEGRAM_ID`/`PLATFORM_PAYMENT_LINK` are currently test values (8156707726 + a placeholder link) — replace with real ones before any non-test billing sweep runs for real. Also still open from before: multi-channel-per-blogger product question (needs Вова)."
last_updated: "2026-07-16T22:35:00.000Z"
last_activity: 2026-07-17
last_activity_desc: Deployed to Railway for real, ran and passed all 3 Phase 04 UAT tests live, found/fixed 3 real bugs (payments_ready gate, missing receipt date, Menu Button auto-onboarding subscribers as blank bloggers). Dispatched 4 more quick tasks in parallel (toggle/cabinet-row CSS polish, a subscriberSlug support bug the routing fix exposed, and the user-requested Dashboard visual redesign) — all planned+executed but session ran out of context before merging/redeploying them. RESUME: merge the 4 worktrees, redeploy, live-verify, then set up the two Railway Cron Jobs by hand.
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
| 260717-1te | Fix autorenew toggle knob alignment — centered via top:50%+translateY instead of fixed top:2px, which rounded asymmetrically at high DPI | 2026-07-17 | d95e4b7 | [260717-1te-fix-autorenew-toggle-switch-alignment-on](./quick/260717-1te-fix-autorenew-toggle-switch-alignment-on/) |
| 260717-1tb | Fix cabinet list-row alignment — badge+chevron grouped into one `.cabinet-card__accessory` so they center against the whole two-line name+expiry block instead of just the first line | 2026-07-17 | c7f8076 | [260717-1tb-fix-subscriber-cabinet-list-row-alignmen](./quick/260717-1tb-fix-subscriber-cabinet-list-row-alignmen/) |
| 260717-1w5 | Fix "Написать в поддержку" silently no-op'ing when reached via Мои подписки → tap row — loadSubscriptionDetail now sets the global subscriberSlug the support flow reads (bug only became reachable after 0sr's routing fix) | 2026-07-17 | d8fc9f7 | [260717-1w5-fix-subscriberslug-not-set-when-reaching](./quick/260717-1w5-fix-subscriberslug-not-set-when-reaching/) |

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
