---
quick_id: 260712-jjp
slug: fix-returning-blogger-entry-routing-init
type: quick
files_modified:
  - frontend/app.js
---

<objective>
A returning blogger who already published a subscription page currently restarts the onboarding channel-picker flow every time they open the Mini App via the bot's Menu Button — `initApp()` unconditionally calls `loadChannels()` regardless of whether the blogger already has a published page. Fix: check `GET /api/blogger/settings` first when there's no `start_param`; if it returns ok (blogger already published), route straight to the Settings screen; if not-ok (never published), fall back to `loadChannels()` as today.

Closes 01-UAT.md test 5 (severity major, discovered on real-device retest 2026-07-12).
</objective>

<context>
@frontend/app.js
</context>

<tasks>

<task type="auto" tdd="false">
  <name>Task 1: Route returning bloggers to Settings instead of the channel picker</name>
  <files>frontend/app.js</files>
  <behavior>
    - Blogger who has never published: opening the Mini App via Menu Button still shows the Step-1-of-4 channel picker (unchanged).
    - Blogger who has already published: opening the Mini App via Menu Button goes straight to the Settings screen, pre-loaded with their current price/about/link (reusing the existing loadSettings()/showScreen("settings") path already used elsewhere).
    - Network/auth failure on the settings check: fall back to loadChannels() rather than showing a broken screen.
  </behavior>
  <action>
    In `initApp()` (frontend/app.js, the `if (!startParam) { loadChannels(); return; }` branch), replace the unconditional `loadChannels()` call with an `apiFetch("/api/blogger/settings")` check:
    - On `response.ok`: call the existing settings-loading path (`loadSettings()` if that's the established helper, or `showScreen("settings")` after populating `lastSettings` from the response body — mirror whatever the existing "Настройки" link handler already does elsewhere in app.js so behavior is identical to navigating there manually).
    - On non-ok response: call `loadChannels()` (today's behavior, unchanged).
    - On fetch rejection/network error: call `loadChannels()` (today's fallback behavior, unchanged).

    Reuse the same `/api/blogger/settings` ownership-resolution endpoint already used by the `start_param` branch just below it in `initApp()` — no backend change needed.
  </action>
  <verify>
    <automated>grep -q "blogger/settings" frontend/app.js && node --check frontend/app.js && echo PASS</automated>
  </verify>
  <done>initApp()'s no-start_param branch checks GET /api/blogger/settings before deciding between loadChannels() (never published) and the settings screen (already published). node --check passes (no syntax errors). Existing backend test suite unaffected (no backend changes): `python3 -m pytest tests/ -q`.</done>
</task>

</tasks>

<verification>
- `grep -q "blogger/settings" frontend/app.js` finds the new check inside initApp().
- `node --check frontend/app.js` — no syntax errors.
- `python3 -m pytest tests/ -q` — full suite still passes (no backend files touched).
- Manual/human-verify (not blocking, note for next UAT pass): a blogger who already published, reopening the Mini App via Menu Button, lands on Settings instead of the channel picker.
</verification>

<output>
Create `.planning/quick/260712-jjp-fix-returning-blogger-entry-routing-init/SUMMARY.md` when done.
</output>
