---
status: complete
---

# Quick Task 260802-3dd: "Мой профиль" preview delay — Summary

**Reported:** "Мой профиль" (subscriber-preview row in Settings) took 2-3s to open, unlike every other Settings row.

**Root cause:** `enterProfilePreview()` made a redundant `GET /api/blogger/settings` fetch (large base64 channel-photo payload, `cache: "no-store"`) purely to read `page_url`/`published` — both already available in the in-memory `lastSettings` populated by `loadSettings()`.

**Fix (2 commits):**
- `25bed21` — `enterProfilePreview()` now reads `page_url`/`published` synchronously from `lastSettings`, removing the redundant network round-trip. The fetch remains only as a defensive fallback if `lastSettings` is null.
- `426bb78` — follow-up polish: the row's icon still had to wait on one genuinely unavoidable network call (`GET /api/subscriber/state`, real live data, can't be cached). Reused the existing `skeleton-fade` pulse convention (already used for `previewPhoto`/`settingsChannelPhoto`) on the row's icon during that wait, instead of a silent freeze.

Build marker bumped `20260802a` → `20260802c` → `20260802d` across the two fixes; each deployed to Railway and confirmed live.

**Verified on device by the user:** row now opens near-instantly; icon pulses during the remaining unavoidable fetch; preview content (title/photo/About/unpublished-alert) unaffected.

No backend files touched either commit; full pytest suite stayed green throughout (232 → 239 as other same-day work landed).
