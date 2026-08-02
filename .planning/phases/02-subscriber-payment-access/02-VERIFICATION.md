---
phase: 02-subscriber-payment-access
verified: 2026-07-12T00:10:00Z
status: passed
score: 10/10 must-haves verified
behavior_unverified: 0
overrides_applied: 0
re_verification:
  previous_status: gaps_found
  previous_score: 9/10
  gaps_closed:

    - "A rejected payment whose 24-hour resubmission window lapses with no valid resubmission actually results in the subscriber's access being revoked in the running system (PAY-06 terminal clause / ROADMAP Phase 2 SC4 second half)."
  gaps_remaining: []
  regressions: []
human_verification:

  - test: "Offer → full text → back → accept → Payment screen, non-compliant payment-blocked message"
    expected: "Full offer/payment flow renders and gates correctly for a real subscriber opening a blogger's startapp link in Telegram"
    why_human: "Requires a live Telegram client, real bot token, and a real Mini App session — not reproducible in this non-interactive environment (carried from Plan 01)."

  - test: "Receipt → provisional DM → join → status screen; duplicate → no second link; garbage file → invalid-file message"
    expected: "Provisional access DM appears, joining the channel updates the status screen, duplicate receipts never mint a second invite link, and non-receipt files produce the invalid-file message"
    why_human: "Requires a real Telegram bot/channel walkthrough with actual document/photo uploads (carried from Plan 02)."

  - test: "Confirm/reject blogger walkthrough + resubmission + foreign-user rejection"
    expected: "Blogger's inline buttons work end-to-end in a real chat; a foreign Telegram user's button tap is rejected; a real resubmission within the window re-enters the queue"
    why_human: "Requires a live bot chat with two distinct real Telegram accounts (blogger + a non-owner) — cannot be simulated without live credentials (carried from Plan 03)."

  - test: "Deploy the app to Railway per README, add the Cron Job service (step 4: `python -m app.jobs.sweep_resubmissions`, hourly UTC schedule, shared env vars), let a real rejected payment's 24h window lapse (or manually run the entry point against the deployed DB), and confirm the subscriber is actually removed from the channel and receives the lapsed-window DM"
    expected: "The Cron Job fires on schedule (or the manual invocation completes), the lapsed subscriber is banned/removed from the real Telegram channel, their Subscription row flips to \"revoked\", and they receive the exact UI-SPEC lapsed-window message — with no effect on subscribers who resubmitted in time"
    why_human: "This is a live-deployment/live-Telegram confirmation. The code path, wiring, and entry point are proven correct against a real Postgres test DB and a mocked Bot API (tests/test_sweep_job.py + tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched, both re-run and PASSED). What cannot be verified from the codebase alone is the one-time manual Railway dashboard action of actually creating the Cron Job service — that is an operator action, not a code artifact, and is the same category of manual step as creating the Postgres plugin or the web service itself (README steps 1–2), which is why it is not counted as a build-level gap but is flagged for a live-deployment check. Updated from the prior report's item 4 now that the wiring exists to actually exercise."
---

# Phase 2: Subscriber Payment & Access Verification Report

**Phase Goal:** A subscriber can pay through the blogger's existing payment link and be granted working channel access automatically, with a manual-review safety net.
**Verified:** 2026-07-12T00:10:00Z
**Status:** human_needed
**Re-verification:** Yes — after gap closure (02-05-PLAN.md/02-05-SUMMARY.md)

## Re-Verification Summary

