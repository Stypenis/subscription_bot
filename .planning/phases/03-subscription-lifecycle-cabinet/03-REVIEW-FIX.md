---
phase: 03
fixed_at: 2026-07-12T22:09:57Z
review_path: .planning/phases/03-subscription-lifecycle-cabinet/03-REVIEW.md
iteration: 1
findings_in_scope: 3
fixed: 3
skipped: 0
status: all_fixed
---

# Phase 3: Code Review Fix Report

**Fixed at:** 2026-07-12T22:09:57Z
**Source review:** .planning/phases/03-subscription-lifecycle-cabinet/03-REVIEW.md
**Iteration:** 1

**Summary:**
- Findings in scope: 3 (Critical + Warning; the 3 Info findings were out of
  `fix_scope: critical_warning` and were not attempted)
- Fixed: 3
- Skipped: 0

## Fixed Issues

### CR-01: sweep_renewal_grace only accepted `confirmed` payments as proof of an in-flight renewal

**Files modified:** `app/services/subscription_service.py`
**Commit:** `86a8e4d`
**Applied fix:** Changed `sweep_renewal_grace`'s later-payment status filter
from `Payment.status == "confirmed"` to
`Payment.status.in_(("pending_review", "confirmed"))`, matching the sibling
`sweep_expired_resubmissions` sweep's already-established pattern (which the
function's own docstring claims to mirror "exactly"). A subscriber who sends
a renewal receipt within the 24h grace window is now protected from an
automatic revoke even if the blogger hasn't reviewed it yet. Updated the
function's docstring to document the rationale. Verified against the
existing `tests/test_renewals.py::test_sweep_renewal_grace_revokes_lapsed_and_leaves_in_window_untouched`
test (still passes) — no new test needed since the existing test doesn't
exercise a `pending_review` payment in the window; the fix is a pure filter
widening with no behavior change for the cases that test does cover.

### WR-01: sweep_expiry_to_grace anchored grace_deadline to the sweep run time instead of the subscription's actual expiry

**Files modified:** `app/services/subscription_service.py`, `tests/test_renewals.py`
**Commit:** `40d423e`
**Applied fix:** Changed `grace_deadline` computation in
`sweep_expiry_to_grace` from `now + RENEWAL_GRACE_WINDOW` to
`subscription.expires_at + RENEWAL_GRACE_WINDOW` (the query already
guarantees `expires_at` is not None). This makes the 24h grace policy a hard
cap from the real expiry instant: a subscription that expired several days
ago (missed-cron gap) now gets a `grace_deadline` that is already in the
past the instant it is set, so the immediately-following
`sweep_renewal_grace` call in the same `run_sweep()` pass
(`app/jobs/sweep_renewals.py`) revokes it right away instead of granting a
fresh full 24h window starting from whenever the delayed cron finally ran.
This also makes `sweep_renewals.py`'s existing module docstring claim
("...still handled correctly in one pass") actually true — no docstring
edit was needed there, only in `sweep_expiry_to_grace` itself, which now
explains the anchoring rationale.

Updated `tests/test_renewals.py::test_sweep_expiry_to_grace_starts_grace_without_revoking`
(Test C), which previously asserted `grace_deadline == now + RENEWAL_GRACE_WINDOW`
— the old (buggy) expectation. The assertion now compares against
`expires_at + RENEWAL_GRACE_WINDOW` instead, matching the fixed behavior.

### WR-02: confirm_payment's renewal-extension branch could restore "active" status on an already-revoked subscription without regranting channel access

**Files modified:** `app/services/subscription_service.py`, `tests/test_renewals.py`
**Commit:** `19d05bd`
**Applied fix:** Chose the smaller, safer option explicitly offered by the
finding — blocking the auto-extension path for already-revoked
subscriptions — rather than plumbing `bot`/`channel_access.grant` into
`confirm_payment`. `confirm_payment` currently has no `bot` parameter, and
adding one to call `channel_access.grant` would require threading `Bot`
through every caller and 6+ existing test call sites
(`app/bot/handlers.py`, `tests/test_invite_link.py`,
`tests/test_renewals.py`, `tests/test_review_queue.py`) for a code path this
codebase's own comments describe as an edge case (a Payment reviewed days
after the grace sweep already revoked access) — a much larger blast radius
than a single added guard condition, and inconsistent with this file's
existing pattern of `confirm_payment`/`reject_payment` never touching
`channel_access` themselves (per the module docstring, that's deliberately
Plan 04/receipt_service's job).

Changed the guard from `if subscription is not None:` to
`if subscription is not None and subscription.status != "revoked":` so the
renewal-extension/status-flip block is skipped entirely when the linked
Subscription is already `"revoked"` — the Subscription row (status,
expires_at, grace_deadline) is left exactly as it was. The Payment itself
still flips to `"confirmed"` (the blogger's review outcome is still
recorded), but real access can now only be restored through the normal
receipt-intake path (`receipt_service.submit_receipt`, which does call
`channel_access.grant`), eliminating the DB/reality divergence the finding
described. Documented this decision in the function's docstring.

Added a new Case 4 to
`tests/test_renewals.py::test_confirm_payment_extends_period_for_renewal_but_not_for_initial_confirm`
(Test E) covering: seed a `"revoked"` Subscription, confirm a Payment
against it, assert the Payment becomes `"confirmed"` but the Subscription's
`status` and `expires_at` are untouched.

**Note for human review:** This finding involves a judgment call between two
valid remediation strategies (re-grant access vs. block the path) — per the
verification_strategy's logic-bug guidance, please confirm the chosen
approach (block + require normal intake path) matches product intent before
this phase proceeds to verification. The alternative (calling
`channel_access.grant` directly inside `confirm_payment`) would restore
access immediately at confirm time instead of requiring the subscriber to
resubmit a receipt, which may be preferable from a UX standpoint even though
it is a larger change.

## Skipped Issues

None — all in-scope findings (CR-01, WR-01, WR-02) were fixed. The 3 Info
findings (IN-01, IN-02, IN-03) were out of `fix_scope: critical_warning` and
were not attempted; see `03-REVIEW.md` for their descriptions and suggested
fixes if a future `--fix` run should include Info-tier findings.

---

_Fixed: 2026-07-12T22:09:57Z_
_Fixer: Claude (gsd-code-fixer)_
_Iteration: 1_
