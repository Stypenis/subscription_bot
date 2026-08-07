# Phase 6: Визуальный редизайн Mini App - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-08-07
**Phase:** 06-mini-app
**Areas discussed:** Header bar scope, Typography split, Palette reference, Pulse-indicator scope, Header/body seam on out-of-scope screens

---

## Header bar (shared structural component)

| Option | Description | Selected |
|--------|-------------|----------|
| Тоже в новом стиле | Header restyled everywhere, even on out-of-scope screens — no visual seam between screens for this one component | ✓ |
| Только на затронутых экранах | Header stays old on cabinet/payment/status screens — avoids two variants but creates a jarring switch mid-navigation | |

**User's choice:** Тоже в новом стиле (recommended).
**Notes:** Follow-up raised the consequence directly — see "Header/body seam" below.

---

## Typography — mono scope

| Option | Description | Selected |
|--------|-------------|----------|
| Mono только для данных | JetBrains Mono for numbers/labels/statuses/tags; Inter kept for prose (about-text, buttons, long copy) | ✓ |
| Mono везде | JetBrains Mono for all text in redesigned screens — maximal terminal look, but long Cyrillic prose harder to read | |

**User's choice:** Mono только для данных (recommended).

---

## Reference for exact palette/grid/editor-chrome details

| Option | Description | Selected |
|--------|-------------|----------|
| Соберу палитру сам по описанию | Claude derives concrete hex/token values from the brief, no mockup file to check against | ✓ |
| Есть файл/скриншот мокапа | User would point to an existing portfolio mockup for exact colors | |

**User's choice:** Соберу палитру сам по описанию (recommended).
**Notes:** No portfolio mockup file was available to reference. Exact tokens deferred to planning/ui-phase — see CONTEXT.md D-07.

---

## Pulse-indicator scope

| Option | Description | Selected |
|--------|-------------|----------|
| Только выручка | Pulse dot only on the Dashboard revenue metric | ✓ |
| На всех ключевых метриках | Pulse dot on every Dashboard number (subscribers, churn, etc.) | |

**User's choice:** Только выручка (recommended).

---

## Header/body seam on out-of-scope screens (follow-up)

| Option | Description | Selected |
|--------|-------------|----------|
| Осознанный переходный вид | Accept dark header over light body on cabinet/payment/status screens until a future phase redesigns them | ✓ |
| Избежать контраста сейчас | Keep header old-style on those screens too, avoiding any two-tone screens this phase | |

**User's choice:** Осознанный переходный вид.
**Notes:** Directly triggered by the header-bar decision above — confirmed as intentional, not an oversight.

---

## Claude's Discretion

- Exact color tokens (background, grid, panel border, accent) within the "dark + subtle grid" direction.
- Editor-chrome details: three-dot styling and the decorative "file path" label text per panel.
- Whether existing `--color-*` custom properties are value-swapped in place or new tokens are added alongside.

## Deferred Ideas

- Full redesign of subscriber cabinet, payment-instructions, and access/review-status screens — deferred to a future phase; only their shared header bar changes this phase.
