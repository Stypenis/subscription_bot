---
phase: 01-blogger-onboarding-subscription-page
plan: 03
subsystem: api
tags: [fastapi, pydantic, sqlalchemy, alembic, secrets, telegram-mini-app, deep-link, postgres]

# Dependency graph
requires:
  - phase: 01-blogger-onboarding-subscription-page (Plan 01)
    provides: initData-authenticated FastAPI dependency (get_current_blogger), Blogger/BotChannelMembership models, channel picker Mini App screen
  - phase: 01-blogger-onboarding-subscription-page (Plan 02)
    provides: Blogger.about/price/channel_chat_id/channel_title/channel_photo, blogger_service module, Screens 2 (about) and 3 (price + preview)
provides:
  - ChannelLink model — UNIQUE chat_id, created only at publish() time (one-channel-to-one-blogger enforcement, Pitfall 2)
  - Blogger gains inn, self_employed_attested, payment_link, slug (unique) — compliance/payment capture for the Plan 04 enforcement gate
  - blogger_service.publish() — atomic channel-link claim, secrets.token_urlsafe(9) slug generation/reuse, verbatim compliance/payment storage
  - blogger_service.validate_inn() — format-only (10/12 digit) soft check, never blocking
  - POST /api/blogger/publish (PublishIn/PublishOut), 409 on ChannelAlreadyClaimedError
  - Mini App Screens 3.5 (payment link + self-attestation, always shown, non-blocking) and 4 (published confirmation with real t.me deep link)
affects: [01-04, phase-2, phase-3, phase-4]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Channel-claim uniqueness enforced via a dedicated ChannelLink table (UNIQUE chat_id), created only at publish() — never on the raw BotChannelMembership tracking table or the preview-time Blogger.channel_chat_id column, so previewing a channel never pre-claims it"
    - "Postgres on_conflict_do_nothing + re-read-and-compare-owner is the atomic claim pattern: race-safe under concurrent publish attempts without a select-then-insert TOCTOU window"
    - "Idempotent republish: slug is generated once (secrets.token_urlsafe(9)) and reused on every subsequent publish call for the same blogger — never regenerated, so a shared link never silently breaks"
    - "Format-only, non-blocking soft validation (ИНН 10/12-digit check) applied at the service layer, never as a Pydantic request validator — keeps D-09's 'publish never blocks' guarantee enforceable by construction, not by convention"

key-files:
  created:
    - tests/test_publish.py
    - alembic/versions/527f94d44430_add_publish_fields_and_channel_links_.py
  modified:
    - app/db/models.py
    - app/api/schemas.py
    - app/services/blogger_service.py
    - app/api/blogger.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "Channel-claim uniqueness lives on a new ChannelLink table (chat_id UNIQUE, blogger_id FK), not on Blogger.channel_chat_id — Plan 02's channel_chat_id column tracks 'currently selected/previewing' state and must NOT gain a uniqueness constraint, or a second blogger merely previewing an already-linked channel on Screen 3 would incorrectly 409 before ever attempting to publish"
  - "self_employed_attested modeled as a nullable Boolean (None = never attested, distinct from an explicit False) per the plan's literal 'bool/timestamp, nullable' instruction — supports a future Plan 04 tri-state compliance-banner check without a later migration"
  - "app/main.py required no changes — publish is registered on the existing blogger_router (already mounted in Plan 01) and D-08 rules out any new static HTML fallback route, so the plan's files_modified listing of app/main.py turned out to be a no-op in practice"
  - "ИНН/payment-link validation lives entirely in blogger_service (validate_inn, verbatim storage), never as a Pydantic field validator on PublishIn — a schema-level constraint would 422 malformed input and violate D-02/D-09's 'publish never blocks' guarantee"

patterns-established:
  - "Pattern: any future 'claim a shared resource uniquely' step (not just channels) should use the same on_conflict_do_nothing-then-verify-owner shape rather than a naive select-then-insert, which has a TOCTOU race under concurrent requests"

requirements-completed: [ONBD-04, COMP-01]

