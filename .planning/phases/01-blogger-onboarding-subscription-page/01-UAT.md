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
result: issue
reported: "Typing enforces the 300-char limit correctly, but pasting text over the limit bypasses it — counter shows 301/300 and the Далее button stays enabled, letting the user advance with over-limit text."
severity: major

### 3. Publish + deep link real-world round trip
expected: Advance to Screen 3.5, leave all fields empty, tap "Опубликовать", confirm it still publishes. Redo with ИНН + checkbox + payment link filled. On Screen 4 confirm the link is a real `t.me/<bot>?startapp=<slug>`, tap copy, paste elsewhere, and open the pasted link to confirm it launches the Mini App.
result: issue
reported: "Publishing with all fields empty works as expected. The generated link is the correct t.me/<bot>?startapp=<slug> format. But opening the copied link (pasted elsewhere, then tapped) opens a regular chat with the bot instead of launching the Mini App."
severity: major

### 4. Settings/compliance banner in real Telegram
expected: Open settings, confirm price/about/link rows show current values. If compliance is incomplete, confirm the "Приём оплат не подключён" banner shows and leads to the fields; complete them and confirm the banner disappears. Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price.
result: issue
reported: "Settings screen shows price/about/link rows with current values correctly (500 ₽/мес, 'Не заполнено', link). Banner sub-finding reclassified as not_a_bug (user had filled compliance earlier in the session, so payments_ready was genuinely true — banner correctly hidden). Remaining real issue: the price row (has a '>' chevron) and the link row (copy works) are both interactive, but tapping the 'О себе' row does nothing at all — no chevron shown, no navigation, no edit screen opens."
severity: major

### 5. Returning blogger entry routing (discovered post-completion, live device retest)
expected: A blogger who already published a subscription page and reopens the Mini App via the bot's Menu Button should land on the Settings screen, not restart the onboarding flow.
result: issue
reported: "Confirmed via code read (frontend/app.js initApp()): when opened with no start_param (Menu Button entry), the code unconditionally calls loadChannels() -> showScreen('channels'), the Step-1-of-4 channel picker. There is no check for whether the blogger already has a published page (e.g. via GET /api/blogger/settings, which the subscriber-routing branch already uses for ownership resolution). An already-onboarded blogger is forced to click back through the channel picker every single time instead of landing on their existing Settings/dashboard."
severity: major

## Summary

total: 5
passed: 1
issues: 4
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
  status: failed
  reason: "User reported: pasting text over the limit bypasses it — counter shows 301/300 and Далее stays enabled"
  severity: major
  test: 2
  artifacts: [.planning/debug/about-text-paste-bypasses-limit.md]
  missing: []
  diagnosis: "Confirmed real defect (partially). frontend/app.js's input listener (fires on both typing and pasting) only updates the counter/error display — it never clamps aboutInput.value back to 300 chars after a paste, unlike native per-keystroke typing which the HTML maxlength attribute reliably blocks. So a paste can leave the field genuinely holding 301+ chars with the counter showing over-limit. The agent could NOT reproduce the second half of the report (Далее actually advancing to the price screen with over-limit text) against current code — the click-handler's length guard (app.js:376-379) blocked it in their repro. That sub-claim needs live re-verification; the confirmed defect is the missing paste-time truncation. Fix: clamp aboutInput.value = aboutInput.value.slice(0, 300) in the input listener."

- truth: "Tap copy on the published t.me/<bot>?startapp=<slug> link, paste elsewhere, open the pasted link, confirm it launches the Mini App"
  status: failed
  reason: "User reported: opening the copied link opens a regular bot chat instead of launching the Mini App"
  severity: major
  test: 3
  artifacts: [.planning/debug/startapp-link-opens-chat-not-miniapp.md]
  missing: []
  diagnosis: "NOT a code bug. The bare t.me/<bot>?startapp=<slug> link format requires the bot to have a Main Mini App registered with Telegram (separate BotFather setting from Menu Button, which only adds an in-chat web-app button). Without Main Mini App registration, Telegram silently falls back to opening a plain chat on tap. Fix is a one-time BotFather configuration step, not a code change; README.md step 8 should be split to document both sub-steps explicitly."

- truth: "If compliance (ИНН/self-attestation/payment link) is incomplete, confirm the 'Приём оплат не подключён' banner shows on the settings screen and leads to the fields"
  status: not_a_bug
  reason: "Reclassified after diagnosis + user confirmation. Debug agent found the backend gate, frontend toggle, and CSS all correct (live integration test: publish with all-empty compliance -> GET settings correctly returns payments_ready:false). User confirmed they had filled ИНН/checkbox/payment link at some point during the continuous test session before reaching test 4, so payments_ready was genuinely true by the time Settings was checked — banner correctly hidden per spec (COMP-01: banner disappears once compliance is complete). Not a defect; closing without a fix."
  severity: n/a
  test: 4
  artifacts: [.planning/debug/settings-compliance-banner-missing.md]
  missing: []

- truth: "Tap the price row, change the price, confirm the PRICE-02 trust copy is visible, save, confirm settings reflect the new price" (about-row equivalent)
  status: failed
  reason: "User reported: on the settings screen, the price row and link row are both interactive (price has a '>' chevron and opens an editor; link can be copied), but tapping the 'О себе' row does nothing — no navigation, no edit screen, no visible affordance"
  severity: major
  test: 4
  artifacts: [.planning/debug/settings-about-row-tap-noop.md]
  missing: []
  diagnosis: "Real implementation gap, not a config issue. frontend/app.js never wires settings-about-row to any click listener (unlike settingsPriceRow/settingsLinkRow, both wired at app.js:581-608) and no about-edit screen/SCREEN_META entry exists to navigate to. index.html also omits the chevron span on this row (only the price row has it), even though the original prototype (prototype_bot.html) shows all three rows with chevrons. Confirmed unrelated to the compliance-banner gap (different root cause, see that entry) — pure front-end omission. Fix: add an about-edit screen mirroring the existing priceEdit pattern, wire the click listener, add the chevron. FOLLOW-UP DEFECT found on live re-verification (2026-07-12, three failed retest attempts): the fix (chevron + click listener) was correctly implemented and merged, but a second, independent CSS bug masked it — `.list-row__value` was `flex: 1` with `white-space: nowrap` but no `min-width: 0`, the classic flexbox bug where a long unbreakable text (a 300-char about value) refuses to shrink below its intrinsic content width, overflowing the row, pushing the chevron off-screen, and likely causing the WebView to interpret the tap as a scroll gesture instead of a click. Fixed directly (user-approved workflow bypass given repeated failed live verification) by adding `min-width: 0` to `.list-row__value` in frontend/styles.css, and preventively to the analogous `.channel-row__title` (same flex+nowrap+ellipsis shape, lower risk since channel names are short)."
