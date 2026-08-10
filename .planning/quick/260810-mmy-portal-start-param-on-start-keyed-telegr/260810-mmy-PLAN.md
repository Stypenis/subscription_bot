---
phase: 260810-mmy
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - app/db/models.py
  - alembic/versions/{new_revision}_add_acquisition_source_and_acquisition_touches.py
  - app/services/acquisition_service.py
  - app/bot/handlers.py
  - app/services/blogger_service.py
  - tests/test_acquisition_source.py
autonomous: true
requirements: [QUICK-260810-MMY]

must_haves:
  truths:
    - "A new user who opens the Portal platform bot via a tagged deep link (t.me/<PortalBot>?start=<label>) has that label persisted, keyed by their telegram_user_id, before they have any Blogger row."
    - "The Portal greeting message itself is byte-for-byte unchanged — same banner photo, same caption, same Открыть button — whether or not a deep-link payload was present."
    - "When that same Telegram user's Blogger row is created for the first time, the stored label lands in Blogger.acquisition_source and the temporary row is gone."
    - "A second/later /start with a different payload never overwrites an already-recorded first touch, and an already-existing Blogger never has its acquisition_source rewritten."
    - "A payload that is not Telegram's own deep-link charset (letters, digits, underscore, hyphen; 1-64 chars) is ignored entirely rather than stored, truncated, or mangled."
    - "The Mini App start_param-as-blogger-slug authorization path (blogger_service.resolve_own_blogger) behaves exactly as before — same slug lookup, same NoSuchBloggerError/NotBloggerOwnerError outcomes."
    - "Traffic arriving through a blogger's own white-label bot never writes an acquisition touch."
  artifacts:
    - "app/db/models.py — Blogger.acquisition_source column + AcquisitionTouch model"
    - "alembic/versions/*_add_acquisition_source_and_acquisition_touches.py"
    - "app/services/acquisition_service.py — normalize_source / record_touch / consume_touch"
    - "tests/test_acquisition_source.py"
  key_links:
    - "t.me/<PortalBot>?start=<label> -> CommandStart -> on_start(command=CommandObject) -> acquisition_service.record_touch -> acquisition_touches row"
    - "Mini App first API call -> blogger_service.get_or_create_blogger (row actually INSERTed) -> acquisition_service.consume_touch -> Blogger.acquisition_source"
    - "webhook_blogger_id is None guard in on_start -> the only gate separating platform-bot acquisition tracking from white-label bot traffic"
---

<objective>
Track where a brand-new blogger came from, for Portal (the platform bot) only.

Today `on_start` never looks at the `/start` payload at all — a deep link like
`t.me/PortalBot?start=instagram_bio` produces a `/start instagram_bio` message
whose argument is silently dropped. This plan reads that argument in the
platform branch, parks it keyed by `telegram_user_id` (the user has no
`Blogger` row yet at that moment), and moves it into a new
`Blogger.acquisition_source` column the first time that user's `Blogger` row
is actually created.

Purpose: give the project a real answer to "which channel produced this
blogger" without asking the blogger anything, and without touching any
existing behavior.

Output: one nullable column, one small temp table, one Alembic revision, one
new service module, two ~5-line call sites, one test file.

## Locked design decisions (chosen here, not left open)

These were decided during planning because this task ran without a discussion
phase. Each is load-bearing — the executor implements these, not variants.

- **D-mmy-01 — Where the payload is read: `CommandObject`, not manual text
  parsing.** Add `command: CommandObject | None = None` as a parameter of
  `on_start`. aiogram's `CommandStart()` filter already produces a
  `CommandObject` and injects it into the handler by keyword, so nothing about
  registration or dispatch changes. The `| None = None` default is required,
  not cosmetic: `tests/test_start_command.py` calls `handlers.on_start(message)`
  directly with no filter dispatch, and every one of those calls must keep
  working untouched.

- **D-mmy-02 — Temp storage is a Postgres table, not an in-process dict.**
  New `acquisition_touches` table (`telegram_user_id` unique, `source`,
  `created_at`). Rejected the in-memory-dict option: the gap between tapping
  a deep link and first opening the Mini App is unbounded (a user can return
  days later), and the Railway web process restarts on every deploy — an
  in-process dict silently loses exactly the attribution this task exists to
  capture. Cost of the chosen option is one ~40-byte row per touched user.

