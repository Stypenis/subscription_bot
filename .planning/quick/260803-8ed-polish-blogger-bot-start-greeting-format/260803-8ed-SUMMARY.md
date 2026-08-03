---
phase: quick-260803-8ed
plan: 01
subsystem: bot
tags: [aiogram, telegram-html, formatting]

# Dependency graph
requires: []
provides:
  - "Blogger /start greeting About block rendered as a native Telegram <blockquote> instead of an emoji-marked italic line"
  - "Price + access blocks collapsed into one bolded-price sentence, dropping the CTA sentence that duplicated the inline keyboard button"
affects: [bot-greeting, blogger-onboarding]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Telegram HTML parse-mode blockquote tags for quoted free text, wrapped around an already-escaped value (never escaped themselves)"

key-files:
  created: []
  modified:
    - app/bot/handlers.py
    - tests/test_start_command.py

key-decisions:
  - "Bold covers only the price amount + currency sign (e.g. <b>990 ₽</b>), not the surrounding prose sentence"
  - "No-price fallback keeps the standalone 🔓 access-and-cancellation sentence unchanged in meaning, just no longer duplicated by a CTA"

patterns-established: []

requirements-completed: [QUICK-260803-8ed]

coverage:
  - id: D1
    description: "Blogger greeting About block renders as a native Telegram blockquote (not an emoji-marked italic line), still HTML-escaped, truncation-before-escape ordering preserved"
    requirement: "QUICK-260803-8ed"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_blockquotes_and_escapes_about"
        status: pass
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_truncation_cannot_split_an_escaped_entity"
        status: pass
    human_judgment: false
  - id: D2
    description: "Price-present greeting collapses price+access into one bolded-price sentence with no standalone access line and no redundant CTA sentence"
    requirement: "QUICK-260803-8ed"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_personalizes_for_fully_populated_blogger"
        status: pass
    human_judgment: false
  - id: D3
    description: "Price-absent greeting still states the access-and-cancellation sentence, with no price artifacts"
    requirement: "QUICK-260803-8ed"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_omits_price_line_when_price_is_none"
        status: pass
    human_judgment: false
  - id: D4
    description: "Platform bot's separate _WELCOME_TEXT greeting is byte-for-byte unchanged"
    requirement: "QUICK-260803-8ed"
    verification:
      - kind: unit
        ref: "tests/test_start_command.py#test_on_start_replies_with_web_app_button_when_base_url_configured"
        status: pass
    human_judgment: false

# Metrics
duration: 6min
completed: 2026-08-03
status: complete
---

# Quick Task 260803-8ed: Polish blogger bot /start greeting format Summary

**Blogger `/start` greeting's About block now renders as a native Telegram `<blockquote>` and the price/access blocks collapse into one bolded-price sentence, dropping the CTA line that duplicated the inline keyboard button below it.**

## Performance

- **Duration:** 6 min (06:06:33 → 06:09:48 UTC+4, per commit timestamps)
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- About block: emoji-marked `<i>` italic wrapper replaced with `<blockquote>…</blockquote>`, escaping-before-wrapping and truncation-before-escaping orderings both preserved verbatim
- Price block (blogger has a price): single 💳 line with `<b>{price} ₽</b>` bold amount+currency, folded together with the access-and-cancellation clause into one sentence; standalone 🔓 line and the redundant "Нажмите «Открыть»…" CTA sentence both removed
- No-price fallback: 🔓 access-and-cancellation sentence retained standalone, unchanged in meaning
- Platform bot's separate `_WELCOME_TEXT` constant untouched

## Task Commits

Each task was committed atomically:

1. **Task 1: Re-pin the greeting tests to the new format (RED)** - `c26f80d` (test)
2. **Task 2: Reformat _blogger_welcome_text (GREEN)** - `98b04d5` (feat)

**Plan metadata:** committed separately by the orchestrator.

## Files Created/Modified
- `app/bot/handlers.py` - `_blogger_welcome_text`: blockquote wrapper for About, collapsed price/access sentence
- `tests/test_start_command.py` - re-pinned 5 assertions across 4 tests to the new format; renamed `test_on_start_italicizes_and_escapes_about` → `test_on_start_blockquotes_and_escapes_about`

## Decisions Made
- Bold wraps only `{price} ₽` (amount + currency sign), not the surrounding "в месяц — доступ..." prose, per plan's explicit scope instruction
- Kept a shared `access_clause` string literal reused (lowercase) in the price branch and written out explicitly (capitalized, standalone) in the no-price branch, rather than a capitalization trick — favors readability over DRY-ing two grammatically different sentence positions

## Deviations from Plan

None - plan executed exactly as written. Both tasks matched their `<behavior>`/`<action>` specs; no Rule 1-4 triggers encountered.

## Issues Encountered

None. `.venv` lives in the main repo (`/Users/tema/Desktop/subscription_bot/.venv`), not inside this worktree, so `.venv/bin/python` needed the absolute path prefix (`/Users/tema/Desktop/subscription_bot/.venv/bin/python -m pytest`) rather than the plan's relative `.venv/bin/python` — purely a path resolution detail, not a deviation from the plan's intent.

## Next Phase Readiness

Quick task complete. No blockers. `git diff --stat` against the plan's expected base confirms exactly two files changed (`app/bot/handlers.py`, `tests/test_start_command.py`), nothing under `frontend/`, no build marker touched. Full suite green: 276/276 tests pass.

---
*Phase: quick-260803-8ed*
*Completed: 2026-08-03*

## Self-Check: PASSED

- FOUND: app/bot/handlers.py
- FOUND: tests/test_start_command.py
- FOUND: .planning/quick/260803-8ed-polish-blogger-bot-start-greeting-format/260803-8ed-SUMMARY.md
- FOUND: c26f80d (test commit)
- FOUND: 98b04d5 (feat commit)
