---
quick_id: 260720-prv
description: Add a "Мой профиль" Settings row that lets a blogger preview exactly what a subscriber sees after opening their invite link — read-only, real data, no state-mutating actions
date: 2026-07-20
---

# Quick Task 260720-prv: "Мой профиль" subscriber-view preview

## Context

User asked for a button like Telegram's own "Мой профиль" — from Settings, a blogger should be able to see exactly what a subscriber sees after following their invite link (the offer screen, and the subsequent payment-info screen with the real price and payment link).

**Confirmed via codebase reading (this session):** the subscriber-facing flow is entirely server-driven and screen-generic — `frontend/app.js`'s `loadSubscriberState()` calls `GET /api/subscriber/state?blogger_slug=X` and shows whichever screen the server names (`offer`, `payment`, or `status`), using the exact same markup/JS a real subscriber's session uses. There is no separate "preview" rendering path today — the most faithful and lowest-effort way to build this is to **reuse the real subscriber flow verbatim**, entered with the blogger's own slug, rather than building a parallel static mockup.

**Confirmed there is exactly ONE state-mutating action reachable from this flow:** the "Принимаю" button (`#offer-accept-button`) on the offer screen calls `POST /api/subscriber/accept-offer`, which permanently stamps `Subscriber.offer_accepted_at` (idempotent, never re-prompted once set, per that field's own docstring). **There is no in-app "pay" button anywhere** — receipt submission happens via a bot DM, not a Mini App UI element (confirmed via the payment-section's own HTML comment: "No file-upload widget here — receipt intake is a bot chat message"). So the only real self-mutation risk in this whole flow is that one Accept button — user explicitly asked (confirmed via a follow-up question) for this specific action to be preview-only/disabled, with the rest of the real flow shown as-is.

**User's decision (asked and confirmed):** preview-only — the "Принимаю" button must not actually call the API or record acceptance when a blogger is previewing their own offer. Everything else (offer text, payment screen's real price/payment-link/instructions) should render exactly as a real subscriber would see it.

