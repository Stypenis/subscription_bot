---
phase: quick-260716-sbj
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/app.js
autonomous: false
requirements:
  - PRICE-01
must_haves:
  truths:
    - "On a fresh Mini App open that routes straight to Settings (Screen 5) after at least one prior successful settings load on this device, the last-known price / about / link text and the compliance + channel-admin banner states appear instantly with no '…' placeholder flash."
    - "The live fetch still runs and silently reconciles the DOM to fresh server values when it resolves (unchanged from today)."
    - "On a genuinely first-ever open (no cache) or a corrupted/unparseable cache, the screen falls back to the existing '…' placeholder behavior and never breaks."
  artifacts:
    - "frontend/app.js loadSettings() reads a localStorage snapshot for the optimistic initial paint and writes a fresh snapshot after each successful load"
  key_links:
    - "localStorage snapshot (price/about/page_url/payments_ready/channel_bot_is_admin) written in loadSettings() success .then() -> read at top of next loadSettings() call when lastSettings is null, in place of the unconditional '…' fallback"
---

<objective>
Add stale-while-revalidate optimistic paint to Settings (Screen 5). Today `loadSettings()` (~line 820-854) shows '…' for Цена/О себе/Ссылка whenever `lastSettings` is null — which is EVERY fresh Mini App open, because `lastSettings` is a JS variable that resets when the WebView closes. Since `initApp()` routes a returning/published blogger straight to Settings, this placeholder flash is the first thing they see every time.

Persist a small display snapshot to `localStorage` after each successful settings load, and on the next fresh open render that last-known snapshot immediately (in place of the '…' fallback) before the fetch starts. The live fetch's `.then()` continues to reconcile the DOM to fresh server values exactly as it does today.

Purpose: Kill a highly-visible, confirmed-annoying placeholder flash on the returning blogger's landing screen — the client already saw this data last session and can paint it instantly.
Output: Updated `frontend/app.js` `loadSettings()` with a localStorage-backed optimistic initial paint and a snapshot write, fully client-side. Any localStorage read/parse/write failure degrades silently to the current '…' behavior.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@frontend/app.js
@.planning/quick/260716-s4i-onboarding-screen-3-channel-preview-load/260716-s4i-PLAN.md
</context>

<tasks>

<task type="auto">
  <name>Task 1: localStorage-backed optimistic initial paint in loadSettings()</name>
  <files>frontend/app.js</files>
  <action>
Modify `loadSettings()` (currently ~line 820-854) to persist and restore a small display snapshot via `localStorage`, keeping the entire live fetch/render path unchanged.

Use a single stable key, the string `sb_settings_snapshot`, and a snapshot object holding only these fields from the server response: `price`, `about`, `page_url`, `payments_ready`, `channel_bot_is_admin`. Do NOT store the channel photo, channel_title, or channel_chat_id — text fields and banner boolean states only (blob URLs and photo caching are handled elsewhere and do not survive across sessions).

1) Optimistic initial paint — replace the current `if (!lastSettings) { ...three '…' assignments... }` block at the top of the function. Keep the `!lastSettings` guard, but inside it: attempt to read and JSON.parse the `sb_settings_snapshot` value from localStorage inside a try/catch.
   - If a snapshot is successfully parsed and is a non-null object, render its fields into the SAME DOM targets and with the SAME formatting the live `.then()` uses, so the optimistic paint is visually identical to a real load:
     - `settingsPriceValue.textContent` = snapshot.price != null ? snapshot.price + " ₽/мес" : "—"
     - `settingsAboutValue.textContent` = snapshot.about || "Не заполнено"
     - `settingsLinkValue.textContent` = snapshot.page_url ? snapshot.page_url with a leading "https://" stripped : "—" (mirror the existing `.replace(/^https:\/\//, "")`)
     - `complianceBanner.classList.toggle("hidden", !!snapshot.payments_ready)`
     - guard channelAdminBanner exactly as the live path does: `if (channelAdminBanner) channelAdminBanner.classList.toggle("hidden", snapshot.channel_bot_is_admin !== false)`
   - If there is no snapshot, OR parsing throws, OR the parsed value is not a usable object: fall back to the EXISTING behavior — set the three `settingsPriceValue` / `settingsAboutValue` / `settingsLinkValue` text values to "…" (do NOT touch the banners in this no-cache path, matching today's behavior where the no-data path leaves banners in their initial HTML state). The try/catch MUST ensure a thrown localStorage/JSON error still results in the '…' fallback and never propagates.

2) Snapshot write — in the existing success `.then(function (data) {...})` handler, AFTER the existing `lastSettings = data;` line and the existing text/banner render lines (leave every one of those lines exactly as-is), add a try/catch that writes `localStorage.setItem("sb_settings_snapshot", JSON.stringify({ price: data.price, about: data.about, page_url: data.page_url, payments_ready: data.payments_ready, channel_bot_is_admin: data.channel_bot_is_admin }))`. Swallow any thrown error silently (quota/private-mode/serialization) — a failed write must not break the live render or the call to `loadSettingsChannel(data)`.

