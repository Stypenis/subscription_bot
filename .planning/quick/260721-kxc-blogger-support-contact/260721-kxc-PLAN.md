---
quick_id: 260721-kxc
description: Add a way for a BLOGGER to contact the platform admin from inside the app. Today the only "Написать в поддержку" entry points are the three SUBSCRIBER screens (Payment/Status/Subscription), wired at frontend/app.js line 1670 ([paymentSupportLink, statusSupportLink, subscriptionSupportLink].forEach), and the subscriber flow (support_service.submit_support_message) forwards a subscriber's message TO the blogger they follow, with a reply-relay (SupportMessage.forwarded_message_id matched back in handlers.on_support_reply). The blogger's own Settings screen has NO support entry at all — a blogger cannot tell the platform admin "something is broken". Fix: add a 7th row to #settings-list (frontend/index.html:174) that opens the EXISTING #support-section screen in a new "blogger" mode and, on submit, forwards a freeform text message to settings.platform_admin_telegram_id via the bot — the SAME recipient targeting billing_service.submit_commission_receipt already uses (app/services/billing_service.py:354 `if settings.platform_admin_telegram_id is not None`), but for a general help message, not a payment receipt. ONE-WAY only, NO reply-relay (the admin follows up with the blogger directly). New minimal BloggerSupportMessage table + Alembic migration (persist-before-notify, so a Telegram send failure never loses the message). New service function submit_blogger_support_message in support_service.py. New POST /api/blogger/support endpoint. Frontend reuses the support screen verbatim via a supportContext flag (mirrors the existing previewMode flag pattern). No rate-limit (admin-directed, low volume — do NOT copy SUPPORT_RATE_LIMIT_WINDOW).
date: 2026-07-21
---

# Quick Task 260721-kxc: Blogger → platform-admin support contact

## Context

A real, previously-undiscovered gap confirmed by reading the code directly this session (not guessed): there is currently **no way for a blogger to report a problem to the platform admin from inside the app.**

**Confirmed live facts (re-verified against the current files, exact line numbers):**

- **The only support entry points are subscriber-facing.** `frontend/index.html:534` `#support-section` and its "Написать в поддержку" links live only on Payment / Status / Subscription-detail. Their click handlers are wired in `frontend/app.js:1670`:
  `[paymentSupportLink, statusSupportLink, subscriptionSupportLink].forEach(function (link) { ... link.addEventListener("click", openSupportScreen); });`
  Settings (`#settings-list`, `frontend/index.html:174`) has no equivalent row.
