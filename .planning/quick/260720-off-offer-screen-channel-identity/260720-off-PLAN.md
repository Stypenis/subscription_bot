---
quick_id: 260720-off
description: Show the actual channel's photo/name and the blogger's About text on the subscriber-facing offer screen, instead of a generic hero
date: 2026-07-20
---

# Quick Task 260720-off: Offer screen channel identity

## Context

User sent screenshots of the offer screen (reached via the new "Мой профиль" preview) and asked "где фото описание и тд" (where's the photo, description, etc) — specifically calling out "особенно где аватарка и имя канала" (especially the channel avatar and name). They referenced a different app's onboarding screen as inspiration for keeping legal/consent text compact.

**Confirmed via code reading:** `SubscriberStateOut` (`app/api/schemas.py` ~129-141) only returns `screen`, `status`, `invite_link` — the subscriber-facing offer screen has NEVER received the channel's photo, title, or the blogger's "about" text at the API level. This is a genuine, confirmed gap, not just a frontend styling issue — the offer screen currently shows a fully generic hero ("💎 Присоединяйтесь к закрытому каналу") with zero per-blogger identity, which is a real product problem: a subscriber can't see WHOSE channel or WHAT content they're about to pay for.

**Scope correction after reading the actual offer-section markup** (`frontend/index.html` ~275-287): the legal/oferta text is ALREADY reasonably compact — a short summary paragraph + an "Открыть полный текст →" link to the full 13-section legal text on a separate screen (not a wall of text on the main screen). The user's reference screenshot (a compact consent block) is closer to what already exists here than it first appears. **The real fix is narrower than a full redesign**: replace the generic hero content with the actual channel's photo + title, and add the blogger's `about` text as a description — the existing compact oferta card + "Открыть полный текст" link structure stays as-is.

`blogger_service._photo_data_uri(blogger)` already exists and is reused as-is here (embeds the cached channel photo as a base64 `data:` URI in the same response — no second round-trip, same pattern already used by `GET /api/blogger/settings` and the "Мой профиль" onboarding preview card).

<files_to_read>
- .planning/STATE.md (read recent entries for this session's conventions — build markers, verify-before-ship via Playwright)
- ./.claude/CLAUDE.md (project guidelines)
- app/api/schemas.py (read `SubscriberStateOut` ~129-141 in full — this is what gets extended)
- app/api/subscriber.py (read `get_state` ~50-71 in full — this is what gets extended; also confirm `_resolve_blogger_by_slug` already gives you the full `Blogger` row with `.channel_title`/`.channel_photo`/`.about` available, no extra query needed)
- app/services/blogger_service.py (read `_photo_data_uri` ~196-207 — reuse verbatim, do not duplicate this logic)
- frontend/index.html (read `#offer-section` ~275-287 in full, and the existing channel-photo preview-card pattern used elsewhere for onboarding/settings, e.g. `#settings-channel-card`/`.preview-card` classes — search for `preview-card__photo`/`preview-card__title` to reuse that exact established visual pattern rather than inventing a new one)
- frontend/app.js (read `loadSubscriberState()` ~2362+ in full — this is where the new photo/title/about fields need to be painted onto the offer screen once the API returns them; also check the `.invisible`/`.hidden` class convention this codebase already established for photo-loading states, quick-260717-7c0/tr4 — reuse it here too, don't reintroduce a layout-shift bug)
</files_to_read>

## Target implementation (already scoped, do not re-derive)

**1. `app/api/schemas.py`, `SubscriberStateOut`:** add 3 new optional fields:
```python
channel_title: str | None = None
channel_photo_data_uri: str | None = None
about: str | None = None
```

**2. `app/api/subscriber.py`, `get_state`:** populate the 3 new fields from the already-resolved `blogger` row:
```python
from app.services.blogger_service import _photo_data_uri
...
return SubscriberStateOut(
    screen=state.screen,
    status=state.status,
    invite_link=state.invite_link,
    channel_title=blogger.channel_title,
    channel_photo_data_uri=_photo_data_uri(blogger),
    about=blogger.about,
)
```

**3. `frontend/index.html`, `#offer-section`:** replace the generic `.offer-hero` block (diamond emoji + "Присоединяйтесь к закрытому каналу" + subtitle) with a channel-identity block reusing the SAME `.preview-card`/photo-circle pattern already used elsewhere in this codebase (search for the exact existing markup on the onboarding/Settings channel-preview card and copy its structure/classes verbatim — do not invent new CSS if an equivalent pattern already exists), followed by the blogger's About text (when present) as a description paragraph. If `about` is empty/null, omit the description paragraph entirely rather than showing an empty block or a "not filled in" placeholder (this is a subscriber-facing screen, not the blogger's own Settings — there's no "заполните это" prompt to show a stranger). Keep the existing `.card-white` oferta summary + "Открыть полный текст →" link block and the "Принимаю" button exactly as they are, unchanged, right after this new identity block.

**4. `frontend/app.js`, `loadSubscriberState()`:** paint the 3 new fields onto the offer screen's new elements once the response arrives — reuse the existing `.invisible` (not `.hidden`) class for the photo element while its loaded/not-loaded state is still undecided, matching this codebase's own established anti-layout-shift convention (quick-260717-7c0/tr4/s4i) so this doesn't reintroduce the exact class of bug that consumed multiple sessions earlier in this project's history.

## Tasks

### Task 1: Extend the backend response

**Files:** `app/api/schemas.py`, `app/api/subscriber.py`

**Action:** Add the 3 fields to `SubscriberStateOut` and populate them in `get_state`, per "Target implementation" §1-2 above.

**Verify:**
```bash
PYTHONPATH=. .venv/bin/pytest -q
```
Also add/extend a test asserting `GET /api/subscriber/state` includes `channel_title`/`channel_photo_data_uri`/`about` in its response for a blogger with those fields set, and that `channel_photo_data_uri` is `None` when the blogger has no `channel_photo` — find the existing test file covering `/api/subscriber/state` (grep for `"/api/subscriber/state"` in `tests/`) and extend it there rather than creating a new file.

**Done when:** full suite passes with the new/extended test included.

### Task 2: Restructure the offer screen's identity block

**Files:** `frontend/index.html`, `frontend/app.js`, `frontend/styles.css` (only if a genuinely new CSS rule is needed — prefer reusing existing `.preview-card`-family classes verbatim over adding new ones)

**Action:** Per "Target implementation" §3-4 above.

**Verify:**
```bash
node --check frontend/app.js
```
Then render the real `#offer-section` via a local Playwright check (same technique used for quick-260720-icn/dsh this session) with representative data (a real channel title, a placeholder photo or none, and a real About paragraph) — confirm the photo/title render where the old generic hero was, the About paragraph appears below it, the existing oferta summary card + "Открыть полный текст" link + "Принимаю" button are all still present and unchanged. Also render once with `about: null` to confirm no empty placeholder block appears.

**Done when:** both a with-about and without-about render look correct, visually confirmed via an actual screenshot (not just CSS review).

### Task 3: Cache-busting bump

**Files:** `frontend/index.html`

**Action:** Bump all 4 build-marker sync points to the next letter after the current value (check the file first before choosing the next letter — quick-260720-mrg may have already bumped it ahead of this task).

**Verify:** standard 4-occurrences grep check.

**Done when:** verified.

## Notes

This touches both backend (new response fields) and frontend — after merging, the orchestrator will need to deploy via `railway up --service web` (backend change, needs a real redeploy, not just a static-asset refresh) and confirm via `railway logs` that the new deploy is live, same as every other backend-touching quick task this session.

Do not add the price to this screen — it already appears on the subsequent payment screen and the user's ask was specifically about photo/description, not restructuring where price lives.
