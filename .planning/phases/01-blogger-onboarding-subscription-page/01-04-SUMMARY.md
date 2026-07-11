---
phase: 01-blogger-onboarding-subscription-page
plan: 04
subsystem: api
tags: [fastapi, pydantic, sqlalchemy, alembic, telegram-mini-app, ownership-check, payment-gate, postgres]

# Dependency graph
requires:
  - phase: 01-blogger-onboarding-subscription-page (Plan 01)
    provides: initData-authenticated FastAPI dependency (get_current_blogger), Blogger model, service-layer conventions
  - phase: 01-blogger-onboarding-subscription-page (Plan 02)
    provides: Blogger.about/price, blogger_service module, onboarding-details persistence pattern
  - phase: 01-blogger-onboarding-subscription-page (Plan 03)
    provides: Blogger.inn/self_employed_attested/payment_link/slug, publish()/ChannelLink, deep-link generation, Screens 3.5 & 4
provides:
  - Subscription model reserving the price_paid snapshot column shape (Pattern 4) so PRICE-02 is a data-model property, not app-layer discipline
  - blogger_service.resolve_own_blogger() -- start_param/slug alone is never sufficient authorization (Pitfall 4); a mismatched owner is rejected, an unknown slug is rejected, no start_param falls back to the caller's own row
  - blogger_service.change_price(), update_compliance(), can_accept_payments(), get_settings() -- the server-side COMP-01/D-03 payment-acceptance gate Phase 2 must consult
  - GET /api/blogger/settings, PATCH /api/blogger/price, PATCH /api/blogger/compliance -- all ownership-checked before acting
  - Mini App Screen 5 (settings/cabinet) with the compliance banner, Screen 5a (price edit sub-screen), and a settings-compliance sub-screen reached from the banner
  - Bug fix: publish() no longer clobbers already-set compliance data with blank fields on a republish
affects: [phase-2, phase-3, phase-4]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Ownership resolution via validated start_param (slug): a blogger-only mutation/read looks up the target blogger by Blogger.slug == auth.start_param when start_param is present, then asserts blogger.telegram_user_id == auth.telegram_user_id (403 on mismatch, 404 on unknown slug); falls back to the caller's own row (get_or_create_blogger) when no start_param is present (e.g. opened via the bot's Menu Button) -- start_param/slug presence alone is never sufficient authorization (Pitfall 4)"
    - "Merge-safe compliance writes: publish() and update_compliance() only overwrite inn/payment_link when the incoming value is non-empty, and only ever raise self_employed_attested to True, never force it back to False on a blank resubmission -- prevents one write path from silently erasing data saved via another"
    - "Server-side boolean gate as the only client-facing signal: can_accept_payments(blogger) is a pure function of Blogger state, exposed to the client solely as SettingsOut.payments_ready -- the client never receives (or could derive its own answer from) the raw compliance fields' completeness logic"

key-files:
  created:
    - tests/test_settings_and_gate.py
    - alembic/versions/b2d52a1939f0_add_subscriptions_table.py
  modified:
    - app/db/models.py
    - app/api/schemas.py
    - app/services/blogger_service.py
    - app/api/blogger.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css
    - tests/test_publish.py

key-decisions:
  - "Settings/price-change/compliance-update routes resolve their target blogger via the same validated start_param mechanism already established for the public deep link (Blogger.slug), rather than adding a new blogger_id path/body parameter -- reuses AuthenticatedBlogger.start_param (already present since Plan 01) and gives a concrete, testable 403/404 ownership boundary instead of an inherent-only (never-actually-checked) one"
  - "can_accept_payments(blogger) gates strictly on ИНН + attestation (D-03's literal 'self-attestation step'), not on payment_link completeness -- UI-SPEC's settings-banner copy mentions payment link too, but the single payments_ready boolean follows the narrower, canonical COMP-01/D-03 definition; payment_link's own completeness is a Phase 2 payment-activation concern, not this phase's gate"
  - "Subscription is a deliberately minimal reserved table (id, blogger_id, price_paid, created_at) -- just enough to prove PRICE-02 is a snapshot-model property; Phase 2 owns the real payment/subscription-creation schema and will extend or replace it"
  - "Settings screen includes a link-row that copies the page_url via the Clipboard API (reusing Screen 4's established copy pattern) rather than leaving it a dead informational row -- legitimate lightweight functionality, not a stub"
  - "Screen 4 gains a 'Настройки' link so a freshly published blogger has an in-session path to the cabinet; no change to the initial app-load routing (still starts at Screen 1) since re-entry routing wasn't specified and is out of this plan's scope"

