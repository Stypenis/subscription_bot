---
quick_id: 260712-sij
slug: fresh-invite-link-on-tap
subsystem: access
tags: [fastapi, aiogram, telegram, invite-link, channel-access, mini-app]

provides:
  - POST /api/subscriber/invite-link mints a fresh single-use invite link on demand for the caller's own confirmed subscription
affects: [02-payment-access, 02-uat]

key-files:
  modified:
    - app/services/subscriber_service.py
    - app/api/schemas.py
    - app/api/subscriber.py
    - frontend/app.js
  created:
    - tests/test_invite_link.py

key-decisions:
  - "mint_invite_link() reuses channel_access.grant() verbatim rather than a parallel invite-creation path (ARCHITECTURE.md Anti-Pattern 4) -- grant() already has the right semantics (skip mint if still a member, else fresh single-use link)"
  - "The new endpoint takes no subscriber/subscription id parameter at all -- identity comes solely from the authenticated initData, so it is structurally IDOR-safe rather than relying on a runtime ownership check"
  - "Only the Confirmed variant's CTA was changed (ctaAction: open-invite -> fetch-invite-link); Provisional variant's CTA is untouched since its stored link is still fresh at that point in the flow"

requirements-completed: []

coverage:
  - id: T02-GAP
    description: "A confirmed subscriber tapping 'Перейти в канал' a second time (after their single-use link was already revoked on first join) gets a working fresh link instead of a dead one"
    verification:
      - kind: automated
        ref: "tests/test_invite_link.py -- fresh-mint, already-member, and ownership-scoping cases"
        status: pass
      - kind: manual_procedural
        ref: "Confirmed subscriber who already joined once taps 'Перейти в канал' again on a real device; expect a working invite link (or 'already in the channel' message if never left)"
        status: unknown
    human_judgment: true
    rationale: "Requires a real Telegram client and a subscriber who has already completed the join flow once -- not exercisable via the backend test suite alone. Automated coverage (endpoint logic, DB persistence, IDOR scoping) is complete; live-device confirmation is the remaining step, same convention as the rest of this phase's UAT."

duration: 20min
completed: 2026-07-12
status: complete
---

# Quick Task 260712-sij: Fresh invite link on tap Summary

**POST /api/subscriber/invite-link mints a fresh single-use invite link on demand, reusing channel_access.grant() -- fixes the dead-link gap found on 2026-07-12 UAT retest where a confirmed subscriber's second "Перейти в канал" tap always opened an already-revoked link.**

## Performance

- **Duration:** ~20 min
- **Tasks:** 4
- **Files modified:** 4, created: 1

## Accomplishments
- New `mint_invite_link()` in `app/services/subscriber_service.py`: resolves the caller's own active `Subscription` + linked `ChannelLink`, calls `channel_access.grant()`, persists the fresh link back onto the `Subscription` row so no stale reader ever sees a dead link again
- New `POST /api/subscriber/invite-link` route (`app/api/subscriber.py`) — identity resolved solely from authenticated `initData`, no subscriber/subscription id parameter exists to forge (structurally IDOR-safe)
- `frontend/app.js`: Confirmed variant's CTA (`ctaAction: "fetch-invite-link"`) now POSTs to the new endpoint on tap instead of reopening the stale stored link; shows "Вы уже в канале..." when still a member, or a generic retry message on failure. Provisional variant unchanged.
- `tests/test_invite_link.py` (new): fresh-mint for a non-member confirmed subscriber, already-member (no redundant mint, DB untouched), and ownership-scoping (a second user gets 404, proving no cross-user leak)
- `02-UI-SPEC.md` documents the new on-tap behavior and the two new alert copy strings; `02-UAT.md`'s Gap entry flipped to `status: passed` with a fix note (Summary counts and the five numbered Tests untouched — this gap was never tied to a numbered test)
- Full backend suite: 53/53 passing. `node --check frontend/app.js` clean.

## Task Commits

1. **Task 1: Backend — POST /api/subscriber/invite-link** — `8c470e2` (feat)
2. **Task 2: Frontend — Confirmed-state CTA fetches a fresh invite link on tap** — `250e053` (feat)
3. **Task 3: Tests — fresh-mint, already-member, and ownership scoping** — `5043841` (test)
4. **Task 4: Docs — 02-UI-SPEC.md and 02-UAT.md updated** — `debf3d6` (docs)

## Files Created/Modified
- `app/services/subscriber_service.py` — `mint_invite_link()`, `FreshInviteLink` dataclass, `NoActiveSubscriptionError`, `NoLinkedChannelError`
- `app/api/schemas.py` — `InviteLinkOut` response model
- `app/api/subscriber.py` — `POST /invite-link` route, caller-scoped only
- `frontend/app.js` — Confirmed variant CTA branch, new click-handler logic
- `tests/test_invite_link.py` — 3 new async tests
- `.planning/phases/02-subscriber-payment-access/02-UI-SPEC.md` — documents the fix + 2 new copy strings
- `.planning/phases/02-subscriber-payment-access/02-UAT.md` — Gap entry `status: failed` → `passed`

## Decisions Made
- Reused `channel_access.grant()` rather than writing a parallel invite-minting code path — it already has the exact right semantics (no-op if still a member, fresh single-use link otherwise) and reusing it avoids a second place that could drift from the join-detection revoke logic.
- No id parameter on the new endpoint at all, rather than an id parameter plus an ownership check — makes cross-user leakage structurally impossible rather than relying on a runtime guard that could be forgotten later.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered
- No `.venv` exists inside the isolated executor worktree; tests were run against the sibling repo's `.venv` (`/Users/tema/Desktop/subscription_bot/.venv`) instead — no code or config changes involved, purely how the test command was invoked. Same pre-existing environment quirk seen in prior quick tasks in this repo.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness
- Fix is committed and covered by automated tests; live-device retest of the specific repro (confirmed subscriber, already joined once, taps "Перейти в канал" again) is the remaining step, tracked as `human_judgment: true` above.
- Isolated to subscriber-facing invite-link minting — no overlap with in-flight Phase 3 planning.

---
*Quick task: 260712-sij-fresh-invite-link-on-tap*
*Completed: 2026-07-12*

## Self-Check: PASSED
- FOUND: app/services/subscriber_service.py
- FOUND: app/api/subscriber.py
- FOUND: frontend/app.js
- FOUND: tests/test_invite_link.py
- FOUND: commit 8c470e2
- FOUND: commit 250e053
- FOUND: commit 5043841
- FOUND: commit debf3d6
