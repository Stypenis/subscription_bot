---
phase: quick-260803-8zq
plan: 01
subsystem: ui
tags: [frontend, mini-app, subscription-detail]

# Dependency graph
requires: []
provides:
  - Subscription-detail screen offers exactly one renewal-reminder control (the toggle)
  - Build marker bumped to 20260803e so Telegram in-app WebView refetches the changed bundle
affects: [frontend]

# Tech tracking
tech-stack:
  added: []
  patterns: []

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/app.js

key-decisions:
  - "Removed the red «Отменить подписку» button entirely rather than renaming it — it was functionally identical to the «Присылать ссылку на оплату» toggle (both just set auto_renew = False), so keeping two controls for one action was misleading. User chose remove over rename/defer."
  - "Backend POST /api/subscriber/subscription/{slug}/cancel endpoint, its service function, and its tests are left untouched — retiring a public API surface was explicitly out of scope for this frontend-only change."

patterns-established: []

requirements-completed: [QUICK-260803-8zq]

coverage:
  - id: D1
    description: "Red cancel-subscription button removed from index.html markup (id, both classes, Russian label) while the settings destructive button and styles.css stay untouched"
    requirement: "QUICK-260803-8zq"
    verification:
      - kind: unit
        ref: "plan verify gate: grep-based residue checks on frontend/index.html and frontend/styles.css"
        status: pass
    human_judgment: false
  - id: D2
    description: "Build marker bumped to 20260803e in all four index.html sync points (meta tag, styles.css ?v=, #build-marker div, app.js ?v=), old marker 20260803d gone"
    requirement: "QUICK-260803-8zq"
    verification:
      - kind: unit
        ref: "plan verify gate: grep -c '20260803e' == 4 and grep -c '20260803d' == 0 on frontend/index.html"
        status: pass
    human_judgment: false
  - id: D3
    description: "app.js JS wiring for the button removed (element ref, render-time visibility computation, click handler with popup+POST /cancel) and parses cleanly"
    requirement: "QUICK-260803-8zq"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js; grep-based residue checks for subscriptionCancelLink/cancelVisible/cancel route literal"
        status: pass
    human_judgment: false
  - id: D4
    description: "Toggle row wiring (toggleVisible/toggleEnabled/subscriptionToggle/auto-renew PATCH) remains fully intact after the deletion, so no reachable behavior is lost in any of the five subscription states"
    requirement: "QUICK-260803-8zq"
    verification:
      - kind: unit
        ref: "plan verify gate: grep -c toggleVisible == 6, auto-renew == 1, subscriptionToggle == 14 on frontend/app.js"
        status: pass
    human_judgment: false
  - id: D5
    description: "Backend is byte-for-byte unchanged (cancel service function + route handler + tests still present); full Python test suite green; diff scoped to exactly the two frontend files"
    requirement: "QUICK-260803-8zq"
    verification:
      - kind: unit
        ref: ".venv/bin/python -m pytest -q -> 276 passed"
        status: pass
      - kind: unit
        ref: "git diff --name-only 59f5c72 -- app tests alembic frontend -> frontend/app.js frontend/index.html only"
        status: pass
    human_judgment: false
  - id: D6
    description: "Live visual confirmation in Telegram that the subscription-detail screen shows the toggle + support link with no red button between them, and the toggle still works"
    verification: []
    human_judgment: true
    rationale: "Requires opening the actual Mini App inside Telegram's in-app WebView as a subscriber and visually confirming layout/behavior — not automatable from this environment."

# Metrics
duration: 12min
completed: 2026-08-03
status: complete
---

# Phase quick-260803-8zq Plan 01: Remove redundant cancel-subscription button Summary

**Deleted the red «Отменить подписку» button (markup, JS wiring, click handler, per-state visibility data) from the subscriber's subscription-detail screen — it was a styling lie, functionally identical to the «Присылать ссылку на оплату» toggle already above it — and bumped the cache-busting build marker to 20260803e across all four index.html sync points.**

## Performance

- **Duration:** 12 min
- **Started:** 2026-08-03T00:00:00Z (approx, quick task)
- **Completed:** 2026-08-03
- **Tasks:** 3 (2 code tasks + 1 verification-only task)
- **Files modified:** 2

