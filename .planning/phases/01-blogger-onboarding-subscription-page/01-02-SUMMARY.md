---
phase: 01-blogger-onboarding-subscription-page
plan: 02
subsystem: api
tags: [fastapi, pydantic, sqlalchemy, alembic, aiogram, telegram-mini-app, photo-proxying, postgres]

# Dependency graph
requires:
  - phase: 01-blogger-onboarding-subscription-page (Plan 01)
    provides: initData-authenticated FastAPI dependency (get_current_blogger), Blogger/BotChannelMembership models, channel picker Mini App screen, aiogram Bot instance
provides:
  - Blogger.about + Blogger.price (ONBD-02/03), defaulting to 500 the first time price is set
  - Server-side channel name/photo caching (fetch-once) proxied through an app-controlled /media/channel/<chat_id> path — the bot token never reaches the client (ONBD-05, Pitfall 3)
  - POST /api/blogger/onboarding-details, GET /api/blogger/channel-preview, GET /media/channel/{chat_id}
  - Mini App Screens 2 (about) and 3 (price + live preview), with Screen 1 now actually selectable/navigable (was display-only in Plan 01)
affects: [01-03, 01-04, phase-2, phase-3]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Photo bytes fetched server-side (get_chat + get_file + download_file) and cached on the Blogger row (bytea + content-type columns), served from an app-controlled /media path — never construct/return a raw api.telegram.org/file/bot<TOKEN>/... URL"
    - "Media endpoints requiring initData auth are fetched via JS `fetch()` + Blob + object URL, not a bare <img src>, since <img> cannot attach a custom auth header"
    - "Partial-update onboarding-details endpoint: about/price both optional in the request; price defaults to 500 only the first time it's ever set for that blogger, never overwriting an already-chosen price on a later about-only save"

key-files:
  created:
    - app/api/schemas.py
    - app/services/blogger_service.py
    - alembic/versions/64e89ac14fea_add_onboarding_details_fields_to_blogger.py
    - tests/test_onboarding_details.py
  modified:
    - app/db/models.py
    - app/api/blogger.py
    - app/main.py
    - tests/conftest.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "Channel photo/title cache lives on the Blogger row itself (channel_chat_id, channel_title, channel_photo bytea, channel_photo_content_type), not a separate Channel table — matches the plan's explicit instruction not to add a unique channel-link constraint yet (that's Plan 03's job)"
  - "price stored as Integer (whole rubles), not Numeric/Decimal — matches the prototype's whole-ruble price display and avoids Decimal JSON-serialization friction; no fractional-ruble requirement surfaced anywhere in RESEARCH/UI-SPEC"
  - "/media/channel/{chat_id} is authenticated (get_current_blogger) per the plan's explicit instruction ('All routes depend on get_current_blogger'), which means the frontend cannot use a bare <img src> — it fetches the photo via authenticated fetch() + Blob + object URL instead"
  - "Screen 1's channel rows, previously display-only in Plan 01, now need to be selectable with a 'Продолжить' CTA to make Screen 2/3 reachable at all — added as in-scope navigation wiring per Task 3's explicit 'Navigation flows Screen 1 -> 2 -> 3' instruction, not scope creep on Plan 01"

patterns-established:
  - "Pattern: any endpoint serving Telegram-derived binary content must cache bytes in Postgres and serve from an app-controlled route; frontend must fetch it with the auth header and construct an object URL, never point <img src> directly at a backend-auth-gated or Telegram-hosted URL"

requirements-completed: [ONBD-02, ONBD-03, ONBD-05]

