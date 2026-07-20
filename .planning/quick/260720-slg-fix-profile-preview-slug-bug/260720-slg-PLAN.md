---
quick_id: 260720-slg
description: Fix "Мой профиль" always showing "publish first" even for an already-published blogger — the guard checked a field that GET /api/blogger/settings never returns
date: 2026-07-20
---

# Quick Task 260720-slg: Fix profile-preview's slug bug

## Context

Quick-260720-prv's `enterProfilePreview()` (`frontend/app.js`) checks `if (!data.slug)` on the response from `GET /api/blogger/settings` to decide whether to show the "Сначала опубликуйте страницу" alert or proceed into preview. User confirmed live: this alert shows even for an ALREADY-published blogger (page is live, "Ссылка на страницу" row shows a real `t.me/...` link).

**Root cause, confirmed by reading the actual schema/service code:** `SettingsOut` (`app/api/schemas.py` ~line 90-126) and `blogger_service.get_settings()` (`app/services/blogger_service.py` ~line 209-235) — the dict this endpoint actually returns — has NO `slug` field at all. It has:
- `published: bool` (line 234 of `get_settings()`: `blogger.slug is not None` — exactly the fact we need, already computed server-side)
- `page_url: str | None` (format `https://t.me/<bot_username>?startapp=<slug>` when published, `None` otherwise — the slug value itself is embedded here as a query param, nowhere else in this response)

So `data.slug` was always `undefined` in the frontend, which is falsy, so the guard always fired — a plan-writing mistake (assumed a field existed without verifying against the actual schema), not an implementation mistake by the executor who built exactly what the plan specified.

## Target implementation (already decided, do not re-derive)

**`frontend/app.js`, inside `enterProfilePreview()`:** replace the `data.slug` check and its use with:
```js
function enterProfilePreview() {
  apiFetch("/api/blogger/settings")
    .then(function (response) {
      if (!response.ok) {
        throw new Error("Request failed: " + response.status);
      }
      return response.json();
    })
    .then(function (data) {
      var slugMatch = data.page_url ? data.page_url.match(/[?&]startapp=([^&]+)/) : null;
      if (!data.published || !slugMatch) {
        if (tg && tg.showAlert) {
          tg.showAlert("Сначала опубликуйте страницу — тогда появится, что видят подписчики.");
        }
        return;
      }
      previewMode = true;
      subscriberSlug = decodeURIComponent(slugMatch[1]);
      loadSubscriberState();
    })
    .catch(function () {
      if (tg && tg.showAlert) {
        tg.showAlert("Не удалось загрузить предпросмотр. Попробуйте ещё раз.");
      }
    });
}
```
(Uses the already-server-computed `published` boolean as the primary guard — matches this exact field's own documented purpose in `SettingsOut`'s docstring: "The client uses it only to decide Mini App entry routing" — this IS that same class of routing decision. The regex match against `page_url` is the only way to recover the actual slug value, since the backend never sends it as a standalone field.)

## Tasks

### Task 1: Fix the slug extraction in enterProfilePreview()

**Files:** `frontend/app.js`

**Action:** Replace the body of `enterProfilePreview()`'s `.then()` callback exactly as specified above. Do not change the function's outer structure, the `apiFetch`/`catch` wrapper, or anything outside this one callback.

**Verify:**
```bash
node --check frontend/app.js && \
grep -q "data.published" frontend/app.js && \
grep -q "startapp=" frontend/app.js && \
! grep -q "if (!data.slug)" frontend/app.js
```

**Done when:** all checks pass — confirms the old broken `data.slug` check is gone and the new `data.published` + regex-extraction approach is in place.

### Task 2: Bump cache-busting build marker

**Files:** `frontend/index.html`

**Action:** Bump all 4 build-marker sync points to the next letter after the current value (check the file first — should be `20260720r` after quick-260720-prv, bump to `20260720s`).

**Verify:** standard 4-occurrences-of-new/0-of-old grep check.

**Done when:** verified.

## Notes

Pure frontend fix, no backend/DB changes. Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is.

Before considering this done, mentally trace through a real published blogger's actual `page_url` value (e.g. `https://t.me/some_bot?startapp=abc123`) against the new regex to confirm it correctly extracts `abc123` — this was exactly the kind of "assumed a field exists without checking" mistake that caused the original bug, so double-check this fix against the REAL shape of `page_url`, not just an assumption.
