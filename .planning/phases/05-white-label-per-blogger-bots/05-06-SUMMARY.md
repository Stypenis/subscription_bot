---
phase: 05-white-label-per-blogger-bots
plan: 06
subsystem: frontend
tags: [mini-app, telegram-webapp, settings-row, screen-state-machine]

requires:
  - phase: 05-03
    provides: "app/api/blogger.py: POST /api/blogger/bot-setup/arm, GET /api/blogger/bot-setup-status endpoints this flow calls"
provides:
  - "frontend/index.html + frontend/styles.css: new 'Свой бот' Settings row (teal tile) + four screen sections (A instructions, B waiting-for-token, C admin-recheck, D confirmation)"
  - "frontend/app.js: Settings-row tap handler, Screens A-D state machine, arm call, status-poll loop; row tap resolves by current bot status (active -> read-only 'Бот подключён' view, not Screen A; none/revoked/pending -> Screen A per D-09)"
affects: []

tech-stack:
  added: []
  patterns:
    - "Reused existing onboarding visual language (.list-row, .channel-list, .add-admin-row, live-poll-banner, success-hero) verbatim per 05-UI-SPEC.md rather than inventing new components"
    - "skeleton-fade pulse convention (already used for previewPhoto/settingsChannelPhoto) reused for async-wait feedback on a row icon, rather than a new animation"

key-files:
  created: []
  modified:
    - frontend/index.html
    - frontend/styles.css
    - frontend/app.js

human-verify:
  status: approved
  notes: >
    End-to-end token-handoff flow (token submit -> delete from chat -> admin recheck
    -> confirmation) verified live on Railway production against a real BotFather-created
    test bot (@Plata_sub_test_bot) and a real test channel. One issue found and fixed
    during verification: tapping the Settings row while the bot was already active
    incorrectly reopened Screen A (BotFather instructions) instead of a read-only
    connected-status view -- corrected in the same session (commit b88033c) and
    re-verified approved.
---

# Plan 05-06: White-Label Bot Setup Frontend — Summary

Built the Mini App front end for the token-handoff flow per `05-UI-SPEC.md`: one new "Свой бот" Settings row and a four-screen linear flow, reusing existing onboarding visual language and API endpoints from Plan 03.

**Commits:**
- `675a8a7` — Settings row + four screen sections (HTML/CSS)
- `bf7826e` — app.js Screens A-D state machine, arm/poll wiring, build marker bump
- `b88033c` — fix: row tap is a no-op / status view when bot already active, not Screen A (found during human-verify checkpoint, fixed same session)

**Verification:** Human-verify checkpoint approved after a live device walkthrough against the deployed production app (build markers `20260802a` through `d` across this plan and same-day follow-up fixes). No backend files touched.

**Deferred to this same phase's later gap-closure plans:** the auth layer (05-07) and `page_url` bot-selection (05-08) gaps surfaced during the live walkthrough of this plan's flow were fixed as separate plans, not folded back into this one.
