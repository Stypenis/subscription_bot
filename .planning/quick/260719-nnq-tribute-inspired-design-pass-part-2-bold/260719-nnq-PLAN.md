---
phase: quick-260719-nnq
plan: 01
type: execute
wave: 1
depends_on: []
files_modified:
  - frontend/index.html
  - frontend/styles.css
autonomous: false
requirements:
  - QUICK-260719-nnq
must_haves:
  truths:
    - "The 'Страница опубликована' success screen shows a bold solid-color (green) banner card with white text and an expressive emoji, not a flat check + plain heading."
    - "The subscriber offer/CTA screen shows a bold solid-color (blue) welcome banner card above the legal offer text, mirroring Tribute's 'join the closed club' banner."
    - "The 'Каналов пока нет' and 'Пока нет подписок' empty states show a large, colorful, expressive emoji sitting on a soft colored halo, reading as a lightweight mascot stand-in rather than a tiny glyph."
    - "All new bold accents render with correct contrast in BOTH Telegram light and dark theme (white text on fixed-color backgrounds, no theme-dependent color for the accent surfaces)."
    - "The cache-busting build marker is bumped consistently in all 4 places."
  artifacts:
    - "frontend/styles.css — new bold-banner + rich-emoji CSS reusing the fixed-token convention"
    - "frontend/index.html — restyled published hero, new offer banner, enriched empty-state icons, bumped build marker"
  key_links:
    - "Bold accent surfaces use ONLY fixed theme-independent tokens (--color-tile-*-bg, --color-on-dark[-secondary]) — never --color-accent/--color-bg/--color-card which are overwritten by applyTelegramTheme()."
    - "Published hero styling is scoped to a modifier class applied ONLY inside #published-section, so #status-section and #subscription-section (which share base .success-hero) are NOT affected."
---

<objective>
Second Tribute-inspired design pass (part 2). Part 1 (quick 260719-mpb) added colored icon tiles to the blogger Settings screen. This part delivers the two remaining research candidates from STATE.md session part 13:

- (b) Bold, solid-color hero/banner cards beyond the existing Dashboard revenue card — applied to the "Страница опубликована" (page published) success screen and the subscriber offer/CTA screen.
- (c) Richer, bigger, more expressive emoji treatment on empty/success states as a lightweight stand-in for Tribute's custom mascot illustrations — applied to the "Каналов пока нет" and "Пока нет подписок" empty states.