patterns-established:
  - "Pattern: any future blogger-only endpoint reachable via the blogger's own public slug link should resolve ownership the same way (resolve_own_blogger shape) rather than inventing a new blogger_id parameter"
  - "Pattern: any field written from more than one independent screen/endpoint should use merge-safe (only-overwrite-on-truthy) writes, not unconditional overwrites, to avoid one path silently erasing another's data"

requirements-completed: [PRICE-01, PRICE-02, COMP-01]

coverage:
  - id: D1
    description: "A blogger can change their subscription price at any time from the settings screen; the change updates only Blogger.price and a subsequent settings read reflects the new value"
    requirement: "PRICE-01"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_price_change_updates_and_settings_reflects_it"
        status: pass
      - kind: e2e
        ref: "manual curl against a running uvicorn instance (real dev Postgres, signed initData): PATCH /api/blogger/price -> 200 {price: 777}; GET /api/blogger/settings -> 200 reflects 777"
        status: pass
    human_judgment: false
  - id: D2
    description: "A price change never alters an already-created subscription/payment row -- enforced by the snapshot data model (price_paid captured at row-creation time), not by app-layer discipline"
    requirement: "PRICE-02"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_price_change_never_cascades_to_existing_subscription_row"
        status: pass
    human_judgment: false
  - id: D3
    description: "A blogger-only endpoint (price change, compliance update, settings read) rejects a request from any Telegram user who is not that blogger, and mutates nothing on rejection"
    requirement: "PRICE-01"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_non_owner_requests_are_rejected_and_mutate_nothing"
        status: pass
      - kind: e2e
        ref: "manual curl: a second Telegram user opening the owner's own slug link and calling settings/price/compliance all got 403; owner's row confirmed unchanged afterward"
        status: pass
    human_judgment: false
  - id: D4
    description: "Whether a blogger may accept payments is decided server-side by can_accept_payments(blogger) -- False until ИНН + self-employment attestation are both present, True once they are -- and exposed to the client only as a boolean, never as the authority itself"
    requirement: "COMP-01"
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_payment_gate_is_false_until_self_attestation_complete_then_true"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py#test_settings_payments_ready_reflects_compliance_gate"
        status: pass
      - kind: e2e
        ref: "manual curl: settings payments_ready flipped False -> True immediately after PATCH /api/blogger/compliance with a valid ИНН + attested=true"
        status: pass
    human_judgment: false
  - id: D5
    description: "Blogger can view settings (price/about/page-link rows), change price from the price-edit sub-screen with the PRICE-02 trust copy shown, and see the compliance banner when payment setup is incomplete (disappearing once complete)"
    verification:
      - kind: automated_ui
        ref: "grep -q 'api/blogger/settings' frontend/app.js && grep -q 'api/blogger/price' frontend/app.js && grep -q 'Приём оплат не подключён' frontend/index.html frontend/app.js && grep -q 'уже оплаченные подписки' frontend/index.html frontend/app.js (Task 3 verify command, UI_WIRED) + node --check frontend/app.js (JS_SYNTAX_OK)"
        status: pass
    human_judgment: true
    rationale: "Requires a real Telegram bot token and a live Telegram client to visually confirm: settings rows render current values, the compliance banner appears/disappears in situ as compliance state changes, and the price-edit sub-screen shows the trust copy and persists a new price -- none of which are available in this non-interactive execution environment. Flagged in the plan's own <human-check> block."