CRITICAL constraints:
- Do NOT change the live data path's fetch, its success-handler render lines, the `.catch` handler, or `loadSettingsChannel()`. The only additions to the live path are the single guarded `localStorage.setItem` write. The `.catch` handler's `if (!lastSettings) { ...'—'... }` fallback stays exactly as-is.
- Do NOT store or attempt to restore any channel photo / blob URL / channel_chat_id.
- Every localStorage access (both read+parse and write) is wrapped so a failure degrades to current behavior — never let a storage error surface. Frontend-only; no backend changes.
  </action>
  <verify>
    <automated>node -e "const s=require('fs').readFileSync('frontend/app.js','utf8'); const m=s.match(/function loadSettings\(\)[\s\S]*?\n  }\n/); if(!m) throw new Error('loadSettings not found'); const b=m[0]; if(!/localStorage\.getItem\(\s*[\x22\x27]sb_settings_snapshot[\x22\x27]/.test(b)) throw new Error('snapshot read missing'); if(!/localStorage\.setItem\(\s*[\x22\x27]sb_settings_snapshot[\x22\x27]/.test(b)) throw new Error('snapshot write missing'); if(!/JSON\.parse/.test(b)) throw new Error('JSON.parse missing'); if(!/JSON\.stringify/.test(b)) throw new Error('JSON.stringify missing'); if((b.match(/try\s*{/g)||[]).length < 2) throw new Error('expected at least two try/catch guards (read paint + write)'); if(!/settingsPriceValue\.textContent\s*=\s*[\x22\x27]…[\x22\x27]/.test(b)) throw new Error('… fallback removed — must remain for no-cache/corrupt case'); if(!/loadSettingsChannel\(data\)/.test(b)) throw new Error('loadSettingsChannel(data) call missing — live path altered'); console.log('OK');"</automated>
  </verify>
  <done>
`loadSettings()` reads and JSON.parses a `sb_settings_snapshot` from localStorage inside the `!lastSettings` branch and, when present/valid, paints price/about/link + both banner states identically to a real load; when absent/corrupt it falls back to the existing '…' placeholders (banners untouched). The success `.then()` writes a fresh snapshot (price, about, page_url, payments_ready, channel_bot_is_admin) via a guarded `localStorage.setItem`. Both read and write are try/catch-wrapped so any storage failure degrades silently. The live fetch, success-handler render lines, `.catch`, and `loadSettingsChannel()` are otherwise unchanged. No backend changes.
  </done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <what-built>Settings (Screen 5) now paints the last-known price / about / link and the compliance + channel-admin banner states instantly from a localStorage snapshot on a fresh Mini App open, instead of flashing '…'. The live fetch still runs and reconciles to fresh server values on resolve. First-ever open (or a cleared/corrupt cache) still shows the '…' placeholders and works normally.</what-built>
  <how-to-verify>
    1. Open the Mini App via the live tunnel (see STATE.md; restart `cloudflared tunnel --url http://localhost:8000` + re-register webhook if the ephemeral URL rotated).
    2. As a returning/published blogger, land on Settings and let it fully load real data once. Then fully close the Mini App / WebView (not just navigate away) and reopen it so it routes straight to Settings again.
    3. On this second open, watch Цена / О себе / Ссылка and the banner area at first paint: the last-known values and banner states should appear immediately with NO '…' flash, then stay/refresh once the live fetch resolves.
    4. Sanity-check the fresh-install path: in Telegram, clear the Mini App's storage/cache (or use a device/profile that has never opened this screen) and confirm the very first open still shows the '…' placeholders briefly and then loads normally — nothing broken.
    5. Confirm the displayed values look correct (correct price format "N ₽/мес", about text, link with https:// stripped) and that if you change price/about on the server the next open eventually shows the updated value after the fetch resolves.
  </how-to-verify>
  <resume-signal>Type "approved" or describe the flash/behavior you see.</resume-signal>
</task>

</tasks>

<verification>
- Fresh reopen after a prior load shows last-known text + banner states instantly, no '…' flash.
- Live fetch still overrides the optimistic paint with fresh server values on resolve.
- No-cache / corrupted-cache open falls back to '…' and loads normally — no error surfaces.
- No backend files touched.
</verification>

<success_criteria>
A returning blogger opening the Mini App fresh sees Settings paint its last-known price/about/link and compliance + channel-admin banner states immediately from localStorage, with zero '…' placeholder flash, while the live fetch silently reconciles to fresh values and refreshes the snapshot. Genuine first-open or storage failure degrades gracefully to the current '…' behavior. Frontend-only, no backend changes.
</success_criteria>

<output>
Create `.planning/quick/260716-sbj-settings-screen-screen-5-loadsettings-in/260716-sbj-SUMMARY.md` when done
</output>