## Accomplishments
- Removed the `#subscription-cancel-link` button element from `frontend/index.html`, leaving the toggle row directly above the CTA/support link as the single renewal-reminder control
- Bumped the build marker `20260803d` → `20260803e` in all four required index.html locations (meta tag, styles.css `?v=`, `#build-marker` div text, app.js `?v=`) so Telegram's in-app WebView refetches the new bundle
- Removed all JS wiring for the deleted button in `frontend/app.js`: the element reference, the render-time visibility computation, the click handler (confirmation popup + `POST .../cancel`), and the dead `cancelVisible` field from all five `SUBSCRIPTION_STATE_VARIANTS` entries
- Confirmed the toggle's own wiring (`toggleVisible`, `toggleEnabled`, `subscriptionToggle`, the `auto-renew` PATCH call) is fully intact, so no reachable action was lost in any of the five subscription states
- Confirmed the backend cancel endpoint, its service function, and its tests are byte-for-byte unchanged; full Python suite (276 tests) still green

## Task Commits

Each task was committed atomically:

1. **Task 1: Delete the button markup and bump the cache-busting build marker** - `31b49d9` (feat)
2. **Task 2: Remove the button's JS wiring, handler, and dead per-state data** - `87a7afe` (feat)
3. **Task 3: Prove the backend is untouched and the suite is still green** - verification only, no commit (no files modified)

**Plan metadata:** committed separately by the orchestrator (docs commit)

## Files Created/Modified
- `frontend/index.html` - Removed the `#subscription-cancel-link` button element; bumped build marker to `20260803e` in all four locations
- `frontend/app.js` - Removed `subscriptionCancelLink` variable, its render-time visibility block, its click-handler listener block, and the `cancelVisible` field from all five state variants; reworded the stale back-navigation comment that had named the removed button

## Decisions Made
- Removed the button entirely (per user's earlier remove/rename/defer decision) rather than renaming it, since it duplicated the toggle's exact behavior (`auto_renew = False` either way)
- Left the backend `POST /api/subscriber/subscription/{slug}/cancel` endpoint, its service function, and its tests completely untouched — this plan's scope was the UI entry point only, not the API surface

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - stale comment] Reworded the doc comment above `SUBSCRIPTION_STATE_VARIANTS` that described the variant shape as including "the secondary cancel link's visibility"**
- **Found during:** Task 2
- **Issue:** The block comment documenting `SUBSCRIPTION_STATE_VARIANTS`' shape explicitly named the now-deleted cancel-link visibility field, which would be factually wrong documentation left in the codebase after the field itself was removed
- **Fix:** Reworded the comment to describe only the toggle row's visible/enabled flags, matching the actual (post-deletion) variant shape
- **Files modified:** frontend/app.js
- **Verification:** `node --check` still passes; comment text no longer references the removed field
- **Committed in:** 87a7afe (Task 2 commit)

### Noted Plan-Gate Discrepancy (not a code issue)

Task 2's automated verify gate asserted `grep -c 'SUBSCRIPTION_STATE_VARIANTS' frontend/app.js` should equal 2. The actual count is 4, and this was already true in the planning-time baseline commit `59f5c72` (confirmed via `git show 59f5c72:frontend/app.js`), before any edits in this plan. None of this plan's edits touched the two additional reference sites (`renderSubscriptionDetail`'s lookup and the toggle-listener's re-render lookup). This is a stale expectation in the plan's verify script, not a regression introduced by this execution — all other Task 2 gate assertions (parses cleanly, zero residue of removed identifiers, toggle wiring positively intact) pass exactly as written.

---

**Total deviations:** 1 auto-fixed (stale comment cleanup), 1 noted plan-gate discrepancy (informational only, not a fix)
**Impact on plan:** No scope creep. The comment fix improves correctness of in-code documentation; the noted discrepancy required no code change since the actual variant-map references were already correct and untouched.

## Issues Encountered
None beyond the plan-gate discrepancy documented above.

## User Setup Required
None - no external service configuration required.

## Next Phase Readiness
- Frontend change is complete, tested (276/276 backend tests pass), and diff-scoped exactly to `frontend/app.js` and `frontend/index.html`
- Remaining verification is the plan's `human-check`: open the Mini App as a subscriber in Telegram, confirm build marker reads `20260803e`, confirm the subscription-detail screen shows the toggle + support link with no red button between them, and confirm toggling still works
- Deployment to Railway not yet performed as part of this quick task — orchestrator/user to decide when to ship

---
*Phase: quick-260803-8zq*
*Completed: 2026-08-03*

## Self-Check: PASSED

- FOUND: frontend/index.html
- FOUND: frontend/app.js
- FOUND: .planning/quick/260803-8zq-remove-redundant-cancel-subscription-but/260803-8zq-SUMMARY.md
- FOUND commit: 31b49d9
- FOUND commit: 87a7afe