- **D-mmy-03 — First touch wins, via the codebase's existing idempotency
  pattern.** Insert with `on_conflict_do_nothing(constraint=...)`, the same
  shape `get_or_create_blogger` and `get_or_create_subscriber` already use.
  A user who taps three different tagged links keeps the first one. This
  matches the stated goal (source of *first* entry).

- **D-mmy-04 — Format is an opaque single label, allowlist-validated, no
  delimiter.** Accept only `[A-Za-z0-9_-]{1,64}` — which is exactly Telegram's
  own documented charset and length bound for a `start` deep-link payload.
  Anything else is ignored (not stored, not truncated, not sanitized-then-
  stored). No delimiter and no internal structure: the whole payload is one
  groupable label, so no parser is needed now or later, and the column stays
  directly usable in a `GROUP BY`. This allowlist is also the entire injection
  and storage-bound defense (see threat register).

- **D-mmy-05 — Transfer happens inside `get_or_create_blogger`, gated on an
  actual INSERT.** That function is the single funnel every `Blogger` row is
  born through (4 call sites in `app/api/blogger.py`, plus
  `resolve_own_blogger`'s no-slug fallback). Detect "this call really created
  the row" with `.on_conflict_do_nothing(...).returning(Blogger.id)` —
  Postgres returns no row on conflict — rather than by comparing timestamps
  or re-reading. Only a genuine creation consumes the touch, so an existing
  blogger's `acquisition_source` can never be rewritten later.

- **D-mmy-06 — Consumption is a single `DELETE ... RETURNING`.** Not
  read-then-delete: one statement is atomic, so two concurrent first-requests
  cannot both claim the same touch. Transfer means transfer — the temp row is
  removed once its value is in the `Blogger` row. Rows for users who never
  become bloggers are simply left in place; no TTL/cleanup job is in scope
  here (flagged in the threat register).

- **D-mmy-07 — Recording is gated on `webhook_blogger_id is None`, not on
  `blogger is None`.** These differ in exactly one case: a deleted blogger
  behind a still-live white-label bot, which falls through to the platform
  greeting. In that case the traffic is still a blogger's own bot, and its
  `/start` payload carries that blogger's semantics, not Portal's. Gating on
  `webhook_blogger_id is None` makes non-interference with the white-label
  branch structural rather than incidental.

## Explicit non-goals

- `blogger_service.resolve_own_blogger` is NOT touched. That function reads
  the Mini App `initData` `start_param` as a **blogger slug** for
  authorization. It is a different transport (Mini App `?startapp=`, not the
  bot `/start` message), a different value space (a `secrets.token_urlsafe(9)`
  slug), and a security-relevant path. This plan adds no code to it and
  changes no behavior in it; Task 3 adds a regression test that proves so.
- No frontend files change, so no build-marker bump is needed.
- No new packages. `requirements.txt` is untouched.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@app/bot/handlers.py
@app/services/blogger_service.py
@app/db/models.py
@tests/conftest.py
@tests/test_start_command.py
@tests/test_migrations.py
@alembic/versions/cbdc61cd4165_add_recipient_full_name_to_blogger.py

## Facts already established during planning — do not re-derive

- Current single Alembic head is **`2e324d5170b9`** (chain tail:
  `... -> 64c0a468db1e -> 66f2f9351e47 -> 2e324d5170b9`). The new revision's
  `down_revision` MUST be `'2e324d5170b9'`.
- `tests/test_migrations.py` pins `NEW_REVISION = "2e324d5170b9"` and asserts
  `revision.down_revision == "66f2f9351e47"` plus `len(heads) == 1`. Adding one
  linear revision keeps all three assertions true. **Do not repoint that
  file's `NEW_REVISION`** — its round-trip test is what proves the *previous*
  migration still works. The new revision gets its own chain assertion in the
  new test file instead.
- `app/db/models.py` already imports `BigInteger, Boolean, DateTime, ForeignKey,
  LargeBinary, String, UniqueConstraint, func` from `sqlalchemy`. A new model
  needs no new imports.
- Models are registered on `Base.metadata` purely by living in
  `app/db/models.py`; `tests/conftest.py::_prepare_schema` does
  `drop_all`/`create_all` per session and `_reset_tables` truncates every table
  before each test, so a new table needs zero conftest changes.
- The Blogger unique constraint is named `uq_bloggers_telegram_user_id`.
- Tests run against a real local Postgres (`subbot_test`), not SQLite — the
  `sqlalchemy.dialects.postgresql.insert` / `RETURNING` constructs below are
  exercised for real by the suite.
</context>

<tasks>

<task type="auto" tdd="true">
  <name>Task 1: Add acquisition_source column, AcquisitionTouch model, and the Alembic revision</name>
  <files>app/db/models.py, alembic/versions/{new_revision}_add_acquisition_source_and_acquisition_touches.py, tests/test_acquisition_source.py</files>
  <behavior>
    - Migration chain still has exactly one head after the new revision is added.
    - The new revision's `down_revision` is `2e324d5170b9`.
    - `upgrade()` then `downgrade()` against real Postgres round-trips cleanly: both `bloggers.acquisition_source` and the `acquisition_touches` table exist after upgrade and are gone after downgrade.
    - `tests/test_migrations.py` continues to pass unmodified.
  </behavior>
  <action>
Per D-mmy-02 and D-mmy-04, extend `app/db/models.py`:

1. On the `Blogger` class, add a nullable column `acquisition_source` typed
   `Mapped[str | None] = mapped_column(String(64), nullable=True)`. Place it
   near the other optional profile/compliance columns, above the
   `__table_args__` line. Nullable because every existing blogger predates
   this feature and there is no sensible backfill value — absent means
   unknown, not "direct". Width 64 mirrors Telegram's own deep-link payload
   bound, so the column can never hold a value the validator would reject.
   Add a short comment naming this quick task (260810-mmy) and stating that
   the value is the raw Portal `/start` deep-link payload, recorded once at
   row creation and never updated afterwards.

2. Add a new model `AcquisitionTouch` with `__tablename__ = "acquisition_touches"`:
   - `id: Mapped[int] = mapped_column(primary_key=True)`
   - `telegram_user_id: Mapped[int] = mapped_column(BigInteger, nullable=False)`
   - `source: Mapped[str] = mapped_column(String(64), nullable=False)`
   - `created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)`
   - `__table_args__ = (UniqueConstraint("telegram_user_id", name="uq_acquisition_touches_telegram_user_id"),)`

   Give it a docstring covering: this is a short-lived staging row for a
   Telegram user who has tapped a tagged Portal deep link but has no `Blogger`
   row yet; it is consumed and deleted the moment that user's `Blogger` row is
   created; the unique constraint is what implements first-touch-wins
   (D-mmy-03); and it is a Postgres table rather than process memory because
   the window between the deep-link tap and Mini App first open is unbounded
   and the web process restarts on every deploy (D-mmy-02).

Then create the Alembic revision. Prefer
`alembic revision --autogenerate -m "add acquisition_source and acquisition_touches"`
if the local Postgres is reachable and already at head; otherwise hand-write
the file following `cbdc61cd4165_add_recipient_full_name_to_blogger.py`'s exact
template (same header comment block, same `Union[str, Sequence[str], None]`
type annotations). Either way:

   - `down_revision` MUST be the string `'2e324d5170b9'`.
   - `upgrade()` does `op.add_column('bloggers', sa.Column('acquisition_source', sa.String(length=64), nullable=True))`
     and `op.create_table('acquisition_touches', ...)` with the four columns and
     the named unique constraint above.
   - `downgrade()` reverses both, dropping the table first, then the column.
   - Review the autogenerated body before keeping it — autogenerate may emit
     unrelated drift from earlier hand-edits; delete anything not listed here.

Finally, create `tests/test_acquisition_source.py` with a module docstring
naming this quick task, and add two migration tests to it, reusing
`tests/test_migrations.py`'s helper shape (`_alembic_config`, `ScriptDirectory`,
`MigrationContext` + `Operations` for the round trip, `information_schema`
queries for existence checks). Name them so `-k migration` selects both, e.g.
`test_migration_chain_has_single_head_and_chains_from_current_head` and
`test_acquisition_migration_round_trips_against_real_postgres`. Follow the
existing round-trip test's safety shape exactly: assert the schema objects
exist first, run `downgrade` inside a `try`, and restore with `upgrade` in a
`finally` so a mid-test failure cannot leave later tests in the session
running against a broken schema.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && python -m pytest tests/test_acquisition_source.py -x -q -k migration && python -m pytest tests/test_migrations.py -x -q && grep -c "down_revision.*2e324d5170b9" alembic/versions/*_add_acquisition_source_and_acquisition_touches.py</automated>
  </verify>
  <done>`Blogger.acquisition_source` and the `acquisition_touches` table exist in the models; a single new Alembic revision chains from `2e324d5170b9`; the chain still has one head; upgrade/downgrade round-trips against real Postgres; `tests/test_migrations.py` passes unmodified.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 2: Add acquisition_service and record the first touch in on_start's platform branch</name>
  <files>app/services/acquisition_service.py, app/bot/handlers.py, tests/test_acquisition_source.py</files>
  <behavior>
    - `normalize_source("instagram_bio")` returns `"instagram_bio"`; `normalize_source(None)`, `normalize_source("")`, `normalize_source("  ")`, `normalize_source("has space")`, `normalize_source("привет")`, and a 65-character value all return `None`.
    - Calling `on_start(message)` with a `CommandObject` carrying `args="instagram_bio"` and no `webhook_blogger_id` writes exactly one `acquisition_touches` row for that user with `source == "instagram_bio"`.
    - That same call still awaits `message.answer_photo` once, with `caption == handlers._WELCOME_TEXT` and the Открыть web_app button — the greeting is unchanged.
    - A second `on_start` for the same user with `args="telegram_ads"` leaves the stored source as `"instagram_bio"` (first touch wins).
    - `on_start(message)` with no `command` at all, or with `args=None`, writes no row and raises nothing.
    - `on_start(message, command=<args="instagram_bio">, webhook_blogger_id=<existing blogger id>)` writes no row — white-label traffic is never recorded.
    - `tests/test_start_command.py` passes completely unmodified.
  </behavior>
  <action>
Create `app/services/acquisition_service.py` — a new, dependency-light module
that imports only `re`, `logging`, SQLAlchemy pieces, and
`app.db.models.AcquisitionTouch`. Keeping it separate from
`blogger_service.py` is deliberate: both `app/bot/handlers.py` and
`app/services/blogger_service.py` need it, and a standalone module keeps that
dependency one-directional. Give the module a docstring explaining the
two-step flow it owns (park at `/start`, hand over at blogger creation) and
stating plainly that it has nothing to do with the Mini App `initData`
`start_param`, which is a blogger slug handled by `blogger_service`.

Contents:

1. A module-level compiled pattern implementing D-mmy-04's allowlist —
   letters, digits, underscore, hyphen, between 1 and 64 characters, anchored
   with `re.fullmatch`. Comment it as Telegram's own documented deep-link
   payload charset and length bound, and as the single validation and storage
   bound for this feature.

2. `def normalize_source(raw: str | None) -> str | None` — returns `None` for
   `None`; otherwise strips surrounding whitespace and returns the value only
   if it matches the pattern, `None` otherwise. Reject-not-repair: never
   truncate an over-long value and never strip disallowed characters out of a
   mixed value, because a partially-rewritten label is a silently wrong
   analytics record, which is worse than no record. Document that.

3. `async def record_touch(session, telegram_user_id: int, raw_source: str | None) -> str | None`
   — normalizes; returns `None` immediately if the result is `None`. Otherwise
   issues `insert(AcquisitionTouch).values(telegram_user_id=..., source=...)`
   using `sqlalchemy.dialects.postgresql.insert` with
   `.on_conflict_do_nothing(constraint="uq_acquisition_touches_telegram_user_id")`,
   then commits. This owns its own transaction because it is called standalone
   from the bot handler, matching how `get_or_create_blogger` and
   `get_or_create_subscriber` own theirs. Log at INFO with the user id and the
   normalized label so the live post-deploy check can be confirmed from
   Railway logs. Returns the normalized value (or `None`) for the caller's
   benefit; the handler ignores it.

4. `async def consume_touch(session, telegram_user_id: int) -> str | None`
   — executes a single `delete(AcquisitionTouch).where(AcquisitionTouch.telegram_user_id == telegram_user_id).returning(AcquisitionTouch.source)`
   and returns `scalar_one_or_none()`. Document per D-mmy-06 why this is one
   statement rather than a select followed by a delete (atomicity under two
   concurrent first requests) and — importantly — that this function
   deliberately does **not** commit: it runs as a sub-step inside
   `get_or_create_blogger`'s own transaction, which commits for it. A stray
   commit here would break that caller's atomicity.

Then wire it into `app/bot/handlers.py`:

- Extend the aiogram filters import to also bring in `CommandObject` alongside
  the existing `CommandStart`.
- Add `acquisition_service` to the existing `from app.services import (...)`
  grouped import.
- Change `on_start`'s signature to
  `async def on_start(message: Message, command: CommandObject | None = None, webhook_blogger_id: int | None = None) -> None:`.
  Keep `webhook_blogger_id` last and keep both defaults — per D-mmy-01 the
  existing direct-call tests pass neither.
- Immediately at the top of the function body, before the
  `webhook_blogger_id is not None` lookup, add the recording block guarded by
  `if webhook_blogger_id is None and command is not None:` — open an
  `async_session_maker()` session (same convention as the lookup just below)
  and await `acquisition_service.record_touch(session, message.from_user.id, command.args)`.
  Guard on `message.from_user` being present before reading `.id`.
  Wrap the whole block in a `try/except Exception` that logs a warning and
  continues: analytics must never be able to stop a user from receiving the
  greeting. Add a comment stating the D-mmy-07 rationale — why the gate is
  `webhook_blogger_id is None` and not `blogger is None`, naming the
  deleted-blogger fall-through as the case that distinguishes them — and a
  comment stating that this reads the bot `/start` payload, a different
  transport and value space from the Mini App slug that `blogger_service`
  handles.
- Change nothing else in `on_start`. The greeting text, banner bytes, keyboard
  construction, and both branches stay exactly as they are.

Add the behavior tests above to `tests/test_acquisition_source.py`. Follow
`tests/test_start_command.py`'s established style: `AsyncMock()` message
doubles, direct `await handlers.on_start(...)` calls bypassing filter
dispatch, `monkeypatch.setattr(handlers.settings, "public_base_url", ...)`,
and its `_seed_blogger` helper shape when a real `Blogger` row is needed for
the white-label case. Construct the injected command as a real
`CommandObject(command="start", args="instagram_bio", prefix="/")` rather than
a mock, so a future aiogram change to that dataclass surfaces here. Set
`message.from_user.id` explicitly on the mock. Read touch rows back with a
plain `select(AcquisitionTouch)` inside `async_session_maker()`.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && python -m pytest tests/test_acquisition_source.py tests/test_start_command.py -x -q && grep -c "webhook_blogger_id is None and command is not None" app/bot/handlers.py</automated>
  </verify>
  <done>`acquisition_service.py` exists with `normalize_source`/`record_touch`/`consume_touch`; a tagged Portal `/start` writes exactly one first-touch row; a malformed, absent, or repeat payload writes nothing new; white-label traffic writes nothing; `tests/test_start_command.py` passes with zero edits.</done>
</task>

<task type="auto" tdd="true">
  <name>Task 3: Transfer the touch into Blogger.acquisition_source at row creation, with non-interference regression guards</name>
  <files>app/services/blogger_service.py, tests/test_acquisition_source.py</files>
  <behavior>
    - Given a touch row for user U and no Blogger for U, `get_or_create_blogger(session, U)` returns a blogger whose `acquisition_source == "instagram_bio"`, and the `acquisition_touches` table no longer has a row for U.
    - Calling `get_or_create_blogger(session, U)` a second time returns the same blogger, still with `acquisition_source == "instagram_bio"`, and does not error on the now-absent touch row.
    - Given an already-existing Blogger for U with `acquisition_source` unset, inserting a fresh touch row and calling `get_or_create_blogger(session, U)` leaves `acquisition_source` as `None` and leaves the touch row in place — an existing blogger is never retro-attributed.
    - With no touch row at all, `get_or_create_blogger` creates a blogger with `acquisition_source is None` and raises nothing.
    - Regression guard: with a touch row present for user U, `resolve_own_blogger(session, U, "<U's slug>")` still returns U's blogger by slug; `resolve_own_blogger(session, U, "no-such-slug")` still raises `NoSuchBloggerError`; and `resolve_own_blogger(session, OTHER, "<U's slug>")` still raises `NotBloggerOwnerError`.
    - The full suite passes.
  </behavior>
  <action>
Per D-mmy-05 and D-mmy-06, modify only `get_or_create_blogger` in
`app/services/blogger_service.py`. Add `acquisition_service` to the existing
`from app.services import blogger_bot as blogger_bot_service` import area
(a plain `from app.services import acquisition_service` line is fine —
`acquisition_service` imports nothing from `blogger_service`, so there is no
cycle).

Rewrite the function body as:

- Execute the existing conflict-tolerant insert, but chain
  `.returning(Blogger.id)` onto it, and capture `scalar_one_or_none()` into a
  local such as `created_id`. Under Postgres, `on_conflict_do_nothing` returns
  no rows when the row already existed, so a non-`None` result is a precise,
  race-free "this call is what created the row" signal. Comment that this is
  the discriminator, and why a timestamp comparison or pre-read would be both
  racy and slower.
- Commit, then re-select the blogger exactly as today.
- Only when `created_id is not None`, await
  `acquisition_service.consume_touch(session, telegram_user_id)`; if it returns
  a non-`None` value, assign it to `blogger.acquisition_source`, `session.add`,
  `await session.commit()`, `await session.refresh(blogger)`. Log at INFO that
  the source was attributed to this blogger id.
- Return the blogger, as today.
- Update the function's docstring: keep the existing idempotency sentence and
  append that first-ever creation also claims any parked acquisition touch for
  this Telegram user, that this is creation-only so an existing blogger's
  source is immutable, and that the touch row is deleted on transfer.

Leave every other function in this file alone. In particular
`resolve_own_blogger` gets no new lines: its `start_param` is a **blogger
slug** from Mini App `initData`, and its slug lookup plus owner check are the
authorization boundary this task must not perturb. Its no-slug fallback picks
up the new behavior for free by calling `get_or_create_blogger`, which is
exactly the intended reach and no more.

Add the behavior tests above to `tests/test_acquisition_source.py`. For the
regression guards, seed a published blogger with a slug the way
`tests/test_publish.py` / `tests/test_settings_and_gate.py` already do rather
than hand-constructing ORM rows, and assert on the real exception types
imported from `blogger_service`. Add one structural guard alongside them: a
positive `grep`-equivalent assertion is not needed, but do assert in a comment
block or test name that these three cases are the non-interference contract,
so a future reader knows why they exist.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot && python -m pytest tests/test_acquisition_source.py -x -q && python -m pytest -q && test "$(grep -c 'Blogger.slug == start_param' app/services/blogger_service.py)" = "1"</automated>
  </verify>
  <done>A first-ever `get_or_create_blogger` claims and deletes the parked touch into `Blogger.acquisition_source`; repeat calls and pre-existing bloggers are never retro-attributed; `resolve_own_blogger`'s slug lookup and both of its error paths are proven unchanged; the full suite passes.</done>
</task>

</tasks>

<threat_model>
## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| Telegram user → Portal bot `/start` | Fully attacker-controlled payload string arrives from any Telegram account, unauthenticated, before any identity beyond `from_user.id` is established |
| Telegram user → Mini App `initData` | Pre-existing, HMAC-authenticated boundary — carries the blogger **slug**; this plan adds no code on this path |
| `acquisition_touches` row → `Blogger.acquisition_source` | Internal hand-off; the value crossing here was already allowlist-validated at the outer boundary |

## STRIDE Threat Register

| Threat ID | Category | Component | Severity | Disposition | Mitigation Plan |
|-----------|----------|-----------|----------|-------------|-----------------|
| T-mmy-01 | Tampering / Injection | `on_start` `/start` payload → `acquisition_touches.source` | medium | mitigate | `normalize_source`'s anchored `[A-Za-z0-9_-]{1,64}` allowlist (D-mmy-04) rejects rather than repairs; the value is bound through SQLAlchemy parameters, is `String(64)` in Postgres, and is never interpolated into the HTML-parse-mode greeting caption or any other rendered surface. Task 2 tests cover space, non-ASCII, empty, and over-length inputs. |
| T-mmy-02 | Denial of Service | `acquisition_touches` unbounded growth | low | accept | One row per unique Telegram user id, capped at 64 bytes of payload, and `on_conflict_do_nothing` means repeat `/start`s from the same account write nothing. Creating rows requires distinct real Telegram accounts. Accepted for this project's scale; no TTL/cleanup job is in scope — revisit only if the table is ever observed to be non-trivial. |
| T-mmy-03 | Elevation of Privilege | Interaction with `resolve_own_blogger`'s slug authorization | high | mitigate | Structural, not incidental: recording writes only into a separate table and only when `webhook_blogger_id is None` (D-mmy-07); consumption only ever sets an analytics-only column on a row being created for the already-identified user; `resolve_own_blogger` receives zero new lines. Task 3 adds three explicit regression tests (slug resolves, `NoSuchBloggerError`, `NotBloggerOwnerError`) that run with a touch row present. |
| T-mmy-04 | Spoofing | A user self-attributing a false source by crafting their own deep link | low | accept | Inherent to any self-reported acquisition tag and true of every referral-link scheme. The value is analytics-only — it grants nothing, gates nothing, and is read by no authorization path. |
| T-mmy-05 | Repudiation / data integrity | Wrong or overwritten attribution | low | mitigate | First-touch-wins at the unique constraint (D-mmy-03) plus creation-only transfer (D-mmy-05) make the recorded value write-once end to end. Reject-not-repair normalization means a stored label is always exactly what the user's link carried. |

No new packages are installed by this plan (`requirements.txt` untouched), so
no supply-chain (`T-*-SC`) legitimacy checkpoint applies.
</threat_model>

<verification>
Automated, run from the repo root with the local `subbot_test` Postgres up:

1. `python -m pytest tests/test_acquisition_source.py -q` — all new tests pass.
2. `python -m pytest -q` — full suite green with no regressions (287+ at last
   count; the new file adds to that number, it must not reduce it).
3. `python -m pytest tests/test_start_command.py tests/test_migrations.py -q`
   with `git diff --stat` showing **zero** changes to either file — the
   strongest available signal that neither the greeting nor the previous
   migration was disturbed.
4. `alembic heads` prints exactly one head.

Human live check after deploy (do this, it is the only thing the test suite
cannot prove):

1. Restart the backend — per STATE.md the dev uvicorn process does **not**
   run with `--reload`, so Python changes are otherwise silently ignored.
2. Apply the migration on Railway and confirm from `railway logs` that the
   revision applied (look for the `2e324d5170b9 -> <new_revision>` line).
3. From a Telegram account with no `Blogger` row, open
   `t.me/<PortalBot>?start=live_check_1`. Confirm the greeting looks exactly
   as before — banner photo, same text, Открыть button.
4. Confirm the INFO log line from `record_touch` appears in `railway logs`.
5. Tap Открыть to open the Mini App, then query production Postgres:
   `select telegram_user_id, acquisition_source from bloggers order by id desc limit 1;`
   should show `live_check_1`, and
   `select count(*) from acquisition_touches where telegram_user_id = <that id>;`
   should be `0`.
6. Confirm no regression on the untouched path: open an existing blogger's
   published page link (`t.me/<bot>?startapp=<slug>`) and confirm Settings
   still loads for its owner.
</verification>

<success_criteria>
- `Blogger.acquisition_source` (nullable `String(64)`) and the
  `acquisition_touches` table exist, created by one Alembic revision chaining
  from `2e324d5170b9`, with a single head and a verified upgrade/downgrade
  round trip.
- A tagged Portal deep link records exactly one first-touch row keyed by
  `telegram_user_id`; malformed, absent, repeat, and white-label-bot payloads
  record nothing.
- The Portal greeting is unchanged — `tests/test_start_command.py` passes with
  zero edits to that file.
- The parked source lands in `Blogger.acquisition_source` on first-ever
  blogger creation and the temp row is deleted; existing bloggers are never
  retro-attributed or overwritten.
- `blogger_service.resolve_own_blogger` has no new lines and three regression
  tests prove its slug lookup and both error paths are unchanged.
- Full test suite passes; no new dependencies.
</success_criteria>

<output>
Create `.planning/quick/260810-mmy-portal-start-param-on-start-keyed-telegr/260810-mmy-SUMMARY.md` when done.
</output>
