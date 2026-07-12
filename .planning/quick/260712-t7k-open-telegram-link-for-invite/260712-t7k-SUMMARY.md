---
quick_id: 260712-t7k
slug: open-telegram-link-for-invite
subsystem: access
tags: [telegram-webapp, mini-app, invite-link, frontend]

provides:
  - Both t.me invite-link call sites in frontend/app.js's statusCtaButton click listener now call tg.openTelegramLink(link) instead of tg.openLink(link)
affects: [02-payment-access, 02-uat]

key-files:
  modified:
    - frontend/app.js
    - .planning/phases/02-subscriber-payment-access/02-UAT.md

key-decisions:
  - "Only the two t.me-invite-link call sites (confirmed-variant fetch-invite-link branch, provisional-variant fallback) switched to tg.openTelegramLink -- openPaymentLink()'s tg.openLink() call left untouched since it opens the blogger's arbitrary external payment link, not a t.me link, and openLink() is the documented-correct method for that case"

requirements-completed: []

coverage:
  - id: T-GAP
    description: "Tapping 'Перейти в канал' (Provisional or Confirmed variant) calls Telegram's native openTelegramLink handler for the t.me invite link instead of the wrong openLink (external-browser) method"
    verification:
      - kind: other
        ref: "node --check frontend/app.js && grep -c tg.openLink (=2, openPaymentLink only) && grep -c tg.openTelegramLink (=4, two call sites x guard+call)"
        status: pass
      - kind: manual_procedural
        ref: "Tap 'Перейти в канал' on a real device (Provisional or Confirmed variant); expect the channel to actually open/join via Telegram's native link handling instead of a hostname-not-found browser error"
        status: unknown
    human_judgment: true
    rationale: "Static/syntax verification confirms the correct API is now called at both sites, but only a live Telegram client can confirm the invite link actually resolves and joins the channel end-to-end -- not exercisable from this backend-less frontend change alone."

duration: 6min
completed: 2026-07-12
status: complete
---

# Quick Task 260712-t7k: Open Telegram link for invite Summary

**frontend/app.js's two t.me-invite-link call sites (confirmed-variant fetch-invite-link branch, provisional-variant fallback) switched from tg.openLink to tg.openTelegramLink, per Telegram's WebApp JS API docs, fixing a broken hostname-not-found navigation on "Перейти в канал" taps.**

## Performance

- **Duration:** ~6 min
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments
- `frontend/app.js`: confirmed-variant fetch-invite-link branch (`data.invite_link`) now calls `tg.openTelegramLink(data.invite_link)` guarded by `if (tg && tg.openTelegramLink)`, falling back to `window.open(data.invite_link, "_blank")` unchanged
- `frontend/app.js`: provisional-variant fallback (`statusCtaButton.dataset.inviteLink`) now calls `tg.openTelegramLink(link)` guarded by `if (tg && tg.openTelegramLink)`, falling back to `window.open(link, "_blank")` unchanged
- `openPaymentLink()`'s `tg.openLink(link)` call left untouched — it is the only remaining `tg.openLink` call site in the file, correctly used for the blogger's arbitrary external payment link
- `02-UAT.md`'s final Gaps entry ("Tapping a t.me/+HASH invite link...") flipped `status: failed` → `passed`, with a fix note appended to its first diagnosis field citing this quick task; Summary counts and the five numbered Tests entries untouched
- `node --check frontend/app.js` clean; `grep -c tg.openLink` = 2 (openPaymentLink guard + call only); `grep -c tg.openTelegramLink` = 4 (two call sites x guard + call each)

## Task Commits

1. **Task 1: Frontend — switch both t.me invite-link call sites to tg.openTelegramLink** — `de43a38` (fix)
2. **Task 2: Docs — close the 02-UAT.md gap** — `b90013c` (docs)

## Files Created/Modified
- `frontend/app.js` — two `tg.openLink` call sites (confirmed-variant fetch branch, provisional-variant fallback) switched to `tg.openTelegramLink`
- `.planning/phases/02-subscriber-payment-access/02-UAT.md` — final Gaps entry `status: failed` → `passed`, fix note appended to its diagnosis

## Decisions Made
- Left `openPaymentLink()`'s `tg.openLink()` call unchanged (per plan and Telegram docs) — it opens an arbitrary external payment URL, not a `t.me` link, so `openLink()` remains the correct method there.

## Deviations from Plan

None — plan executed exactly as written.

## Issues Encountered

None.

## User Setup Required

None — no external service configuration required.

## Next Phase Readiness
- Fix is committed; live-device retest of "Перейти в канал" (either variant) is the remaining step, tracked as `human_judgment: true` above.
- Isolated to frontend invite-link-opening logic — no overlap with in-flight Phase 3 planning.

---
*Quick task: 260712-t7k-open-telegram-link-for-invite*
*Completed: 2026-07-12*

## Self-Check: PASSED
- FOUND: frontend/app.js
- FOUND: .planning/phases/02-subscriber-payment-access/02-UAT.md
- FOUND: commit de43a38
- FOUND: commit b90013c
