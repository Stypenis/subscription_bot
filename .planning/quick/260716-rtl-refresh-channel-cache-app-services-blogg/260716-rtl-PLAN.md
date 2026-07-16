---
phase: quick-260716-rtl
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/db/models.py
  - alembic/versions/*_add_channel_photo_file_unique_id.py
  - app/services/blogger_service.py
  - tests/test_settings_and_gate.py
autonomous: true
requirements: [QUICK-260716-rtl]
must_haves:
  truths:
    - "Opening Settings when the channel photo is UNCHANGED no longer triggers bot.get_file()/bot.download_file() — Settings loads without the photo-download latency introduced in r7d"
    - "When the channel photo actually changes on Telegram, the new bytes are still downloaded and persisted, and /media/channel/{chat_id} serves the new image on next load"
    - "The channel title still re-syncs from get_chat on every Settings load, exactly as before"
    - "A mid-fetch Telegram failure/timeout still leaves the cached title/photo/uid intact and never 500s Settings (T-r7d-02 preserved)"
  artifacts:
    - "app/db/models.py: Blogger.channel_photo_file_unique_id column"
    - "alembic migration adding bloggers.channel_photo_file_unique_id (down_revision 0d6b01f0aa8d)"
    - "app/services/blogger_service.py: refresh_channel_cache gated on big_file_unique_id"
  key_links:
    - "chat.photo.big_file_unique_id (stable) compared against blogger.channel_photo_file_unique_id BEFORE get_file/download_file"
---

<objective>
Optimize refresh_channel_cache() (app/services/blogger_service.py ~line 252-292) so it stops re-downloading the full channel photo bytes on EVERY GET /api/blogger/settings load. Today it unconditionally calls bot.get_file() + bot.download_file() whenever the channel has a photo, adding visible loading latency to every Settings open (regression introduced in quick-260716-r7d; Settings used to load instantly from the DB cache).

The fix uses Telegram's stable ChatPhoto.big_file_unique_id (verified present on the installed aiogram ChatPhoto type — it accompanies the big_file_id this code already downloads, and only changes when the actual photo changes). Persist the last-seen value in a new Blogger.channel_photo_file_unique_id column, and in refresh_channel_cache compare it — after the cheap get_chat() — BEFORE any get_file/download_file. Only download+persist new bytes when the unique id differs (which also covers has-photo to no-photo transitions, since None vs a real id differs). The title comparison/refresh (already cheap, from get_chat alone) stays on every load.

Purpose: remove per-load photo-download latency without breaking live title refresh or the fail-safe.
Output: new column + Alembic migration, gated refresh_channel_cache, and tests proving the download is skipped when the photo is unchanged.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@app/services/blogger_service.py
@app/db/models.py
@tests/test_settings_and_gate.py
@alembic/versions/ec13a7894b5c_add_subscription_ended_at_column.py

Verified facts (do not re-derive):
- aiogram ChatPhoto exposes big_file_unique_id: str (and small_file_unique_id) — stable, changes only when the photo changes. The code downloads chat.photo.big_file_id, so compare chat.photo.big_file_unique_id (the BIG variant, matching the downloaded file).
- Current Alembic head revision is 0d6b01f0aa8d (add_platform_invoices_table_and_payment_). The new migration's down_revision must be 0d6b01f0aa8d.
- Migration style: single op.add_column('bloggers', sa.Column(..., nullable=True)) — see the referenced ec13a7894b5c migration and 64e89ac14fea (which added the channel_photo columns).
- fetch_and_cache_channel (~line 219-249) is the onboarding cache-once path — MUST stay untouched.
- app/api/blogger.py's _refresh_channel_cache wrapper (asyncio.wait_for timeout=3.0 fail-safe) is untouched by this plan. No frontend changes.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Add channel_photo_file_unique_id column to Blogger model + Alembic migration</name>
  <files>app/db/models.py, alembic/versions/*_add_channel_photo_file_unique_id.py</files>
  <action>
In app/db/models.py, in the Blogger model, add a nullable String column channel_photo_file_unique_id directly after the existing channel_photo_content_type column (line 48), keeping the four channel-cache columns grouped. Declare it as: channel_photo_file_unique_id: Mapped[str | None] = mapped_column(String, nullable=True). Add a brief comment noting it stores the last-seen Telegram ChatPhoto big_file_unique_id used by refresh_channel_cache to skip re-downloading unchanged photos. Do NOT touch fetch_and_cache_channel or any other model.

Create the Alembic migration via the CLI so the revision id and down_revision are wired to the current head automatically (does NOT require a DB connection): run .venv/bin/alembic revision -m "add channel_photo_file_unique_id to blogger". Then edit the generated file to fill in the body, matching the established single-column pattern (see alembic/versions/ec13a7894b5c migration):
  - upgrade(): op.add_column('bloggers', sa.Column('channel_photo_file_unique_id', sa.String(), nullable=True))
  - downgrade(): op.drop_column('bloggers', 'channel_photo_file_unique_id')
Confirm the generated file's down_revision is 0d6b01f0aa8d (the current head). If alembic revision is unavailable, hand-write the file mirroring ec13a7894b5c with a fresh 12-hex revision id and down_revision set to 0d6b01f0aa8d.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && grep -q channel_photo_file_unique_id app/db/models.py && grep -rl channel_photo_file_unique_id alembic/versions/ | head -1 && grep -rl "0d6b01f0aa8d" alembic/versions/ | head -1 && .venv/bin/python -c "import app.db.models"</automated>
  </verify>
  <done>Blogger model has the new nullable channel_photo_file_unique_id column; a new migration in alembic/versions/ adds it to bloggers with down_revision 0d6b01f0aa8d; models import cleanly.</done>
</task>

<task type="auto">
  <name>Task 2: Gate refresh_channel_cache on big_file_unique_id before downloading</name>
  <files>app/services/blogger_service.py</files>
  <action>
Rewrite ONLY the body of refresh_channel_cache (~line 252-292). Keep its signature and the invariant that ALL network I/O completes into locals BEFORE any DB write (T-r7d-02). New logic:
  1. chat = await bot.get_chat(chat_id) and title = chat.title or f"Канал {chat_id}" — unchanged, still every load.
  2. Compute new_uid = chat.photo.big_file_unique_id if chat.photo else None.
  3. Compute photo_changed = new_uid != blogger.channel_photo_file_unique_id. This one comparison covers all cases: same photo (equal uids to skip), changed photo (different uids to re-download), photo added (None to uid), photo removed (uid to None).
  4. Only when photo_changed is True AND chat.photo is present, call bot.get_file(chat.photo.big_file_id) + bot.download_file(...) into a local photo_bytes and set content_type = "image/jpeg". When photo_changed is True but chat.photo is None (photo removed), set photo_bytes = None and content_type = None. When photo_changed is False, do NOT call get_file/download_file at all — this is the whole point of the optimization.
  5. Compute title_changed = blogger.channel_title != title. If neither title_changed nor photo_changed, return (no DB write, as today).
  6. On write: always update blogger.channel_title = title. Only when photo_changed, also update blogger.channel_photo = photo_bytes, blogger.channel_photo_content_type = content_type, and blogger.channel_photo_file_unique_id = new_uid. Then session.add/commit/refresh as today.
Update the docstring to describe the file_unique_id gate (photo bytes are only re-downloaded when the stable unique id changes; title still refreshes every load). Do NOT change fetch_and_cache_channel. Do NOT change app/api/blogger.py.
Note: rows cached before this migration have channel_photo_file_unique_id = NULL, so their first Settings load after deploy re-downloads once to backfill the uid, then skips on every subsequent unchanged load — an acceptable one-time cost.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && grep -q big_file_unique_id app/services/blogger_service.py && grep -q channel_photo_file_unique_id app/services/blogger_service.py && .venv/bin/python -c "import ast; ast.parse(open('app/services/blogger_service.py').read())"</automated>
  </verify>
  <done>refresh_channel_cache only calls get_file/download_file when chat.photo.big_file_unique_id differs from the stored channel_photo_file_unique_id; title still refreshes every load; fetch_and_cache_channel unchanged; module parses.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Tests — photo-unchanged skips download, photo-changed downloads + persists uid</name>
  <files>tests/test_settings_and_gate.py</files>
  <behavior>
    - When a channel photo exists and big_file_unique_id matches the stored channel_photo_file_unique_id, GET /api/blogger/settings does NOT await bot.get_file (regression guard for the r7d latency bug). Title still refreshes.
    - When big_file_unique_id differs, bot.get_file/bot.download_file ARE awaited, and the new photo bytes + content_type + channel_photo_file_unique_id are persisted to the Blogger row.
    - Existing r7d tests (title-refresh, fail-safe-serves-cached, no-channel-skips) still pass unchanged.
  </behavior>
  <action>
In tests/test_settings_and_gate.py, extend the existing _seed_channel_cache helper (~line 428) with optional keyword params photo_bytes: bytes | None = None, content_type: str | None = None, and file_unique_id: str | None = None, defaulting to None so all existing callers keep their current behavior; when provided, seed blogger.channel_photo, blogger.channel_photo_content_type, and blogger.channel_photo_file_unique_id respectively.

Add two async tests mirroring the structure of the existing test_settings_refreshes_channel_title_on_load (same client/valid_init_data/monkeypatch fixtures, same channel_service.is_still_admin AsyncMock(return_value=True), same /api/blogger/channels warm-up call, unique telegram_user_id/chat_id per test):
  1. test_settings_skips_photo_download_when_unique_id_unchanged: seed the blogger with photo_bytes=b"OLDBYTES", content_type="image/jpeg", file_unique_id="UID_SAME". Mock bot.get_chat to return types.SimpleNamespace(title="Новое имя", photo=types.SimpleNamespace(big_file_id="BIGID", big_file_unique_id="UID_SAME")). Mock bot.get_file as an AsyncMock and bot.download_file as an AsyncMock. GET /api/blogger/settings -> assert 200, assert response channel_title == "Новое имя" (title still refreshed), and assert bot.get_file.assert_not_awaited() and bot.download_file.assert_not_awaited() (the download is skipped). This is the core regression guard.
  2. test_settings_downloads_and_persists_when_unique_id_changed: seed the blogger with photo_bytes=b"OLDBYTES", content_type="image/jpeg", file_unique_id="UID_OLD". Mock bot.get_chat to return photo=types.SimpleNamespace(big_file_id="NEWBIGID", big_file_unique_id="UID_NEW"). Mock bot.get_file as AsyncMock(return_value=types.SimpleNamespace(file_path="new/path.jpg")) and bot.download_file as AsyncMock returning an object whose .read() yields b"NEWBYTES" (e.g. types.SimpleNamespace(read=lambda: b"NEWBYTES")). GET /api/blogger/settings -> assert 200, assert bot.get_file.assert_awaited(), then re-query the Blogger row and assert channel_photo == b"NEWBYTES" and channel_photo_file_unique_id == "UID_NEW".

Keep the imports (types, unittest.mock.AsyncMock) local to each test as the existing refresh tests do.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && .venv/bin/python -m pytest tests/test_settings_and_gate.py -q 2>&1 | tail -15</automated>
  </verify>
  <done>The two new tests pass — proving the photo download is skipped when big_file_unique_id is unchanged and performed+persisted when it changes — and the full tests/test_settings_and_gate.py suite (including the three prior r7d tests) passes with no regressions.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| bot to Telegram API | get_chat/get_file/download_file network calls made inside a GET request handler; can hang, error, or return unexpected shapes |
| refresh to DB | refresh_channel_cache commits cached channel fields to Postgres |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-r7d-02 | Denial of Service | refresh_channel_cache mid-fetch failure/cancellation | medium | mitigate | All network I/O (get_chat, and get_file/download_file when downloaded) completes into locals BEFORE any DB write, so a wait_for timeout leaves cached title/photo/uid intact (carried forward from r7d, preserved by Task 2) |
| T-rtl-01 | Denial of Service | per-load photo re-download latency | medium | mitigate | Task 2 gates get_file/download_file on big_file_unique_id so the expensive download only runs when the photo actually changed — removes the per-load latency regression |
| T-rtl-02 | Tampering | stale/incorrect cached photo after change | low | mitigate | big_file_unique_id is Telegram-authoritative and changes with the photo; channel_photo_file_unique_id is persisted only alongside the new bytes, so cache and uid never drift apart |
</threat_model>

<verification>
- .venv/bin/python -m pytest tests/test_settings_and_gate.py -q passes (two new tests + three prior r7d tests, no regressions).
- grep confirms channel_photo_file_unique_id in app/db/models.py, in a new alembic migration (down_revision 0d6b01f0aa8d), and referenced in app/services/blogger_service.py.
- fetch_and_cache_channel (~line 219-249) and app/api/blogger.py remain unmodified.
</verification>

<success_criteria>
- refresh_channel_cache skips bot.get_file/bot.download_file when chat.photo.big_file_unique_id equals the stored channel_photo_file_unique_id (proven by test_settings_skips_photo_download_when_unique_id_unchanged).
- A changed photo is still downloaded and persisted with its new uid (proven by test_settings_downloads_and_persists_when_unique_id_changed).
- Channel title still refreshes on every Settings load; fail-safe and no-channel-skip behavior unchanged.
- New nullable column + Alembic migration present; no frontend or fetch_and_cache_channel changes.
</success_criteria>

<output>
Create .planning/quick/260716-rtl-refresh-channel-cache-app-services-blogg/260716-rtl-SUMMARY.md when done.
</output>
