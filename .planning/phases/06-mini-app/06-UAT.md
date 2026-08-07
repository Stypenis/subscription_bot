---
status: testing
phase: 06-mini-app
source: [06-VERIFICATION.md]
started: 2026-08-07T00:00:00Z
updated: 2026-08-07T00:00:00Z
---

## Current Test

number: 1
name: Dark grid canvas, mono/Inter typography split, Cyrillic rendering across all 19 in-scope screens
expected: |
  Dark #0C0C1D canvas with subtle 24px grid; mono for labels/data/figures; Inter for prose; correct Cyrillic glyph rendering in both fonts.
awaiting: user response

## Tests

### 1. Dark grid canvas, mono/Inter typography split, Cyrillic rendering across all 19 in-scope screens
expected: Dark #0C0C1D canvas with subtle 24px grid (not a visible ruler); mono for labels/data/figures; Inter for prose (about-text, offer paragraphs, BotFather instructions, button labels); correct Cyrillic glyph rendering in both fonts (no boxes/tofu, no fallback-serif mismatch).
result: [pending]

### 2. Live theme-toggle stability
expected: While a Dashboard screen is open, toggling the Telegram client between light and dark theme does not flicker, change, or revert the dark terminal palette (--color-terminal-* values) — only the five runtime-synced tokens respond.
result: [pending]

### 3. Header legibility across screen groups (including out-of-scope)
expected: Header (.miniapp-bar) is dark navy with a legible white title, dimmed white subtitle, and a clearly tappable blue back chevron on every screen — including an out-of-scope screen (e.g. payment-instructions or subscriber cabinet) where the dark header over a still-light body is the confirmed acceptable transitional look (D-06), not a defect.
result: [pending]

### 4. Chrome-row seam rendering across all 17 rows
expected: Each of the 17 chrome bars (across 15 in-scope screens, 2 on Dashboard) sits flush against its panel with a single hairline, no doubled seam or corner gap; the standalone fully-rounded chip appearance on an empty "Все подписчики" screen (no panel) renders correctly before any subscriber loads.
result: [pending]

### 5. Pulse animation quality + reduced-motion behavior
expected: Without Reduce Motion — Dashboard revenue pulse dot shows a soft green glow that expands and fades over ~1.6s, not a hard blink. With Reduce Motion enabled (iOS Settings > Accessibility > Motion, or Android Accessibility > Remove animations) — dot is visible and green but fully static, no animation.
result: [pending]

### 6. CLI status tag rendering + no text-wrap regression
expected: In-scope (Dashboard "Отписавшиеся"/"Истекает скоро" entries, bot-setup-admin status badge) — bracketed monospace CLI tags with thin colored outline and faint tint fill, no row-name text wrapping. Out-of-scope (subscriber cabinet, subscription screens) — original uppercase rounded pastel pill, unchanged.
result: [pending]

### 7. Focus-ring appearance on in-scope input panels
expected: Tapping into the About textarea, ИНН field, or price field on in-scope screens shows a visible green focus-ring on the containing card (not the input itself), returning to the faint hairline on blur.
result: [pending]

### 8. On-device build-marker confirmation after deploy
expected: After deploying, fully closing and reopening the Mini App on a real device shows build marker 20260807b in the bottom-left (not a stale cached id).
result: [pending]

### 9. Fast first paint after tapping into the Mini App (no black-screen stall)
expected: Opening the Mini App (fresh, or via a blogger's own bot) shows the app's own content within a normal loading time — no extended black screen showing only Telegram's native "Portal"/bot-name header and the bottom-left build marker with nothing else. Live-tested after the 20260807b font-loading fix (moved Google Fonts from a render-blocking CSS @import to preconnected &lt;link&gt; tags in index.html — see commit 1786c45).
result: [pending]

## Summary

total: 8
passed: 0
issues: 0
pending: 8
skipped: 0
blocked: 0

## Gaps