coverage:
  - id: D1
    description: "Blogger enters about text (<=300 chars) and a price; price defaults to 500 when left unset"
    requirement: "ONBD-03"
    verification:
      - kind: unit
        ref: "tests/test_onboarding_details.py#test_price_defaults_to_500_when_unset"
        status: pass
      - kind: unit
        ref: "tests/test_onboarding_details.py#test_about_over_limit_and_non_positive_price_are_rejected"
        status: pass
      - kind: e2e
        ref: "manual curl against a running uvicorn instance: signed initData -> POST /api/blogger/onboarding-details {about only} -> 200 {price: 500}; about>300 -> 422"
        status: pass
    human_judgment: false
  - id: D2
    description: "Channel-preview endpoint returns the channel's real title and an app-controlled photo URL; the raw Telegram file-download URL (bot-token-bearing) never appears in any response"
    requirement: "ONBD-05"
    verification:
      - kind: unit
        ref: "tests/test_onboarding_details.py#test_channel_preview_returns_title_and_token_safe_photo_url"
        status: pass
      - kind: unit
        ref: "tests/test_onboarding_details.py#test_channel_preview_fetches_and_caches_photo_only_once"
        status: pass
    human_judgment: false
  - id: D3
    description: "Blogger can enter about text (capped at 300, counter enforced) and a price (default 500 shown) in the Mini App, and sees a live preview card with the real channel name and photo loaded via the proxied /media path"
    verification:
      - kind: automated_ui
        ref: "grep -q 'onboarding-details' frontend/app.js && grep -q 'channel-preview' frontend/app.js && grep -Eq '500' frontend/app.js frontend/index.html (Task 3 verify command, UI_WIRED)"
        status: pass
    human_judgment: true
    rationale: "Requires a real Telegram bot token and a live Telegram client to visually confirm the 300-char counter blocks further typing, the preview card renders the real channel photo (not a broken image), and the price field updates as typed — none of which are available in this non-interactive execution environment. Flagged in the plan's own <human-check> block."
  - id: D4
    description: "Every onboarding-details/channel-preview/media route is authenticated via get_current_blogger; a blogger can only read/write their own record"
    requirement: "T-02-03"
    verification:
      - kind: unit
        ref: "tests/test_channel_discovery.py (existing 401/ownership coverage) + tests/test_onboarding_details.py (all four tests require a validly-signed initData header to reach 200/422; the media route was manually curl-verified to require it too)"
        status: pass
    human_judgment: false

# Metrics
duration: 8min
completed: 2026-07-11
status: complete
---

# Phase 1 Plan 02: About + Price + Channel Preview Summary

**Server-side channel name/photo proxying (getChat + getFile + download_file, cached once in Postgres bytea, served from /media/channel/<chat_id>) backing a token-safe live preview card, plus about/price persistence defaulting to 500₽ — wired into Screens 2 and 3 of the Mini App.**

## Performance

- **Duration:** ~8 min
- **Started:** 2026-07-11T03:56:48+03:00 (Task 1 commit)
- **Completed:** 2026-07-11T04:01:40+03:00 (Task 3 commit)
- **Tasks:** 3/3
- **Files modified:** 11 (4 new: schemas.py, blogger_service.py, migration, test file; 7 modified)