<files_to_read>
- .planning/STATE.md (read recent entries for context on this session's other work — not directly related, but establishes current build-marker/deploy conventions to follow)
- ./.claude/CLAUDE.md (project guidelines — vanilla JS/CSS, no build step, theme-safe tokens)
- frontend/index.html (read `#settings-list` rows ~174-201 for the exact `.list-row`/icon-tile markup pattern to copy for the new "Мой профиль" row; read `#offer-section` ~275-287, `#offer-fulltext-section` ~289-306, and `#payment-section` ~308-330+ in full to understand exactly what needs a preview-banner insertion point)
- frontend/app.js — read in full before touching anything, specifically:
  - `loadSubscriberState()` / `enterSubscriberFlow()` (~2362-2391) — the real entry function this reuses
  - `resolveNonBloggerEntry()` / `initApp()` (~2404+) — confirms how blogger-vs-subscriber routing normally works, so the new preview entry point doesn't collide with it
  - the `offerAcceptButton` click handler (~1707-1730) — exactly what to intercept
  - `goBack()` (~447-500) — exactly where to add the new preview-exit branch
  - the Settings row click-handler wiring pattern for existing rows like `#settings-dashboard-row`/`#settings-payment-row` (search for their `addEventListener` calls) — copy this exact pattern for the new row
  - search for `var subscriberSlug` and every assignment to it, to understand the existing state variable this preview reuses
</files_to_read>

## Target implementation (design already decided from codebase research + user confirmation, do not re-derive)

**1. New Settings row** (`frontend/index.html`, inside `#settings-list`, after the existing 5 rows):
```html
<li class="list-row" id="settings-profile-preview-row">
  <span class="list-row__icon list-row__icon--profile" aria-hidden="true"><svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M12 12c2.76 0 5-2.24 5-5s-2.24-5-5-5-5 2.24-5 5 2.24 5 5 5zm0 2c-3.34 0-10 1.67-10 5v3h20v-3c0-3.33-6.66-5-10-5z"/></svg></span>
  <span class="list-row__name">Мой профиль</span>
  <span class="list-row__chev" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 6l6 6-6 6"/></svg></span>
</li>
```
(Filled person-icon SVG, matches this session's already-shipped filled-icon style from quick-260720-flt; chevron matches quick-260720-chv's SVG chevron — copy that exact markup, do not reintroduce a text-based `&#8250;`.)

**2. New CSS** (`frontend/styles.css`): add a `--color-tile-profile-bg` fixed token (pick a color visually distinct from the existing 5 tile colors — e.g. a pink/magenta `#FF2D55`, matching the existing fixed-hex-token convention at the `:root` block alongside `--color-tile-price-bg` etc.) and a `.list-row__icon--profile { background: var(--color-tile-profile-bg); }` rule, mirroring the other 5 icon-tile modifiers exactly.

**3. New preview-banner markup**, one instance inside `#offer-section` (right after the opening tag, before `.offer-hero`) and one inside `#payment-section` (same position), both `hidden` by default:
```html
<div class="preview-banner hidden" id="offer-preview-banner">
  👁 Вы видите эту страницу так же, как её видит подписчик. Кнопка «Принимаю» здесь не работает.
</div>
```
(id differs per section: `offer-preview-banner` / `payment-preview-banner`. New `.preview-banner` CSS rule — a small dismissible-looking but static top strip, theme-safe fixed colors, similar visual weight to the existing `.field-error`/hint-style elements — check `frontend/styles.css` for an existing hint/notice style to match rather than inventing a new visual language.)

**4. New JS state and entry function** (`frontend/app.js`):
```js
var previewMode = false; // true only while a blogger is viewing their own offer/payment screens read-only
```
```js
function enterProfilePreview() {
  apiFetch("/api/blogger/settings")
    .then(function (response) {
      if (!response.ok) { throw new Error("Request failed: " + response.status); }
      return response.json();
    })
    .then(function (data) {
      if (!data.slug) {
        if (tg && tg.showAlert) {
          tg.showAlert("Сначала опубликуйте страницу — тогда появится, что видят подписчики.");
        }
        return;
      }
      previewMode = true;
      subscriberSlug = data.slug;
      loadSubscriberState();
    })
    .catch(function () {
      if (tg && tg.showAlert) {
        tg.showAlert("Не удалось загрузить предпросмотр. Попробуйте ещё раз.");
      }
    });
}
```
Wire `#settings-profile-preview-row`'s click handler to call `enterProfilePreview()`, matching the exact `addEventListener` pattern already used by the other Settings rows (`hapticImpact`, etc. — copy whatever the neighboring rows already do).

**5. Show/hide the preview banners** — inside `loadSubscriberState()`'s `.then()` (where it currently branches on `data.screen` to call `showScreen(...)`), after each `showScreen` call, toggle the relevant banner's `hidden` class based on `previewMode`:
```js
document.getElementById("offer-preview-banner").classList.toggle("hidden", !previewMode || data.screen !== "offer");
document.getElementById("payment-preview-banner").classList.toggle("hidden", !previewMode || data.screen !== "payment");
```
(Adjust to match whatever the actual `data.screen` values are once confirmed by reading the code — the plan's assumption is `"offer"`/`"payment"`/`"status"` per the existing `loadSubscriberState` branches already read above.)

**6. Intercept the Accept button in preview mode** — inside the existing `offerAcceptButton` click handler, add a guard as the VERY FIRST line:
```js
if (previewMode) {
  hapticImpact("light");
  if (tg && tg.showAlert) {
    tg.showAlert("Это предпросмотр — в реальном приложении подписчик нажал бы «Принимаю» и перешёл к оплате.");
  }
  return;
}
```
(Do not call the real API, do not navigate screens, do not set `offerAcceptButton.disabled`.)

**7. Exit preview cleanly via `goBack()`** — add a new branch (matching the existing `else if (currentScreen === "dashboard") { ... }`-style branches):
```js
} else if (previewMode && (currentScreen === "offer" || currentScreen === "payment")) {
  previewMode = false;
  subscriberSlug = null;
  showScreen("settings");
}
```
Place this branch BEFORE the existing `currentScreen === "offerFulltext"` branch (which already correctly routes back to `"offer"` — that one must stay unchanged and unaffected by preview mode, since `offerFulltext` is reached via the "Открыть полный текст →" link from within offer, both in real and preview use).

**8. Defensive reset** — at the top of the REAL subscriber entry points (`enterSubscriberFlow()` and wherever `initApp()`/`resolveNonBloggerEntry()` ultimately calls into the subscriber flow for a genuine incoming subscriber), explicitly set `previewMode = false` before proceeding, so a stale preview session can never leak into a real subscriber's view if the same WebView instance were somehow reused (defensive, matches this codebase's existing belt-and-suspenders style seen elsewhere, e.g. quick-260717-k2p's redundant `list-style: none`).

**9. Cache-busting bump** — bump all 4 build-marker sync points in `frontend/index.html` to the next letter after whatever `260720-rdt`'s deploy leaves it at (check the CURRENT value in the file before choosing the next one — do not assume, another quick task may have already bumped it).

## Tasks

### Task 1: Add the Settings row, icon tile color, and preview-banner markup

**Files:** `frontend/index.html`, `frontend/styles.css`

**Action:** Add the new Settings row (§1), the new icon-tile color token + CSS rule (§2), and both preview-banner elements (§3) exactly as specified.

**Verify:**
```bash
grep -q 'id="settings-profile-preview-row"' frontend/index.html && \
grep -q 'id="offer-preview-banner"' frontend/index.html && \
grep -q 'id="payment-preview-banner"' frontend/index.html && \
grep -q '\-\-color-tile-profile-bg' frontend/styles.css && \
grep -q '\.list-row__icon--profile' frontend/styles.css && \
grep -q '\.preview-banner' frontend/styles.css
```

**Done when:** all checks pass.

### Task 2: Wire the preview entry point, banner visibility, and Accept-button guard in app.js

**Files:** `frontend/app.js`

**Action:** Add `previewMode` state, `enterProfilePreview()`, the click handler on the new Settings row, the banner-visibility toggle inside `loadSubscriberState()`, and the guard at the top of the `offerAcceptButton` click handler — exactly per §4/§5/§6 above.

**Verify:**
```bash
node --check frontend/app.js && \
grep -q "function enterProfilePreview" frontend/app.js && \
grep -q "var previewMode" frontend/app.js
```

**Done when:** both pass.

### Task 3: Wire preview-exit in goBack() and the defensive reset

**Files:** `frontend/app.js`

**Action:** Add the new `goBack()` branch (§7) in the correct position relative to the existing `offerFulltext` branch, and the defensive `previewMode = false` reset at real subscriber-entry points (§8).

**Verify:**
```bash
node --check frontend/app.js
```
Manually re-read the edited `goBack()` function afterward to confirm the new branch does not shadow or get shadowed by the existing `offerFulltext`/`subscription` branches (order matters in an if/else-if chain).

**Done when:** syntax passes and the branch ordering is confirmed correct by inspection.

### Task 4: Cache-busting bump

**Files:** `frontend/index.html`

**Action:** Bump all 4 build-marker sync points to the next letter in sequence, per §9 — check the current value first, do not assume.

**Verify:** standard 4-occurrences-of-new/0-of-old grep check, matching this session's established pattern.

**Done when:** verified.

## Notes

- This is entirely frontend (no backend/DB changes) — reuses existing `GET /api/blogger/settings` (for the slug) and the existing `GET /api/subscriber/state` (for the real screen content), both already-shipped endpoints.
- Run `PYTHONPATH=. .venv/bin/pytest -q` after — no backend files touched, should stay at whatever the current passing count is (this task may run concurrently with quick-260720-rdt which DOES touch the backend/adds a migration — if that task's changes aren't yet merged into your worktree's base, your test count may differ from the final number; that's expected, not a problem to fix here).
- Do not attempt to also preview the `status`/`subscription` screens (an EXISTING subscriber's cabinet view) — out of scope, the user's ask was specifically about what a NEW subscriber sees after following the invite link, which is the offer/payment path only.
