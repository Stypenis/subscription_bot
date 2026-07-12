---
phase: 01-blogger-onboarding-subscription-page
verified: 2026-07-11T01:30:42Z
human_verified: 2026-07-12
status: verified
score: 13/13 must-haves verified
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Open the Mini App inside a real Telegram client (via tunnel + configured Menu Button). Add the bot as admin to a test channel, reopen the Mini App, confirm the channel appears with a checkmark. Remove the bot as admin, reopen, confirm it disappears. Open with no admin channels, confirm the add-admin instructions show instead of a blank list."
    expected: "Channel list updates live as bot admin status changes in situ; empty state never shows a blank list."
    why_human: "Requires a real Telegram bot token, a live HTTPS tunnel, and manual interaction inside a real Telegram client (add/remove bot as channel admin) — not available in this non-interactive verification environment. (Plan 01 Task 3 human-check, coverage D4.)"
    confirmed: "01-UAT.md test 1, result: pass (2026-07-12)"
  - test: "In Telegram: pick a channel, advance to the about screen, type past 300 chars and confirm the counter/limit blocks it. Advance to the price screen and confirm it shows 500 ₽ by default with a preview card showing the real channel name/photo. Change the price and confirm the field updates."
    expected: "300-char limit visibly blocks further typing; preview card renders the real channel photo (not broken); price field updates as typed."
    why_human: "Requires a real Telegram client to visually confirm rendering and input-blocking behavior — not available in this non-interactive verification environment. (Plan 02 Task 3 human-check, coverage D3.)"
    confirmed: "01-UAT.md test 2, result: pass (2026-07-12, after paste-clamp fix)"
  - test: "In Telegram: advance to Screen 3.5, leave all fields empty, tap 'Опубликовать', confirm it still publishes. Redo with ИНН + checkbox + payment link filled. On Screen 4 confirm the link is a real t.me/<bot>?startapp=<slug>, tap copy, paste elsewhere, and open the pasted link to confirm it launches the Mini App."
    expected: "Publish succeeds with all compliance fields empty; the copied link is a real, working t.me deep link that relaunches the Mini App."
    why_human: "Requires a real bot token and Telegram client to confirm the deep link actually launches the Mini App when opened — not available in this non-interactive verification environment. (Plan 03 Task 3 human-check, coverage D5.)"
    confirmed: "01-UAT.md test 3, result: pass (2026-07-12, after fixing BotFather's Main Mini App URL config drift)"
  - test: "In Telegram: open settings, confirm the price/about/link rows show current values. If compliance is incomplete, confirm the 'Приём оплат не подключён' banner shows and leads to the fields; complete them and confirm the banner disappears. Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, and confirm settings reflect the new price."
    expected: "Settings rows render live values; compliance banner appears/disappears in situ with compliance state; price edit persists and shows trust copy."
    why_human: "Requires a real Telegram client to visually confirm in-situ banner/UI behavior — not available in this non-interactive verification environment. (Plan 04 Task 3 human-check, coverage D5.)"
    confirmed: "01-UAT.md test 4, result: pass (2026-07-12, after about-row click-listener + CSS min-width fix)"
---

# Phase 1: Blogger Onboarding & Subscription Page Verification Report

