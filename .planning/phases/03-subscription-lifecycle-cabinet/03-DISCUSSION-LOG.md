# Phase 3 Discussion Log

**Date:** 2026-07-12

## Areas Discussed

### Grace period duration
- **Options presented:** 24h (recommended, matches Phase 2 PAY-06) vs 48h
- **Selection:** 24h
- **Notes:** User agreed with the recommendation for product consistency.

### Access during grace period
- **Options presented:** keep access until grace period lapses (recommended, matches PAY-06) vs pause immediately
- **Selection:** Keep access, matches PAY-06 pattern
- **Notes:** User agreed with the recommendation.

### Cabinet scope
- **Options presented (initial):** single-blogger scoped (per startapp slug, recommended) vs cross-blogger list
- **Selection:** Revised mid-discussion — user pushed back on the single-blogger recommendation: "вообще логичней сделать чтобы было видно списком блогеров на кого подписан это муторно для каждого блогера ссылку хранить условно" (a cross-blogger list is more logical — tedious to have to keep track of each blogger's link individually).
- **Follow-up:** Claude proposed the entry-routing consequence (non-blogger subscriber opening the bot via Menu Button routes to the cross-blogger cabinet list instead of blogger onboarding) — user confirmed ("да").
- **Final decision:** Cross-blogger "Мои подписки" list (D-04), with extended entry routing (D-05).

## Deferred Ideas

- Precedence for a user who is both a blogger and a subscriber elsewhere, beyond "blogger flow wins" — not a real problem yet, deferred.

## Claude's Discretion

- Whether the daily renewal-reminder job and the grace-period-sweep job are combined into one Railway Cron Job or kept separate — left to planning, not a user-facing product decision.