- **The subscriber support flow is NOT reusable as-is.** `app/services/support_service.py::submit_support_message` (line 91) sends a subscriber's message TO the blogger they subscribe to (resolved via `blogger_slug`), and stores `SupportMessage.forwarded_message_id` so `app/bot/handlers.py::on_support_reply` can relay the blogger's native Telegram reply back. That reply-matching path authorizes replies by looking up `Blogger.telegram_user_id == blogger_telegram_id` — the platform admin's telegram id generally does NOT correspond to any Blogger row, so reusing this table/relay for blogger→admin would misfire. Recipient concept is fundamentally different.
- **The correct precedent to copy is the recipient-targeting only.** `app/services/billing_service.py::submit_commission_receipt` (line 270) persists first, then at line 354 sends a review DM to `settings.platform_admin_telegram_id` guarded by `if settings.platform_admin_telegram_id is not None:`. Copy that *targeting* idea, NOT its schema (it's a Payment/receipt, not freeform text).

**Config location (verified):** `app/config.py:26` — `platform_admin_telegram_id: int | None = None` (accessed as `settings.platform_admin_telegram_id`).

**Send helper (verified):** `app/services/subscription_service.py:302` — `async def _send_with_retry_once(bot, telegram_user_id, text) -> Message | None`. This is the best-effort text-send used everywhere for persist-then-notify (returns `None` on failure, never raises out).

**Blogger resolution precedent (verified):** `app/services/billing_service.py:249` — `_resolve_blogger_by_telegram_id(session, telegram_user_id)` (selects `Blogger` where `Blogger.telegram_user_id == telegram_user_id`). `support_service.py` currently only has `_resolve_blogger_by_slug` — a telegram-id variant must be added.

**Migration auto-applies on deploy (verified):** `railway.json:7` `startCommand` is `alembic upgrade head && uvicorn ...` — a normal `railway up --service web` runs the migration on production automatically. Confirm the deploy logs show it applied; no separate manual production-migration command is needed.

**Baseline test count (verified this session):** `PYTHONPATH=. .venv/bin/pytest -q` → **142 passed**.

## Scope decisions (already made — implement, do NOT re-litigate)

1. **One-way only, NO reply-relay.** The user asked "куда блогеру написать" — a one-way forward to the admin is enough for this MVP. Do NOT build message-matching / reply-relay infrastructure mirroring `on_support_reply`. The admin (this platform's operator) follows up with the blogger directly.
2. **New minimal DB table** `BloggerSupportMessage` (id, blogger_id FK → bloggers.id, message_text, created_at) — NOT a reuse of `SupportMessage` (its subscriber_id/forwarded_message_id/reply-relay columns are a semantically wrong fit). Persist the row BEFORE the Telegram send (this project's consistent persist→notify pattern — a send failure must never lose the message). Requires an Alembic migration.
3. **New service function** `submit_blogger_support_message` — extend `app/services/support_service.py` (prefer extending over a new module). No rate-limit (admin-directed, far lower volume than the subscriber→blogger spam risk that motivated `SUPPORT_RATE_LIMIT_WINDOW` — do NOT copy that constraint).
4. **New endpoint** `POST /api/blogger/support` in `app/api/blogger.py`, body `{message_text}`, calls the service with `auth.telegram_user_id`. Validation: non-empty + `max_length=500` (mirror the subscriber `SupportMessageIn` bound and the `#support-input maxlength="500"` in index.html:540).
5. **Frontend reuses the EXISTING `#support-section` screen verbatim** via a new `supportContext` flag (`"subscriber"` = existing, unchanged | `"blogger"` = new), mirroring how `previewMode` (app.js:251) already does "same screen, different behavior". The blogger path must NOT disturb any of the 3 existing subscriber entry points.
6. **New Settings row** — a 7th `<li class="list-row">` in `#settings-list`, following `#settings-profile-preview-row` (index.html:202-206, the simplest precedent: icon + name + chevron, no `.list-row__value`). Needs one NEW color token (support/help is a genuinely new semantic concept; all 6 existing `--color-tile-*-bg` tokens are claimed for price/about/link/dashboard/payment/profile).

## The exact integration points (re-verified against the live files)

**The 6 existing tile colors** (`frontend/styles.css:55-60`) — the new token must not clash:
| token | hex | concept |
|-------|-----|---------|
| `--color-tile-price-bg` | `#007AFF` | Цена (blue) |
| `--color-tile-about-bg` | `#34C759` | О себе (green) |
| `--color-tile-link-bg` | `#FF9500` | Ссылка (orange) |
| `--color-tile-dashboard-bg` | `#5856D6` | Дашборд (indigo) |
| `--color-tile-payment-bg` | `#30B0C7` | Приём оплат (teal) |
| `--color-tile-profile-bg` | `#FF2D55` | Мой профиль (pink) |

**Chosen new token:** `--color-tile-support-bg: #8E8E93` — iOS system gray, distinct from all 6 above (no blue/green/orange/indigo/teal/pink collision), a conventional neutral for "help/support". Add it after `--color-tile-profile-bg` (styles.css:60), and its `.list-row__icon--support { background: var(--color-tile-support-bg); }` rule after the `--profile` icon rule (styles.css:831-833).

**Icon-color rules block:** `frontend/styles.css:811-833` (`.list-row__icon--price` … `--profile`). Append `.list-row__icon--support` here.

**app.js support flow (all verified):**
- Support DOM refs: lines 196-217 (`paymentSupportLink`/`statusSupportLink`/`subscriptionSupportLink`/`supportSection`/`supportInput`/`supportSubmitButton`).
- `previewMode` flag declared at line 251 (pattern to mirror for the new `supportContext`).
- `supportReturnScreen` declared at line 269.
- `openSupportScreen()` at lines 1648-1668 — **guards `if (!subscriberSlug) return;` at 1649** (a blogger has no `subscriberSlug`, so the blogger entry CANNOT reuse this function as-is), sets `supportReturnScreen = currentScreen`, sets the header title, resets input/counter/error, `showScreen("support")`.
- Subscriber entry links `forEach` at lines 1670-1674.
- Submit handler at lines 1676-1727+ — posts to `/api/subscriber/support?blogger_slug=...` with `{message_text}`, handles 429, on success `goBack()`.
- `goBack()` support branch at lines 485-489: `showScreen(supportReturnScreen || "payment")` — so if the blogger opener sets `supportReturnScreen = "settings"`, back/submit-success both return to Settings with no new goBack branch needed.

**Build markers (verified):** `frontend/index.html` lines **6** (`<meta name="app-build" content="20260721a" />`), **12** (`styles.css?v=20260721a`), **554** (`build 20260721a` marker div), **557** (`app.js?v=20260721a`). Current value `20260721a` → bump all four to `20260721b`.

**Test files to mirror:** `tests/test_support.py` (subscriber-support style), `tests/test_billing.py` (platform-admin-DM mocking pattern).

---

## Tasks (single wave, run in order)

### Task 1 — Backend: model + migration + service + endpoint + tests

**Files:** `app/db/models.py`, `app/api/schemas.py`, `app/api/blogger.py`, `app/services/support_service.py`, a new `alembic/versions/*_add_blogger_support_messages_table.py`, `tests/test_support.py`

**Action:**
1. **Model** — add `BloggerSupportMessage(Base)` to `app/db/models.py` near the existing `SupportMessage` class (line 369). Columns: `id` (pk), `blogger_id: Mapped[int] = mapped_column(ForeignKey("bloggers.id"), nullable=False, index=True)`, `message_text: Mapped[str] = mapped_column(String, nullable=False)`, `created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)`. `__tablename__ = "blogger_support_messages"`. NO subscriber_id, NO forwarded_message_id, NO reply-relay columns, NO relationship needed (one-way, never read back for a reply). Write a short docstring stating this is a one-way blogger→platform-admin message, persisted before the best-effort DM, never part of a reply-relay.
2. **Migration** — `.venv/bin/alembic revision --autogenerate -m "add blogger_support_messages table"`, then review the generated file (confirm it only creates the one additive table + its index, nothing destructive; add a matching `downgrade()` that drops the table). Follow the additive-nullable/new-table precedent of `a0206f2dc0b2` / `5aec6a53332d`.
3. **Schema** — add to `app/api/schemas.py` a `BloggerSupportMessageIn(BaseModel)` with `message_text: str = Field(max_length=500)` (mirror `SupportMessageIn` at line 271). Reuse the existing `SupportMessageOut(sent: bool)` (line 282) for the response.
4. **Service** — add to `app/services/support_service.py`:
   - `_resolve_blogger_by_telegram_id(session, telegram_user_id) -> Blogger | None` mirroring `billing_service._resolve_blogger_by_telegram_id` (select `Blogger` where `telegram_user_id` matches).
   - `async def submit_blogger_support_message(session, bot, *, blogger_telegram_id, message_text) -> BloggerSupportMessage`. Resolve the blogger (raise the module's `NoTargetBloggerError` if not found), construct + `session.add` + `commit` + `refresh` the `BloggerSupportMessage` row FIRST, then send the DM: guard `if settings.platform_admin_telegram_id is not None:` and call `subscription_service._send_with_retry_once(bot, settings.platform_admin_telegram_id, text)`. The DM text must identify the blogger by `channel_title` (fall back to a generic label if null) AND `blogger.telegram_user_id` (this MVP's Blogger model stores no Telegram username — same precedent noted in `billing_service.COMMISSION_REVIEW_TEXT_TEMPLATE`), plus the message text. Add a module-level text template constant for it. Import `settings` from `app.config` and `BloggerSupportMessage` from `app.db.models`. Do NOT add any rate-limit check.
5. **Endpoint** — add `@blogger_router.post("/support")` in `app/api/blogger.py` shaped like `change_price` (line 259): `payload: BloggerSupportMessageIn`, `auth = Depends(get_current_blogger)`, `session = Depends(get_session)`; call `support_service.submit_blogger_support_message(session, bot, blogger_telegram_id=auth.telegram_user_id, message_text=payload.message_text)`; map `support_service.NoTargetBloggerError` → `HTTPException(404, "Blogger not found")`; return `SupportMessageOut(sent=True)`. `bot` is already imported at `app/api/blogger.py:33`. Add `BloggerSupportMessageIn`, `SupportMessageOut` to the schema import block (lines 19-32).
6. **Tests** — add to `tests/test_support.py` (mirror its subscriber-support style + `tests/test_billing.py`'s admin-DM mocking):
   - persist-then-notify happy path: with `platform_admin_telegram_id` set + a mocked send, a `BloggerSupportMessage` row is committed AND the send targets `platform_admin_telegram_id` with text containing the blogger's channel_title/telegram_user_id and the message.
   - `platform_admin_telegram_id is None` guard: the row is still persisted and the function returns normally WITHOUT crashing and WITHOUT attempting a send.
   - blogger resolution: an unknown `blogger_telegram_id` raises `NoTargetBloggerError` (→ 404 at the endpoint).

**Verify:**
- `PYTHONPATH=. .venv/bin/pytest -q` → all pass, count = 142 + new tests (report the new total).
- Migration round-trip on a FRESH throwaway Postgres DB (NOT `subbot_test` — per 260720-rdt its `alembic_version` is stale vs its `create_all` schema and `upgrade head` fails there with DuplicateColumnError): create a fresh DB, `alembic upgrade head` → `alembic current` → `alembic downgrade -1` → `alembic upgrade head` all clean, and the `blogger_support_messages` table exists after. Drop the throwaway DB when done.

**Done when:** the new table, migration, schema, service function, and endpoint exist; new tests cover persist-then-notify + None-guard + resolution; full suite green; migration round-trips cleanly on a fresh DB.

---

### Task 2 — Frontend: Settings row + support-screen blogger mode + build markers

**Files:** `frontend/index.html`, `frontend/styles.css`, `frontend/app.js`

**Action:**
1. **styles.css** — add `--color-tile-support-bg: #8E8E93;` after line 60 (`--color-tile-profile-bg`), and `.list-row__icon--support { background: var(--color-tile-support-bg); }` after the `.list-row__icon--profile` rule (line 831-833).
2. **index.html** — add a 7th `<li class="list-row" id="settings-support-row">` to `#settings-list`, immediately after `#settings-profile-preview-row` (after line 206), following that row's EXACT structure: `<span class="list-row__icon list-row__icon--support" aria-hidden="true"><svg …></svg></span>` + `<span class="list-row__name">Написать в поддержку</span>` + the same chevron `<span class="list-row__chev">…</span>`. Hand-author a support glyph in the exact style of the sibling icons (single `viewBox="0 0 24 24" fill="currentColor"`, bold Material-style path, per the 260720-flt filled-icon precedent — re-read one existing settings icon's exact viewBox/fill convention before drawing) — a headset or question-mark-in-circle glyph.
3. **app.js** —
   - Declare a new `supportContext` variable (default `"subscriber"`) next to `previewMode` (line 251), mirroring that flag's declaration style.
   - Add a DOM ref for the new `#settings-support-row` alongside the other settings-row refs.
   - Add a blogger-specific opener (do NOT reuse `openSupportScreen`, which early-returns on `!subscriberSlug` at line 1649). It sets `supportContext = "blogger"`, `supportReturnScreen = "settings"`, sets the support header title to a generic "Поддержка" (`SCREEN_META.support.title`), resets input/counter/error (same reset lines as `openSupportScreen`), and `showScreen("support")`. Wire it to the `#settings-support-row` click.
   - In `openSupportScreen()` (the subscriber opener, 1648), set `supportContext = "subscriber"` at entry so the existing 3 entry points always restore subscriber mode.
   - In the submit handler (1676-1727+), branch on `supportContext`: when `"blogger"`, POST `/api/blogger/support` with `{message_text}` (no `blogger_slug` query param), and on success `goBack()` (returns to Settings via `supportReturnScreen`), with a suitable success alert (e.g. "Сообщение отправлено в поддержку."). The existing `"subscriber"` branch (subscriber POST + 429 handling + return to `supportReturnScreen`) must remain byte-for-byte unchanged in behavior — do not disturb the 3 subscriber entry points.
4. **Build markers** — bump all four `20260721a` → `20260721b` in `frontend/index.html` lines 6, 12, 554, 557.

**Verify:** `git diff --stat` shows only the 3 frontend files; grep confirms `20260721b` appears exactly 4× in index.html and `20260721a` no longer appears; the new `settings-support-row` / `--color-tile-support-bg` / `supportContext` identifiers are present.

**Done when:** the 7th Settings row renders with its own icon/color; the support screen opens in blogger mode from Settings and posts to `/api/blogger/support`; all 3 subscriber entry points still open in subscriber mode unchanged; build markers all read `20260721b`.

---

### Task 3 — Verify, deploy, document

**Files:** `frontend/*` / backend (no new edits expected), `.planning/quick/260721-kxc-blogger-support-contact/260721-kxc-SUMMARY.md`, `.planning/STATE.md`

**Action:**
1. **Full suite** once more: `PYTHONPATH=. .venv/bin/pytest -q` — green.
2. **Playwright functional check** (not just a screenshot — per the 260721-2xi / 260721-3ow functional-check precedent): confirm the new Settings row renders correctly in BOTH light and dark theme; then enter the support screen from it, type a message, submit, and confirm it returns to Settings (functionally, not just visually). Confirm the 3 existing subscriber entry points still open/submit/return correctly (regression guard).
3. **Deploy:** `railway up --service web`. The migration auto-applies via `railway.json`'s `alembic upgrade head` start command — confirm the deploy logs show the `blogger_support_messages` migration applying before considering it live (no separate manual production-migration command needed).
4. **Curl-confirm** the new build marker is live: `curl -s https://web-production-ce857.up.railway.app/index.html | grep 20260721b`.
5. **Document:** write `260721-kxc-SUMMARY.md` (what shipped, the one-way/no-reply-relay decision, the new table+migration id, the `#8E8E93` token choice + why it doesn't collide, the exact test-count delta, deploy/migration-log confirmation, and any Playwright findings). Add a row to the STATE.md "Quick Tasks Completed" table.

**Verify:** suite green; Playwright functional pass in both themes with subscriber paths unregressed; `railway up` exit 0 + migration seen in deploy logs; curl returns the `20260721b` marker; SUMMARY.md + STATE.md row present; changes committed.

**Done when:** feature is live on Railway with the migration applied, the blogger can send a support message that reaches `platform_admin_telegram_id`, subscriber support is unregressed, and the standard SUMMARY/STATE docs are updated.

## Notes

- **Persist-before-notify is mandatory** — the `BloggerSupportMessage` row commits before the DM send; a Telegram failure must leave the message recoverable in the DB.
- **No reply-relay, no rate-limit** — explicitly out of scope (see Scope decisions 1 & 3). Do not add `forwarded_message_id`, `on_support_reply`-style matching, or `SUPPORT_RATE_LIMIT_WINDOW`.
- **Do not disturb the subscriber support path** — the `#support-section` screen is reused by 3 existing subscriber entry points; the `supportContext` branch must leave all of them behaving exactly as before.