**Phase Goal:** A blogger can go from "nothing set up" to a live, priced subscription page they can share, entirely self-service.
**Verified:** 2026-07-11T01:30:42Z
**Human-verified:** 2026-07-12 (see 01-UAT.md, 7/7 tests passing)
**Status:** verified
**Re-verification:** No — initial verification

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | (ONBD-01) Blogger connects a channel by adding the bot as admin (or picking from the list of channels the bot is already admin in) — no BotFather setup required | ✓ VERIFIED | `app/bot/handlers.py` registers `my_chat_member` promotion/demotion handlers unconditionally at startup; `app/services/channel_service.py::upsert_membership`; `GET /api/blogger/channels` in `app/api/blogger.py` filters by `added_by_user_id`+`status=administrator`. Exercised end-to-end by `tests/test_channel_discovery.py::test_promoted_membership_appears_in_channel_list` — **re-run by verifier, PASSED**. |
| 2 | Every Mini App API call is authenticated via validated `initData`; missing/forged header is rejected 401 and never touches the DB | ✓ VERIFIED | `app/api/deps.py::get_current_blogger` uses `aiogram.utils.web_app.safe_parse_webapp_init_data` (never `initDataUnsafe`), raises 401 on failure. `tests/test_channel_discovery.py::test_missing_or_tampered_init_data_returns_401_and_never_touches_db` — **re-run by verifier, PASSED**. |
| 3 | (D-05) An empty admin-channel list renders add-admin instructions, never a blank list | ✓ VERIFIED | `frontend/app.js::renderChannels` shows `emptySection` when `lastChannels.length === 0`; `frontend/index.html` line 33 contains the exact copy "Каналов пока нет". `tests/test_channel_discovery.py::test_no_admin_memberships_returns_empty_list` — **re-run by verifier, PASSED**. |
| 4 | (ONBD-02/03) Blogger enters an about text (≤300 chars) and a price; price defaults to 500 when left unset | ✓ VERIFIED | `app/services/blogger_service.py::save_onboarding_details` applies the 500 default only the first time price is ever set; `app/api/schemas.py::OnboardingDetailsIn` constrains about ≤300. `tests/test_onboarding_details.py::test_price_defaults_to_500_when_unset` and `::test_about_over_limit_and_non_positive_price_are_rejected` — **re-run by verifier, both PASSED**. |
| 5 | (ONBD-05) The price screen shows a live preview card with the channel's real name/photo, auto-fetched without the blogger typing them | ✓ VERIFIED | `blogger_service.py::fetch_and_cache_channel` calls `bot.get_chat`/`get_file`/`download_file`; `frontend/app.js::loadChannelPreview` renders `preview.title`/photo. `tests/test_onboarding_details.py::test_channel_preview_returns_title_and_token_safe_photo_url` and `::test_channel_preview_fetches_and_caches_photo_only_once` — **re-run by verifier, both PASSED**. |
| 6 | The channel photo is served from an app-controlled URL; the raw Telegram file-download URL (token-bearing) is never sent to the client | ✓ VERIFIED | `GET /media/channel/{chat_id}` in `app/api/blogger.py` serves cached bytes from Postgres; `fetch_and_cache_channel` never constructs/returns a Telegram file URL. Test asserts response body contains no token-bearing host string — **re-run by verifier, PASSED**. |
| 7 | (ONBD-04/COMP-01/D-09) Screen 3.5 (payment link + ИНН self-attestation) is always shown; all fields optional and never block publish | ✓ VERIFIED | `frontend/index.html` compliance-section has no `disabled` on `publish-button`; `frontend/app.js` publish handler never gates on field validity. `tests/test_publish.py::test_publish_with_empty_compliance_fields_succeeds_and_returns_deep_link` — **re-run by verifier, PASSED**. |
| 8 | Publishing links the chosen channel to the blogger; a second blogger cannot claim a channel already linked to someone else | ✓ VERIFIED | `app/db/models.py::ChannelLink` has `UNIQUE chat_id`; `blogger_service.py::_link_channel` uses `on_conflict_do_nothing` + re-read-owner-check, raising `ChannelAlreadyClaimedError` → 409. `tests/test_publish.py::test_second_blogger_claiming_same_channel_is_rejected` — **re-run by verifier, PASSED**. |
| 9 | (ONBD-04) After publishing, the blogger gets a unique `t.me/<bot>?startapp=<slug>` deep link, generated with `secrets.token_urlsafe`, that they can copy/share | ✓ VERIFIED | `blogger_service.py::publish` — `secrets.token_urlsafe(9)`, stable across republish; `frontend/app.js` copy-link handler via Clipboard API. `tests/test_publish.py::test_slug_is_token_urlsafe_shaped_and_stable_across_republish` — **re-run by verifier, PASSED**. |
| 10 | (PRICE-01) Blogger can change price at any time from the cabinet; the change updates only the blogger's current price | ✓ VERIFIED | `PATCH /api/blogger/price` → `blogger_service.py::change_price` touches only `Blogger.price`. `tests/test_settings_and_gate.py::test_price_change_updates_and_settings_reflects_it` — **re-run by verifier, PASSED**. |
| 11 | (PRICE-02) A price change never alters any already-created subscription/payment row — enforced by the snapshot data model | ✓ VERIFIED | `app/db/models.py::Subscription.price_paid` is copied at row-creation time, never re-read live. `tests/test_settings_and_gate.py::test_price_change_never_cascades_to_existing_subscription_row` (seeds a snapshot row, changes price, asserts row untouched) — **re-run by verifier, PASSED**. |
| 12 | A blogger-only endpoint (price change, compliance update, settings read) rejects a request from any Telegram user who is not that blogger | ✓ VERIFIED | `blogger_service.py::resolve_own_blogger` + `app/api/blogger.py::_resolve_owned_blogger` — mismatched owner → 403, unknown slug → 404. `tests/test_settings_and_gate.py::test_non_owner_requests_are_rejected_and_mutate_nothing` — **re-run by verifier, PASSED**. |
| 13 | (COMP-01/D-03) Whether a blogger may accept payments is decided server-side by compliance state — not by the client hiding a button | ✓ VERIFIED | `blogger_service.py::can_accept_payments` — pure server function (ИНН + attestation), exposed only as `SettingsOut.payments_ready`. `tests/test_settings_and_gate.py::test_payment_gate_is_false_until_self_attestation_complete_then_true` and `::test_settings_payments_ready_reflects_compliance_gate` — **re-run by verifier, both PASSED**. |

