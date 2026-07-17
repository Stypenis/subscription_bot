---
phase: 260717-1te-fix-autorenew-toggle-switch-alignment-on
plan: 01
subsystem: frontend
tags: [css, ui-polish, toggle]
dependency-graph:
  requires: []
  provides: [".toggle__knob vertical centering"]
  affects: ["frontend/styles.css"]
tech-stack:
  added: []
  patterns: ["transform-based centering (top: 50% + translateY(-50%)) instead of fixed pixel insets, to avoid high-DPI sub-pixel rounding"]
key-files:
  created: []
  modified:
    - frontend/styles.css
decisions:
  - "Compose translateY(-50%) with the existing translateX(20px) in the ON-state transform (order: translateY first) rather than adding a second positioning mechanism, so the horizontal slide and vertical centering never fight."
metrics:
  duration: "~10 min"
  completed: 2026-07-17
status: complete
---

# Quick Task 260717-1te: Fix autorenew toggle switch alignment Summary

Centered the Автопродление toggle's knob vertically using transform-based centering (`top: 50%` + `translateY(-50%)`) instead of a fixed `top: 2px`, eliminating high-DPI sub-pixel rounding that made the knob look crooked; composed the same `translateY(-50%)` into the ON-state's horizontal slide transform so it doesn't get clobbered.

## What Was Built

- `.toggle__knob` (frontend/styles.css): changed `top: 2px` to `top: 50%` and added `transform: translateY(-50%)` as the resting transform. Left `left: 2px`, width/height/border-radius/background/transition untouched.
- `.toggle.toggle--on .toggle__knob`: changed `transform: translateX(20px)` to `transform: translateY(-50%) translateX(20px)` so the ON state composes both the vertical centering and the horizontal slide instead of one clobbering the other.

## Deviations from Plan

None — plan executed exactly as written. One implementation-detail note: the plan's automated `grep` verify command uses `-A6`/`-A2` context windows, which required keeping the explanatory CSS comments short enough that `top: 50%` / `transform: translateY(-50%)` fall inside those windows. Comments were trimmed accordingly; no functional deviation.

## Verification

**Automated (ran, PASSED):**
```
cd frontend && grep -A6 '.toggle__knob {' styles.css | grep -q 'top: 50%' \
  && grep -A6 '.toggle__knob {' styles.css | grep -q 'translateY(-50%)' \
  && grep -A2 '.toggle.toggle--on .toggle__knob' styles.css | grep -E 'translateY\(-50%\).*translateX\(20px\)' \
  && echo PASS
```
Output: `PASS`

**Scope guardrail (ran, PASSED):** `git diff frontend/styles.css` touches only the `.toggle__knob` and `.toggle.toggle--on .toggle__knob` rules — no `.list-row`, `.card-white`, `#subscription-toggle-row`, `frontend/index.html`, or `frontend/app.js` lines changed. Confirmed clear of the parallel 260717-1tb quick task.

**Still needed — live human visual confirmation (NOT automatable, not performed in this session):**
The plan's checkpoint task (`checkpoint:human-verify`) asks for visual confirmation in the actual Mini App / browser:
1. Open the subscription-detail screen (row labeled "Автопродление").
2. Confirm the white knob is vertically centered in the track in the OFF (gray) state — equal gap top/bottom.
3. Toggle ON (purple track) — confirm the knob glides right and stays vertically centered with the same equal gap.
4. Confirm the slide animation still glides (doesn't jump).

This was not verified live in this session — the CSS geometry is correct by construction (20px knob in a 24px track, `top: 50%` + `translateY(-50%)` = exact 2px symmetric inset, same math as before but computed by the browser instead of hardcoded, which is what fixes the high-DPI rounding artifact) and the automated grep checks confirm the rule shape, but actual rendering in Telegram's Mini App WebView has not been eyeballed.

## Self-Check

- `frontend/styles.css` exists and contains the updated `.toggle__knob` / `.toggle.toggle--on .toggle__knob` rules: FOUND
- Commit `d95e4b7` exists in git log: FOUND

## Self-Check: PASSED
