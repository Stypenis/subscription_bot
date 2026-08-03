---
phase: 260803-7ja
plan: 01
subsystem: ui
tags: [telegram-bot, html-escape, copy, mini-app]

requires: []
provides:
  - "Blogger /start greeting About block truncated to 150 chars + ellipsis, italicized, escape-safe"
  - "Subscriber cabinet toggle label renamed to match its actual behavior (RENEW-02)"
  - "3-day reminder DMs (RENEW-01) rewritten to remove stale auto-renewal claims, pinned to 03-UI-SPEC.md by test"
affects: [03-subscription-lifecycle-cabinet, app-bot-handlers, frontend-index]

tech-stack:
  added: []
  patterns:
    - "truncate raw -> html.escape -> wrap in literal tag strings (never escape the wrapper itself) for any HTML-parsed Telegram caption/message built from blogger free text"
    - "SPEC-sync test (Path(__file__).resolve().parent.parent, skipif file missing) pins a UI-SPEC.md copy row to its Python constant so they cannot silently drift apart"

key-files:
  created: []
  modified:
    - app/bot/handlers.py
    - tests/test_start_command.py
    - frontend/index.html
    - app/services/subscription_service.py
    - tests/test_renewals.py
    - .planning/phases/03-subscription-lifecycle-cabinet/03-UI-SPEC.md

key-decisions:
  - "About truncation happens on the RAW string before html.escape, never after -- escaping first then cutting can slice an entity in half and emit a malformed HTML fragment (T-7ja-01)"
  - "Italic wrapper built by string concatenation around the already-escaped value, never itself passed through html.escape, so it renders as live markup and the About text is never double-escaped (T-7ja-02)"
  - "Toggle renamed to 'Присылать ссылку на оплату' -- names exactly what auto_renew gates (sweep_renewal_requests/RENEW-02), not the always-firing RENEW-01 reminder"
  - "3-day reminder copy rewritten to manual-renewal framing; 03-UI-SPEC.md's two message rows and the stale 'Автопродление' copywriting-contract row updated in the same task so SPEC and code stay each other's source of truth"

patterns-established:
  - "Truncate-then-escape-then-wrap ordering for any future blogger-free-text field rendered into an HTML-parsed Telegram message"

requirements-completed: [RENEW-01, RENEW-02]

coverage:
  - id: D1
    description: "Blogger /start greeting truncates About to 150 chars + ellipsis when longer, escapes it, wraps it in italics, and never splits an HTML entity mid-cut"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_truncates_long_about_in_greeting"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_italicizes_and_escapes_about"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_truncation_cannot_split_an_escaped_entity"
        status: pass
    human_judgment: false
  - id: D2
    description: "Subscriber cabinet toggle row reads 'Присылать ссылку на оплату'; old label removed; toggle id/aria/JS untouched"
    verification:
      - kind: other
        ref: "grep -c 'Присылать ссылку на оплату' frontend/index.html == 1 && grep -c 'Напоминать о продлении' frontend/index.html == 0"
        status: pass
    human_judgment: false
  - id: D3
    description: "Build marker bumped to 20260803c at all 4 sync points (meta tag, styles.css ?v=, #build-marker div, app.js ?v=)"
    verification:
      - kind: other
        ref: "grep -c '20260803c' frontend/index.html == 4 (single distinct value in file)"
        status: pass
    human_judgment: false
  - id: D4
    description: "Both 3-day reminder DM constants no longer contain auto-renewal vocabulary in any case form, and are byte-identical to their 03-UI-SPEC.md rows"
    verification:
      - kind: unit
        ref: "tests/test_renewals.py#test_reminder_3d_messages_contain_no_stale_autorenewal_vocabulary"
        status: pass
      - kind: unit
        ref: "tests/test_renewals.py#test_reminder_3d_messages_match_ui_spec_verbatim"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-08-03
status: complete
---

# Quick Task 260803-7ja Summary

**Truncated/italicized the blogger greeting's About block with escape-safe ordering, renamed the cabinet toggle to what it actually controls, and rewrote the 3-day reminder DMs to drop stale auto-renewal claims — pinned to 03-UI-SPEC.md by a new test.**

## Performance

- **Duration:** ~12 min
- **Tasks:** 3 completed
- **Files modified:** 6

