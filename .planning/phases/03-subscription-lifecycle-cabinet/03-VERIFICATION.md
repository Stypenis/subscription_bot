---
phase: 03-subscription-lifecycle-cabinet
verified: 2026-07-13T00:00:00Z
status: passed
score: 16/16 must-haves verified
behavior_unverified: 0
overrides_applied: 0
human_verification:
  - test: "Open the Mini App via the bot Menu Button as a subscriber who is not a blogger and has a subscription; confirm the cross-blogger 'Мои подписки' list renders with correct badges/expiry, and as a user with no subscription/no channel confirm the 'Пока нет подписок' empty state; as the blogger confirm the blogger flow still wins."
    expected: "Correct screen per identity per D-05 routing rules."
    why_human: "Requires the real Telegram Mini App runtime and a live bot/Telegram user session; deferred to end-of-phase UAT per human_verify_mode: end-of-phase (03-01-PLAN.md human-check)."
  - test: "On a throwaway test bot with a real subscription: open cabinet, tap a subscription, toggle auto-renew off/on, tap 'Отменить подписку' and confirm the native tg.showPopup destructive dialog, and in expiring/grace/revoked states tap 'Продлить'/'Оформить заново'."
    expected: "Toggle flips optimistically with correct badge changes; showPopup shows the two destructive/cancel buttons; renew CTA opens the existing payment/receipt screen."
    why_human: "Requires real Telegram WebApp showPopup rendering and visual/interaction correctness inside the Mini App; deferred to end-of-phase UAT (03-02-PLAN.md human-check)."
  - test: "On a test bot, force a subscription's expires_at near/past and run `python -m app.jobs.sweep_renewals`; confirm the reminder / renewal-request / grace-start / grace-lapsed DMs arrive with correct wording and access is revoked only after grace lapses."
    expected: "Correct DM wording per state; channel access revoked only after the 24h grace window with no valid renewal."
    why_human: "Requires observing real Telegram DM delivery and channel-membership state over a forced-expiry timeline on a live test bot/channel; deferred to end-of-phase UAT (03-03-PLAN.md human-check)."
---

# Phase 3: Subscription Lifecycle & Cabinet Verification Report

**Phase Goal:** A subscriber can see and control their subscription at any time, and the system keeps active subscriptions honest — reminding, re-billing, and revoking automatically as the period turns over.
**Verified:** 2026-07-13
**Status:** passed
**Re-verification:** No — initial verification (a prior verifier attempt was spawned but the session ended before it returned; no VERIFICATION.md existed on disk).

## Note on ROADMAP `Mode: mvp`

ROADMAP.md tags Phase 3 `Mode: mvp`, but the phase goal text is prose ("A subscriber can see and control...") rather than the strict `As a [role], I want to [capability], so that [outcome].` user-story format (`gsd_run query user-story.validate` returns `valid: false` for it). Per the MVP-mode guard, strict MVP-mode verification (User Flow Coverage table keyed to a validated user-story goal) was not applied to avoid a low-quality report against a non-conforming goal string. Standard goal-backward verification was used instead, which is a superset check (it covers user-observable flows plus artifacts/wiring/tests) and does not reduce scope.

## Goal Achievement

### Observable Truths (ROADMAP Success Criteria)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Subscriber sees a subscription screen (plan, status, expiry, auto-renew toggle) or, with none, a dedicated empty-state screen | ✓ VERIFIED | `GET /api/subscriber/subscription/{blogger_slug}` (`app/api/subscriber.py:188-210`) + Screen B (`frontend/app.js` `renderSubscriptionDetail`/`SUBSCRIPTION_STATE_VARIANTS`); CAB-05 empty state `#cabinet-empty-section` (`frontend/index.html:300-302`). D-05 (locked context decision) explains the empty state has no "path to subscribe" button because there is no in-app blogger catalog to link to — subscriptions are only reached via a blogger's shared link; copy explains this instead of a CTA. Documented deviation from the literal ROADMAP wording, made explicitly during context-gathering, not an oversight. |
| 2 | 3-day-before reminder, wording differs by auto-renew | ✓ VERIFIED | `sweep_three_day_reminders()` (`app/services/subscription_service.py:315-364`), `tests/test_renewals.py` — passes with the full suite |
| 3 | Day-before auto request (auto-renew ON) + manual renew from cabinet at current price | ✓ VERIFIED | `sweep_renewal_requests()` uses `blogger.price` (current price, PRICE-02) (`subscription_service.py:367-417`); CAB-02 "Продлить" CTA reuses `enterSubscriberFlow()`/Phase 2 payment flow (`frontend/app.js`) |
| 4 | Cancel with confirmation (access continues, auto-renew off), re-enable before expiry | ✓ VERIFIED | `POST .../cancel` → `cancel_subscription()` (auto_renew=False only, no status change) + `tg.showPopup` destructive confirm (`frontend/app.js:1417-1443`); `PATCH .../auto-renew` re-enables (`tests/test_cabinet_detail.py`) |
| 5 | Failed renewal enters grace period (narrowed to fixed 24h per D-02) with notification, then revoke | ✓ VERIFIED | `sweep_expiry_to_grace()` / `sweep_renewal_grace()` (`subscription_service.py:420-545`), `RENEWAL_GRACE_WINDOW = timedelta(hours=24)`; grace start never revokes (D-03); lapse revokes + notifies. Both post-review-fix bugs (grace_deadline anchoring, pending_review acceptance) verified fixed in current code (see Review Findings below). |

