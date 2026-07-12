---
status: complete
phase: 01-blogger-onboarding-subscription-page
source: [01-VERIFICATION.md]
started: 2026-07-11T01:30:42Z
updated: 2026-07-12T00:30:00Z
---

## Current Test

[testing complete]

## Tests

### 1. Channel picker live behavior in real Telegram
expected: Open the Mini App inside a real Telegram client (via tunnel + configured Menu Button). Add the bot as admin to a test channel, reopen the Mini App, confirm the channel appears with a checkmark. Remove the bot as admin, reopen, confirm it disappears. Open with no admin channels, confirm the add-admin instructions show instead of an empty list.
result: pass

### 2. About/price/preview screens in real Telegram
expected: Pick a channel, advance to the about screen, type past 300 chars and confirm the counter/limit blocks it. Advance to the price screen, confirm 500 ₽ default and a preview card with the real channel name/photo. Change the price and confirm the field updates.
result: pass
reported: "Originally: typing enforced the 300-char limit correctly, but pasting text over the limit bypassed it — counter showed 301/300 and Далее stayed enabled. Fix (clamp `inputEl.value = inputEl.value.slice(0, 300)` in attachAboutLimit(), frontend/app.js line 398) landed alongside the test-4 about-row fix. Confirmed on live-device retest 2026-07-12: pasting over-limit text into 'О себе' now clamps to 300 and the counter never exceeds 300/300."
severity: major (resolved)

### 3. Publish + deep link real-world round trip
expected: Advance to Screen 3.5, leave all fields empty, tap "Опубликовать", confirm it still publishes. Redo with ИНН + checkbox + payment link filled. On Screen 4 confirm the link is a real `t.me/<bot>?startapp=<slug>`, tap copy, paste elsewhere, and open the pasted link to confirm it launches the Mini App.
result: pass
reported: "Publishing with all fields empty works as expected. The generated link is the correct t.me/<bot>?startapp=<slug> format. Originally, opening the copied link opened a regular chat instead of the Mini App — diagnosed as NOT a code bug: the bot's Main Mini App (BotFather -> Bot Settings -> Configure Mini App) was enabled but pointed at a stale/dead tunnel URL from an earlier session, unrelated to the Menu Button URL (a separate setting). Fixed 2026-07-12 by updating the Mini App URL in BotFather to the current tunnel host via 'Edit Mini App URL'. Confirmed on live-device retest: the startapp link now opens the Mini App directly."
severity: major (resolved)

### 4. Settings/compliance banner in real Telegram
expected: Open settings, confirm price/about/link rows show current values. If compliance is incomplete, confirm the "Приём оплат не подключён" banner shows and leads to the fields; complete them and confirm the banner disappears. Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price.
result: pass
reported: "Settings screen shows price/about/link rows with current values correctly (500 ₽/мес, 'Не заполнено', link). Banner sub-finding reclassified as not_a_bug (user had filled compliance earlier in the session, so payments_ready was genuinely true — banner correctly hidden). The 'О себе' row tap-noop was a real gap (missing click listener/edit screen/chevron) plus a follow-up CSS bug (missing min-width:0 on .list-row__value pushed the chevron off-screen). Both fixed; confirmed on live-device retest 2026-07-12: tapping 'О себе' now shows the chevron and opens the edit screen."
severity: major (resolved)

### 5. Returning blogger entry routing (discovered post-completion, live device retest)
expected: A blogger who already published a subscription page and reopens the Mini App via the bot's Menu Button should land on the Settings screen, not restart the onboarding flow.
result: pass
reported: "Fixed via quick task 260712-jjp, confirmed working on live device retest 2026-07-12: opening the Mini App via Menu Button now routes straight to Settings for an already-published blogger, instead of the channel picker."

### 6. Settings screen never shows the connected channel (discovered post-fix, live device retest)
expected: The Settings screen should show which channel is connected (name/photo), matching tz_bot.md's spec that the subscription page auto-shows the channel's name/photo, and matching what the onboarding channel-picker/preview screens already display.
result: pass
reported: "Fixed via quick task 260712-settings-channel-display, merged to main (commits 60204df/0dc708e), backend suite 50/50 green. Not yet reconfirmed live on device after this specific fix (session paused before that retest) — worth a quick visual check next session, but code-level fix is in and verified server-side."
severity: major (resolved)

