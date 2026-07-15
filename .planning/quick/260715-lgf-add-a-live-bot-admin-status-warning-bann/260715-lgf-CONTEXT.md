# Quick Task 260715-lgf: Add a live bot-admin-status warning banner to Settings - Context

**Gathered:** 2026-07-15
**Status:** Ready for planning

<domain>
## Task Boundary

Add a live bot-admin-status warning banner to Settings for an already-published channel. Once a channel is linked/published, Settings currently never re-checks whether the bot is still an admin there — it just shows the cached title/photo forever. Warn the blogger if the bot has lost admin rights on their channel, using the existing `channel_service.is_still_admin(bot, chat_id)` helper, checked live on every Settings load (not from a cached/stale DB row). Explicitly out of scope: any disconnect/unlink/relink/choose-a-different-channel flow — this is a warning banner only.

</domain>

<decisions>
## Implementation Decisions

### Fallback on API error/timeout
- If the live `is_still_admin()` Telegram API call fails or times out, treat the bot as **still admin** (fail-safe to `true`, do not show the warning). A transient network hiccup must never falsely alarm the blogger.

### Where to check
- Live admin-status check runs **only on the Settings screen**, not on Dashboard. Dashboard does not get an extra Telegram API round-trip for this.

### Claude's Discretion
- Exact banner copy/wording (draft something clear and non-alarmist, consistent with the existing compliance-banner's tone).
- Whether to add a short timeout to the `is_still_admin()` call itself (e.g. via `asyncio.wait_for`) so a genuinely hung Telegram API call can't stall the whole Settings response — implementer's call, but must resolve to "still admin" (per the fallback decision above) if it times out.

</decisions>

<specifics>
## Specific Ideas

No specific UI mockup — reuse the existing `#compliance-banner` visual pattern (card-style warning banner) but visually distinct/labeled for this different problem (bot-admin-lost, not payments-not-configured). Draft copy along the lines of: "Бот больше не администратор канала — доступ подписчикам не выдаётся и не отзывается. Верните боту права администратора канала, чтобы восстановить работу."

</specifics>

<canonical_refs>
## Canonical References

No external specs — requirements fully captured in decisions above. Relevant existing code: `app/services/channel_service.py::is_still_admin()`, `app/bot/handlers.py::bot_demoted_or_removed`, `app/api/blogger.py` GET /api/blogger/settings route, `frontend/index.html` `#compliance-banner` (pattern precedent), `frontend/app.js::loadSettings()` (where complianceBanner is toggled unconditionally on every load — new banner follows the same unconditional-every-load pattern, NOT gated by the lastSettings caching guard from quick task 260713-u11).

</canonical_refs>