**Score:** 5/5 ROADMAP success criteria verified.

### Observable Truths (PLAN must_haves, merged)

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | Cross-blogger cabinet list (CAB-01/D-04) — subscriber sees every subscription across every blogger | ✓ VERIFIED | `get_cabinet_subscriptions()` filters `Subscription.subscriber_id` alone, no `blogger_id` filter (`subscription_service.py:708-749`); `tests/test_cabinet.py` |
| 2 | CAB-05 empty state, no crash, no channel picker | ✓ VERIFIED | `#cabinet-empty-section` exact copy; `resolveNonBloggerEntry()` routes here when caller has zero subscriptions and isn't a blogger |
| 3 | Blogger flow wins (D-05 routing priority) | ✓ VERIFIED | `initApp()`/`resolveNonBloggerEntry()` checks blogger settings, then bot-admin channels, before falling to cabinet/empty (`frontend/app.js:1524-1570`) |
| 4 | Cabinet endpoint IDOR-safe — identity from initData only, no client-supplied id | ✓ VERIFIED | `GET /api/subscriber/cabinet` takes no id param; resolves subscriber via `auth.telegram_user_id` (`app/api/subscriber.py:143-171`); `tests/test_cabinet.py` IDOR test |
| 5 | New Subscriptions stamped with `expires_at`/`auto_renew` at provisional-grant time | ✓ VERIFIED | `receipt_service.py` provisional-grant path (imports `SUBSCRIPTION_PERIOD`); model `server_default='true'` for `auto_renew`; migration `991716356d41` |
| 6 | Detail screen shows resolved status/expiry/toggle, server-derived state | ✓ VERIFIED | `get_subscription_detail()`/`_resolve_cabinet_state()` (`subscription_service.py:571-688`); `tests/test_cabinet_detail.py` 5 state-resolution cases |
| 7 | Auto-renew OFF toggle — no dialog, optimistic + revert-on-failure | ✓ VERIFIED | `frontend/app.js` toggle handler (optimistic flip, PATCH, revert + `tg.showAlert` on failure) |
| 8 | Explicit cancel via `tg.showPopup` destructive confirm, turns auto-renew off | ✓ VERIFIED | `frontend/app.js:1417-1443`; `cancel_subscription()` sets `auto_renew=False` only |
| 9 | Re-enable auto-renew any time before expiry | ✓ VERIFIED | `PATCH .../auto-renew` is a pure field flip, no state guard preventing re-enable (`set_auto_renew()`) |
| 10 | "Продлить" CTA opens existing Phase 2 payment/receipt flow, blogger's current price | ✓ VERIFIED | CTA dispatch calls `enterSubscriberFlow(bloggerSlug)` reusing PAY-01 flow |
| 11 | Every detail read/mutation ownership-scoped, 404 + no mutation on non-owned | ✓ VERIFIED | `get_owned_subscription()` raises `NoSubscriptionError`→404 before any mutation (`subscription_service.py:630-648`, routes at `app/api/subscriber.py:188-265`); `tests/test_cabinet_detail.py` IDOR test |
| 12 | Daily sweep sends 3-day reminder, wording by auto-renew, at most once per cycle | ✓ VERIFIED | `sweep_three_day_reminders()` `reminder_sent_at IS NULL` guard; `tests/test_renewals.py` |
| 13 | Day before expiry, auto-renew-ON sweep sends renewal payment request, never silently charges | ✓ VERIFIED | `sweep_renewal_requests()` only sends (no Payment/charge created), `auto_renew=False` never auto-requested |
| 14 | Expiry with no completed renewal → fixed 24h grace, access continues | ✓ VERIFIED | `sweep_expiry_to_grace()` sets `status="grace"`, never calls `channel_access.revoke` (D-03) |
| 15 | Grace lapse with no valid renewal receipt → revoke + notify | ✓ VERIFIED | `sweep_renewal_grace()` mirrors `sweep_expired_resubmissions` structure; accepts `pending_review` OR `confirmed` as "in flight" (CR-01 fix verified present in current code) |
| 16 | Renewal receipt confirmed in expiring/grace window extends `expires_at`, clears grace, resets guards | ✓ VERIFIED | `confirm_payment()` renewal-extension branch (`subscription_service.py:118-176`); guarded against already-`revoked` subscriptions (WR-02 fix verified present) |