## Accomplishments
- RED->GREEN TDD cycle: four failing tests (405/404 — routes didn't exist) driven to passing against the real Postgres-backed FastAPI app, including a mocked-Bot cache-once assertion (`get_chat`/`get_file`/`download_file` called exactly once across two preview requests)
- `POST /api/blogger/onboarding-details` persists about (<=300 chars, server-validated) and price, applying the 500₽ default the first time price is ever set for a blogger — never clobbering an already-chosen price
- `GET /api/blogger/channel-preview` + `GET /media/channel/{chat_id}` fetch and cache the channel's real title/photo server-side and serve the photo from an app-controlled path; verified (unit test + manual response-body grep) that no `api.telegram.org/file/bot<TOKEN>/...` string ever reaches the client (Pitfall 3, T-02-01)
- Alembic migration `64e89ac14fea` reviewed and applied cleanly to the local dev Postgres instance on top of Plan 01's schema
- Mini App Screen 1 upgraded from display-only to selectable (channel rows now tappable, "Продолжить" CTA gates on selection) so Screens 2 (about) and 3 (price + live preview) are actually reachable; preview photo loaded via authenticated `fetch()` + Blob + object URL since `<img src>` cannot carry the `X-Telegram-Init-Data` header
- Live end-to-end verification against a running `uvicorn` instance (real Postgres dev DB, signed initData): about-only save returns `price: 500`, over-limit `about` returns 422, unset media returns 404 — confirms the unit-test coverage matches real runtime behavior

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for about/price persistence + channel preview** - `55d6dc3` (test)
2. **Task 2: Onboarding-details persistence, schemas, and channel photo caching** - `e836561` (feat)
3. **Task 3: About (Screen 2) and Price + live preview (Screen 3) UI** - `bfb32b5` (feat)

**Plan metadata:** (this SUMMARY commit, separate — see below)

## Files Created/Modified
- `app/db/models.py` - Blogger gains `about`, `price`, `channel_chat_id`, `channel_title`, `channel_photo` (bytea), `channel_photo_content_type`
- `app/api/schemas.py` - `OnboardingDetailsIn`/`OnboardingDetailsOut`, `ChannelPreviewOut` (Pydantic v2)
- `app/services/blogger_service.py` - `get_or_create_blogger`, `save_onboarding_details` (500 default applied once), `fetch_and_cache_channel` (fetch-once, token-safe)
- `app/api/blogger.py` - `GET /channel-preview`, `POST /onboarding-details`, `GET /media/channel/{chat_id}` (new `media_router`); `list_channels` refactored onto the shared `get_or_create_blogger` helper
- `app/main.py` - registers `media_router`
- `alembic/versions/64e89ac14fea_*.py` - adds the six new Blogger columns
- `frontend/index.html` - Screen 2 (about textarea + counter), Screen 3 (price field + preview card); Screen 1 gains a "Продолжить" CTA
- `frontend/app.js` - screen-navigation state machine, channel selection, about/price API wiring, authenticated photo fetch-to-blob
- `frontend/styles.css` - `.cta-button`, `.card-white`, about/price/preview-card styles per 01-UI-SPEC.md tokens
- `tests/test_onboarding_details.py` - four tests (price default, validation, token-safe preview, cache-once)
- `tests/conftest.py` - schema fixture now drops+recreates tables per session (see Deviations)

## Decisions Made
- Cached channel title/photo directly on `Blogger` rather than a separate `Channel` table, per the plan's explicit "do not add a unique channel-link constraint yet" instruction — keeps this plan's schema change minimal and defers the link-step schema decision to Plan 03.
- `price` is an `Integer` (whole rubles), not `Numeric`/`Decimal` — matches the prototype's "500 ₽" whole-number display and sidesteps Decimal JSON-serialization quirks; nothing in RESEARCH.md or the UI-SPEC calls for fractional rubles.
- Kept `/media/channel/{chat_id}` behind `get_current_blogger` (per the plan's literal "All routes depend on get_current_blogger"), which forced the frontend to fetch the photo via `fetch()` + Blob + `URL.createObjectURL` instead of a plain `<img src>` — documented as a pattern for any future Telegram-derived-media route.
- Extended Screen 1 with real channel selection + a "Продолжить" CTA (previously just a static list) since Task 3 explicitly required "Navigation flows Screen 1 -> 2 -> 3" and Plan 01 never built a way to actually pick a channel and move forward.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Test database schema fixture didn't pick up new columns**
- **Found during:** Task 2 (running the new tests against the extended `Blogger` model)
- **Issue:** `tests/conftest.py`'s session-scoped `_prepare_schema` fixture only ran `Base.metadata.create_all`, which is a no-op for tables that already exist from a prior test session — so the `subbot_test` database still had the old (Plan 01) `bloggers` table shape and every query against the new columns failed with `UndefinedColumnError: column bloggers.about does not exist`.
- **Fix:** Added `Base.metadata.drop_all` before `create_all` in the same fixture. Safe because `subbot_test` is explicitly documented (module docstring) as a disposable, per-test-session database, never shared with dev/prod.
- **Files modified:** tests/conftest.py (not in the plan's original `files_modified` list for this task, but required to make the TDD cycle work)
- **Verification:** `python -m pytest tests/ -q` — all 8 tests (Plan 01 + Plan 02) pass.
- **Committed in:** `e836561` (Task 2 commit)

---

**Total deviations:** 1 auto-fixed (blocking/test-infra). No architectural changes (Rule 4) and no user input required.
**Impact on plan:** Necessary to make the TDD RED->GREEN cycle actually exercise the new schema; no scope creep beyond what Task 2 already required.

## Issues Encountered
- The already-running local dev environment's `.env` `BOT_TOKEN` did not match the test suite's fake signing token (expected — `.env` holds either a real or placeholder production-shaped token, not the pytest fixture's literal value). For the live curl verification, the `uvicorn` process was started with the same `BOT_TOKEN`/`DATABASE_URL` env vars the test suite uses (pointing at `subbot_dev`, not `subbot_test`), so a properly HMAC-signed `initData` string could be constructed for the manual check. No `.env` file was read or modified.

## User Setup Required
None - no new external service configuration required beyond what Plan 01 already documented (real bot token, webhook, Mini App menu button). This plan only added backend/DB/frontend code on top of the already-established local dev stack.

## Manual Verification Still Needed (Task 3 human-check, coverage id D3)
Task 3's automated verification (`UI_WIRED`) passed, and the full about/price/preview API contract was verified end-to-end against a running `uvicorn` instance with a correctly-signed `initData` header (200/422/404 as expected). The plan's `<human-check>` step — opening the Mini App inside a real Telegram client, typing past the 300-char about limit to confirm the counter blocks it, and visually confirming the price screen shows 500 ₽ by default with a preview card showing the real channel name and photo — requires a real bot token and Telegram client access not available in this non-interactive execution environment. Flagged `human_judgment: true` (coverage id D3) for the user to confirm once Plan 01's "User Setup Required" steps are complete.

## Known Stubs
None. Every new UI element (about textarea, price field, preview card) is wired to real backend data with no hardcoded/mocked values. Screen 3's "Далее" CTA intentionally ends the flow at "Сохранено ✓" rather than faking a Screen 3.5/publish transition — those screens don't exist until Plan 03, and building a dead-end placeholder screen for them would have been a misleading stub.

## Next Phase Readiness
- Plan 03 can build directly on `Blogger.about`/`price`/`channel_chat_id`/`channel_title`/`channel_photo` and the `blogger_service` module without renegotiating architecture — the plan's own note that "Screen 3.5 field spec is Plan 03" and "the unique channel-link constraint lands in Plan 03" are both still open, exactly as scoped.
- `app/api/blogger.py`'s route/auth/response shape (Pydantic schemas, `get_current_blogger` on every route) is now an established in-repo analog for Plan 03's payment-link/compliance endpoints, per 01-PATTERNS.md's note that "Phase 2 onward should treat Phase 1's completed files as the real in-repo analogs."
- Blocker for real-world use (not for continuing Plan 03 development): a real Telegram bot token and one-time BotFather Mini App configuration, per Plan 01's "User Setup Required" (unchanged, not re-verified this plan).

---
*Phase: 01-blogger-onboarding-subscription-page*
*Completed: 2026-07-11*

## Self-Check: PASSED

- All 11 files listed in "Files Created/Modified" verified present on disk.
- All 3 task commit hashes (`55d6dc3`, `e836561`, `bfb32b5`) verified present in `git log`.
- `python -m pytest tests/ -q` re-run clean: 8/8 passed (4 Plan 01 + 4 Plan 02).
- `alembic current` confirms migration `64e89ac14fea` applied to the local dev DB.