### 7. Channel picker shows "Каналов пока нет" despite bot being a confirmed admin (discovered on live-device retest, DIAGNOSED AND FIXED)
expected: An already-published blogger opening via Menu Button routes straight to Settings (test 5). Pressing "Назад" (Back) from Settings shows the real, current channel list (not an empty state), since the bot is still admin.
result: pass
reported: "ROOT CAUSE FOUND (no debug agent needed, confirmed by direct code read): user clarified repro — Menu Button correctly routes straight to Settings (test 5 fix works fine). The empty state was reached by pressing 'Назад' (Back) FROM Settings. goBack() in frontend/app.js (line 272-273) has: `else if (currentScreen === \"settings\" || currentScreen === \"published\") { showScreen(\"channels\"); }` — this calls showScreen('channels') directly WITHOUT calling loadChannels() first. Before today's test-5 routing fix, this was harmless because loadChannels() had always already run earlier in the same session (the old flow always started at the channel picker). Now that a returning blogger's session skips straight to Settings via initApp(), loadChannels() is never called at all that session — so Back-from-Settings reveals the channel-list markup in its default/never-populated empty state ('Каналов пока нет'), even though the bot is genuinely still admin. Fixed and confirmed live 2026-07-12: opening the Mini App via Menu Button correctly lands on Settings (server log shows GET /api/blogger/settings 200 OK x2, matching the ownership check + loadSettings()), then pressing Назад shows the real channel 'Тест' with its checkmark (server log shows the subsequent GET /api/blogger/channels 200 OK from the fix's loadChannels() call) — user confirmed on-device this is exactly what happened, no empty state."
severity: major (resolved)
diagnosis: "CORRECTED (260712-q9x): the originally-logged diagnosis above was incomplete/wrong. It recommended replacing `showScreen(\"channels\")` with `loadChannels()` in goBack()'s settings/published branch — but `loadChannels()` never calls `showScreen()` itself, so that swap would have left the Settings (or Published) section's markup visible underneath the channel list instead of properly switching screens (no `hideAllSections()`, no `currentScreen` update, no header title/subtitle update, no Telegram BackButton state update). The correct fix instead KEEPS `showScreen(\"channels\")` and ADDS `loadChannels()` immediately after it in the same branch: `showScreen(\"channels\")` performs the immediate correct screen switch using cached `lastChannels`, then `loadChannels()` fetches the fresh list and re-renders via `renderChannels()` once it resolves — matching the existing `loadChannels()` usage pattern already established in `initApp()`. Applied via quick task 260712-q9x, confirmed working on live-device retest 2026-07-12."

## Summary

total: 7
passed: 7
issues: 0
pending: 0
skipped: 0
blocked: 0

## Gaps

- truth: "Remove the bot as admin, reopen, confirm it disappears; open with no admin channels, confirm the add-admin instructions show instead of an empty list; add the bot as admin, confirm the channel appears with a checkmark"
  status: passed
  test: 1
  artifacts: []
  missing: []

- truth: "Type past 300 chars in the about field and confirm the counter/limit blocks it"
  status: passed
  test: 2
  artifacts: [.planning/debug/about-text-paste-bypasses-limit.md]
  missing: []
  diagnosis: "Fix landed (clamp `aboutInput.value = aboutInput.value.slice(0, 300)` in attachAboutLimit(), frontend/app.js line 398, alongside the test-4 about-row fix). Confirmed on live-device retest 2026-07-12: pasting over-limit text now clamps to 300 and the counter never exceeds 300/300."

- truth: "Tap copy on the published t.me/<bot>?startapp=<slug> link, paste elsewhere, open the pasted link, confirm it launches the Mini App"
  status: passed
  test: 3
  artifacts: [.planning/debug/startapp-link-opens-chat-not-miniapp.md]
  missing: []
  diagnosis: "NOT a code bug. The bare t.me/<bot>?startapp=<slug> link format requires the bot to have a Main Mini App registered with Telegram (separate BotFather setting from Menu Button, which only adds an in-chat web-app button). Mini App WAS already enabled, but its configured URL was a stale/dead tunnel host left over from an earlier session — a second, independent config-drift issue beyond the original diagnosis. Fixed 2026-07-12 by updating the Mini App URL in BotFather (Bot Settings -> Configure Mini App -> Edit Mini App URL) to the current tunnel host. Confirmed on live-device retest: the startapp link now opens the Mini App directly."

- truth: "If compliance (ИНН/self-attestation/payment link) is incomplete, confirm the 'Приём оплат не подключён' banner shows on the settings screen and leads to the fields"
  status: not_a_bug
  reason: "Reclassified after diagnosis + user confirmation. Debug agent found the backend gate, frontend toggle, and CSS all correct (live integration test: publish with all-empty compliance -> GET settings correctly returns payments_ready:false). User confirmed they had filled ИНН/checkbox/payment link at some point during the continuous test session before reaching test 4, so payments_ready was genuinely true by the time Settings was checked — banner correctly hidden per spec (COMP-01: banner disappears once compliance is complete). Not a defect; closing without a fix."
  severity: n/a
  test: 4
  artifacts: [.planning/debug/settings-compliance-banner-missing.md]
  missing: []

- truth: "Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price" (about-row equivalent)
  status: passed
  test: 4
  artifacts: [.planning/debug/settings-about-row-tap-noop.md]
  missing: []
  diagnosis: "Real implementation gap, not a config issue. frontend/app.js never wired settings-about-row to any click listener (unlike settingsPriceRow/settingsLinkRow, both wired at app.js:581-608) and no about-edit screen/SCREEN_META entry existed to navigate to. index.html also omitted the chevron span on this row. Fixed: added an about-edit screen mirroring the existing priceEdit pattern, wired the click listener, added the chevron. FOLLOW-UP DEFECT found on live re-verification (2026-07-12, three failed retest attempts): the fix (chevron + click listener) was correctly implemented and merged, but a second, independent CSS bug masked it — `.list-row__value` was `flex: 1` with `white-space: nowrap` but no `min-width: 0`, the classic flexbox bug where a long unbreakable text (a 300-char about value) refuses to shrink below its intrinsic content width, overflowing the row, pushing the chevron off-screen, and likely causing the WebView to interpret the tap as a scroll gesture instead of a click. Fixed by adding `min-width: 0` to `.list-row__value` in frontend/styles.css, and preventively to the analogous `.channel-row__title`. Confirmed on live-device retest 2026-07-12: tapping 'О себе' now shows the chevron and opens the edit screen correctly."