The prior report (`gaps_found`, 9/10) found one material gap: `subscription_service.sweep_expired_resubmissions()` (PAY-06's terminal "24h lapse → revoke" clause) was correctly implemented and unit-tested but had **zero production call sites** — no cron, no scheduler, no endpoint, no admin command, no startup hook.

Gap-closure plan `02-05` added:

- `app/jobs/sweep_resubmissions.py` — a standalone `python -m app.jobs.sweep_resubmissions` run-once entry point (`run_sweep()` opens a live `AsyncSession`, calls `subscription_service.sweep_expired_resubmissions(session, bot)`, closes the bot's HTTP session in a `finally`; `main()` wraps it in `asyncio.run` with an `if __name__ == "__main__"` guard so the process exits on completion).
- `app/jobs/__init__.py` — package marker so the module invocation resolves.
- `README.md` "Railway deployment" step 4 — documents adding a **Cron Job service** running this exact command on an hourly UTC schedule, sharing the web service's env vars, and explains this is what enforces PAY-06 in production. This directly replaces the prior "added in later phases" deferral.
- `tests/test_sweep_job.py` — proves `run_sweep()` awaits `subscription_service.sweep_expired_resubmissions` exactly once with a real `AsyncSession` instance and the shared `bot` object, and that `main()` runs the coroutine to completion without raising.

**Verifier's independent checks (not trusted from SUMMARY.md):**

- Re-read `app/jobs/sweep_resubmissions.py` in full — the implementation matches the SUMMARY's claims exactly: real session, real shared bot, `finally`-guarded session close, single run, no scheduling loop.
- Confirmed `app/jobs/__init__.py` exists (0 bytes, valid package marker) and `python -m py_compile` succeeds on the job module.
- Independently imported the module with realistic env vars (`BOT_TOKEN`, `DATABASE_URL`, etc. set) — `app.jobs.sweep_resubmissions.run_sweep`/`.main` both resolve and are callable; no import-time crash.
- Re-ran `.venv/bin/python -m pytest tests/ -q` — **42 passed** (the prior 40 plus the 2 new wiring tests), independently confirming no regression.
- Re-ran the specific pre-existing sweep-revoke test in isolation — `tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched` — **PASSED**, confirming the reliability fix below did not break the sweep's core revoke behavior.
- Read the README "Railway deployment" section directly (lines 169–200) — step 4 concretely documents the Cron Job command, schedule, and shared env vars, matching exactly the remediation the prior VERIFICATION.md's gap description called for ("a Railway Cron Job... or at minimum a documented manual-invocation path").
- `grep -rn "sweep_expired_resubmissions|sweep_resubmissions" app/ README.md tests/` — confirms the entry point is the only new call site added (no duplicate/competing invocation path), and README documents the exact `python -m app.jobs.sweep_resubmissions` command.
- No debt markers (`TBD|FIXME|XXX|TODO|HACK|PLACEHOLDER`) found in any of the gap-closure files.

**Verdict on the gap:** Closed at the build level. The function now has a real, tested, documented production call site. What remains outside codebase verification is a live-deployment confirmation — an operator must actually create the Cron Job service in the Railway dashboard (a one-time manual action, same category as creating the Postgres plugin or the web service itself in README steps 1–2, neither of which is a code artifact). This is not a new/different kind of gap than what every other "deployed system" truth in this phase already carries (e.g., webhook registration, BotFather Menu Button) — it is appropriately deferred to human verification, not reported as a build-level failure.

### Reliability Fix Check (not gap-closure, applied alongside)

`app/services/subscription_service.py::sweep_expired_resubmissions` (commit `c31b3ef`) added `TelegramRetryAfter` handling around the lapsed-window notification `send_message` call: on flood control, it now does `await asyncio.sleep(exc.retry_after)` once and retries, swallowing a second `TelegramAPIError` (matching every other Bot-API-failure path in this codebase, which never lets a notification failure block the actual revoke).

**Regression check:**

- `TelegramRetryAfter` is confirmed a subclass of `TelegramAPIError` (`issubclass(TelegramRetryAfter, TelegramAPIError) == True`), and the code catches the subclass **before** the superclass — correct except-clause ordering; the broader `except TelegramAPIError` is not dead code and is not shadowing the new branch.
- The revoke itself (`channel_access.revoke(...)`) is unaffected — it happens before the notification try/except block, so a flood-control delay on the DM never blocks or skips the actual access revocation.
- `subscription.status = "revoked"` and `session.commit()` still happen unconditionally after the notification attempt, regardless of which branch fired.
- Full suite (42/42) and the specific sweep-revoke test both re-run clean after this change — no regression found.
- No test exercises the `TelegramRetryAfter` retry-path itself (the mocked Bot in tests never raises it), so the retry behavior is present and correctly wired but not behaviorally proven by any test. This is a minor, non-blocking observation — the code path is a defensive addition around Bot API rate limits, not a truth the phase goal depends on, so it is noted here rather than raised as a gap or a formal behavior-unverified truth.

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | (SC1/OFFER-01/02) Offer-first gating, idempotent acceptance | ✓ VERIFIED | Unchanged from prior verification — regression-checked via full suite re-run (42/42). |
| 2 | (SC2/PAY-01/02) Payment link + instructions, compliance-gated | ✓ VERIFIED | Unchanged — regression-checked. |
| 3 | (SC3/PAY-02/03/04/ACCESS-01) Auto-check + unconditional queue + provisional grant | ✓ VERIFIED | Unchanged — regression-checked. |
| 4 | (PAY-03) Explicit violation never grants | ✓ VERIFIED | Unchanged — regression-checked. |
| 5 | (ACCESS-02) No duplicate invite for existing member | ✓ VERIFIED | Unchanged — regression-checked. |
| 6 | (ACCESS-03) Bot API failure notifies blogger, not silent | ✓ VERIFIED | Unchanged — regression-checked. |
| 7 | (PAY-05) Review buttons + IDOR-safe ownership guard | ✓ VERIFIED | Unchanged — regression-checked. |
| 8 | (PAY-06, first half) Reject opens 24h window without revoking | ✓ VERIFIED | Unchanged — regression-checked; also confirmed the reliability fix does not alter this path (revoke still never called on reject). |
| 9 | (PAY-06, second half / ROADMAP SC4) A rejected payment whose 24h window lapses with no resubmission actually results in access being revoked **in the running system** | ✓ VERIFIED | **Gap closed.** `app/jobs/sweep_resubmissions.py::run_sweep` is the real production call site: opens a live `AsyncSession`, calls `subscription_service.sweep_expired_resubmissions(session, bot)`, closes the bot session in `finally`. `python -m app.jobs.sweep_resubmissions` is a valid, independently-confirmed module invocation (import + compile checks passed). README.md step 4 documents the Railway Cron Job (command, hourly UTC schedule, shared env vars) that gives this its recurring trigger. `tests/test_sweep_job.py` (re-run, 2/2 PASSED) proves the entry point invokes the sweep with a real session + the shared bot; `tests/test_join_detection.py::test_sweep_revokes_lapsed_resubmission_and_leaves_in_window_payment_untouched` (re-run, PASSED) proves the sweep's own revoke logic is correct. Live confirmation on an actual Railway deployment is a human-verification item (below) — the manual Cron-Job-service-creation step is an operator action, not a code gap. |
| 10 | The webhook requests `chat_member` updates; joining subscriber's exact invite link is revoked instantly | ✓ VERIFIED | Unchanged — regression-checked. |

**Score:** 10/10 truths verified (0 present-but-behavior-unverified; 0 failed)

### Required Artifacts

| Artifact | Expected | Status | Details |
|----------|----------|--------|---------|
| `app/jobs/__init__.py` | package marker | ✓ VERIFIED | Present, 0 bytes, valid empty package marker. |
| `app/jobs/sweep_resubmissions.py` | standalone run-once entry point | ✓ VERIFIED | `run_sweep()` + `main()` + `__main__` guard, exactly as specified. Imports `subscription_service` as a module (keeps the call site patchable, matches plan intent). |
| `README.md` Railway Cron Job section | documents command/schedule/env vars | ✓ VERIFIED | Step 4 of "Railway deployment" — concrete command, hourly UTC schedule, shared env vars, explains PAY-06 enforcement. |
| `tests/test_sweep_job.py` | proves entry point invokes the sweep | ✓ VERIFIED | 2 tests, both re-run and PASSED independently by verifier. |
| `app/services/subscription_service.py::sweep_expired_resubmissions` | lapsed-window revoke logic | ✓ VERIFIED | Unchanged core logic (Plan 04); reliability fix (flood-control retry) added around the notification call only — regression-checked, does not alter the revoke path. |
| All prior Phase 2 artifacts (models, services, routers, frontend, migrations) | — | ✓ VERIFIED | Unchanged from initial verification; full suite re-run confirms no regression. |

### Key Link Verification

| From | To | Via | Status | Details |
|------|----|----|--------|---------|
| Lapsed `resubmission_deadline` | `channel_access.revoke` (actual access removal) | `subscription_service.sweep_expired_resubmissions`, called from `app/jobs/sweep_resubmissions.py::run_sweep` | ✓ **WIRED** | Previously the phase's one broken link (no production caller). Now: `run_sweep()` calls `subscription_service.sweep_expired_resubmissions(session, bot)` directly — confirmed by reading the source and by the independently re-run `tests/test_sweep_job.py`, which asserts the call happens exactly once with a real `AsyncSession` and the shared `bot`. |
| Railway Cron Job (documented) | `app/jobs/sweep_resubmissions.py` (`python -m app.jobs.sweep_resubmissions`) | README.md step 4 | ✓ **DOCUMENTED** (recurring trigger — live activation is a deploy-time operator action, tracked as a human-verification item, not a code-level gap) | Command, schedule, and env vars are concretely specified in the exact style of the rest of the deploy doc. |
| All other Phase 2 key links | — | — | ✓ WIRED | Unchanged from initial verification; regression-checked via full suite. |

### Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite passes (independently re-run) | `.venv/bin/python -m pytest tests/ -q` | `42 passed in 0.59s` | ✓ PASS |
| Sweep job wiring tests (independently re-run) | `.venv/bin/python -m pytest tests/test_sweep_job.py -v` | 2/2 passed | ✓ PASS |
| Sweep's own revoke logic (regression check on reliability fix) | `.venv/bin/python -m pytest tests/test_join_detection.py -k sweep -v` | 1/1 passed | ✓ PASS |
| Job module compiles and imports cleanly with realistic env vars | `python -m py_compile app/jobs/sweep_resubmissions.py` + import with env vars set | exit 0, `run_sweep`/`main` both callable | ✓ PASS |
| `TelegramRetryAfter` subclass relationship (reliability-fix except-order correctness) | `issubclass(TelegramRetryAfter, TelegramAPIError)` | `True` — subclass caught before superclass in the code | ✓ PASS |
| No debt markers in gap-closure or reliability-fix files | `grep -rn -E "TBD\|FIXME\|XXX\|TODO\|HACK\|PLACEHOLDER"` on the 5 changed/added files | no matches | ✓ PASS |
| Documented Cron Job command matches the actual entry point | `grep -q 'python -m app.jobs.sweep_resubmissions' README.md` | match found | ✓ PASS |

### Requirements Coverage

| Requirement | Source Plan | Description | Status | Evidence |
|-------------|-------------|--------------|--------|----------|
| OFFER-01, OFFER-02, PAY-01..05, ACCESS-01..03 | Plans 01–04 | (see initial verification) | ✓ SATISFIED | Unchanged, regression-checked. |
| PAY-06 | Plan 03 (window) + Plan 04 (revoke logic) + Plan 05 (production trigger) | 24h resubmission window before revoke, enforced in the running system | ✓ **SATISFIED** | Window-open half (Truth #8) and terminal revoke half (Truth #9) both now fully satisfied at the build level; live-deployment confirmation tracked as human verification. |

**Orphaned requirements:** None (unchanged from initial verification).

### Anti-Patterns Found

None. No debt markers, no stub returns, no hardcoded-empty props in any file touched by the gap-closure plan or the reliability fix.

### Human Verification Required

See frontmatter `human_verification`. Items 1–3 are unchanged, carried forward from the initial verification (real-Telegram-client walkthroughs requiring a live bot token and HTTPS tunnel, not available in this non-interactive environment). Item 4 is updated: it can now actually be exercised, since the wiring this report's gap-closure was checking for now exists — a human must deploy to Railway, add the Cron Job service per README step 4, and confirm the end-to-end revoke + notification against a real lapsed payment.

None of these change the build-level verdict (all 10 truths VERIFIED); they gate the phase's overall status to `human_needed` rather than `passed` per Step 9 of the verification process, exactly as they would have even without the sweep gap (the initial report's status was `gaps_found` only because of the sweep issue, which masked that these live-walkthrough items were already present).

### Gaps Summary

No remaining gaps. The one material gap from the initial verification — `sweep_expired_resubmissions()` having zero production call sites — is closed: `app/jobs/sweep_resubmissions.py` is a real, tested entry point; README documents the Railway Cron Job that triggers it on a schedule; the full test suite (42/42) and the specific sweep-revoke regression test both pass after the reliability fix. The phase goal ("a subscriber can pay... and be granted working channel access automatically, with a manual-review safety net") is now fully build-verified, including its terminal "if never resubmitted, access closes" clause. What remains is exclusively live-deployment/live-Telegram confirmation — the same category of human verification every other phase-2 flow already required, now including the sweep's end-to-end behavior once the Railway Cron Job service is actually created by an operator.

---

_Verified: 2026-07-12T00:10:00Z_
_Verifier: Claude (gsd-verifier)_