coverage:
  - id: D1
    description: "Publishing with empty ИНН, unchecked checkbox, and empty payment link still succeeds and returns a t.me/<bot_username>?startapp=<slug> deep link (D-02/D-09 — publishing is never blocked by compliance status)"
    requirement: "ONBD-04"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_publish_with_empty_compliance_fields_succeeds_and_returns_deep_link"
        status: pass
      - kind: e2e
        ref: "manual curl against a running uvicorn instance (real dev Postgres, signed initData): empty compliance fields -> 200 {page_url: https://t.me/local_dev_bot?startapp=<slug>}"
        status: pass
    human_judgment: false
  - id: D2
    description: "Slug is generated via secrets.token_urlsafe (url-safe alphabet, unguessable length) and republishing the same blogger/channel returns the same slug/page_url rather than minting a new one"
    requirement: "ONBD-04"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_slug_is_token_urlsafe_shaped_and_stable_across_republish"
        status: pass
      - kind: e2e
        ref: "manual curl: two sequential publish calls for the same blogger/chat_id returned an identical page_url/slug"
        status: pass
    human_judgment: false
  - id: D3
    description: "A second blogger attempting to claim an already-linked channel is rejected with a clear error; the DB-level UNIQUE constraint (not just an app-level check) makes a concurrent second claim fail atomically (Pitfall 2)"
    requirement: "ONBD-04"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_second_blogger_claiming_same_channel_is_rejected"
        status: pass
      - kind: e2e
        ref: "manual curl: second Telegram user publishing the same chat_id already claimed by the first got 409 with the exact UI-SPEC 'уже подключён' copy"
        status: pass
    human_judgment: false
  - id: D4
    description: "A non-empty payment link is stored verbatim with no format validation (D-07); a present-but-malformed ИНН is flagged only by a zero-external-dependency format check (10/12 digits) and never blocks publish (D-01/D-09)"
    requirement: "COMP-01"
    verification:
      - kind: unit
        ref: "tests/test_publish.py#test_payment_link_stored_verbatim_and_inn_format_checked_without_external_call"
        status: pass
    human_judgment: false
  - id: D5
    description: "Screen 3.5 (payment link + self-attestation) is always shown with no skip action; all three fields are optional and never disable the always-enabled 'Опубликовать' CTA; Screen 4 renders the real t.me deep link (not the prototype's placeholder vanity format) and copies it via 'Скопировать ссылку'"
    verification:
      - kind: automated_ui
        ref: "grep -q 'publish' frontend/app.js && grep -q 'startapp=' frontend/app.js frontend/index.html && grep -q 'Опубликовать' frontend/index.html frontend/app.js (Task 3 verify command, UI_WIRED) + node --check frontend/app.js (JS_SYNTAX_OK)"
        status: pass
    human_judgment: true
    rationale: "Requires a real Telegram bot token and a live Telegram client to visually confirm: leaving all Screen 3.5 fields empty and tapping Опубликовать still publishes, the ИНН inline error appears on blur without disabling the CTA, and the copied Screen 4 link opens the Mini App when pasted elsewhere — none of which are available in this non-interactive execution environment. Flagged in the plan's own <human-check> block."

# Metrics
duration: 4min
completed: 2026-07-11
status: complete
---

# Phase 1 Plan 03: Publish, Channel Linking & Compliance Capture Summary

**Publish endpoint links a channel via an atomic, race-safe UNIQUE-constraint claim (ChannelLink table), mints a `secrets.token_urlsafe(9)`-based `t.me/<bot>?startapp=<slug>` deep link that's stable across republishes, and captures ИНН/self-attestation/payment-link without ever blocking on them — backing the always-shown, non-blocking Screen 3.5 and the real-deep-link Screen 4.**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-07-11T04:08:16+03:00 (Task 1 commit)
- **Completed:** 2026-07-11T04:11:55+03:00 (Task 3 commit)
- **Tasks:** 3/3
- **Files modified:** 9 (2 new: test file, migration; 7 modified)

