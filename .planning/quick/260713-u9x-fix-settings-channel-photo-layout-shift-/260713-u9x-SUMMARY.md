---
phase: quick-260713-u9x
plan: 01
subsystem: ui
tags: [javascript, telegram-mini-app, layout-shift, caching]

requires: []
provides:
  - "No horizontal title jump in Settings when photo visibility state is already known"
affects: [frontend]

tech-stack:
  added: []
  patterns:
    - "Cache the resolved entity id (channel_chat_id) to skip a hide-then-reveal reset when the state is already known -- same shape as the lastSettings/lastSettingsChannelChatId caching precedent"

key-files:
  created: []
  modified:
    - frontend/app.js

key-decisions:
  - "Track lastSettingsChannelChatId; skip the immediate hide + deferred skeleton timer only when the incoming channel_chat_id matches the cached one -- a genuinely new/different channel still goes through the full reset dance"
  - ".then()/.catch() still run unconditionally and still set the final hidden/visible/src state, so a real photo change or channel switch is still picked up correctly; the skip only avoids the pointless hide-then-show flicker for the already-known case"

patterns-established: []
requirements-completed: []

coverage:
  - id: D1
    description: "Repeated Settings visits for the same channel no longer toggle the photo's hidden class, eliminating the flex-layout jump of the title text"
    verification:
      - kind: unit
        ref: "node --check frontend/app.js"
        status: pass
    human_judgment: true
    rationale: "Absence of a visible horizontal jump on repeat navigation can only be confirmed by a human opening the real Mini App; node --check only proves syntax validity."

duration: 10min
completed: 2026-07-14
status: incomplete
---

# Quick Task 260713-u9x: Fix Settings channel-photo layout-shift Summary

**Cached the last-resolved channel_chat_id so loadSettingsChannel() no longer hides-then-reveals the photo (and jumps the title text) on every single Settings visit -- only a genuinely new/different channel goes through the full reset.**

## Performance
- **Duration:** ~10 min
- **Tasks:** 2 of 3 complete (Task 3 is a blocking human-verify checkpoint, not yet resolved)
- **Files modified:** 1

## Accomplishments
- `frontend/app.js::loadSettingsChannel()` now tracks `lastSettingsChannelChatId`. When the incoming `channel_chat_id` matches the cached value, the immediate hide + deferred 150ms skeleton-reveal block is skipped entirely -- the photo/title stay exactly as currently displayed while the fetch runs quietly in the background. A new/different `channel_chat_id` (or the first-ever call) still runs the full reset exactly as before.
- `.then()`/`.catch()` still run unconditionally and set the final hidden/visible/src state from the real response, so a genuine photo change or a channel switch is still correctly reflected -- reapplying the same state that was already showing is a no-op, producing no visible jump.

## Task Commits
1. **Gate loadSettingsChannel reset on cached channel_chat_id** - `e233705` (fix)

Task 3 (`checkpoint:human-verify`, gate="blocking") has NOT been executed — awaiting human verification in the real Telegram Mini App.

## Files Created/Modified
- `frontend/app.js` - `loadSettingsChannel()` gated on `lastSettingsChannelChatId`

## Deviations from Plan
None.

## Issues Encountered
None. `node --check frontend/app.js` passed; `python -m pytest -q` → 93 passed, 0 failed (confirmed after merge to main).

## User Setup Required
None. Frontend files served live by StaticFiles.

## Next Phase Readiness
- Task 3 checkpoint outstanding: a human must open the real Mini App and confirm, across repeat Settings↔Dashboard navigation:
  1. Channel WITH a photo: title doesn't jump, photo stays displayed continuously (no hide/skeleton flash).
  2. Channel WITHOUT a photo: title stays flush-left, no jump/flash on repeat visits.
  3. (If a second test channel exists) switching channels still shows/hides the correct photo per channel.
- `status: incomplete` reflects that this checkpoint has not yet been approved.

---
*Phase: quick-260713-u9x*
*Completed: 2026-07-14 (pending checkpoint approval)*
