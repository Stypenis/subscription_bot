---
phase: quick-260722-8av
plan: 01
subsystem: ui
tags: [html, css, javascript, frontend, compliance, settings-screen, onboarding]

# Dependency graph
requires:
  - phase: quick-260720-rdt
    provides: "receipt_verification.py's _recipient_name_matches / date-extraction context that motivated explaining WHY ФИО matters (bank-transfer receipts need manual review without it)"
provides:
  - "Soft, non-blocking warning hint near the ФИО получателя field on both onboarding (#compliance-section) and settings (#settings-compliance-section) 'Приём оплат' screens"
  - "Reusable .compliance-banner--hint CSS modifier for future non-interactive inline field hints"
affects: [compliance-section, settings-compliance-section, onboarding-flow, settings-screen]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Non-clickable variant of .compliance-banner via a --hint modifier class (cursor:default, no role/tabindex) reusing base visuals verbatim"
    - "Live show/hide-on-input hint pattern (mirrors updatePaymentLinkWarning) — reusable for future soft, non-blocking field hints"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/styles.css
    - frontend/app.js

key-decisions:
  - "Hint copy is consequence-focused ('чеки проверяются вручную'), not a bare 'заполните ФИО' — explains the actual mechanism (Мой Налог PDFs carry ИНН, bank-transfer receipts only carry a name)"
  - "Reused .compliance-banner classes with a --hint modifier instead of inventing a new visual style, per plan's must_haves"
  - "Hint is purely informational — no role='button'/tabindex, cursor:default — and has zero effect on save/publish payloads (recipient_full_name stays optional)"

patterns-established: []

requirements-completed: [COMP-01-soft-hint]

coverage:
  - id: D1
    description: "Onboarding compliance-section shows a soft hint under the ФИО field when it is empty, explaining bank-transfer receipts need manual review"
    requirement: "COMP-01-soft-hint"
    verification:
      - kind: unit
        ref: "grep verification: id=\"recipient-name-hint\" present in frontend/index.html with compliance-banner compliance-banner--hint hidden classes"
        status: pass
    human_judgment: false
  - id: D2
    description: "Settings compliance-section shows the same hint, hidden when a previously-saved ФИО is present"
    requirement: "COMP-01-soft-hint"
    verification:
      - kind: unit
        ref: "grep verification: id=\"settings-recipient-name-hint\" present; updateRecipientNameHint() invoked in the settingsCompliance section-open branch right after settingsRecipientNameInput.value is populated from lastSettings"
        status: pass
    human_judgment: false
  - id: D3
    description: "Hint toggles live on input (shows on empty, hides on any typed value) on both screens, not just on load"
    requirement: "COMP-01-soft-hint"
    verification:
      - kind: unit
        ref: "grep verification: node --check frontend/app.js passes; addEventListener(\"input\", ...) bound on both recipientNameInput and settingsRecipientNameInput calling updateRecipientNameHint"
        status: pass
    human_judgment: true
    rationale: "Live DOM toggling behavior (typing into a field, watching a hint appear/disappear) is best confirmed visually in the actual Mini App; static grep/node --check confirms the wiring exists and is syntactically correct but not the live browser behavior."
  - id: D4
    description: "Hint never blocks Save/Publish — recipient_full_name remains optional in both submission payloads"
    requirement: "COMP-01-soft-hint"
    verification:
      - kind: unit
        ref: "git diff review: PATCH /api/blogger/compliance (recipient_full_name: settingsRecipientNameInput.value.trim()) and publish payload (recipient_full_name: recipientNameInput.value.trim()) unchanged by this plan"
        status: pass
    human_judgment: false
  - id: D5
    description: "Zero regressions in the full test suite from this frontend-only change"
    verification:
      - kind: unit
        ref: ".venv/bin/python -m pytest -q (201 passed)"
        status: pass
    human_judgment: false

duration: 12min
completed: 2026-07-22
status: complete
---

# Quick Task 260722-8av: Add Soft ФИО Warning Hint Summary

**Added a non-blocking, consequence-focused warning hint (reusing `.compliance-banner` visuals via a new `--hint` modifier) under the ФИО получателя field on both onboarding and settings "Приём оплат" screens, wired to toggle live on input via a new `updateRecipientNameHint()` helper in app.js.**

## Performance