**Score:** 13/13 truths verified (0 present-but-behavior-unverified)

All behavior-dependent truths (#8 uniqueness race, #11 no-cascade snapshot, #12 ownership rejection, #13 gate transition) are backed by tests that were independently re-executed by this verifier against the real Postgres-backed app (not just SUMMARY claims) — see Behavioral Spot-Checks below.

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/main.py` | Single FastAPI process serving Mini App + API + aiogram webhook | ✓ VERIFIED | Mounts `blogger_router`, `media_router`, `POST /webhook/telegram/{secret}` (secret-gated), static frontend at `/`. |
| `app/db/models.py` | Blogger, BotChannelMembership, ChannelLink, Subscription models | ✓ VERIFIED | All present with correct constraints (`uq_bloggers_telegram_user_id`, `uq_bot_channel_memberships_chat_added_by`, `channel_links.chat_id` UNIQUE). |
| `app/api/deps.py` | initData authentication dependency | ✓ VERIFIED | `get_current_blogger` — HMAC validation via aiogram, never `initDataUnsafe`. |
| `app/bot/handlers.py` | my_chat_member handlers persisting membership changes | ✓ VERIFIED | Promotion + demotion/removal handlers registered unconditionally. |
| `app/services/blogger_service.py` | onboarding/publish/settings/gate business logic | ✓ VERIFIED | `save_onboarding_details`, `fetch_and_cache_channel`, `publish`, `change_price`, `update_compliance`, `can_accept_payments`, `get_settings`, `resolve_own_blogger`. |
| `frontend/index.html` + `app.js` + `styles.css` | Screens 1–5a (channel picker → about → price/preview → compliance → published → settings → price edit) | ✓ VERIFIED | All screens present, wired to real endpoints via `apiFetch`, no hardcoded/mocked values found. |
| `alembic/` migrations | 4 migrations building the full schema | ✓ VERIFIED | `3428ab6581a4`, `64e89ac14fea`, `527f94d44430`, `b2d52a1939f0` — `alembic current` (re-run by verifier) confirms head applied cleanly to local dev Postgres. |
| `requirements.txt` | Pinned CLAUDE.md stack versions, no [SUS] packages | ✓ VERIFIED | All versions match `.claude/CLAUDE.md`'s table (aiogram 3.29.1, fastapi 0.139.0, sqlalchemy 2.0.51, etc.); no `python-stdnum` or other flagged package. |
| `README.md` | Reproducible local run + Railway deploy docs | ✓ VERIFIED | Documents venv/Docker Postgres/tunnel/`setWebhook`, env var table, Railway deploy shape. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| `my_chat_member` update | `bot_channel_memberships` row | `channel_service.upsert_membership` | ✓ WIRED | Registered at startup (`dp.include_router` in `main.py`); idempotent upsert on `(chat_id, added_by_user_id)`. |
| Mini App fetch | `GET /api/blogger/channels` | `X-Telegram-Init-Data` header → `get_current_blogger` → DB filter by authenticated user | ✓ WIRED | `frontend/app.js::apiFetch` attaches header on every call; endpoint filters by `auth.telegram_user_id`. |
| `POST onboarding-details` | `Blogger` row | `blogger_service.save_onboarding_details` | ✓ WIRED | Persists about/price with 500 default logic. |
| Channel preview | `bot.get_chat`/`get_file`/`download_file` → cached bytes → `/media/channel/<id>` | `fetch_and_cache_channel` | ✓ WIRED | Cache-once verified by test (Bot methods called exactly once across two requests). |
| `publish` | `ChannelLink` (unique) → `secrets.token_urlsafe` slug → `t.me/<bot>?startapp=<slug>` | `blogger_service.publish` | ✓ WIRED | Atomic claim + slug generation confirmed by tests + live curl (per SUMMARY, independently re-verified by unit test re-run). |
| Price change | `Blogger.price` column only | `change_price` | ✓ WIRED | Confirmed to leave `Subscription.price_paid` untouched by seeded-row test. |
| `can_accept_payments` | Server-side gate | `SettingsOut.payments_ready` | ✓ WIRED | Client never receives raw compliance fields' completeness logic, only the boolean. |

### Data-Flow Trace (Level 4)

| Artifact | Data Variable | Source | Produces Real Data | Status |
|----------|---------------|--------|---------------------|--------|
| Screen 1 channel list | `lastChannels` | `GET /api/blogger/channels` → real Postgres query filtered by authenticated user | Yes (DB query, not static) | ✓ FLOWING |
| Screen 3 preview card | `preview.title`/`photo_url` | `GET /api/blogger/channel-preview` → `fetch_and_cache_channel` → real Telegram Bot API call (mocked in tests, real in prod) → cached in Postgres | Yes | ✓ FLOWING |
| Screen 5 settings | `lastSettings` | `GET /api/blogger/settings` → `blogger_service.get_settings(blogger)` from live `Blogger` row | Yes | ✓ FLOWING |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full phase test suite passes against real Postgres (independently re-run, not trusting SUMMARY) | `.venv/bin/python -m pytest tests/ -v` | `18 passed in 0.27s` | ✓ PASS |
| Alembic migrations apply cleanly to local dev DB | `.venv/bin/python -m alembic current` | `b2d52a1939f0 (head)` | ✓ PASS |
| No debt markers (TBD/FIXME/XXX/TODO/HACK/PLACEHOLDER) in phase-modified files | `grep -rn -E "TBD|FIXME|XXX|TODO|HACK|PLACEHOLDER" app/ frontend/ tests/` | No matches | ✓ PASS |
| Publish CTA never disabled regardless of compliance field state (D-09) | Read `frontend/index.html` compliance-section + `app.js` publish handler | No `disabled` attribute on `#publish-button`; JS never gates on field validity | ✓ PASS |
| Requirements.txt pinned to exact CLAUDE.md stack, no [SUS] packages | Read `requirements.txt` | Matches CLAUDE.md table exactly | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| ONBD-01 | Plan 01 | Blogger picks channel from bot-admin list or adds bot manually, no BotFather | ✓ SATISFIED | Truths #1–3 |
| ONBD-02 | Plan 02 | Blogger enters about text | ✓ SATISFIED | Truth #4 |
| ONBD-03 | Plan 02 | Blogger sets price, default 500₽ | ✓ SATISFIED | Truth #4 |
| ONBD-04 | Plan 03 | Unique subscription page URL after publish | ✓ SATISFIED | Truths #7–9 |
| ONBD-05 | Plan 02 | Auto-populated channel name/photo | ✓ SATISFIED | Truths #5–6 |
| COMP-01 | Plan 03 (capture) + Plan 04 (gate) | One-time ИНН/self-employment check before payments accepted | ✓ SATISFIED | Truths #7, #13 |
| PRICE-01 | Plan 04 | Blogger changes price anytime | ✓ SATISFIED | Truth #10 |
| PRICE-02 | Plan 04 | Price change doesn't affect paid subscriptions | ✓ SATISFIED | Truth #11 |

**Orphaned requirements:** None. REQUIREMENTS.md's traceability table maps exactly these 8 IDs to Phase 1, and all 8 appear in at least one PLAN's `requirements:` frontmatter field.

### Anti-Patterns Found

None. Scanned all files listed in each plan's `key-files` (created/modified) for TBD/FIXME/XXX/TODO/HACK/PLACEHOLDER, empty-return stubs, and hardcoded-empty props. No blockers, no warnings.

### Human Verification Required — COMPLETE (2026-07-12)

Every plan (01–04) independently flagged the same category of gap in its own SUMMARY: the automated test suite and manual `curl` verification against a running `uvicorn` instance cover 100% of the backend contract, but the plans' own `<human-check>` blocks (visual/interactive confirmation inside a real Telegram client, requiring a real `BOT_TOKEN`, a live HTTPS tunnel, and a configured Mini App Menu Button) were never executed at the time this report was first generated. All four were subsequently run against a real Telegram client on 2026-07-12 (see `01-UAT.md`) — all 7 UAT tests pass (4 initially, 3 found real bugs — paste-clamp, about-row tap, and a startapp-link BotFather config-drift issue — all fixed and reconfirmed live). Details below.

### 1. Channel picker live behavior in real Telegram

**Test:** Open the Mini App inside a real Telegram client (via tunnel + configured Menu Button). Add the bot as admin to a test channel, reopen the Mini App, confirm the channel appears with a checkmark. Remove the bot as admin, reopen, confirm it disappears. Open with no admin channels, confirm the add-admin instructions show instead of an empty list.
**Expected:** Channel list updates live as bot admin status changes; empty state never shows a blank list.
**Why human:** Requires a real bot token, live tunnel, and manual Telegram client interaction unavailable in this environment.

### 2. About/price/preview screens in real Telegram

**Test:** Pick a channel, advance to the about screen, type past 300 chars and confirm the counter/limit blocks it. Advance to the price screen, confirm 500 ₽ default and a preview card with the real channel name/photo. Change the price and confirm the field updates.
**Expected:** Char limit visibly enforced; preview card shows real photo, not broken; price field responsive.
**Why human:** Requires visual confirmation inside a real Telegram client.

### 3. Publish + deep link real-world round trip

**Test:** Advance to Screen 3.5, leave all fields empty, tap "Опубликовать", confirm it still publishes. Redo with ИНН + checkbox + payment link filled. On Screen 4 confirm the link is a real `t.me/<bot>?startapp=<slug>`, tap copy, paste elsewhere, and open the pasted link to confirm it launches the Mini App.
**Expected:** Publish succeeds regardless of compliance fields; copied link is a genuine working deep link.
**Why human:** Requires a real bot token/Telegram client to confirm the deep link actually opens the Mini App.

### 4. Settings/compliance banner in real Telegram

**Test:** Open settings, confirm price/about/link rows show current values. If compliance is incomplete, confirm the "Приём оплат не подключён" banner shows and leads to the fields; complete them and confirm the banner disappears. Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price.
**Expected:** Banner appears/disappears in situ with compliance state; price edit persists with trust copy shown.
**Why human:** Requires visual/interactive confirmation inside a real Telegram client.

### Gaps Summary

No gaps found. All 13 derived observable truths (covering all 8 requirement IDs and all 5 ROADMAP success criteria) are backed by code that this verifier independently confirmed: the full 18-test suite was re-run against the real local Postgres instance (not trusted from SUMMARY.md) and passed cleanly, Alembic migrations apply cleanly to head, and no stub/placeholder/debt-marker patterns were found in any phase-modified file. The only open item across all four plans is the same category of manual, real-Telegram-client verification that none of the plans' own executors could perform in a non-interactive environment — this is expected, was flagged consistently and honestly in every SUMMARY, and does not indicate an unbuilt or hollow capability. It requires a real `BOT_TOKEN`/`BOT_USERNAME`, a live HTTPS tunnel, and a configured Mini App Menu Button (per Plan 01's `user_setup`) before the user can perform it.

---

_Verified: 2026-07-11T01:30:42Z_
_Verifier: Claude (gsd-verifier)_