## Accomplishments
- `_blogger_welcome_text`'s About block now truncates to 150 chars (raw, before escaping) + a single ellipsis, then `html.escape`s, then wraps in a literal `<i>...</i>` — three new tests cover the happy path, the escape+italic combo, and the entity-split edge case
- `#subscription-toggle-row` label renamed from "Напоминать о продлении" to "Присылать ссылку на оплату" (matches what `auto_renew`/`sweep_renewal_requests` actually does); build marker bumped `20260803b` → `20260803c` at all 4 sync points
- `_REMINDER_3D_AUTORENEW_ON_MESSAGE`/`_REMINDER_3D_AUTORENEW_OFF_MESSAGE` rewritten to manual-renewal framing (no more "продлится"/"автопродление"), `03-UI-SPEC.md`'s two Bot Message Components rows and its stale "Автопродление" copywriting-contract row updated to match, and two new tests (copy-regression + SPEC-sync) pin code and SPEC together going forward

## Task Commits

Each task was committed atomically:

1. **Task 1: Truncate and italicize the About block in the blogger /start greeting** - `8e4831a` (feat)
2. **Task 2: Rename the cabinet toggle label and bump the build marker** - `ae452dd` (feat)
3. **Task 3: Rewrite the 3-day reminder DM copy and pin it to 03-UI-SPEC.md** - `e14ec5f` (feat)

_Plan metadata commit intentionally deferred to the orchestrator per the quick-task docs-commit convention._

## Files Created/Modified
- `app/bot/handlers.py` - added `_GREETING_ABOUT_LIMIT = 150`; rewrote the About branch to truncate-raw → escape → wrap-in-italics, in that exact order
- `tests/test_start_command.py` - added 3 tests (truncation, italics+escape, entity-split safety) using fresh `telegram_user_id`s 960000007-960000009
- `frontend/index.html` - toggle label text change; build marker bumped at all 4 sync points
- `app/services/subscription_service.py` - rewrote both `_REMINDER_3D_AUTORENEW_*_MESSAGE` constants to manual-renewal copy
- `tests/test_renewals.py` - added a copy-regression guard and a `03-UI-SPEC.md`-sync guard (skipif file absent)
- `.planning/phases/03-subscription-lifecycle-cabinet/03-UI-SPEC.md` - synced the two 3-day reminder rows and the auto-renew toggle label row to the new copy

## Decisions Made
- Truncate-then-escape-then-wrap ordering treated as load-bearing (not stylistic) per the plan's threat model T-7ja-01/T-7ja-02 — documented inline as code comments, enforced by the entity-split test
- SPEC-sync test resolves `03-UI-SPEC.md` via `Path(__file__).resolve().parent.parent`, independent of pytest's cwd, and `skipif`s if the file is absent so a `.planning/`-less checkout stays green

## Deviations from Plan

None - plan executed exactly as written, including the exact replacement strings and exact truncate/escape/wrap ordering specified in Task 1's `<action>`.

## Issues Encountered

None. The project's `.venv` (`/Users/tema/Desktop/subscription_bot/.venv`) was used to run pytest since no venv exists inside the worktree itself — expected, shared virtualenv across worktrees.

## User Setup Required

None - no external service configuration required. Frontend build-marker bump takes effect on next static-file serve; no backend restart needed for the `frontend/index.html` change, but the Python changes (`handlers.py`, `subscription_service.py`) require the standing project rule: restart the dev uvicorn (no `--reload`) before manual verification, if one is running.

## Next Phase Readiness
- All 3 tasks' automated verification gates pass individually and the plan's full combined verification block passes (276/276 tests, all 4 grep gates green)
- `frontend/app.js`'s two remaining "Автопродление" prose sentences (lines ~2085, ~2123) remain explicitly out of scope per the plan — flagged as a pre-existing, not-newly-introduced follow-up
- No blockers for deploy; this is a copy-only change with no schema/behavior impact

---
*Quick task: 260803-7ja*
*Completed: 2026-08-03*

## Self-Check: PASSED

All 6 modified source/spec files confirmed present on disk. All 3 task commits (`8e4831a`, `ae452dd`, `e14ec5f`) confirmed present in git log. No missing items.