## Accomplishments
- RED->GREEN TDD cycle: four failing tests (404 on the nonexistent publish route) driven to passing against the real Postgres-backed FastAPI app
- `ChannelLink` model with a UNIQUE `chat_id` constraint, created only at `publish()` time — deliberately separate from Plan 02's `Blogger.channel_chat_id` (preview-time selection) and Plan 01's `BotChannelMembership` (raw event tracking), so previewing a channel never pre-claims it (Pitfall 2)
- `blogger_service.publish()`: atomic `on_conflict_do_nothing` + re-read-and-compare-owner claim (race-safe, no select-then-insert TOCTOU window), `secrets.token_urlsafe(9)` slug generated once and reused on every subsequent publish for the same blogger, compliance/payment fields stored verbatim
- `blogger_service.validate_inn()`: zero-external-dependency format-only check (10/12 digits), applied as a soft inline warning only — never as a Pydantic request validator, keeping D-09's "publish never blocks" guarantee structural rather than conventional
- `POST /api/blogger/publish` returns 409 with the exact UI-SPEC "уже подключён" copy when a second blogger tries to claim an already-linked channel; ownership is inherent via `get_current_blogger` (no separate blogger-id request field to spoof, T-03-02)
- Alembic migration `527f94d44430` reviewed (explicit constraint names substituted for autogenerate's `None` placeholders), applied cleanly to the local dev Postgres instance on top of Plan 02's schema
- Mini App Screen 3.5 (ИНН field with inline non-blocking format check, self-employment checkbox, payment-link field — all optional, single always-enabled "Опубликовать" CTA) and Screen 4 (success hero using the `#34C759` color + checkmark focal point, real `t.me/<bot_username>?startapp=<slug>` link row, "Скопировать ссылку" via the Clipboard API with a `tg.showAlert` fallback)
- Live end-to-end verification against a running `uvicorn` instance (real Postgres dev DB, signed initData): empty-fields publish returns 200 with a real deep link, republishing the same blogger/channel returns the identical slug, and a second Telegram user claiming the same channel gets 409 with the exact expected error copy

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for publish, channel-linking uniqueness, and slug/deep-link** - `65dc428` (test)
2. **Task 2: Publish endpoint, channel linking (unique), slug/deep-link, compliance capture** - `5e410d1` (feat)
3. **Task 3: Payment link + self-attestation (Screen 3.5) and Published confirmation (Screen 4)** - `e569d56` (feat)

**Plan metadata:** (this SUMMARY commit, separate — see below)

## Files Created/Modified
- `app/db/models.py` - `ChannelLink` model (UNIQUE `chat_id`, FK to `bloggers.id`); `Blogger` gains `inn`, `self_employed_attested`, `payment_link`, `slug` (unique)
- `app/api/schemas.py` - `PublishIn` (chat_id required; inn/attested/payment_link optional, no format constraints), `PublishOut` (page_url, slug)
- `app/services/blogger_service.py` - `ChannelAlreadyClaimedError`, `validate_inn()`, `_link_channel()` (atomic claim), `publish()` (link + slug + compliance capture)
- `app/api/blogger.py` - `POST /api/blogger/publish`, imports `PublishIn`/`PublishOut`
- `alembic/versions/527f94d44430_*.py` - adds `channel_links` table + four `Blogger` columns (explicit constraint names, not autogenerate's `None` placeholders)
- `frontend/index.html` - Screen 3.5 (ИНН/checkbox/payment-link fields, "Опубликовать" CTA), Screen 4 (success hero, link row, "Скопировать ссылку" CTA)
- `frontend/app.js` - screen-navigation extended to compliance/published states, ИНН blur-check (non-blocking), publish wiring, clipboard copy
- `frontend/styles.css` - `.field-label`, `.text-input`, `.checkbox-row`, `.success-hero`, `.link-row` per 01-UI-SPEC.md tokens
- `tests/test_publish.py` - four tests (non-blocking publish, slug shape/stability, claim uniqueness, verbatim storage + format check)

**No change:** `app/main.py` — publish is registered on the already-mounted `blogger_router`; D-08 rules out any new static HTML route, so nothing in this file needed to change despite being listed in the plan's `files_modified`.

## Decisions Made
- Put channel-claim uniqueness on a new `ChannelLink` table rather than adding a UNIQUE constraint to `Blogger.channel_chat_id`, because the latter is written during Screen 3 preview (Plan 02) — constraining it there would incorrectly 409 a second blogger merely *previewing* an already-linked channel, before either of them has published.
- Modeled `self_employed_attested` as a nullable Boolean (not a non-null default-False) per the plan's literal instruction, preserving a "never attested" vs. "explicitly unchecked" distinction that Plan 04's compliance gate can use later.
- Kept all ИНН/payment-link validation at the service layer (soft, non-blocking) rather than as Pydantic schema validators — a 422 from a malformed compliance field would violate D-02/D-09 by construction, not just by oversight.
- Named the Alembic-autogenerated unique constraint explicitly (`uq_bloggers_slug`) instead of leaving autogenerate's `None` placeholder, matching the existing named-constraint convention (`uq_bloggers_telegram_user_id`) and avoiding an unnamed-constraint downgrade failure.

## Deviations from Plan

None - plan executed exactly as written. The one nominal "deviation" (no changes needed in `app/main.py`) is documented above as a no-op, not a fix.

## Issues Encountered
None. The local dev environment (Python 3.12 `.venv`, Docker Postgres `subscription_bot_pg`) from Plans 01-02 was reused as-is; no new setup was required.

## User Setup Required
None - no new external service configuration required beyond what Plan 01 already documented (real bot token, webhook, Mini App menu button).

## Manual Verification Still Needed (Task 3 human-check, coverage id D5)
Task 3's automated verification (`UI_WIRED`, `JS_SYNTAX_OK`) passed, and the full publish API contract was verified end-to-end against a running `uvicorn` instance with correctly-signed `initData` headers (200 on empty fields, stable slug on republish, 409 with the exact copy on a conflicting claim). The plan's `<human-check>` step — advancing to Screen 3.5 inside a real Telegram client, leaving fields empty and confirming publish still succeeds, then redoing with all fields filled, and finally confirming the Screen 4 link is a real working `t.me/<bot>?startapp=<slug>` that launches the Mini App when copied/pasted elsewhere — requires a real bot token and Telegram client access not available in this non-interactive execution environment. Flagged `human_judgment: true` (coverage id D5) for the user to confirm once Plan 01's "User Setup Required" steps are complete.

## Known Stubs
None. Screen 3.5 and Screen 4 are both wired to the real `/api/blogger/publish` endpoint with no hardcoded/mocked values; the published link rendered on Screen 4 is always the backend's real `page_url`.

## Next Phase Readiness
- Plan 04 can build directly on `Blogger.inn`/`self_employed_attested`/`payment_link` (the compliance data this plan captures but never enforces) to implement the actual payment-acceptance gate (D-03) and the settings-screen compliance banner described in 01-UI-SPEC.md.
- `ChannelLink` is now the authoritative one-channel-to-one-blogger link table; any future feature needing "which blogger owns this channel" should query it directly rather than re-deriving from `BotChannelMembership` or `Blogger.channel_chat_id`.
- The atomic `on_conflict_do_nothing` + re-read-and-compare-owner claim pattern established in `_link_channel()` is reusable for any future "claim a shared resource uniquely" requirement.
- Blocker for real-world use (not for continuing Plan 04 development): a real Telegram bot token and one-time BotFather Mini App configuration, per Plan 01's "User Setup Required" (unchanged, not re-verified this plan).

---
*Phase: 01-blogger-onboarding-subscription-page*
*Completed: 2026-07-11*

## Self-Check: PASSED

- All 9 files listed in "Files Created/Modified" verified present on disk.
- All 3 task commit hashes (`65dc428`, `5e410d1`, `e569d56`) verified present in `git log`.
- `python -m pytest tests/ -q` re-run clean: 12/12 passed (4 Plan 01 + 4 Plan 02 + 4 Plan 03).
- `alembic current` confirms migration `527f94d44430` applied to the local dev DB.