**Score:** 16/16 must-haves verified (merged ROADMAP + PLAN frontmatter truths, deduplicated).

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/db/models.py::Subscription` | +`expires_at`, `auto_renew`, `grace_deadline`, `reminder_sent_at`, `renewal_requested_at` | ✓ VERIFIED | Columns present (lines ~124-140), migration `991716356d41` adds all five, applies cleanly (autogenerate, reviewed) |
| `app/services/subscription_service.py` | `SUBSCRIPTION_PERIOD`, `get_cabinet_subscriptions()`, `get_subscription_detail()`, `set_auto_renew()`, `cancel_subscription()`, 4 sweep fns, notification-copy constants | ✓ VERIFIED | All present, 749 lines, substantive logic (not stubs), reused by tests |
| `app/services/receipt_service.py` | provisional-grant stamps `expires_at`/`auto_renew` on new rows only | ✓ VERIFIED | Confirmed via SUMMARY + `tests/test_cabinet.py` Test D passing |
| `app/api/subscriber.py` | `GET /cabinet`, `GET/PATCH/POST /subscription/{slug}[...]` | ✓ VERIFIED | All 4 routes present, ownership-gated, wired to service layer |
| `app/api/schemas.py` | `CabinetSubscriptionOut`, `CabinetOut`, `SubscriptionDetailOut`, `AutoRenewIn` | ✓ VERIFIED | All 4 classes present (lines 153-197) |
| `app/jobs/sweep_renewals.py` | combined daily Cron entry point running 4 sweeps | ✓ VERIFIED | `run_sweep()` invokes all 4 in lifecycle order, `main()` exits cleanly; wiring test passes |
| `frontend/index.html`/`app.js`/`styles.css` | Screen A (cabinet list), CAB-05 empty state, Screen B (detail), toggle, badges | ✓ VERIFIED | `#cabinet-section`, `#cabinet-empty-section`, `#subscription-section`, `.toggle`/`.toggle__knob`, `.status-badge--neutral`/`--destructive` all present and wired into `hideAllSections()`/`showScreen()` |
| `tests/test_cabinet.py`, `test_cabinet_detail.py`, `test_renewals.py`, `test_sweep_renewals_job.py` | Behavior tests for all of the above | ✓ VERIFIED | 74/74 full suite passes; the 4 phase-specific files contribute 20 passing tests |

### Key Link Verification

| From | To | Via | Status | Details |
|------|-----|-----|--------|---------|
| `GET /api/subscriber/cabinet` | `get_cabinet_subscriptions()` | resolves `Subscriber` from `auth.telegram_user_id` only, no id param | ✓ WIRED | `app/api/subscriber.py:143-171` |
| `frontend/app.js initApp()` | `resolveNonBloggerEntry()` → `loadCabinet()`/empty | blogger-settings check first, then bot-admin channels, then cabinet | ✓ WIRED | Lines ~1524-1570; D-05 priority order preserved |
| `PATCH .../auto-renew`, `POST .../cancel` | `get_owned_subscription()` → mutation fn | ownership resolved+verified before mutation, `NoSubscriptionError`→404 | ✓ WIRED | `app/api/subscriber.py:216-265` |
| `frontend "Продлить"/"Оформить заново" CTA` | `enterSubscriberFlow(bloggerSlug)` | reuses existing Phase 2 payment/receipt screen | ✓ WIRED | `frontend/app.js` CTA dispatch |
| `app/jobs/sweep_renewals.py::run_sweep()` | 4 `subscription_service` sweep fns | single session, shared bot, sequential lifecycle order | ✓ WIRED | `tests/test_sweep_renewals_job.py` asserts each awaited once |
| `sweep_renewal_grace()` | `sweep_expired_resubmissions()` structure | query lapsed → re-check no later valid Payment (`pending_review`/`confirmed`) → revoke+notify → commit | ✓ WIRED | Verified CR-01 fix present in current code (line ~512: `Payment.status.in_(("pending_review", "confirmed"))`) |
| `confirm_payment()` renewal branch | grace/expiring detection | `subscription.status == "grace" or expires_at - now <= EXPIRING_WINDOW`, guarded by `status != "revoked"` | ✓ WIRED | Verified WR-02 fix present (line 159: `and subscription.status != "revoked"`) |
| `sweep_expiry_to_grace()` | `grace_deadline` anchoring | `subscription.expires_at + RENEWAL_GRACE_WINDOW` (not `now +`) | ✓ WIRED | Verified WR-01 fix present (line 462) |