Purpose: make the app "feel more alive" (user's own words) by extending the bold-color and expressive-emoji visual language Tribute uses throughout its Mini App, using only the established vanilla HTML/CSS/JS + fixed-color-token conventions already in this codebase.

Output: purely presentational changes to frontend/index.html and frontend/styles.css — no JS logic, no backend, no id/structure changes that app.js depends on.
</objective>

<execution_context>
@$HOME/.claude/gsd-core/workflows/execute-plan.md
@$HOME/.claude/gsd-core/templates/summary.md
</execution_context>

<context>
@.planning/STATE.md
@frontend/index.html
@frontend/styles.css

# Established visual language to reuse (do NOT invent new theme-dependent colors):
# - Fixed accent tokens: --color-tile-price-bg (#007AFF blue), --color-tile-about-bg (#34C759 green),
#   --color-tile-link-bg (#FF9500), --color-tile-dashboard-bg (#5856D6), all in :root, all deliberately
#   NOT synced to tg.themeParams (styles.css lines ~51-58).
# - On-dark text tokens: --color-on-dark (#FFFFFF), --color-on-dark-secondary (rgba(255,255,255,0.5)).
# - Existing bold-card precedent: .dashboard-hero / .dashboard-revenue-card (styles.css ~980-1062) —
#   gradient variant. Tribute's real banners are SOLID color (research point 3), so use solid fills here
#   to both match Tribute more literally AND visually distinguish these from the Dashboard gradient.
# - --color-accent / --color-bg / --color-card are OVERWRITTEN at runtime by applyTelegramTheme() from
#   tg.themeParams — they are theme-DEPENDENT. NEVER use them as a bold accent surface background.

# IMPORTANT (parallel work): a separate quick task (260719-nj1, new "Подписчики" screen) is also editing
# these three frontend files and merges into main BEFORE this plan executes. Re-read the exact current
# markup/line numbers of #published-section, #offer-section, #empty-state-section, #cabinet-empty-section
# and the :root token block at execution time — line numbers below are as-of planning and may have shifted.
</context>

<tasks>

<task type="auto">
  <name>Task 1: Bold solid-color hero/banner cards — published success screen + subscriber offer screen</name>
  <files>frontend/styles.css, frontend/index.html</files>
  <action>
Deliver candidate (b): two bold, solid-color banner cards using the fixed-token convention.

CSS (frontend/styles.css):
1. Add a scoped modifier for the published success hero — a new class such as `success-hero--publish`. It turns the existing centered `.success-hero` block into a bold SOLID green banner card: background var(--color-tile-about-bg), border-radius 10px, padding var(--space-lg) var(--space-md). Its heading and any descendant text switch to var(--color-on-dark). CRITICAL: style this via the MODIFIER selector only (e.g. `.success-hero--publish { ... }` and `.success-hero--publish .success-hero__heading { ... }`) so the base `.success-hero` rule is untouched — #status-section and #subscription-section share the base class and MUST NOT change (they are out of scope).
2. Inside the published banner, present a large expressive emoji instead of the small green check circle. Either add a new element class (e.g. `success-hero__emoji`, font-size ~48-56px, line-height 1) or restyle the check slot within the modifier scope. It must read as celebratory and colorful on the green banner.
3. Add an offer welcome banner class such as `offer-hero`: a bold SOLID blue banner card, background var(--color-tile-price-bg), border-radius 10px, padding var(--space-lg) var(--space-md), centered content, an expressive white-friendly emoji, a bold heading in var(--color-on-dark) and a supporting line in var(--color-on-dark-secondary). This mirrors Tribute's "Присоединяйтесь к закрытому клубу" solid-blue banner (research point 3).

Markup (frontend/index.html):
4. #published-section: add the `success-hero--publish` modifier to that section's `.success-hero` div, and replace the plain `success-hero__check` checkmark glyph with a large genuine colorful emoji (e.g. party popper &#127881; 🎉). Keep the "Страница опубликована" heading text and the existing link-row / copy-link / Настройки buttons unchanged below the banner.
5. #offer-section: insert a new `offer-hero` banner div at the TOP of the section, ABOVE the existing "Оферта" screen__label + card-white offer text. Give it a genuine colorful emoji (e.g. gem &#128142; 💎 or lock/key — pick one that renders in color), a bold white heading inviting the subscriber to join the blogger's closed channel, and a short white-secondary sub-line. Do NOT remove or alter the existing legal offer text, the "Открыть полный текст" link, or the "Принимаю" CTA — the banner is additive.

Reuse ONLY fixed tokens for the accent surfaces (--color-tile-*-bg, --color-on-dark[-secondary]). Do not introduce any --color-accent/--color-bg/--color-card as a banner background. Do not touch the Dashboard or Settings screens.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot/frontend && grep -q 'success-hero--publish' styles.css && grep -q 'success-hero--publish' index.html && grep -q 'offer-hero' styles.css && grep -q 'offer-hero' index.html && grep -q 'color-tile-about-bg' styles.css && grep -q 'color-tile-price-bg' styles.css && echo PASS</automated>
  </verify>
  <done>Published success screen renders as a bold solid-green banner with white heading + large emoji; offer screen shows a bold solid-blue welcome banner above the untouched legal offer text; both use only fixed theme-independent tokens; base .success-hero (status/subscription screens) is unchanged.</done>
</task>

<task type="auto">
  <name>Task 2: Richer, bigger emoji treatment on empty states — "Каналов пока нет" + "Пока нет подписок"</name>
  <files>frontend/styles.css, frontend/index.html</files>
  <action>
Deliver candidate (c): a bigger, more expressive emoji-as-mascot treatment on the two empty states.

CSS (frontend/styles.css):
1. Add a modifier such as `empty-state__icon--rich` that upsizes the existing 40px `.empty-state__icon` to a large illustration slot (~56-64px) and sets it on a soft colored circular halo: a fixed-size round backdrop (e.g. ~104px, border-radius 50%) with a low-opacity fixed accent tint background so it reads as an intentional mascot slot in BOTH light and dark theme. Use a fixed rgba tint (e.g. a translucent blue/green derived from the tile palette) — NOT a theme-dependent token — so the halo never washes out on a dark Telegram background. Center the emoji within the halo (flex centering).

Markup (frontend/index.html):
2. #empty-state-section ("Каналов пока нет"): add `empty-state__icon--rich` to its `.empty-state__icon` div. Keep the genuine colorful satellite emoji &#128225; (📡) — it is topically apt for channels/broadcast — or swap for another genuine colorful emoji if more expressive. It must be a real color-presentation emoji (NOT a monochrome text-presentation glyph like the Settings icon-tile unicode).
3. #cabinet-empty-section ("Пока нет подписок"): add `empty-state__icon--rich` to its `.empty-state__icon` div, keeping the genuine colorful mailbox emoji &#128237; (📭).

Do NOT touch the base `.empty-state` / `.empty-state__heading` / `.empty-state__body` rules beyond adding the new icon modifier. Do NOT touch the payment-blocked empty text (#payment-blocked) — it has no icon and is out of scope.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot/frontend && grep -q 'empty-state__icon--rich' styles.css && [ "$(grep -c 'empty-state__icon--rich' index.html)" -ge 2 ] && echo PASS</automated>
  </verify>
  <done>Both empty-state screens show a large colorful emoji centered on a soft fixed-tint circular halo that stays visible in light and dark theme; base empty-state rules unchanged.</done>
</task>

<task type="auto">
  <name>Task 3: Bump cache-busting build marker in all 4 places</name>
  <files>frontend/index.html</files>
  <action>
Frontend files changed, so bump the build marker per this project's established 4-place convention. At execution time read the CURRENT marker value first (the parallel 260719-nj1 task may have already advanced it past 20260719a), then increment to the next unused same-day suffix letter (e.g. if current reads 20260719a → use 20260719b; if it already reads 20260719b → use 20260719c). Set the SAME new value in ALL FOUR places, exactly consistent:
1. The `<meta name="app-build" content="...">` tag in <head>.
2. The `<link rel="stylesheet" href="/styles.css?v=...">` query string.
3. The `<script src="/app.js?v=...">` query string.
4. The visible `#build-marker` div text at the bottom of <body> ("build ...").
All four must read the identical value or the self-heal stale-cache check misfires.
  </action>
  <verify>
    <automated>cd /Users/tema/Desktop/subscription_bot/frontend && MARK=$(grep -o 'app-build" content="[^"]*"' index.html | grep -o '2026[0-9a-z]*') && [ "$(grep -c "$MARK" index.html)" -ge 4 ] && echo "PASS $MARK"</automated>
  </verify>
  <done>All four build-marker locations (meta tag, styles.css ?v=, app.js ?v=, #build-marker div) read the identical newly-incremented value.</done>
</task>

<task type="checkpoint:human-verify" gate="blocking">
  <what-built>
Bold solid-color banner cards on the "Страница опубликована" success screen (green) and the subscriber offer screen (blue), plus a larger colorful emoji-on-halo treatment on the "Каналов пока нет" and "Пока нет подписок" empty states. All accent surfaces use fixed theme-independent colors.
  </what-built>
  <how-to-verify>
This project has repeatedly shipped dark-theme-only contrast bugs, so verify in BOTH themes:
1. Confirm the on-screen build marker (bottom-left) reads the new value bumped in Task 3.
2. In Telegram set to LIGHT theme, open the Mini App and check: (a) the offer screen shows a bold blue welcome banner with readable white text + a colorful emoji above the offer text; (b) after publishing (or on the published screen) the "Страница опубликована" banner is bold green with readable white text + a colorful emoji; (c) the "Каналов пока нет" empty state shows a large colorful emoji on a soft circular halo.
3. Switch Telegram to DARK theme and re-check the SAME three screens — white text must stay readable on the green/blue banners, and the emoji halo must remain visible (not washed out) against the dark background.
4. Confirm the Dashboard and Settings screens look unchanged (out of scope), and the subscriber status/subscription screens still show their normal (non-banner) success hero.
  </how-to-verify>
  <resume-signal>Type "approved" or describe any contrast/layout issues (especially dark-theme).</resume-signal>
</task>

</tasks>

<verification>
- Automated greps in Tasks 1-3 confirm the new CSS classes exist in styles.css AND are wired into index.html, the fixed tokens are referenced, and the build marker is consistent across all 4 places.
- No backend/Python files touched; no app.js changes.
- Base .success-hero and .empty-state rules unchanged (only new modifier/additive classes) → status/subscription/other screens unaffected.
- Human-verify checkpoint confirms light AND dark theme contrast (the recurring failure mode for this project).
</verification>

<success_criteria>
- Published success screen and subscriber offer screen each carry a bold solid-color banner in the established fixed-token visual language.
- Both empty states show a bigger, colorful, expressive emoji on a soft colored halo.
- Correct contrast in both Telegram light and dark theme.
- Build marker bumped consistently in all 4 places.
- Dashboard and Settings screens untouched; no backend changes.
</success_criteria>

<output>
Create `.planning/quick/260719-nnq-tribute-inspired-design-pass-part-2-bold/260719-nnq-SUMMARY.md` when done.
</output>
