---
phase: quick-260803-9td
plan: 01
subsystem: ui
tags: [fastapi, pydantic, vanilla-js, mini-app, onboarding]

requires:
  - phase: quick-260803-9ex
    provides: Portal Menu Button routing to the "Подключение канала" / empty-state onboarding screen
provides:
  - GET /api/blogger/settings now returns platform_bot_username (global platform bot config)
  - A reachable "Добавить бота админом" button on #empty-state-section, sharing openAddAdminInstructions() with the existing #channel-list-section button
  - The add-admin alert names the platform bot's real @username when known, falling back to the prior generic wording otherwise
affects: [onboarding, mini-app-frontend, settings-api]

tech-stack:
  added: []
  patterns:
    - "Route-layer injection of global config into a per-blogger response payload (SettingsOut), keeping the shared service dict untouched so sibling endpoints (PATCH /price, PATCH /compliance) stay unaffected"
    - "Same-class/distinct-id button pairing across sibling DOM sections (mirrors 260803-9ex's dual «Мои подписки» links) so one JS handler serves two entry points"

key-files:
  created: []
  modified:
    - app/api/schemas.py
    - app/api/blogger.py
    - tests/test_settings_and_gate.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css

key-decisions:
  - "platform_bot_username defaults to None on SettingsOut (not required) so the four other endpoints that build SettingsOut from blogger_service.get_settings()'s dict keep returning 200 unchanged (T-9td-04)"
  - "Injection happens in the get_settings route handler only, not in blogger_service.get_settings(), to confine the blast radius to the one endpoint the frontend reads this from"
  - "openAddAdminInstructions() stays a single function; both buttons share it via existence-guarded addEventListener, mirroring the established pattern from 260803-9ex's dual footnote links"
  - "A leading '@' is defensively stripped client-side even though the backend stores the value bare, to guard against a future config typo producing a doubled '@@' in a user-facing alert"

patterns-established:
  - "Global static config crossing into a per-tenant response schema: additive optional field + docstring paragraph distinguishing it from any similarly-named per-tenant field on a sibling schema"

requirements-completed: [QUICK-260803-9td]

coverage:
  - id: D1
    description: "GET /api/blogger/settings returns platform_bot_username sourced from app.config.settings.bot_username, bare (no leading @), identical for every caller"
    requirement: QUICK-260803-9td
    verification:
      - kind: unit
        ref: "tests/test_settings_and_gate.py::test_settings_exposes_platform_bot_username"
        status: pass
      - kind: unit
        ref: "tests/test_settings_and_gate.py::test_price_change_updates_and_settings_reflects_it (PATCH /price still 200 with the new optional field)"
        status: pass
    human_judgment: false
  - id: D2
    description: "A first-time visitor with zero bot-admin channels sees a tappable 'Добавить бота админом' button on #empty-state-section, wired to the same openAddAdminInstructions() as the existing #channel-list-section button"
    requirement: QUICK-260803-9td
    verification:
      - kind: unit
        ref: "node --check frontend/app.js (syntax) + static grep gates in 260803-9td-PLAN.md Task 2/4 verify blocks (button id present exactly once inside #empty-state-section, absent from #channel-list-section, openAddAdminInstructions referenced by exactly two click registrations)"
        status: pass
    human_judgment: true
    rationale: "Visual placement, centering, and tap behavior inside Telegram's actual WebView on a real zero-channel account cannot be confirmed by an automated grep/pytest gate — needs the manual post-deploy check called out in the plan's <verification> section."
  - id: D3
    description: "The add-admin alert names the bot (@<username>) when the value is known and falls back verbatim to the prior generic wording when it is not, with no code path producing undefined/null/bare-@/doubled-@@"
    requirement: QUICK-260803-9td
    verification:
      - kind: unit
        ref: "static grep gates in 260803-9td-PLAN.md Task 2/4 verify blocks (exactly one 'выберите этого бота', exactly one 'выберите @', shared prefix factored once)"
        status: pass
    human_judgment: true
    rationale: "Confirming the alert actually reads correctly with a live @username in Telegram's native showAlert dialog is a visual/manual check, not something a grep gate proves end-to-end."

duration: ~10min
completed: 2026-08-03
status: complete
---

# Quick Task 260803-9td: Reachable add-admin instructions + named bot Summary

**Closed the onboarding dead-loop by adding a second "Добавить бота админом" button to the empty-state screen (sharing the existing handler) and made the add-admin alert name the platform bot's real @username instead of "этого бота".**

## Performance

- **Duration:** ~10 min (commit span 16:27:28 → 16:30:39 local, plus verification)
- **Tasks:** 4 (3 executed with file changes, 1 verification-only)
- **Files modified:** 6