### Behavioral Spot-Checks / Test Execution

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite green | `.venv/bin/python -m pytest tests/ -q` | `74 passed in 1.02s` | ✓ PASS |
| Phase-3-specific tests | `pytest tests/test_cabinet.py tests/test_cabinet_detail.py tests/test_renewals.py tests/test_sweep_renewals_job.py -q` | `20 passed in 0.46s` | ✓ PASS |
| Migration file valid, mirrors model | manual read of `alembic/versions/991716356d41_*.py` | 5 columns match `Subscription` model exactly, clean autogenerate, explicit column names | ✓ PASS |
| No debt markers in phase files | `grep -n -E "TBD\|FIXME\|XXX\|TODO\|HACK\|PLACEHOLDER"` across all phase-modified files | no matches | ✓ PASS |

Note: `alembic current` against my shell's default `DATABASE_URL` shows `ebd9f3cf2bd8` (one revision behind head `991716356d41`) rather than head — this reflects that the test suite uses `Base.metadata.create_all` (not Alembic) against a separate test database, and the plan's migration was applied to that test DB during execution (per 03-01-SUMMARY.md), not to whatever DB my current shell env happens to point at. This is an environment/deployment-sequencing detail, not a code defect — the migration file itself is correct and the columns work end-to-end via the passing test suite.

### Review Findings Cross-Check (03-REVIEW.md → 03-REVIEW-FIX.md)

All 3 in-scope (critical + warning) findings were verified fixed in the CURRENT code, not just claimed in the fix report:

| ID | Finding | Fix claimed | Verified in code |
|----|---------|-------------|-------------------|
| CR-01 | `sweep_renewal_grace` only accepted `confirmed` Payment as proof of in-flight renewal, contradicting its own "mirrors sweep_expired_resubmissions exactly" docstring | Widen filter to `("pending_review", "confirmed")` | ✓ Confirmed at `subscription_service.py:512` |
| WR-01 | `sweep_expiry_to_grace` anchored `grace_deadline` to sweep-run time (`now`) instead of `expires_at`, breaking the missed-cron-day "catch up in one pass" claim | Anchor to `subscription.expires_at + RENEWAL_GRACE_WINDOW` | ✓ Confirmed at `subscription_service.py:462` |
| WR-02 | `confirm_payment`'s renewal-extension could reactivate an already-`revoked` Subscription (status flipped to `"active"`) without regranting real channel access | Guard: skip extension/status-flip when `subscription.status == "revoked"` | ✓ Confirmed at `subscription_service.py:159` (`and subscription.status != "revoked"`) |