# Metrics
duration: 20min
completed: 2026-07-11
status: complete
---

# Phase 1 Plan 04: Settings, Price Change & Compliance Payment Gate Summary

**Settings/price-change/compliance routes resolve blogger ownership via the same validated slug (start_param) the public deep link already carries -- rejecting a non-owner with 403/404 rather than trusting slug presence alone -- backing an always-editable price screen (PRICE-01/02, snapshot-guaranteed via a reserved Subscription table) and a server-only can_accept_payments() gate (COMP-01/D-03) surfaced to the client as a single settings boolean.**

## Performance

- **Duration:** ~20 min
- **Started:** 2026-07-11T04:17:00+03:00 (Task 1 commit)
- **Completed:** 2026-07-11T04:37:00+03:00 (deviation fix commit)
- **Tasks:** 3/3 (+ 1 post-verification bug fix)
- **Files modified:** 10 (2 new: test file, migration; 8 modified)

## Accomplishments
- RED->GREEN TDD cycle: 5 failing tests (405 Method Not Allowed on the nonexistent routes) driven to passing against the real Postgres-backed FastAPI app
- `Subscription` model reserves the `price_paid` snapshot column shape (Pattern 4) with a real Alembic migration (`b2d52a1939f0`) applied cleanly on top of Plan 03's schema -- PRICE-02 is now provably a data-model property (seeded row's `price_paid` untouched by a later price change), not app-layer discipline
- `blogger_service.resolve_own_blogger()`: the settings/price/compliance routes resolve their target blogger via `Blogger.slug == start_param` (the same validated field the public subscription-page deep link already carries) and assert the authenticated Telegram user owns it -- a mismatched owner gets 403, an unknown slug gets 404, and a request with no start_param (Menu Button entry) falls back to the caller's own row
- `can_accept_payments(blogger)`: pure server-side function, True only once ИНН + self-employment attestation are both present -- the single source of truth exposed to the client solely via `SettingsOut.payments_ready`, ready for Phase 2's "Оплатить" activation to consult
- `GET /api/blogger/settings`, `PATCH /api/blogger/price`, `PATCH /api/blogger/compliance` -- all route through the same ownership resolution before acting
- Mini App Screen 5 (settings/cabinet: price/about/page-link rows, compliance banner), Screen 5a (price edit with the PRICE-02 trust copy verbatim), and a settings-compliance sub-screen reached from the banner, all wired to the new endpoints
- Live end-to-end verification against a running `uvicorn` instance (real Postgres dev DB, signed initData): price change persists and reflects in settings, a different Telegram user opening the owner's own slug link is rejected 403 on settings/price/compliance with the owner's data confirmed unchanged, and `payments_ready` flips False -> True immediately after a valid compliance PATCH
- That same live verification surfaced and fixed a real bug (see Deviations): `publish()` was unconditionally overwriting compliance fields, so a republish with blank fields silently erased data already saved via the new settings screen

## Task Commits

Each task was committed atomically:

