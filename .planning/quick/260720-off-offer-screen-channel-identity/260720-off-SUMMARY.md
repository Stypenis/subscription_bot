---
quick_id: 260720-off
status: complete
subsystem: subscriber-facing Mini App (offer screen)
tags: [backend, frontend, subscriber-offer, channel-identity]
dependency-graph:
  requires: [blogger_service._photo_data_uri (existing, reused verbatim)]
  provides: [SubscriberStateOut.channel_title/channel_photo_data_uri/about]
  affects: [GET /api/subscriber/state, #offer-section]
tech-stack:
  added: []
  patterns: [".preview-card photo-circle pattern reused for the offer screen", ".invisible/.hidden anti-layout-shift convention reused"]
key-files:
  created: []
  modified:
    - app/api/schemas.py
    - app/api/subscriber.py
    - tests/test_offer_and_payment_info.py
    - frontend/index.html
    - frontend/app.js
    - frontend/styles.css
decisions:
  - "Reused blogger_service._photo_data_uri verbatim (no second round-trip for the photo, same pattern as Settings/onboarding)"
  - "Removed the now-dead .offer-hero/.offer-hero__* CSS rules — their only consumer (the generic hero markup) was replaced, leaving them unused"
  - "About paragraph is omitted entirely (not shown as empty/placeholder) when blogger.about is null/empty — this is a subscriber-facing screen, no 'заполните это' prompt makes sense for a stranger"
metrics:
  duration: "~35 min"
  completed: 2026-07-20
---

# Quick Task 260720-off: Offer screen channel identity Summary

Extended the subscriber-facing offer screen to show the actual blogger's channel photo, title, and About text instead of a generic "Присоединяйтесь к закрытому каналу" hero, closing a real gap where a subscriber couldn't see whose channel or what content they were about to pay for.

## What changed

**Backend (`app/api/schemas.py`, `app/api/subscriber.py`):** `SubscriberStateOut` gained three optional fields — `channel_title`, `channel_photo_data_uri`, `about` — populated in `get_state` directly from the already-resolved `blogger` row. `channel_photo_data_uri` reuses `blogger_service._photo_data_uri()` verbatim (same base64 `data:` URI embedding already used by `GET /api/blogger/settings` and the "Мой профиль" preview), so there's no second network round-trip for the photo.

**Frontend (`frontend/index.html`, `frontend/app.js`):** Replaced the `.offer-hero` block (diamond emoji + generic heading/subtitle) with a `.card-white.preview-card` block — the exact same photo-circle + title markup pattern already used on onboarding Screen 3 (`#preview-photo`/`#preview-title`) and Settings (`#settings-channel-photo`/`#settings-channel-title`). A new `<p id="offer-about">` paragraph sits below it, populated with the blogger's About text when present and hidden entirely (not shown as an empty/placeholder block) when absent. A new `paintOfferIdentity(data)` function in `app.js` paints these fields from the `/api/subscriber/state` response, called from `loadSubscriberState()`, reusing the codebase's established `.invisible` (box reserved, not yet decided) → `.hidden` (display:none, genuinely no photo) convention from quick-260716-s4i/260717-tr4 so this does not reintroduce the sideways-text-jump layout-shift bug that consumed multiple prior sessions. The existing `.card-white` oferta summary card, "Открыть полный текст →" link, and "Принимаю" CTA button are unchanged, immediately following the new identity block.

**Cleanup:** removed the now-dead `.offer-hero`/`.offer-hero__emoji`/`.offer-hero__heading`/`.offer-hero__subtitle` CSS rules from `styles.css` — their only consumer was the markup just replaced.

**Cache-busting (`frontend/index.html`):** bumped all 4 sync points (`app-build` meta tag, `styles.css?v=`, `#build-marker` text, `app.js?v=`) from `20260720t` to `20260720u`.

## Verification performed

- `PYTHONPATH=. .venv/bin/pytest -q` → 139/139 passed (138 existing + 1 new test asserting `GET /api/subscriber/state` returns the 3 new fields, and that `channel_photo_data_uri` is `None` when the blogger has no `channel_photo`).
- `node --check frontend/app.js` → passed.
- Visual verification via a local Playwright render of the real `index.html`/`styles.css`/`app.js` (static file server, no build step): rendered `#offer-section` in three states — (1) title + photo + About paragraph all present, (2) title + no photo (`.hidden` collapses the circle cleanly, no empty placeholder) + no About paragraph (also correctly hidden, no empty block), (3) title + a real photo data URI rendering as a filled circle + About paragraph. All three confirmed the oferta card, "Открыть полный текст →" link, and "Принимаю" button render unchanged immediately below the new identity block.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1/3 - cleanup] Removed dead `.offer-hero` CSS after replacing its only consumer**
- **Found during:** Task 2
- **Issue:** the plan's target markup replaces the `.offer-hero` block entirely; leaving the CSS rules in `styles.css` would be dead code with no remaining consumer in the codebase (confirmed via grep across `index.html`/`app.js`).
- **Fix:** removed `.offer-hero`, `.offer-hero__emoji`, `.offer-hero__heading`, `.offer-hero__subtitle` rule blocks.
- **Files modified:** `frontend/styles.css`
- **Commit:** d50898c

No other deviations — plan executed as scoped.

## Known Stubs

None. The identity block always paints real data from the extended API response; the About paragraph is intentionally omitted (not stubbed) when the blogger has no About text.

## Threat Flags

None. This extends an existing read-only, already-authenticated (`get_current_blogger`) subscriber route with additional fields sourced from the same already-resolved `Blogger` row — no new endpoint, no new trust boundary, no new user input accepted.

## Self-Check: PASSED

- `app/api/schemas.py` — FOUND, `SubscriberStateOut` has `channel_title`/`channel_photo_data_uri`/`about`.
- `app/api/subscriber.py` — FOUND, `get_state` populates the 3 new fields.
- `tests/test_offer_and_payment_info.py` — FOUND, `test_state_includes_channel_identity_fields` present.
- `frontend/index.html` — FOUND, `#offer-channel-photo`/`#offer-channel-title`/`#offer-about` present, build marker `20260720u` (4/4 occurrences).
- `frontend/app.js` — FOUND, `paintOfferIdentity` defined and called from `loadSubscriberState`.
- `frontend/styles.css` — FOUND, `.offer-hero*` rules removed.
- Commits `8a88c9e`, `d50898c`, `d3b8f84` — all present in `git log --oneline`.