## Accomplishments
- `GET /api/blogger/settings` now returns `platform_bot_username` (global static config from `app.config.settings.bot_username`), defaulting to `None` so it never breaks `PATCH /price`/`PATCH /compliance`
- `#empty-state-section` gained a new `#add-admin-row-empty` button, placed after the explanatory paragraph and before the cabinet footnote link, visually identical to the existing `#add-admin-row`
- Both buttons now call the single `openAddAdminInstructions()` function, which interpolates the real `@username` when known and falls back to the exact original generic sentence otherwise
- Build marker bumped to `20260803g` in all four `index.html` slots
- 277/277 tests pass (276 + 1 new regression test); `node --check` clean

## Task Commits

1. **Task 1: Expose the platform bot's username on GET /api/blogger/settings** - `1361ab5` (feat)
2. **Task 2/3: Add the reachable instructions button, share one handler, and name the bot in the alert** - `da63ff0` (feat)
3. **Task 4: Full-suite verification and cross-file consistency** - no files modified, verification only (see below)

**Plan metadata:** committed separately by the orchestrator (not part of this SUMMARY's task commits, per execution constraints).

## Files Created/Modified
- `app/api/schemas.py` - Added `platform_bot_username: str | None = None` to `SettingsOut`, with a docstring paragraph distinguishing it from `BotSetupStatusOut.bot_username` (untouched)
- `app/api/blogger.py` - Added `from app.config import settings`; `get_settings` route now injects `payload["platform_bot_username"] = settings.bot_username` unconditionally before returning
- `tests/test_settings_and_gate.py` - Added `test_settings_exposes_platform_bot_username`, asserting presence, equality to `app_settings.bot_username`, equality to the conftest-pinned literal `"test_subscription_bot"`, and no leading `@`
- `frontend/index.html` - New `#add-admin-row-empty` button inside `#empty-state-section`; build marker bumped to `20260803g` in all 4 slots
- `frontend/styles.css` - One new scoped rule `.empty-state .add-admin-row { justify-content: center; }` (10 insertions, 0 deletions)
- `frontend/app.js` - New `addAdminRowEmpty` element lookup, new `platformBotUsername` module-level var, capture site inside `initApp()`'s settings `.then()` callback (guarded non-empty, strips leading `@`), new click handler for the second button, and `openAddAdminInstructions()` restructured to a shared-prefix conditional message

## Decisions Made
- Injection point chosen as the route handler (not `blogger_service.get_settings()`) to keep the four other `SettingsOut(**get_settings(...))` call sites unaffected by construction, not just by the `None` default
- Kept the plan's Task 2 and Task 3 as a single commit — both task bodies were byte-identical in the plan (frontend/app.js edits described twice), so executing them as one coordinated frontend commit avoided a no-op re-edit of the same lines

## Deviations from Plan

None - plan executed exactly as written. Tasks 2 and 3 in the plan text specify the identical `frontend/app.js` edits (element lookup, module-level var, capture site, handler sharing) — Task 2 additionally covers `index.html`/`styles.css`. These were executed together as one coherent frontend change since Task 3's action block is a verbatim subset of Task 2's, and both share the same verify gate. No functional deviation from what either task specifies.

## Issues Encountered
None. All verify gates (Task 1, Task 2, Task 4) passed on first attempt after correcting one self-caused issue during editing (see below).

**Self-corrected during editing (not a plan deviation, not shipped):** while adding the `app.config` import to `app/api/blogger.py`, an initial `Edit` call accidentally duplicated the `BloggerSupportMessageIn` import line instead of touching the import block's tail. Caught immediately via a follow-up `Read`, reverted with a second `Edit` before any commit, and the correct `from app.config import settings` line was added afterward. Similarly, the first draft of the `platform_bot_username` capture site and comment produced literal-occurrence counts that didn't match the plan's exact grep gates (`openAddAdminInstructions` 4× instead of 3×, `platform_bot_username` 3× instead of 1×) — reworded the comment and hoisted a local `rawPlatformBotUsername` variable to bring both counts back to the plan's mandated literals before committing.

## User Setup Required

None - no external service configuration required.

## Next Phase Readiness

Ready for the manual post-deploy check called out in the plan's `<verification>` section: open Portal from a Telegram account that admins zero channels, confirm the "Каналов пока нет" screen shows the new button under the paragraph, and confirm tapping it shows the alert ending in the real `@username`. Not a blocker for this quick task's completion — it is the standard human-verification step GSD checkpoints reserve for live Telegram WebView behavior.

---
*Phase: quick-260803-9td*
*Completed: 2026-08-03*

## Self-Check: PASSED

All 6 modified files found on disk (app/api/schemas.py, app/api/blogger.py, tests/test_settings_and_gate.py, frontend/index.html, frontend/app.js, frontend/styles.css). Both task commits (1361ab5, da63ff0) found in git log.