1. **Task 1: Failing test for price change, ownership, no-cascade, and the payment gate** - `367bc59` (test)
2. **Task 2: Ownership-guarded settings/price-change routes + compliance gate function** - `37659e2` (feat)
3. **Task 3: Settings (Screen 5), Price edit (Screen 5a), compliance banner** - `7009fb8` (feat)
4. **Deviation fix (Rule 1, found during Task 3's live verification): republish no longer erases saved compliance data** - `3e404fe` (fix)

**Plan metadata:** (this SUMMARY commit, separate — see below)

## Files Created/Modified
- `app/db/models.py` - `Subscription` model (id, blogger_id FK, price_paid, created_at) -- minimal reserved shape for Pattern 4
- `app/api/schemas.py` - `PriceChangeIn`, `ComplianceUpdateIn`, `SettingsOut` (with `payments_ready`)
- `app/services/blogger_service.py` - `resolve_own_blogger()`, `change_price()`, `update_compliance()`, `can_accept_payments()`, `get_settings()`, `NoSuchBloggerError`/`NotBloggerOwnerError`; `publish()` fixed to merge-safe compliance writes
- `app/api/blogger.py` - `GET /settings`, `PATCH /price`, `PATCH /compliance`, shared `_resolve_owned_blogger` helper turning service exceptions into 403/404
- `alembic/versions/b2d52a1939f0_*.py` - adds the `subscriptions` table
- `frontend/index.html` - Screen 5 (settings list + compliance banner), Screen 5a (price edit + trust copy), settings-compliance sub-screen; Screen 4 gains a "Настройки" link
- `frontend/app.js` - settings load/render, price-edit save, compliance-edit save, page-link copy, extended screen-navigation state machine
- `frontend/styles.css` - `.compliance-banner`, `.list-row`, `.trust-copy`, `.secondary-link` per 01-UI-SPEC.md tokens
- `tests/test_settings_and_gate.py` - 5 tests (price change + settings read, no-cascade snapshot, non-owner rejection across 3 routes, payment-gate transitions, payments_ready API round-trip)
- `tests/test_publish.py` - added a regression test for the merge-safe compliance-write fix

## Decisions Made
- Resolved "how does a settings/price/compliance route know which blogger it's acting on" by reusing the blogger's own validated `start_param` (slug) -- already carried by `AuthenticatedBlogger` since Plan 01 -- rather than inventing a new `blogger_id` field to spoof. This gives Pitfall 4's warning ("start_param/slug alone is never sufficient authorization") a concrete, testable boundary: slug presence identifies *which* blogger, but only a matching `telegram_user_id` authorizes acting on them.
- `can_accept_payments()` gates strictly on ИНН + attestation (D-03's literal "self-attestation step"), not on `payment_link` completeness. UI-SPEC's banner copy also mentions the payment link, but the single `payments_ready` boolean follows the narrower, canonical COMP-01/D-03 definition test-driven in Task 1; payment-link completeness is left as a Phase 2 payment-activation concern.
- `Subscription` is deliberately minimal (four columns) -- just enough to prove PRICE-02 is a snapshot-model property. Phase 2 owns the real payment/subscription-creation schema and will extend or replace it.
- The settings screen's "Ссылка на страницу" row is wired to copy the URL via the Clipboard API (reusing Screen 4's established pattern) instead of being a dead informational row.
- Screen 4 gained a "Настройки" link as the in-session path to the cabinet; initial Mini App load still starts at Screen 1 (channel picker) regardless of prior publish state, since re-entry routing for an already-published blogger wasn't specified in this plan and is left for a future phase to decide deliberately rather than guessed at here.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] `publish()` silently erased compliance data saved via the new settings screen on a republish**
- **Found during:** Task 3's live end-to-end verification (manual curl against a running uvicorn instance) -- not caught by the existing test suite because no prior test exercised "compliance set via settings, then publish() called again."
- **Issue:** `publish()` unconditionally set `blogger.inn = inn or None`, `blogger.self_employed_attested = bool(attested)`, `blogger.payment_link = payment_link or None` on every call. Once Plan 04 added an independent way to set compliance data (`PATCH /api/blogger/compliance`), a later `publish()` call with blank fields (e.g. Screen 3.5's fields, which don't prefill from existing data) would silently wipe out already-saved compliance state -- including flipping `payments_ready` back to False.
- **Fix:** Changed `publish()` to only overwrite `inn`/`payment_link` when the incoming value is non-empty, and to only ever raise `self_employed_attested` to `True`, never force it back to `False` on a blank resubmission.
- **Files modified:** `app/services/blogger_service.py`, `tests/test_publish.py` (added `test_republish_with_blank_compliance_fields_preserves_previously_set_values`)
- **Verification:** New regression test passes; full suite (18 tests) green; manually re-verified against the live uvicorn instance that a republish with blank compliance fields now preserves previously-saved data while ownership rejection still functions correctly.
- **Committed in:** `3e404fe`

---

**Total deviations:** 1 auto-fixed (correctness bug, Rule 1). No architectural changes (Rule 4) and no user input required.
**Impact on plan:** The fix was necessary for PRICE-adjacent correctness once two independent write paths (Screen 3.5's publish and the new settings-compliance screen) touch the same fields -- without it, COMP-01/D-03's payment gate could be silently re-disabled by an unrelated re-onboarding action. No scope creep beyond what live verification of Task 3's own deliverables required.

## Issues Encountered
None beyond the deviation documented above. The local dev environment (Python 3.12 `.venv`, Docker Postgres `subscription_bot_pg`) from Plans 01-03 was reused as-is; no new setup was required.

## User Setup Required
None - no new external service configuration required beyond what Plan 01 already documented (real bot token, webhook, Mini App menu button).

## Manual Verification Still Needed (Task 3 human-check, coverage id D5)
Task 3's automated verification (`UI_WIRED`, `JS_SYNTAX_OK`) passed, and the full settings/price/compliance API contract was verified end-to-end against a running `uvicorn` instance with correctly-signed `initData` (price change persists, non-owner rejected 403 on all three routes with the owner's data confirmed unchanged, `payments_ready` flips correctly after a compliance PATCH, and the republish-preserves-compliance-data fix confirmed live). The plan's `<human-check>` step -- opening the Mini App inside a real Telegram client, visually confirming the settings rows/banner/price-edit trust copy render and behave correctly in situ -- requires a real bot token and Telegram client access not available in this non-interactive execution environment. Flagged `human_judgment: true` (coverage id D5) for the user to confirm once Plan 01's "User Setup Required" steps are complete.

## Known Stubs
None. Every new UI element (settings rows, compliance banner, price-edit field, settings-compliance fields) is wired to real backend data via the new endpoints, with no hardcoded/mocked values.

## Next Phase Readiness
- Phase 2 can consult `blogger_service.can_accept_payments(blogger)` directly (or the `SettingsOut.payments_ready` boolean it derives) as the single server-side source of truth before activating the subscriber-facing "Оплатить" flow (D-03) -- it must not re-derive its own compliance-completeness logic.
- Phase 2's real payment/subscription-creation code should extend or replace the minimal `Subscription` table (`id`, `blogger_id`, `price_paid`, `created_at`) reserved here, adding subscriber identity, status, and expiry; the `price_paid`-copied-at-creation-time invariant this plan tested must be preserved.
- `blogger_service.resolve_own_blogger()`'s ownership-resolution shape (validated slug -> owner check, self-scoped fallback) is the established pattern for any future blogger-only endpoint reachable via the blogger's own public link.
- Phase 1 is now feature-complete: onboarding (channel connect, about/price, payment-link + self-attestation capture, publish) and the settings/price-change/compliance-gate cabinet are both in place.
- Blocker for real-world use (not for continuing Phase 2 development): a real Telegram bot token and one-time BotFather Mini App configuration, per Plan 01's "User Setup Required" (unchanged, not re-verified this plan).

---
*Phase: 01-blogger-onboarding-subscription-page*
*Completed: 2026-07-11*

## Self-Check: PASSED

- All 11 files listed in "Files Created/Modified" verified present on disk.
- All 4 commit hashes (`367bc59`, `37659e2`, `7009fb8`, `3e404fe`) verified present in `git log`.
- `python -m pytest tests/ -q` re-run clean: 18/18 passed (12 Plans 01-03 + 5 new Plan 04 tests + 1 Plan 03 regression test added this plan).
- `alembic current` confirms migration `b2d52a1939f0` applied to the local dev DB.
