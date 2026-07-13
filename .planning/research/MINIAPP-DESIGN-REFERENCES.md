# Mini App Design References — for a future design-polish pass

Research date: 2026-07-13. Scope: real, concrete UX/visual reference points for the subscriber/blogger
Mini App at `frontend/index.html` / `frontend/styles.css` / `frontend/app.js`. This is a read-only
research artifact — **no code was changed**. Two of the three UAT gaps (theme colors, haptics) are being
fixed separately; this doc is fuel for the *next* pass, and for the deferred `tg.MainButton` refactor.

Current project constraints this doc respects: vanilla HTML/CSS/JS, no build step, no framework
(per `.claude/CLAUDE.md` Stack Patterns). Every recommendation below is chosen to be doable in plain
CSS/JS unless explicitly marked "requires MainButton adoption" or "requires a build step."

---

## 1. Official Telegram guidance

**Source:** [core.telegram.org/bots/webapps](https://core.telegram.org/bots/webapps), [docs.telegram-mini-apps.com](https://docs.telegram-mini-apps.com/)

What Telegram itself says, verbatim/paraphrased:
- "Interactive elements should mimic the style, behavior, and intent of UI components that already exist" — i.e. don't invent new button/list shapes, copy Telegram's native ones.
- "All included animations should be smooth, ideally 60fps."
- Respect `safeAreaInset` / `contentSafeAreaInset` (CSS vars `var(--tg-safe-area-inset-top)` etc.) — relevant if this project ever adopts fullscreen mode; not urgent at current viewport-only usage.
- Three haptic families exist: `impact` (light/medium/heavy/rigid/soft), `notification` (error/success/warning), `selectionChanged`. Telegram's own docs don't give an action→feedback mapping table — that mapping had to be reconstructed from community sources (see §5 below), since haptics are being wired up separately anyway.

**Takeaway:** the official docs are thin on visual/spacing specifics — they defer to "look like native Telegram," which makes the *unofficial* component library below the more useful reference for concrete values.

---

## 2. `@telegram-apps/telegram-ui` (a.k.a. "TelegramUI") — the reference component library

**Repo:** [github.com/telegram-mini-apps-dev/TelegramUI](https://github.com/telegram-mini-apps-dev/TelegramUI) — 834 stars, actively maintained (last release Oct 2025), MIT license.
**Storybook (visual browsing, no install needed):** https://tgui.xelene.me/
**Figma UI kit (same visual language, for browsing without code):** https://www.figma.com/community/file/1348989725141777736/telegram-mini-apps-ui-kit

**Is it usable without React/a build step?** No — it's a React component library with CSS Modules, npm-installed. **Do not adopt it directly** given this project's no-build-step constraint. But its source is public and MIT-licensed, so its exact CSS values below are freely copyable into plain `styles.css` — that's the actual value here: use it as a **spec sheet**, not a dependency.

### Full component inventory (for vocabulary / knowing what "native" covers)
- **Blocks:** Accordion, Avatar, AvatarStack, Badge, Banner, Blockquote, Button, Card, Cell, IconButton, IconContainer, Image, InlineButtons, List, Placeholder, Section, Steps, Timeline
- **Feedback:** CircularProgress, Progress, Skeleton, Snackbar, Spinner, Spoiler
- **Form:** Checkbox, Chip, ColorInput, FileInput, FormInput, Input, Multiselect, PinInput, Radio, Rating, Select, Slider, Switch, Textarea
- **Layout:** FixedLayout, Tabbar
- **Navigation:** Breadcrumbs, CompactPagination, Link, Pagination, SegmentedControl, TabsList
- **Overlays:** Modal, Popper, Tooltip
- **Service:** Tappable (the press-state wrapper every interactive component uses), HorizontalScroll, RootRenderer
- **Typography:** Caption, Headline, LargeTitle, Subheadline, Text, Title

### Concrete, copyable values (pulled directly from source `.module.css` files)

**Tappable — the single highest-leverage pattern.** Every interactive element (Cell, Button, list row) wraps in this. It has zero equivalent anywhere in this project's current `styles.css` — no `.channel-row`, `.list-row`, `.cta-button`, or `.cabinet-card` has an `:active` state today. This is very likely a big part of why the UI reads as "raw": nothing visibly responds to touch.
```css
/* iOS-platform interactive elements (dim on press) */
.tappable {
  transition: opacity .15s ease-out;
}
.tappable:active { opacity: .65; }
@media (hover: hover) and (pointer: fine) {
  .tappable:hover { opacity: .85; }
}
```
Android/"base" platform instead gets a **ripple**: a 24px circle appears at touch point, scales to 8x over `.3s cubic-bezier(.3,.3,.5,1)` while fading opacity 1→0, colored with the theme's outline/hairline color. TelegramUI picks opacity-dim vs. ripple based on `platform` (iOS vs. Android/other) — worth doing the same via `Telegram.WebApp.platform` (already available from the SDK) rather than picking one globally.

**Cell (list row) — directly comparable to this project's `.list-row` / `.channel-row` / `.cabinet-card`:**
```css
.cell {
  display: flex;
  align-items: center;
  gap: 24px;          /* Android; iOS uses 16px */
  padding: 0 24px;     /* iOS uses 0 16px */
}
.cell__middle { padding: 16px 0; }      /* iOS: 12px 0 */
.cell:hover { background: var(--tertiary_bg_color); }  /* hover/press highlight, desktop */
```
Current project's `.list-row`/`.channel-row` (styles.css:127-138, 458-469) use `padding: var(--space-sm) var(--space-md)` = `8px 16px` and never highlight on hover/press. Bringing in a `background` shift on `:active` (see §6) closes this gap without touching layout.

**Switch — directly comparable to this project's `.toggle` (styles.css:667-704):**
| | This project's `.toggle` | TelegramUI `Switch` |
|---|---|---|
| Track size | 44×24px | 52×32px |
| Knob transition | `transform 0.15s ease` (linear-ish) | `transform 300ms cubic-bezier(0.175, 0.885, 0.32, 1.275)` (Material-spec spring/overshoot) — iOS variant: `0.2s cubic-bezier(0.36, -0.24, 0.26, 1.32)` |
| Track color transition | `background-color 0.15s ease` | `background-color, border-color 67ms linear` (deliberately near-instant, faster than the knob) |

The overshoot easing curve is the specific thing that makes native toggles feel "alive" instead of mechanical — a pure CSS `transition-timing-function` swap, zero JS, zero markup change.

**SegmentedControl** (not currently used in this project, but relevant if a future settings screen needs one, e.g. filtering subscriber cabinet by status): pill-shaped container `border-radius: 44px`, `padding: 2px`, with a sliding highlight `div` (`transition: transform 150ms`) — not a per-item background toggle. iOS variant uses `border-radius: 9px` (squared) + a drop shadow on the active pill instead of a filled color.

**Skeleton loading** — directly relevant to `#preview-photo`/`#preview-title` in `index.html` (currently shows literal text "Загрузка...") and to `#settings-channel-photo`/`#settings-channel-title`:
```css
@keyframes skeleton-fade {
  0%, 100% { opacity: .4; }
  50%      { opacity: .7; }
}
.skeleton {
  background: var(--secondary_bg_color); /* base layer */
  position: relative;
}
.skeleton::after {
  content: ''; position: absolute; inset: 0;
  background: var(--bg_color);
  animation: skeleton-fade 1.8s linear infinite;
}
```
Note this is a **pulsing fade**, not the diagonal shimmer-sweep gradient many devs default to — simpler to implement in vanilla CSS (one keyframe, two colors) and it's what Telegram's own component actually does.

**Badge** — directly comparable to `.status-badge` (styles.css:577-613):
- Dot variant: 6px circle, 7px margin.
- Number/text variant: 20px height (24px "large"), `border-radius: 20px` (fully pill), horizontal padding 5px (6px large).
- Color modes are semantic tokens (`primary`/`critical`/`secondary`/`gray`/`white`), not one-off hex codes — this project's `.status-badge--warning` etc. already use hardcoded hex (`#FFF3CD`/`#856404` etc., styles.css:588-613), which is the same class of problem as the "hardcoded colors not synced to theme" issue already being fixed separately. Worth folding badge colors into that same theme-token pass rather than treating it as a separate later fix.

**Section** (grouped list container, comparable to this project's `.channel-list`/`.card-white` pattern): iOS variant gets `border-radius: 12px` on the group with the first/last child individually corner-rounded and a `Divider` auto-inserted between rows — this project already does effectively this (`.channel-list { border-radius: 10px; overflow: hidden }` + `border-bottom` dividers on rows, styles.css:121-138). **This is one pattern the project already gets right** — no change needed here, just confirms the current approach matches the native reference.

**Placeholder** (empty-state component) — comparable to `.empty-state` (styles.css:188-207): centered flex column, `gap: 24px`, `padding: 32px`, optional `children` slot at the top *for an icon/illustration/animation* before the header text, then header → description → optional action button. This project's `.empty-state` (both `#empty-state-section` and `#cabinet-empty-section` in `index.html`) has heading + body but no icon slot at all — purely textual. Adding an icon (even a simple emoji or single-color SVG) above the heading is the one gap vs. the reference pattern.

---

## 3. tma.js / `@telegram-apps/sdk` — vanilla-JS-compatible SDK layer

Distinct from TelegramUI (the *component* library above), the same community also ships an SDK usable without React:
- **Official vanilla template:** [github.com/Telegram-Mini-Apps/vanillajs-template](https://github.com/Telegram-Mini-Apps/vanillajs-template) (uses `@telegram-apps/sdk` + plain JS, no React) — low star count (15) but official.
- **Plain boilerplate, zero dependencies:** [github.com/telegram-mini-apps-dev/vanilla-js-boilerplate](https://github.com/telegram-mini-apps-dev/vanilla-js-boilerplate) — 212 stars, explicitly "without relying on complex build tools or bleeding-edge libraries," i.e. the same philosophy this project already follows. Worth a skim for how it structures theme-param syncing and back-button wiring in plain JS, since that's close to a like-for-like precedent.
- `@telegram-apps/sdk` can be loaded via a plain `<script>` tag (IIFE build from jsDelivr) without a bundler, but the SDK itself only wraps/organizes calls to `window.Telegram.WebApp` — this project's direct use of `telegram-web-app.js` already covers the same surface. **Not worth adopting** — it would add an abstraction layer over an API this project already calls directly, with no vanilla-JS UI benefit (that's what §2's CSS values are for).

---

## 4. Open-source Mini Apps with genuinely good UI (real projects, not toy demos)

All confirmed via GitHub API for star count / recency (checked 2026-07-13):

| Project | Stars | Stack | Why it's a good reference |
|---|---|---|---|
| [kubk/memo-card](https://github.com/kubk/memo-card) | 145, actively maintained | React + TS | Telegram-contest-winning flashcard app. Praised specifically for: streak/heatmap visualization (relevant if this project's blogger dashboard ever gets a revenue heatmap), native push notifications instead of in-app polling, cross-platform consistency (Telegram/browser/iOS/Android) from one codebase. |
| [UselessStudio/TeleOTP](https://github.com/UselessStudio/TeleOTP) | 125 | React + MUI | OTP/2FA manager. Notable for: per-account brand icons (Simple Icons) with user-assignable colors — a pattern this project could reuse for per-channel avatars in the cabinet list — and Lottie/Telegram-sticker animations used for empty/success states instead of static text. |
| [neSpecc/telebook](https://github.com/neSpecc/telebook) | 188 | — | Explicitly built as a Mini-App *reference example*, hotel-booking shaped (list → detail → booking flow) — structurally close to this project's channel-list → detail → payment flow. Worth a direct screen-by-screen skim if a future planner wants a same-shape app to compare against. |
| [deptyped/notepher-bot](https://github.com/deptyped/notepher-bot) | 211 | — | Cloud-synced note app; simple CRUD-list UI, good minimal reference for list+detail without extra chrome. |

**Caveat on scope:** most well-known, visually excellent Telegram Mini Apps at scale (Wallet/@wallet, Hamster Kombat, Notcoin, Fragment) are **closed-source** — they could not be used per the "open source" requirement. The above four are the realistic, verifiable open-source set; none is as visually refined as those closed-source products, which is itself a useful calibration: TelegramUI's component source (§2) is actually the higher-fidelity reference for "what native-feeling components look like in code," while these four are better for "what a real multi-screen app's information architecture looks like."

---

## 5. Haptics — action-to-feedback mapping (since this is being wired up separately, for that work to reference)

Telegram's own docs don't publish a mapping table; this is reconstructed from `docs.telegram-mini-apps.com/platform/haptic-feedback` + community consensus (turumburum.com UX guide):
- Button tap / row tap → `impact('light')`
- Toggle flip (e.g. `#subscription-toggle`) → `impact('light')` or `selectionChanged()` — the latter is the more semantically correct one for a binary on/off flip
- Successful save/publish (e.g. `#publish-button`, `#settings-price-save`) → `notificationOccurred('success')`
- Validation error (e.g. INN format error, price ≤ 0) → `notificationOccurred('error')`
- Destructive action confirm (e.g. `#subscription-cancel-link`) → `impact('medium')` or `notificationOccurred('warning')` before the confirm dialog
- Explicit warning against overuse: "emitting haptic events too often can negatively impact battery" — don't fire on every keystroke in `#about-input`/`#price-input`, only on discrete state transitions.

---

## 6. Screen-by-screen: concrete patterns for this product's actual screens

### Subscriber cabinet / list (`#cabinet-list`, `.cabinet-card`)
- Reference shape: TelegramUI `Cell` + `Badge` composition — avatar/icon on the left (`before`), title + subtitle stacked in the middle, badge and chevron on the right (`after`). This project's `.cabinet-card` (styles.css:635-661) already has this shape (name+badge, meta, trailing chevron) — the gap is purely interaction feedback (§ Tappable) and possibly a channel avatar image where currently there's likely just text (worth checking `renderCabinetCard()` in `app.js`).
- TeleOTP's per-item colored icon pattern is directly applicable: a small colored circle/initial avatar per channel would make the cabinet list scannable at a glance, the way TeleOTP's account list uses brand-colored icons to distinguish services.

### Detail/status screen with state-dependent badges (`#status-section`, `#subscription-section`)
- This project's badge markup (`.status-badge--warning/success/neutral/destructive`) already follows the right *structural* pattern (pill badge + hero checkmark + body text + CTA) — matches TelegramUI's `Badge` component's `mode` prop concept (primary/critical/secondary/gray) almost 1:1, just with hardcoded hex instead of semantic tokens.
- Concrete gap: no transition/animation when the badge changes state (e.g. provisional → confirmed after blogger review). Since this is server-driven (polled via `GET /api/subscriber/state`), a simple cross-fade (`transition: opacity .2s`) when `renderStatusScreen()`/`renderSubscriptionDetail()` swaps badge class would avoid the badge just "popping" to a new color on next poll.

### Settings/toggle row (`#subscription-toggle-row`, `.toggle`)
- Already covered in §2 — swap easing curve, consider track-size bump to 52×32 to match native iOS switch proportions (current 44×24 is closer to Android's older spec).

### Payment/receipt flow (`#payment-section`, `#offer-section`)
- Important scoping note: this project's receipt intake is **explicitly not a file-upload widget in the Mini App** — the code comment in `index.html` (line 241) and `instruction-list` copy ("Пришлите чек прямо в этот чат с ботом — не через Mini App") make clear the receipt goes through bot chat, not the Mini App UI. So TelegramUI's `FileInput` component and any "drag-and-drop receipt upload" pattern from other apps is **not applicable** here — don't let a future pass introduce an in-app upload widget by pattern-matching on "other apps have one," since that would contradict this product's explicit architecture decision.
- What *is* applicable: the `.link-card` payment-link button (styles.css:525-554) and the numbered `.instruction-list` are already a reasonable pattern (prominent colored card for the primary external action + numbered steps below). The main gap is again Tappable feedback on `.link-card` itself (an `<a>` with `cursor: pointer` but no `:active` state).

---

## 7. Prioritized quick wins (given: vanilla JS, no build step, `tg.MainButton` refactor deferred)

Ranked by leverage-per-effort. All are pure CSS or a few lines of JS, none require adopting React/TelegramUI/tma.js as a dependency, and none depend on the `tg.MainButton` refactor landing first.

1. **Add `:active` press feedback to every tappable element** (`.cta-button`, `.list-row`, `.channel-row`, `.cabinet-card`, `.link-card`, `.secondary-link`, `.add-admin-row`, `.compliance-banner`). One shared rule: `transition: opacity .15s ease-out; } :active { opacity: .65; }` (or a background-shift variant for list rows, per TelegramUI's Cell `:hover`/`:active` background using a `--tertiary_bg_color`-equivalent token). This is the single highest-leverage change — right now *nothing* in the UI visibly responds to touch, which is a large contributor to "feels raw." Zero markup changes, one CSS block added near the top of `styles.css`.
2. **Swap the toggle's transition easing from linear to a spring/overshoot curve** (`cubic-bezier(0.175, 0.885, 0.32, 1.275)` for the knob) in `.toggle__knob` (styles.css:683-696). One-line CSS value change, immediately more "alive."
3. **Replace the literal "Загрузка..." text placeholder with a skeleton pulse** on `#preview-title`/`#preview-photo` and the settings equivalents, using the exact TelegramUI keyframe (`opacity .4 → .7` over 1.8s) — a shared `.skeleton` class, applied/removed via JS exactly where `preview-title` is currently set to "Загрузка..." in `app.js`.
4. **Add an icon/illustration slot above the two empty-state headings** (`#empty-state-section`, `#cabinet-empty-section`) — even a single flat-color SVG or emoji — matching the Placeholder pattern's `children` slot before the header. Currently pure text, which reads emptier/rawer than it needs to.
5. **Fold `.status-badge--*` hex colors into the same theme-token pass already underway for the general color fix** rather than treating badges as a separate later cleanup — they're the same root cause (hardcoded hex instead of CSS custom properties), and TelegramUI's own `Badge` modes confirm badges should be theme-driven tokens (`--tgui--button_color`, `--tgui--destructive_text_color`, etc.), not one-off hex per state.

None of these touch `app.js` screen logic, the `tg.MainButton` question, or require a package manager — they're additive CSS (plus ~5-10 lines of JS for #3's class-toggle) layered onto the existing class names already in `index.html`.
