# Quick Task 260803-ng7: Reorder onboarding: connect own bot before channel connection, so blogger only adds one bot as channel admin - Context

**Gathered:** 2026-08-03
**Status:** Ready for planning

<domain>
## Task Boundary

Reorder blogger onboarding so connecting the blogger's own subscriber-facing
bot (white-label, currently a later/optional step reached from Settings →
"Свой бот") happens BEFORE the "Подключение канала" (channel connection)
step, instead of after. Goal: a blogger should only ever add ONE bot as
channel administrator — their own — never Portal (the platform bot).

</domain>

<decisions>
## Implementation Decisions

### Legacy / already-onboarded bloggers
- No backward-compat fallback required. All current bloggers in this
  environment are test data — do not build a Portal-admin fallback path for
  bloggers who onboarded under the old order. `_refresh_channel_cache` and
  `_live_bot_is_admin` (app/api/blogger.py) can assume an active
  `BloggerBot` row always exists by the time they run, once this reorder
  ships. No `resolve_page_bot_username`-style fallback-to-platform-bot
  branch is needed for these two call sites.

### Step numbering
- Sequential numbering 1-7 across the whole onboarding, not two visually
  separate mini-flows. Own-bot setup (BotFather handoff, waiting, admin
  check) becomes Шаг 1-3, channel connection becomes Шаг 4, about/price/
  compliance become Шаг 5-7. Update all step subtitles accordingly
  (SCREEN_META in frontend/app.js and the equivalent `screen__label`/
  subtitle copy in index.html where step numbers are hardcoded).

### Own-bot connection is mandatory, no opt-out
- Every new blogger MUST connect their own bot — there is no "skip, stay on
  the shared Portal bot" path. This matches the project's Phase 5 decision
  (PROJECT.md line 69, confirmed with Вова 2026-08-01: "дополнительно
  подключает" read as universal, not optional). Do not add a skip button or
  an alternate "shared bot" onboarding branch.

### Claude's Discretion
- Exact wording of renumbered step subtitles/screen titles, as long as they
  follow the sequential 1-7 scheme above.
- Whether the existing "Свой бот" Settings entry point (for a blogger who
  wants to reconnect/replace their bot after initial onboarding) stays as
  the same screens reused, vs any copy tweaks needed there for consistency
  with the new onboarding-embedded flow — the reused Screens A-D
  (botSetupInstructions/botSetupWaiting/botSetupAdmin/botSetupDone) should
  need minimal to no changes since they are being relocated, not rebuilt.

</decisions>

<specifics>
## Specific Ideas

No specific visual/copy references given beyond the numbering scheme above —
open to standard approaches for exact subtitle wording.

</specifics>

<canonical_refs>
## Canonical References

- `.planning/PROJECT.md` line 69 — Phase 5 white-label architecture decision
  (confirmed with Вова 2026-08-01): platform bot stays the control-panel
  bot; each blogger additionally connects their own subscriber-facing bot.
- This session's prior quick tasks (260803-9ex, 260803-9td, and the
  gsd-fast support-routing fix) already established the pattern of
  resolving a blogger's own bot via `blogger_bot_service.get_blogger_bot()`
  instead of the hardcoded platform bot — same pattern applies here to
  `_refresh_channel_cache`/`_live_bot_is_admin` in `app/api/blogger.py`.

</canonical_refs>