The 3 Info-tier findings (IN-01 misleading cancel-failure alert copy, IN-02 client-timezone off-by-one-day display, IN-03 stale README intro) were explicitly out of `fix_scope: critical_warning` and were not fixed — confirmed still present in code (`frontend/app.js` still uses the auto-renew alert copy for cancel failures; `formatCabinetExpiryDate` still uses local-timezone getters; README intro still says "Phase 1 Plan 01"). These are cosmetic/informational, not goal-blocking — they do not affect any observable truth above and are appropriately left for a future info-tier pass.

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|------------|-------------|--------|----------|
| RENEW-01 | 03-03 | 3-day reminder, wording by auto-renew | ✓ SATISFIED | `sweep_three_day_reminders()` + test |
| RENEW-02 | 03-03 | Daily check, day-before renewal payment/receipt request | ✓ SATISFIED | `sweep_renewal_requests()` + test |
| RENEW-03 | 03-03 | Grace period (24-48h, narrowed to 24h per D-02) + notify + revoke | ✓ SATISFIED | `sweep_expiry_to_grace()`/`sweep_renewal_grace()` + tests, review-fix verified |
| CAB-01 | 03-01, 03-02 | "Моя подписка" screen — plan, status, expiry, auto-renew toggle | ✓ SATISFIED | cabinet list + detail screen |
| CAB-02 | 03-02 | "Продлить" button, current price, same receipt flow | ✓ SATISFIED | CTA reuses `enterSubscriberFlow` |
| CAB-03 | 03-02 | "Отменить" with confirmation, auto-renew off, access continues | ✓ SATISFIED | `tg.showPopup` + `cancel_subscription()` |
| CAB-04 | 03-02 | Re-enable auto-renew before expiry | ✓ SATISFIED | `PATCH .../auto-renew` |
| CAB-05 | 03-01 | No active subscription — dedicated screen, path to sign-up | ✓ SATISFIED (with documented D-05 scope note) | `#cabinet-empty-section`; no CTA button per locked D-05 decision (no in-app blogger catalog to link) |

No orphaned requirement IDs found — all 8 phase requirement IDs (RENEW-01..03, CAB-01..05) appear in at least one plan's `requirements:` frontmatter field, and REQUIREMENTS.md's phase-mapping table lists exactly these 8 for Phase 3.

(Note: REQUIREMENTS.md's requirement checklist and phase-mapping table both still show `[ ]`/"Pending" for these 8 IDs — this is a documentation-sync artifact of REQUIREMENTS.md not yet being updated after Phase 3 execution, not evidence the requirements are unmet; ROADMAP.md's own Phase 3 row already shows "Complete".)

### Anti-Patterns Found

None blocking. No `TBD`/`FIXME`/`XXX`/`TODO`/`HACK`/`PLACEHOLDER` markers found in any phase-modified file. No empty-return stubs, no hardcoded-empty data flowing to render paths, no console.log-only implementations. The 3 Info-tier review findings (IN-01/02/03) are minor and explicitly deferred, not stubs.

### Human Verification Required

3 items, all deferred to end-of-phase UAT per this project's `human_verify_mode: end-of-phase` configuration (not blockers — the underlying code is present, wired, and covered by passing automated tests; these are visual/interaction/live-Telegram checks that cannot be run by this verifier):

1. **Mini App entry-routing walkthrough** (03-01-PLAN.md human-check)
   **Test:** Open the Mini App via the bot Menu Button as a subscriber with a subscription (not a blogger); as a user with no subscription/no channel; as a blogger.
   **Expected:** Correct screen per D-05 routing (cabinet list / empty state / blogger flow respectively).
   **Why human:** Requires the real Telegram Mini App runtime and live Telegram user sessions.

2. **Detail screen toggle/cancel/renew walkthrough** (03-02-PLAN.md human-check)
   **Test:** On a test bot, tap a subscription, toggle auto-renew off/on, tap "Отменить подписку" and confirm the native `tg.showPopup` destructive dialog, tap "Продлить"/"Оформить заново" in expiring/grace/revoked states.
   **Expected:** Correct badge/body per state, native popup renders with the right two buttons, renew CTA opens the payment screen.
   **Why human:** Requires real Telegram WebApp `showPopup` rendering and visual verification.

3. **End-to-end renewal sweep walkthrough** (03-03-PLAN.md human-check)
   **Test:** Force a subscription's `expires_at` near/past on a test bot and run `python -m app.jobs.sweep_renewals`; observe DM delivery and channel-membership state.
   **Expected:** Correct DM wording per stage; access revoked only after the 24h grace window lapses with no valid renewal.
   **Why human:** Requires observing real Telegram DM delivery and channel-membership changes over a forced-expiry timeline.

### Gaps Summary

No gaps found. All 5 ROADMAP success criteria and all 16 merged must-have truths from the 3 plans are verified present, substantive, and wired in the current codebase — not merely claimed in SUMMARY.md. All 3 critical/warning code-review findings (CR-01, WR-01, WR-02) were independently re-confirmed fixed by reading the current source (not trusting 03-REVIEW-FIX.md's claims alone). The full test suite (74 tests) passes, including the 20 tests specific to this phase's 4 new files. The only outstanding items are 3 human-check walkthroughs explicitly deferred to end-of-phase UAT by this project's own configuration — expected, not a verification failure.

---

_Verified: 2026-07-13_
_Verifier: Claude (gsd-verifier)_