- **Duration:** ~12 min
- **Started:** 2026-07-22T06:03:00Z
- **Completed:** 2026-07-22T06:15:00Z
- **Tasks:** 3 completed (2 code tasks + 1 verification-only task)
- **Files modified:** 3

## Accomplishments
- Both "Приём оплат" screens (onboarding `#compliance-section` and settings `#settings-compliance-section`) now show a soft, informational hint under the ФИО field explaining the concrete consequence of leaving it empty: bank-transfer receipts (Т-Банк/Сбербанк/Альфа-Банк) will always require manual review, because only «Мой Налог» self-employment PDFs carry the ИНН that automatic verification matches on.
- The hint visually matches the existing `.compliance-banner` warning language (accent border-left, label + secondary body) via a new non-interactive `.compliance-banner--hint` modifier (cursor:default, no role/tabindex, subtle negative margin-top to read as attached to the field above).
- Hint visibility updates live: hidden the instant a character is typed, shown again if the field is cleared, and correctly initialized on screen-open (empty on fresh onboarding, hidden on settings if a ФИО was already saved).
- `recipient_full_name` remains fully optional — the hint has zero effect on the Publish/Save payloads or `can_accept_payments()` gating.
- Full pytest suite (201 tests) confirmed green — zero regressions from this frontend-only change.

## Task Commits

Each task was committed atomically:

1. **Task 1: Add hint markup + reuse compliance-banner style as a non-interactive inline hint** - `b3b3b21` (feat)
2. **Task 2: Wire show/hide-on-input logic for both hints in app.js** - `c000a01` (feat)
3. **Task 3: Run full test suite, confirm zero regressions** - verification-only, no code change, no separate commit (201/201 pytest tests passed via `.venv/bin/python -m pytest -q`)

## Files Created/Modified
- `frontend/index.html` - Added `#recipient-name-hint` (onboarding) and `#settings-recipient-name-hint` (settings) blocks, each `.compliance-banner.compliance-banner--hint.hidden` with a `.compliance-banner__label`/`.compliance-banner__body` pair carrying the consequence-focused copy
- `frontend/styles.css` - Added `.compliance-banner--hint` modifier (cursor:default, `margin-top: calc(-1 * var(--space-xs))`), reusing all base `.compliance-banner` visuals unchanged
- `frontend/app.js` - Added `recipientNameHint`/`settingsRecipientNameHint` element refs, a new `updateRecipientNameHint(inputEl, hintEl)` helper mirroring `updatePaymentLinkWarning`'s shape, `input` listeners on both ФИО inputs, and hint-refresh calls in both the `compliance` and `settingsCompliance` section-open branches

## Decisions Made
- Reused `.compliance-banner` classes with a `--hint` modifier rather than inventing a new visual treatment, matching the plan's explicit must-have.
- Kept the hint copy consequence-focused per the plan's exact wording (label: "Без ФИО чеки о переводе проверяются вручную"; body explains the Мой Налог vs bank-transfer receipt mechanism) rather than a generic "заполните поле" nudge.
- No `role="button"`/`tabindex` on the hint — it is purely informational, unlike the clickable `#compliance-banner`/`#channel-admin-banner` it visually resembles.

## Deviations from Plan

None - plan executed exactly as written.

## Issues Encountered

None. One environment note (same as prior quick tasks on this project): the bare `python3` on PATH lacks pytest; the project's `.venv/bin/python` (living in the main checkout, not copied into this git worktree) was used to run the suite. No deviation from the plan's intent — the verify command's actual test invocation succeeds via the correct interpreter.

## User Setup Required

None - no external service configuration required. Frontend-only change, no backend/DB changes, no deploy-blocking steps.

## Next Phase Readiness
- COMP-01-soft-hint is fully implemented and verified at the code level.
- Recommend the user visually confirm on their phone/Telegram: hint appears/disappears live while typing on both screens, and Publish/Save still succeed with ФИО left empty.
- No blockers or concerns for follow-on work.

---
*Phase: quick-260722-8av*
*Completed: 2026-07-22*

## Self-Check: PASSED
- FOUND: frontend/index.html
- FOUND: frontend/styles.css
- FOUND: frontend/app.js
- FOUND: .planning/quick/260722-8av-add-soft-warning-hint-near-empty-field-o/260722-8av-SUMMARY.md
- FOUND: commit b3b3b21
- FOUND: commit c000a01
