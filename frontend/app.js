/**
 * Onboarding flow (blogger) — Screen 1 (channel picker, ONBD-01, D-04/D-05),
 * Screen 2 (about text, ONBD-02), Screen 3 (price + live preview, ONBD-03/05),
 * Screen 3.5 (payment link + compliance self-attestation, COMP-01, D-06/D-09),
 * Screen 4 (published confirmation, ONBD-04), Screen 5 (settings/cabinet,
 * PRICE-01) with the compliance banner, Screen 5a (price edit sub-screen,
 * PRICE-01/PRICE-02).
 *
 * Subscriber flow (Phase 2 Plan 01/02/03) — Screen 1 (offer, OFFER-01/02),
 * Screen 1a (offer full text), Screen 2 (payment instructions, PAY-01),
 * Screen 3 (access & review status -- Provisional (PAY-04)/Confirmed
 * (PAY-05)/Rejected-resubmission (PAY-06) variants, ACCESS-01/02; Plan 04
 * adds the terminal Revoked variant).
 * Entered when the Mini App is opened with a start_param slug and the
 * current Telegram user is NOT that slug's owner (see initApp below) — the
 * blogger-owner keeps the onboarding/settings flow above. The gated screen
 * is always chosen server-side by GET /api/subscriber/state; the client
 * never decides screen=offer vs screen=payment vs screen=status on its own
 * (UI-SPEC routing rule, T-02-01-02). Receipt intake itself is NOT a Mini
 * App form -- the subscriber sends the receipt as a bot chat message
 * (02-RESEARCH.md Hard Problem 1); Screen 3 only ever mirrors state.
 *
 * Reads Telegram.WebApp.initData and sends it as the auth header on every
 * API call (X-Telegram-Init-Data — matches app/api/deps.py). Screen 3's
 * preview photo is loaded via an authenticated fetch (not a bare <img src>)
 * because /media/channel/<chat_id> requires the same initData header as
 * every other blogger route — never a raw Telegram file URL (Pitfall 3).
 *
 * Screen 3.5 is always shown (no skip action) but every field is optional —
 * "Опубликовать" is always enabled regardless of field state (D-09). Publish
 * returns page_url shaped as https://t.me/<bot_username>?startapp=<slug>
 * (D-08) — never the prototype's placeholder bot.me/<slug> vanity format.
 *
 * Settings (Screen 5) reads GET /api/blogger/settings; the compliance
 * banner is shown only when payments_ready is false (server-computed
 * COMP-01/D-03 gate — never a client-side flag). The price row leads to
 * Screen 5a, which PATCHes /api/blogger/price and shows the PRICE-02 trust
 * copy verbatim.
 */
(function () {
  "use strict";

  var tg = window.Telegram && window.Telegram.WebApp;
  if (tg) {
    tg.ready();
    tg.expand();
  }

  // --- Telegram theme sync -------------------------------------------------
  // Maps this app's base UI-chrome custom properties (background, card,
  // text, accent/button) onto tg.themeParams so the Mini App follows the
  // user's actual Telegram theme instead of the hardcoded :root defaults in
  // styles.css. Those :root values remain as fallback for outside-Telegram
  // testing. Semantic status colors (--color-success, --color-destructive,
  // --color-hairline) have no direct themeParams match and are left as-is.
  var THEME_PARAM_MAP = {
    "--color-bg": "bg_color",
    "--color-card": "secondary_bg_color",
    "--color-accent": "button_color",
    "--color-text": "text_color",
    "--color-text-secondary": "hint_color",
  };

  function applyTelegramTheme() {
    if (!tg || !tg.themeParams) {
      return;
    }
    var params = tg.themeParams;
    Object.keys(THEME_PARAM_MAP).forEach(function (cssVar) {
      var value = params[THEME_PARAM_MAP[cssVar]];
      if (value) {
        document.documentElement.style.setProperty(cssVar, value);
      }
    });
  }

  applyTelegramTheme();
  if (tg && tg.onEvent) {
    tg.onEvent("themeChanged", applyTelegramTheme);
  }

  // --- Haptic feedback helpers ----------------------------------------------
  // Thin wrappers around tg.HapticFeedback so every call site stays a single
  // guarded line. impactOccurred: light for generic taps/navigation (list
  // rows, chevrons, back), medium for primary CTA button presses.
  // notificationOccurred: success on confirmed mutations, error on failed
  // mutations/validation errors.
  function hapticImpact(style) {
    if (tg && tg.HapticFeedback && tg.HapticFeedback.impactOccurred) {
      tg.HapticFeedback.impactOccurred(style);
    }
  }

  function hapticNotify(type) {
    if (tg && tg.HapticFeedback && tg.HapticFeedback.notificationOccurred) {
      tg.HapticFeedback.notificationOccurred(type);
    }
  }

  var headerTitle = document.getElementById("header-title");
  var headerSubtitle = document.getElementById("header-subtitle");
  var backButton = document.getElementById("back-button");
  // Quick fix after 06-mini-app went live: visible-by-default loading cursor
  // shown before initApp()'s API round trip resolves. hideAllSections() below
  // hides it the instant a real screen is chosen and it is never re-shown.
  var appLoadingEl = document.getElementById("app-loading");

  var listSection = document.getElementById("channel-list-section");
  var listEl = document.getElementById("channel-list");
  var emptySection = document.getElementById("empty-state-section");
  var addAdminRow = document.getElementById("add-admin-row");
  var addAdminRowEmpty = document.getElementById("add-admin-row-empty");
  var channelContinueButton = document.getElementById("channel-continue");
  var channelsCabinetLink = document.getElementById("channels-cabinet-link");
  var channelsEmptyCabinetLink = document.getElementById("channels-empty-cabinet-link");

  var aboutSection = document.getElementById("about-section");
  var aboutInput = document.getElementById("about-input");
  var aboutCounter = document.getElementById("about-counter");
  var aboutError = document.getElementById("about-error");
  var aboutContinueButton = document.getElementById("about-continue");

  var priceSection = document.getElementById("price-section");
  var priceInput = document.getElementById("price-input");
  var priceError = document.getElementById("price-error");
  var previewPhoto = document.getElementById("preview-photo");
  var previewTitle = document.getElementById("preview-title");
  var priceContinueButton = document.getElementById("price-continue");

  var complianceSection = document.getElementById("compliance-section");
  var innInput = document.getElementById("inn-input");
  var innError = document.getElementById("inn-error");
  var attestedCheckbox = document.getElementById("attested-checkbox");
  var paymentLinkInput = document.getElementById("payment-link-input");
  var recipientNameInput = document.getElementById("recipient-name-input");
  var recipientNameHint = document.getElementById("recipient-name-hint");
  var publishButton = document.getElementById("publish-button");

  var publishedSection = document.getElementById("published-section");
  var publishedLinkEl = document.getElementById("published-link");
  var copyLinkButton = document.getElementById("copy-link-button");
  var openSettingsButton = document.getElementById("open-settings-button");

  var settingsSection = document.getElementById("settings-section");
  var settingsChannelCard = document.getElementById("settings-channel-card");
  var settingsChannelPhoto = document.getElementById("settings-channel-photo");
  var settingsChannelTitle = document.getElementById("settings-channel-title");
  var lastSettingsChannelChatId = null;
  var complianceBanner = document.getElementById("compliance-banner");
  var channelAdminBanner = document.getElementById("channel-admin-banner");
  var settingsPriceRow = document.getElementById("settings-price-row");
  var settingsPriceValue = document.getElementById("settings-price-value");
  var settingsAboutRow = document.getElementById("settings-about-row");
  var settingsAboutValue = document.getElementById("settings-about-value");
  var settingsLinkRow = document.getElementById("settings-link-row");
  var settingsLinkValue = document.getElementById("settings-link-value");

  var setupChecklist = document.getElementById("setup-checklist");
  var setupChecklistProgress = document.getElementById("setup-checklist-progress");
  var setupSteps = setupChecklist
    ? setupChecklist.querySelectorAll(".setup-step[data-step]")
    : [];

  var priceEditSection = document.getElementById("price-edit-section");
  var settingsPriceInput = document.getElementById("settings-price-input");
  var settingsPriceError = document.getElementById("settings-price-error");
  var settingsPriceSave = document.getElementById("settings-price-save");

  var aboutEditSection = document.getElementById("about-edit-section");
  var settingsAboutInput = document.getElementById("settings-about-input");
  var settingsAboutCounter = document.getElementById("settings-about-counter");
  var settingsAboutError = document.getElementById("settings-about-error");
  var settingsAboutSave = document.getElementById("settings-about-save");

  var settingsComplianceSection = document.getElementById("settings-compliance-section");
  var settingsInnInput = document.getElementById("settings-inn-input");
  var settingsInnError = document.getElementById("settings-inn-error");
  var settingsAttestedCheckbox = document.getElementById("settings-attested-checkbox");
  var settingsPaymentLinkInput = document.getElementById("settings-payment-link-input");
  var settingsPaymentLinkWarning = document.getElementById("settings-payment-link-warning");
  var settingsRecipientNameInput = document.getElementById("settings-recipient-name-input");
  var settingsRecipientNameHint = document.getElementById("settings-recipient-name-hint");
  var settingsComplianceSave = document.getElementById("settings-compliance-save");
  var settingsPaymentRow = document.getElementById("settings-payment-row");
  var settingsProfilePreviewRow = document.getElementById("settings-profile-preview-row");
  // Icon of the "Мой профиль" row -- gets the shared `.skeleton` pulse class
  // (same convention as previewPhoto/settingsChannelPhoto: classList
  // add/remove('skeleton') while a real value is pending) while
  // enterProfilePreview() waits on the one necessary network call
  // (loadSubscriberState) it can't avoid. Unlike those photo elements this
  // icon already has a background color, so only the animation (opacity
  // pulse) becomes visible -- no new CSS needed, no background flash.
  var settingsProfilePreviewIcon = settingsProfilePreviewRow
    ? settingsProfilePreviewRow.querySelector(".list-row__icon")
    : null;
  var settingsSupportRow = document.getElementById("settings-support-row");

  // Quick task 260722-6z0: custom offer-page background upload sub-screen.
  var settingsBackgroundRow = document.getElementById("settings-background-row");
  var backgroundEditSection = document.getElementById("background-edit-section");
  var settingsBackgroundPreview = document.getElementById("settings-background-preview");
  var settingsBackgroundFile = document.getElementById("settings-background-file");
  var settingsBackgroundUpload = document.getElementById("settings-background-upload");
  var settingsBackgroundRemove = document.getElementById("settings-background-remove");

  // Phase 5 Plan 06: white-label per-blogger bot token-handoff flow
  // (05-UI-SPEC.md Screens A-D), reached from the new "Свой бот" Settings row.
  var settingsBotRow = document.getElementById("settings-bot-row");
  var settingsBotValue = document.getElementById("settings-bot-value");
  var botSetupInstructionsSection = document.getElementById("bot-setup-instructions-section");
  var botSetupOpenBotfather = document.getElementById("bot-setup-open-botfather");
  var botSetupArmButton = document.getElementById("bot-setup-arm-button");
  var botSetupWaitingSection = document.getElementById("bot-setup-waiting-section");
  var botSetupOpenBotChat = document.getElementById("bot-setup-open-bot-chat");
  var botSetupTokenError = document.getElementById("bot-setup-token-error");
  var botSetupAdminSection = document.getElementById("bot-setup-admin-section");
  var botSetupAdminUsername = document.getElementById("bot-setup-admin-username");
  var botSetupAdminChannelName = document.getElementById("bot-setup-admin-channel-name");
  var botSetupAdminChannelPhoto = document.getElementById("bot-setup-admin-channel-photo");
  var botSetupAdminChannelTitle = document.getElementById("bot-setup-admin-channel-title");
  var botSetupOpenChannel = document.getElementById("bot-setup-open-channel");
  var botSetupAdminBadge = document.getElementById("bot-setup-admin-badge");
  // Quick task 260803-ng7: Screen C's two copy variants (channel-specific,
  // reused as-is from Settings re-entry; generic, new for onboarding where
  // no channel is linked yet) plus the channel list wrapper, so all three
  // can be shown/hidden as a unit alongside the "Открыть канал" button.
  var botSetupAdminChannelCopy = document.getElementById("bot-setup-admin-channel-copy");
  var botSetupAdminGenericCopy = document.getElementById("bot-setup-admin-generic-copy");
  var botSetupAdminGenericUsername = document.getElementById("bot-setup-admin-generic-username");
  var botSetupAdminChannelList = document.getElementById("bot-setup-admin-channel-list");
  var botSetupDoneSection = document.getElementById("bot-setup-done-section");
  var botSetupDoneUsername = document.getElementById("bot-setup-done-username");
  var botSetupDoneButton = document.getElementById("bot-setup-done-button");
  var lastBotSetupStatus = null; // last GET /api/blogger/bot-setup-status response
  var botSetupPollTimer = null; // recursive setTimeout handle -- always cleared on screen navigation (T-05-06-03)

  var offerSection = document.getElementById("offer-section");
  var offerChannelPhoto = document.getElementById("offer-channel-photo");
  var offerChannelTitle = document.getElementById("offer-channel-title");
  var offerAbout = document.getElementById("offer-about");
  var offerAboutBlock = document.getElementById("offer-about-block");
  var offerFulltextLink = document.getElementById("offer-fulltext-link");
  var offerAcceptButton = document.getElementById("offer-accept-button");
  var offerConfirmCheckbox = document.getElementById("offer-confirm-checkbox");
  var offerPreviewBanner = document.getElementById("offer-preview-banner");

  var offerFulltextSection = document.getElementById("offer-fulltext-section");

  var paymentSection = document.getElementById("payment-section");
  var paymentPreviewBanner = document.getElementById("payment-preview-banner");
  var paymentBlocked = document.getElementById("payment-blocked");
  var paymentContent = document.getElementById("payment-content");
  var paymentPriceValue = document.getElementById("payment-price-value");
  var paymentInstructionPrice = document.getElementById("payment-instruction-price");
  var paymentLinkCard = document.getElementById("payment-link-card");
  var paymentCtaButton = document.getElementById("payment-cta-button");

  var statusSection = document.getElementById("status-section");
  var statusCheck = document.getElementById("status-check");
  var statusBadge = document.getElementById("status-badge");
  var statusBody = document.getElementById("status-body");
  var statusCtaButton = document.getElementById("status-cta-button");
  var paymentSupportLink = document.getElementById("payment-support-link");
  var statusSupportLink = document.getElementById("status-support-link");

  var cabinetSection = document.getElementById("cabinet-section");
  var cabinetListEl = document.getElementById("cabinet-list");
  var cabinetEmptySection = document.getElementById("cabinet-empty-section");

  var subscriptionSection = document.getElementById("subscription-section");
  var subscriptionCheck = document.getElementById("subscription-check");
  var subscriptionBadge = document.getElementById("subscription-badge");
  var subscriptionBody = document.getElementById("subscription-body");
  var subscriptionToggleRow = document.getElementById("subscription-toggle-row");
  var subscriptionToggle = document.getElementById("subscription-toggle");
  var subscriptionCtaButton = document.getElementById("subscription-cta-button");
  var subscriptionSupportLink = document.getElementById("subscription-support-link");

  var supportSection = document.getElementById("support-section");
  var supportInput = document.getElementById("support-input");
  var supportCounter = document.getElementById("support-counter");
  var supportError = document.getElementById("support-error");
  var supportSubmitButton = document.getElementById("support-submit-button");

  var settingsDashboardRow = document.getElementById("settings-dashboard-row");
  var dashboardSection = document.getElementById("dashboard-section");
  var dashboardMonthRow = document.getElementById("dashboard-month-row");
  var dashboardMonthPrev = document.getElementById("dashboard-month-prev");
  var dashboardMonthNext = document.getElementById("dashboard-month-next");
  var dashboardMonthLabel = document.getElementById("dashboard-month-label");
  var dashboardHeroPill = document.getElementById("dashboard-hero-pill");
  var dashboardCustomToggle = document.getElementById("dashboard-custom-toggle");
  var dashboardRangeRow = document.getElementById("dashboard-range-row");
  var dashboardRangeFrom = document.getElementById("dashboard-range-from");
  var dashboardRangeTo = document.getElementById("dashboard-range-to");
  var dashboardRangeApply = document.getElementById("dashboard-range-apply");
  var dashboardRangeBack = document.getElementById("dashboard-range-back");
  var dashboardMetricJoined = document.getElementById("dashboard-metric-joined");
  var dashboardMetricLeft = document.getElementById("dashboard-metric-left");
  var dashboardRevenueValue = document.getElementById("dashboard-revenue-value");
  var dashboardRevenueCaption = document.getElementById("dashboard-revenue-caption");
  var dashboardJoinedList = document.getElementById("dashboard-joined-list");
  var dashboardJoinedEmpty = document.getElementById("dashboard-joined-empty");
  var dashboardLeftList = document.getElementById("dashboard-left-list");
  var dashboardLeftEmpty = document.getElementById("dashboard-left-empty");
  var dashboardExpiringList = document.getElementById("dashboard-expiring-list");
  var dashboardExpiringEmpty = document.getElementById("dashboard-expiring-empty");
  var dashboardSubscribersLink = document.getElementById("dashboard-subscribers-link");

  var subscribersSection = document.getElementById("subscribers-section");
  var subscribersList = document.getElementById("subscribers-list");
  var subscribersEmpty = document.getElementById("subscribers-empty");

  var selectedChannel = null; // { chat_id, title }
  var currentScreen = "channels";
  var lastSettings = null;
  // Quick task 260803-ng7: the module-level PLATFORM bot username variable
  // from Quick task 260803-9td was removed -- openAddAdminInstructions()
  // now reads the blogger's OWN bot username from lastBotSetupStatus
  // instead, since this alert must never name Portal (the whole point of
  // this task). The backend's platform_bot_username SettingsOut field is
  // left alone (a separate concern; other clients may read it later).
  var subscriberSlug = null; // blogger_slug this subscriber session is scoped to
  var previewMode = false; // true only while a blogger is viewing their own offer/payment screens read-only
  // Quick Task 260803-48l: read once at load time from the URL's query
  // string. Telegram puts its own payload in the URL HASH (#tgWebAppData=...),
  // never the query string, so window.location.search stays clean here even
  // though tg.initDataUnsafe carries the same session. Regex is bounded by
  // ?/& on the left and &/end on the right so it matches the marker as a
  // whole parameter, not a substring of some other value.
  var openedViaBloggerBot = /[?&]src=blogger_bot(&|$)/.test(window.location.search);
  // Which entry point started the CURRENT preview: "settings" (the Settings
  // row, Quick Task 260720-prv) or "bloggerBot" (the per-blogger bot's Menu
  // Button, Quick Task 260803-48l) or null when not previewing. Determines
  // where goBack() and showScreen() route preview-exit/back-button.
  var previewEntry = null;
  // Quick Task 260803-9ex: how the CURRENT cabinet/cabinet-empty screen was
  // reached. null means the cabinet is a true entry point (today's behavior:
  // no back button, server-driven routing at app start or the per-blogger
  // bot's own Menu Button entry). "channelsLink" means it was opened via the
  // «Мои подписки» footnote link on the channels screen -- showScreen() and
  // goBack() both read this to give that path a working back button, mirroring
  // how previewEntry already lets one screen behave differently depending on
  // how it was entered.
  var cabinetEntry = null;
  // Quick task 260803-ng7: which entry point started the CURRENT bot-setup
  // (Screens A-D) flow -- "settings" (the existing "Свой бот" Settings row)
  // or "onboarding" (a first-run blogger routed here before the channel
  // picker, D-02/D-03). Read by showScreen() (to blank the step subtitle
  // and the header back button outside onboarding) and by goBack()/the
  // Screen D CTA (to decide whether "back"/"forward" lands on Settings or
  // continues the onboarding sequence). Mirrors previewEntry/cabinetEntry's
  // exact idiom above.
  var botSetupEntry = "settings";
  var supportContext = "subscriber"; // "subscriber" (default, 3 existing entry points) | "blogger" (Settings row, quick task 260721-kxc)
  var lastSubscriberState = null; // last GET /api/subscriber/state response
  var lastCabinetData = null; // last GET /api/subscriber/cabinet response
  var lastSubscriptionDetail = null; // last GET/PATCH/POST .../subscription/{slug}... response

  // Dashboard period state (D-01) -- "month" (default, month switcher) or
  // "range" (custom From/To). dashboardMonthDate is always the FIRST DAY of
  // the currently-displayed month (local Date, recomputed to UTC bounds
  // when building the request). dashboardRange{From,To}Value only reflect
  // an APPLIED range (set on "Применить", not on every keystroke).
  var dashboardMode = "month";
  var dashboardMonthDate = null;
  var dashboardRangeFromValue = null;
  var dashboardRangeToValue = null;

  // Support screen (SUPP-01, SUPP-02, D-04) -- remembers which subscriber
  // screen opened it so goBack() returns there (Payment/Status/Subscription
  // are the only entry points, per 04-UI-SPEC.md).
  var supportReturnScreen = null;

  function getInitData() {
    if (tg && tg.initData) {
      return tg.initData;
    }
    return "";
  }

  function apiFetch(path, options) {
    options = options || {};
    options.headers = options.headers || {};
    options.headers["X-Telegram-Init-Data"] = getInitData();
    // Quick task 260722-q2m (BUG 3): the response header alone
    // (Cache-Control: no-store, app/main.py's no_cache_shell) was not fully
    // trusted for this class of bug in this codebase -- the part-8 self-heal
    // script (index.html) needed the request-level `cache: "no-store"` fetch
    // flag specifically because a response header did not reliably stop
    // Telegram's WKWebView from replaying a stale response for a repeated
    // URL. Applying the same explicit network-bypass flag to every apiFetch
    // call (not just the shell's self-heal check) so a query string that's
    // identical across an entire calendar month (e.g. Dashboard's default
    // period bounds) can never be served from a stale cache entry.
    options.cache = "no-store";
    return fetch(path, options);
  }

  // --- Screen navigation -------------------------------------------------

  // Quick task 260803-ng7 (D-02): sequential 1-7 numbering across the WHOLE
  // onboarding now that own-bot setup runs BEFORE channel connection -- the
  // three bot-setup screens are Шаг 1-3, channels is Шаг 4, about Шаг 5,
  // price Шаг 6, compliance Шаг 7. This one table serves BOTH the
  // onboarding entry point and the Settings "Свой бот" re-entry point;
  // showScreen() blanks the subtitle for the latter (see the botSetupEntry
  // guard below) rather than forking this into two tables.
  var SCREEN_META = {
    channels: { title: "Подключение канала", subtitle: "Шаг 4 из 7" },
    about: { title: "О себе", subtitle: "Шаг 5 из 7" },
    price: { title: "Цена подписки", subtitle: "Шаг 6 из 7" },
    compliance: { title: "Приём оплат", subtitle: "Шаг 7 из 7" },
    published: { title: "Готово", subtitle: "" },
    settings: { title: "Настройки", subtitle: "" },
    priceEdit: { title: "Цена подписки", subtitle: "" },
    aboutEdit: { title: "О себе", subtitle: "" },
    settingsCompliance: { title: "Приём оплат", subtitle: "" },
    // quick task 260722-6z0.
    backgroundEdit: { title: "Фон страницы", subtitle: "" },
    // Phase 5 Plan 06 -- white-label per-blogger bot token-handoff flow
    // (05-UI-SPEC.md Screens A-D). Quick task 260803-ng7: relocated to
    // Шаг 1-3 of the reordered 1-7 onboarding scheme (D-02) -- reached
    // FIRST now, ahead of channels/about/price/compliance, in addition to
    // its existing "Свой бот" Settings-row re-entry (whose subtitle is
    // blanked by the botSetupEntry guard in showScreen()).
    botSetupInstructions: { title: "Свой бот", subtitle: "Шаг 1 из 7" },
    botSetupWaiting: { title: "Свой бот", subtitle: "Шаг 2 из 7" },
    botSetupAdmin: { title: "Свой бот", subtitle: "Шаг 3 из 7" },
    // Confirmation beat, not a numbered step (unchanged).
    botSetupDone: { title: "Готово", subtitle: "" },
    offer: { title: "Оферта", subtitle: "" },
    offerFulltext: { title: "Оферта", subtitle: "Полный текст" },
    payment: { title: "Оплата и подтверждение", subtitle: "" },
    status: { title: "Статус подписки", subtitle: "" },
    cabinet: { title: "Мои подписки", subtitle: "список подписок" },
    "cabinet-empty": { title: "Мои подписки", subtitle: "" },
    subscription: { title: "Подписка", subtitle: "подписка" },
    // subtitle is overwritten by updateDashboardHeaderSubtitle() right after
    // showScreen() applies this default -- reflects whichever period
    // (month label or custom range) is currently active (D-01).
    dashboard: { title: "Дашборд", subtitle: "" },
    // "Подписчики" (NJ1-SUBSCRIBERS-SCREEN, Quick Task 260719-nj1) -- a NEW
    // screen, reached from the Dashboard's "Все подписчики →" link; NOT in
    // NO_BACK_SCREENS below, so the standard back button returns to
    // "dashboard" (see goBack()).
    subscribers: { title: "Подписчики", subtitle: "" },
    // title is overwritten by openSupportScreen() when the blogger's name
    // is already known client-side (e.g. opened from the Subscription
    // detail screen); "Поддержка" is the fallback otherwise (Payment/Status
    // screens don't hold a blogger display name client-side).
    support: { title: "Поддержка", subtitle: "поддержка" },
  };

  // Screens with no meaningful "back" destination hide the Telegram back
  // button. offer/payment/status/cabinet(-empty) are entry points reached
  // straight from initApp()'s server-driven routing — whichever one is
  // named is the first screen of that session. "subscription" IS reached
  // from within the app (tapping a cabinet row) so it keeps the back button
  // (returns to "cabinet" via goBack()).
  var NO_BACK_SCREENS = {
    channels: true,
    offer: true,
    payment: true,
    status: true,
    cabinet: true,
    "cabinet-empty": true,
    // Quick task 260803-ng7 (D-02/D-03): botSetupInstructions is now Шаг 1
    // of onboarding -- a legitimate entry point with no back destination
    // during onboarding. The Settings-row re-entry exception is handled
    // separately below (cabinetLinkBackVisible's sibling), not by widening
    // this map.
    botSetupInstructions: true,
  };

  function hideAllSections() {
    appLoadingEl.classList.add("hidden");
    listSection.classList.add("hidden");
    emptySection.classList.add("hidden");
    aboutSection.classList.add("hidden");
    priceSection.classList.add("hidden");
    complianceSection.classList.add("hidden");
    publishedSection.classList.add("hidden");
    settingsSection.classList.add("hidden");
    priceEditSection.classList.add("hidden");
    aboutEditSection.classList.add("hidden");
    settingsComplianceSection.classList.add("hidden");
    backgroundEditSection.classList.add("hidden");
    botSetupInstructionsSection.classList.add("hidden");
    botSetupWaitingSection.classList.add("hidden");
    botSetupAdminSection.classList.add("hidden");
    botSetupDoneSection.classList.add("hidden");
    offerSection.classList.add("hidden");
    offerFulltextSection.classList.add("hidden");
    paymentSection.classList.add("hidden");
    statusSection.classList.add("hidden");
    cabinetSection.classList.add("hidden");
    cabinetEmptySection.classList.add("hidden");
    subscriptionSection.classList.add("hidden");
    dashboardSection.classList.add("hidden");
    subscribersSection.classList.add("hidden");
    supportSection.classList.add("hidden");
  }

  function showScreen(name) {
    currentScreen = name;
    // T-05-06-03: the bot-setup status poll must never survive a navigation
    // away from Screens B/C -- clearing unconditionally here (regardless of
    // destination) is the single choke point that guarantees it, rather than
    // relying on every individual navigation call site to remember.
    clearBotSetupPoll();
    hideAllSections();

    var meta = SCREEN_META[name];
    if (meta && headerTitle && headerSubtitle) {
      headerTitle.textContent = meta.title;
      headerSubtitle.textContent = meta.subtitle;
    }

    // Quick task 260803-ng7: SCREEN_META's step subtitle for the four
    // bot-setup screens only applies when this flow is the CURRENT
    // onboarding run (botSetupEntry === "onboarding") -- a published
    // blogger reopening the "Свой бот" Settings row is NOT on step one of
    // seven, so blank it rather than fork SCREEN_META into two tables.
    if (
      headerSubtitle &&
      (name === "botSetupInstructions" ||
        name === "botSetupWaiting" ||
        name === "botSetupAdmin" ||
        name === "botSetupDone") &&
      botSetupEntry !== "onboarding"
    ) {
      headerSubtitle.textContent = "";
    }

    if (tg && tg.BackButton) {
      if (NO_BACK_SCREENS[name]) {
        tg.BackButton.hide();
      } else {
        tg.BackButton.show();
      }
    }

    if (backButton) {
      // Custom in-header back button follows the SAME NO_BACK_SCREENS gate as
      // the native Telegram button above (fixes 260721-3ow: it was always
      // visible, so tapping it on an entry-point screen fell through goBack()
      // to tg.close() and silently closed the whole Mini App). Kept visible
      // while previewEntry === "settings" — it is the ONLY control that exits
      // the Settings-row "Мой профиль" preview (the preview banner has no
      // exit button), so hiding it there would break preview-exit (see
      // goBack()'s previewMode branch). Quick Task 260803-48l: a
      // "bloggerBot"-entered preview (per-blogger bot Menu Button) shows NO
      // back button on offer/payment/status — matching what a real
      // subscriber sees on those entry screens, since there is no Settings
      // screen behind it to return to. Quick Task 260803-9ex: also kept
      // visible on "cabinet"/"cabinet-empty" when cabinetEntry ===
      // "channelsLink" — the cabinet was reached via the channels screen's
      // «Мои подписки» link, so unlike a real entry-point cabinet it DOES
      // have a meaningful back destination (goBack() routes it there).
      var cabinetLinkBackVisible =
        (name === "cabinet" || name === "cabinet-empty") && cabinetEntry === "channelsLink";
      // Quick task 260803-ng7: mirrors cabinetLinkBackVisible's exact shape.
      // botSetupInstructions is Шаг 1 of onboarding (no back destination,
      // hence NO_BACK_SCREENS above), but when reached via the Settings
      // "Свой бот" row it DOES have one (Settings) -- this custom button is
      // the only one that reflects that, the native tg.BackButton branch
      // above stays keyed off NO_BACK_SCREENS alone (out of scope to widen).
      var botSetupInstructionsBackVisible =
        name === "botSetupInstructions" && botSetupEntry === "settings";
      backButton.classList.toggle(
        "hidden",
        !!NO_BACK_SCREENS[name] &&
          previewEntry !== "settings" &&
          !cabinetLinkBackVisible &&
          !botSetupInstructionsBackVisible
      );
    }

    if (name === "channels") {
      renderChannels(lastChannels);
    } else if (name === "about") {
      aboutSection.classList.remove("hidden");
    } else if (name === "price") {
      priceSection.classList.remove("hidden");
      loadChannelPreview();
    } else if (name === "compliance") {
      complianceSection.classList.remove("hidden");
      updateRecipientNameHint(recipientNameInput, recipientNameHint);
    } else if (name === "published") {
      publishedSection.classList.remove("hidden");
    } else if (name === "settings") {
      settingsSection.classList.remove("hidden");
      // Defensive reset: guarantees the "Мой профиль" icon's loading pulse
      // (added synchronously in enterProfilePreview()) never lingers into a
      // later Settings visit, even though the success path already hides
      // this whole section before the pulse would otherwise matter.
      if (settingsProfilePreviewIcon) {
        settingsProfilePreviewIcon.classList.remove("skeleton");
      }
      loadSettings();
    } else if (name === "priceEdit") {
      priceEditSection.classList.remove("hidden");
      settingsPriceError.classList.add("hidden");
      if (lastSettings && lastSettings.price != null) {
        settingsPriceInput.value = lastSettings.price;
      }
    } else if (name === "aboutEdit") {
      aboutEditSection.classList.remove("hidden");
      settingsAboutError.classList.add("hidden");
      settingsAboutInput.value = lastSettings && lastSettings.about ? lastSettings.about : "";
      settingsAboutCounter.textContent = String(settingsAboutInput.value.length);
    } else if (name === "settingsCompliance") {
      settingsComplianceSection.classList.remove("hidden");
      settingsInnError.classList.add("hidden");
      if (lastSettings) {
        settingsInnInput.value = lastSettings.inn || "";
        settingsAttestedCheckbox.checked = !!lastSettings.attested;
        settingsPaymentLinkInput.value = lastSettings.payment_link || "";
        settingsRecipientNameInput.value = lastSettings.recipient_full_name || "";
        updatePaymentLinkWarning();
        updateRecipientNameHint(settingsRecipientNameInput, settingsRecipientNameHint);
      }
    } else if (name === "backgroundEdit") {
      backgroundEditSection.classList.remove("hidden");
      renderBackgroundPreview(lastSettings && lastSettings.background_image_data_uri);
    } else if (name === "botSetupInstructions") {
      botSetupInstructionsSection.classList.remove("hidden");
    } else if (name === "botSetupWaiting") {
      botSetupWaitingSection.classList.remove("hidden");
      if (botSetupTokenError) {
        botSetupTokenError.classList.add("hidden");
      }
      startBotSetupPoll();
    } else if (name === "botSetupAdmin") {
      botSetupAdminSection.classList.remove("hidden");
      renderBotSetupAdminScreen();
      startBotSetupPoll();
    } else if (name === "botSetupDone") {
      botSetupDoneSection.classList.remove("hidden");
      if (botSetupDoneUsername) {
        botSetupDoneUsername.textContent =
          lastBotSetupStatus && lastBotSetupStatus.bot_username
            ? "@" + lastBotSetupStatus.bot_username
            : "—";
      }
      // Quick task 260803-ng7: the CTA advances FORWARD to the channel
      // picker during onboarding (Шаг 3 -> Шаг 4) instead of returning to
      // Settings, which isn't a reachable destination for an unpublished
      // blogger yet -- label reflects which action it will take.
      if (botSetupDoneButton) {
        botSetupDoneButton.textContent = botSetupEntry === "onboarding" ? "Продолжить" : "Готово";
      }
    } else if (name === "offer") {
      offerSection.classList.remove("hidden");
    } else if (name === "offerFulltext") {
      offerFulltextSection.classList.remove("hidden");
    } else if (name === "payment") {
      paymentSection.classList.remove("hidden");
      loadPaymentInfo();
    } else if (name === "status") {
      renderStatusScreen();
      statusSection.classList.remove("hidden");
    } else if (name === "cabinet") {
      // Data is already fetched and rendered into #cabinet-list by
      // renderCabinetList() before this screen is shown (mirrors
      // loadSubscriberState()'s "fetch, store, then showScreen" order) --
      // no re-fetch here.
      cabinetSection.classList.remove("hidden");
    } else if (name === "cabinet-empty") {
      cabinetEmptySection.classList.remove("hidden");
    } else if (name === "subscription") {
      // Data is already fetched and rendered by renderSubscriptionDetail()
      // before this screen is shown (mirrors the cabinet's fetch-then-show
      // order) -- no re-fetch here.
      subscriptionSection.classList.remove("hidden");
    } else if (name === "dashboard") {
      dashboardSection.classList.remove("hidden");
      if (!dashboardMonthDate) {
        dashboardMonthDate = startOfMonth(new Date());
      }
      updateDashboardPeriodUI();
      updateDashboardHeaderSubtitle();
      // A fresh custom range with no applied From/To yet has nothing to
      // fetch -- "Применить" is what triggers the first range fetch.
      if (dashboardMode !== "range" || (dashboardRangeFromValue && dashboardRangeToValue)) {
        loadDashboard();
      }
    } else if (name === "subscribers") {
      subscribersSection.classList.remove("hidden");
      loadSubscribers();
    } else if (name === "support") {
      // openSupportScreen() already reset the textarea/counter/error and
      // the disabled CTA state before calling showScreen() -- no fetch
      // here, this is a plain form (D-04: no inbox/history to load).
      supportSection.classList.remove("hidden");
    }
  }

  function goBack() {
    hapticImpact("light");
    if (currentScreen === "about") {
      showScreen("channels");
    } else if (currentScreen === "price") {
      showScreen("about");
    } else if (currentScreen === "compliance") {
      showScreen("price");
    } else if (currentScreen === "priceEdit") {
      showScreen("settings");
    } else if (currentScreen === "aboutEdit") {
      showScreen("settings");
    } else if (currentScreen === "backgroundEdit") {
      showScreen("settings");
    } else if (
      currentScreen === "botSetupInstructions" ||
      currentScreen === "botSetupWaiting" ||
      currentScreen === "botSetupAdmin" ||
      currentScreen === "botSetupDone"
    ) {
      // Poll timer (Screens B/C) is already cleared inside showScreen()
      // itself -- no separate cleanup needed here.
      // Quick task 260803-ng7: Settings is NOT a reachable destination for
      // an unpublished blogger mid-onboarding (its data was never loaded)
      // -- route back to the flow's own entry point (the instructions
      // screen) instead. The instructions screen itself never reaches this
      // branch during onboarding (step 4's NO_BACK_SCREENS entry hides its
      // back button there).
      if (botSetupEntry === "onboarding") {
        showScreen("botSetupInstructions");
      } else {
        showScreen("settings");
      }
    } else if (currentScreen === "settingsCompliance") {
      showScreen("settings");
    } else if (currentScreen === "dashboard") {
      showScreen("settings");
    } else if (currentScreen === "subscribers") {
      showScreen("dashboard");
    } else if (currentScreen === "support") {
      // Returns to whichever subscriber screen opened Support (Payment,
      // Status, or Subscription -- 04-UI-SPEC.md); falls back to "payment"
      // if that was somehow never set.
      showScreen(supportReturnScreen || "payment");
    } else if (currentScreen === "settings" || currentScreen === "published") {
      // Fetch-then-show (mirrors resolveNonBloggerEntry's pattern) rather
      // than showScreen("channels") followed by loadChannels() -- the old
      // order rendered whatever lastChannels held BEFORE the fetch resolved
      // (still [] if this session reached Settings directly from initApp()
      // without ever loading the channel list first, e.g. a returning
      // published blogger), flashing "Каналов пока нет" for a moment before
      // the real list popped in a beat later. Confirmed live/annoying to
      // the user. Staying on the current screen a little longer while the
      // fetch is in flight reads better than flashing a wrong empty state.
      apiFetch("/api/blogger/channels")
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (channels) {
          renderChannels(channels);
          showScreen("channels");
        })
        .catch(function () {
          renderChannels([]);
          showScreen("channels");
        });
    } else if (
      previewMode &&
      previewEntry === "settings" &&
      (currentScreen === "offer" || currentScreen === "payment" || currentScreen === "status")
    ) {
      // Quick Task 260720-prv: exits the "Мой профиль" preview cleanly back
      // to Settings. Must be checked BEFORE the offerFulltext branch below --
      // offerFulltext itself still always routes back to "offer" (reached
      // from the "Открыть полный текст →" link in both real and preview use)
      // and must stay unaffected by preview mode. Quick Task 260803-48l:
      // narrowed to previewEntry === "settings" only -- a "bloggerBot"
      // preview (entered via the per-blogger bot's Menu Button) has no
      // Settings screen behind it, so it falls through the remaining
      // else-if chain to the terminal tg.close() instead.
      previewMode = false;
      previewEntry = null;
      subscriberSlug = null;
      showScreen("settings");
    } else if (currentScreen === "offerFulltext") {
      showScreen("offer");
    } else if (currentScreen === "subscription") {
      // Re-fetch rather than replay stale cabinet data -- toggling the
      // reminder switch on the detail screen may have changed this row's
      // state/badge.
      loadCabinet();
    } else if (
      (currentScreen === "cabinet" || currentScreen === "cabinet-empty") &&
      cabinetEntry === "channelsLink"
    ) {
      // Quick Task 260803-9ex: cabinet reached via the channels screen's
      // «Мои подписки» link. Clear the flag (its provenance is consumed once
      // used) and return to the channels screen -- no refetch needed,
      // showScreen("channels") re-renders from lastChannels, which
      // resolveNonBloggerEntry() already populated before this cabinet was
      // ever shown, so this is flash-free by construction.
      cabinetEntry = null;
      showScreen("channels");
    } else if (tg) {
      tg.close();
    }
  }

  if (backButton) {
    backButton.addEventListener("click", goBack);
  }
  if (tg && tg.BackButton) {
    tg.BackButton.onClick(goBack);
  }

  // --- Screen 1: channel picker -------------------------------------------

  var lastChannels = [];

  function renderChannelRow(channel) {
    var li = document.createElement("li");
    li.className = "channel-row";
    li.dataset.chatId = String(channel.chat_id);

    var title = document.createElement("span");
    title.className = "channel-row__title";
    title.textContent = channel.title || ("Канал " + channel.chat_id);
    li.appendChild(title);

    var check = document.createElement("span");
    check.className = "channel-row__check";
    check.setAttribute("aria-label", "Бот подключён администратором");
    check.setAttribute("role", "img");
    check.textContent = "✓";
    li.appendChild(check);

    li.addEventListener("click", function () {
      hapticImpact("light");
      selectedChannel = { chat_id: channel.chat_id, title: channel.title };
      Array.prototype.forEach.call(
        listEl.querySelectorAll(".channel-row"),
        function (row) {
          row.classList.toggle(
            "channel-row--selected",
            row.dataset.chatId === String(channel.chat_id)
          );
        }
      );
      if (channelContinueButton) {
        channelContinueButton.disabled = false;
      }
    });

    return li;
  }

  function renderChannels(channels) {
    lastChannels = channels || [];

    if (!lastChannels.length) {
      listSection.classList.add("hidden");
      emptySection.classList.remove("hidden");
      return;
    }

    listEl.innerHTML = "";
    lastChannels.forEach(function (channel) {
      listEl.appendChild(renderChannelRow(channel));
    });

    emptySection.classList.add("hidden");
    listSection.classList.remove("hidden");
  }

  function openAddAdminInstructions() {
    if (tg && tg.showAlert) {
      var prefix =
        "Откройте настройки вашего канала в Telegram → Администраторы → Добавить администратора → ";
      // Quick task 260803-ng7: repointed at the blogger's OWN bot -- this
      // alert is reached from the channel-picker screen (Шаг 4) and its
      // empty state, exactly the step this task removes Portal from.
      // Falls back to generic wording when the own-bot username isn't
      // known yet, NEVER to the platform bot's username (that would
      // reintroduce the bug this task fixes).
      var ownBotUsername = lastBotSetupStatus && lastBotSetupStatus.bot_username;
      var suffix = ownBotUsername
        ? "выберите @" + ownBotUsername + "."
        : "выберите этого бота.";
      tg.showAlert(prefix + suffix);
    }
  }

  if (addAdminRow) {
    addAdminRow.addEventListener("click", function () {
      hapticImpact("light");
      openAddAdminInstructions();
    });
  }

  if (addAdminRowEmpty) {
    addAdminRowEmpty.addEventListener("click", function () {
      hapticImpact("light");
      openAddAdminInstructions();
    });
  }

  if (channelContinueButton) {
    channelContinueButton.addEventListener("click", function () {
      if (!selectedChannel) {
        return;
      }
      hapticImpact("medium");
      showScreen("about");
    });
  }

  // Quick Task 260803-9ex: both footnote links open the subscriber cabinet
  // that resolveNonBloggerEntry() used to fall through to automatically --
  // same loadCabinet() call, now reached by explicit tap instead. Setting
  // cabinetEntry BEFORE loadCabinet() ensures showScreen()'s back-button
  // toggle already sees the flag on the very first render of the cabinet.
  if (channelsCabinetLink) {
    channelsCabinetLink.addEventListener("click", function () {
      hapticImpact("light");
      cabinetEntry = "channelsLink";
      loadCabinet();
    });
  }

  if (channelsEmptyCabinetLink) {
    channelsEmptyCabinetLink.addEventListener("click", function () {
      hapticImpact("light");
      cabinetEntry = "channelsLink";
      loadCabinet();
    });
  }

  function loadChannels() {
    apiFetch("/api/blogger/channels")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(renderChannels)
      .catch(function () {
        // Auth failure or network error: fall back to the add-admin
        // instructions rather than showing a blank/broken screen.
        renderChannels([]);
      });
  }

  // --- Screen 2: about text (ONBD-02) -------------------------------------

  // Shared char limiter for any textarea-with-counter (onboarding Screen 2,
  // the Settings about-edit screen, and the Support screen). This is UX
  // only — the real bound is the server's own Field(max_length=...)
  // (OnboardingDetailsIn.about=300, SupportMessageIn.message_text=500 --
  // app/api/schemas.py); this helper just keeps the client value in sync
  // with what the server will accept, including on paste (native
  // `maxlength` only blocks per-keystroke typing, not paste). maxLen
  // defaults to 300 so every pre-existing caller (About text) is unchanged;
  // the Support screen passes 500 explicitly (Phase 4 Plan 02).
  function attachAboutLimit(inputEl, counterEl, errorEl, maxLen) {
    if (!inputEl || !counterEl) {
      return;
    }
    maxLen = maxLen || 300;
    inputEl.addEventListener("input", function () {
      if (inputEl.value.length > maxLen) {
        inputEl.value = inputEl.value.slice(0, maxLen);
      }
      counterEl.textContent = String(inputEl.value.length);
      if (errorEl) {
        errorEl.classList.add("hidden");
      }
    });
  }

  attachAboutLimit(aboutInput, aboutCounter, aboutError);

  if (aboutContinueButton) {
    aboutContinueButton.addEventListener("click", function () {
      var about = aboutInput.value;
      hapticImpact("medium");
      if (about.length > 300) {
        hapticNotify("error");
        aboutError.classList.remove("hidden");
        return;
      }

      apiFetch("/api/blogger/onboarding-details", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ about: about }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function () {
          showScreen("price");
        })
        .catch(function () {
          hapticNotify("error");
          aboutError.classList.remove("hidden");
        });
    });
  }

  // --- Screen 3: price + live preview (ONBD-03, ONBD-05) -----------------

  function loadChannelPreview() {
    if (!selectedChannel) {
      return;
    }

    // Title is already known client-side (set at channel-selection time),
    // so render it immediately/synchronously instead of showing a
    // skeleton and waiting on the preview fetch (quick-260716-s4i).
    // Reconciled to the server value below if it ever differs (e.g.
    // channel renamed on Telegram since the channels list was fetched).
    previewTitle.textContent = selectedChannel.title || "Ваш канал";
    previewTitle.classList.remove("skeleton");

    // Skeleton shows immediately, no deferral (reverts quick-260713-tr4's
    // 150ms-delayed reveal, which traded a consistent loading state for
    // avoiding a flicker on fast connections -- confirmed live that the
    // inconsistency itself read as more jarring/"triggering" than a fast
    // connection's brief skeleton blip does). Uses .invisible (not .hidden)
    // as the pre-decision fallback only for the synchronous reset below --
    // .hidden collapses width to 0, which snapped the title text sideways
    // the instant the circle appeared (confirmed live via a frame-by-frame
    // screen recording). Only the genuinely-final "no photo" outcomes below
    // still use .hidden, collapsing the row for good.
    previewPhoto.removeAttribute("src");
    previewPhoto.classList.add("skeleton");
    previewPhoto.classList.remove("hidden", "invisible");

    apiFetch(
      "/api/blogger/channel-preview?chat_id=" + encodeURIComponent(selectedChannel.chat_id)
    )
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (preview) {
        previewTitle.classList.remove("skeleton");
        previewTitle.textContent = preview.title;
        // photo_data_uri is embedded directly in this same response (no
        // second fetch to photo_url) -- that extra round-trip was the
        // visible gap between the row appearing and its photo showing.
        previewPhoto.classList.remove("skeleton", "invisible");
        if (preview.photo_data_uri) {
          previewPhoto.classList.remove("hidden");
          previewPhoto.src = preview.photo_data_uri;
        } else {
          previewPhoto.classList.add("hidden");
        }
      })
      .catch(function () {
        previewTitle.classList.remove("skeleton");
        previewTitle.textContent = selectedChannel.title || "Ваш канал";
        previewPhoto.classList.remove("skeleton", "invisible");
        previewPhoto.classList.add("hidden");
      });
  }

  if (priceContinueButton) {
    priceContinueButton.addEventListener("click", function () {
      var rawPrice = priceInput.value;
      var price = parseFloat(rawPrice);
      hapticImpact("medium");
      if (!(price > 0)) {
        hapticNotify("error");
        priceError.classList.remove("hidden");
        return;
      }
      priceError.classList.add("hidden");

      apiFetch("/api/blogger/onboarding-details", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ price: price }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function () {
          showScreen("compliance");
        })
        .catch(function () {
          hapticNotify("error");
          priceError.classList.remove("hidden");
        });
    });
  }

  // --- Screen 3.5: payment link + compliance self-attestation (COMP-01, D-06/D-09) ---

  if (innInput && innError) {
    innInput.addEventListener("blur", function () {
      var value = innInput.value.trim();
      if (!value) {
        innError.classList.add("hidden");
        return;
      }
      // Inline format-only check (D-01) — NEVER disables the CTA (D-09).
      var isValidFormat = /^(\d{10}|\d{12})$/.test(value);
      innError.classList.toggle("hidden", isValidFormat);
    });
  }

  if (publishButton) {
    publishButton.addEventListener("click", function () {
      if (!selectedChannel) {
        return;
      }
      hapticImpact("medium");
      publishButton.disabled = true;

      apiFetch("/api/blogger/publish", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          chat_id: selectedChannel.chat_id,
          inn: innInput.value.trim(),
          attested: attestedCheckbox.checked,
          payment_link: paymentLinkInput.value.trim(),
          recipient_full_name: recipientNameInput.value.trim(),
        }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (result) {
          // result.page_url is https://t.me/<bot_username>?startapp=<slug> (D-08)
          hapticNotify("success");
          publishedLinkEl.textContent = result.page_url.replace(/^https:\/\//, "");
          publishedLinkEl.dataset.fullUrl = result.page_url;
          publishButton.disabled = false;
          showScreen("published");
        })
        .catch(function () {
          hapticNotify("error");
          publishButton.disabled = false;
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось опубликовать страницу. Попробуйте ещё раз.");
          }
        });
    });
  }

  // --- Screen 4: published confirmation (ONBD-04) --------------------------

  if (copyLinkButton) {
    copyLinkButton.addEventListener("click", function () {
      hapticImpact("light");
      var fullUrl = publishedLinkEl.dataset.fullUrl || "";
      if (!fullUrl) {
        return;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(fullUrl).then(function () {
          hapticNotify("success");
          copyLinkButton.textContent = "Скопировано ✓";
        });
      } else if (tg && tg.showAlert) {
        tg.showAlert(fullUrl);
      }
    });
  }

  if (openSettingsButton) {
    openSettingsButton.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("settings");
    });
  }

  // --- Screen 5: settings/cabinet (PRICE-01) ------------------------------

  function loadSettings() {
    if (!lastSettings) {
      var paintedFromSnapshot = false;
      try {
        var rawSnapshot = localStorage.getItem("sb_settings_snapshot");
        if (rawSnapshot) {
          var snapshot = JSON.parse(rawSnapshot);
          if (snapshot && typeof snapshot === "object") {
            settingsPriceValue.textContent = snapshot.price != null ? snapshot.price + " ₽/мес" : "—";
            settingsAboutValue.textContent = snapshot.about || "Не заполнено";
            settingsLinkValue.textContent = snapshot.page_url
              ? snapshot.page_url.replace(/^https:\/\//, "")
              : "—";
            complianceBanner.classList.toggle("hidden", !!snapshot.payments_ready);
            if (channelAdminBanner) {
              channelAdminBanner.classList.toggle("hidden", snapshot.channel_bot_is_admin !== false);
            }
            if (snapshot.channel_chat_id) {
              loadSettingsChannel(snapshot);
            }
            renderSetupChecklist(snapshot);
            paintedFromSnapshot = true;
          }
        }
      } catch (e) {
        paintedFromSnapshot = false;
      }
      if (!paintedFromSnapshot) {
        settingsPriceValue.textContent = "…";
        settingsAboutValue.textContent = "…";
        settingsLinkValue.textContent = "…";
      }
    }

    apiFetch("/api/blogger/settings")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        lastSettings = data;
        settingsPriceValue.textContent = data.price != null ? data.price + " ₽/мес" : "—";
        settingsAboutValue.textContent = data.about || "Не заполнено";
        settingsLinkValue.textContent = data.page_url
          ? data.page_url.replace(/^https:\/\//, "")
          : "—";
        complianceBanner.classList.toggle("hidden", !!data.payments_ready);
        if (channelAdminBanner) {
          channelAdminBanner.classList.toggle("hidden", data.channel_bot_is_admin !== false);
        }
        try {
          localStorage.setItem(
            "sb_settings_snapshot",
            JSON.stringify({
              price: data.price,
              about: data.about,
              page_url: data.page_url,
              payments_ready: data.payments_ready,
              channel_bot_is_admin: data.channel_bot_is_admin,
              channel_chat_id: data.channel_chat_id,
              channel_title: data.channel_title,
              channel_photo_data_uri: data.channel_photo_data_uri,
              published: data.published,
            })
          );
        } catch (e) {
          // Storage quota/private-mode/serialization failure — ignore silently.
        }
        loadSettingsChannel(data);
        renderSetupChecklist(data);
        loadBotSetupStatus();
      })
      .catch(function () {
        if (!lastSettings) {
          settingsPriceValue.textContent = "—";
          settingsAboutValue.textContent = "—";
          settingsLinkValue.textContent = "—";
        }
      });
  }

  // Phase 5 Plan 06 -- populates the "Свой бот" Settings row value from the
  // current BloggerBot state (05-UI-SPEC.md Copywriting Contract). Separate
  // fetch from GET /api/blogger/settings (own endpoint per Plan 03) rather
  // than folded into that response, so this row's state can be re-polled
  // independently of the rest of Settings.
  function renderBotSetupRow(data) {
    lastBotSetupStatus = data;
    if (!settingsBotValue) {
      return;
    }
    settingsBotValue.style.color = "";
    if (!data || data.status === "none" || data.status === "pending") {
      settingsBotValue.textContent = data && data.status === "pending" ? "Настраивается" : "";
    } else if (data.status === "active") {
      settingsBotValue.textContent = data.bot_username ? "@" + data.bot_username : "";
    } else if (data.status === "revoked") {
      settingsBotValue.textContent = "Токен недействителен";
      settingsBotValue.style.color = "var(--color-destructive)";
    }
  }

  function loadBotSetupStatus() {
    apiFetch("/api/blogger/bot-setup-status")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(renderBotSetupRow)
      .catch(function () {
        // Network/auth hiccup -- leave whatever was last rendered (or the
        // initial empty state) rather than showing a misleading error state
        // on a row that isn't the focus of this screen load.
      });
  }

  if (settingsBotRow) {
    settingsBotRow.addEventListener("click", function () {
      hapticImpact("light");
      // Quick task 260803-ng7: this is the "settings" re-entry point into
      // the bot-setup flow -- set before either showScreen() call below so
      // showScreen()'s step-subtitle guard and the custom back button's
      // botSetupInstructionsBackVisible exception both see it.
      botSetupEntry = "settings";
      // status === "active": the bot is already connected and working --
      // reopening Screen A's "create a bot from scratch" instructions here
      // would send a working setup back through from-scratch onboarding
      // (caught live: 05-06 checkpoint re-test). There is nothing to
      // configure, so this reuses Screen D's success-hero as a read-only
      // "connected" view -- its only action is "Готово" back to Settings,
      // no forward/edit action exists in this phase's scope.
      // status === "revoked"/"none"/"pending" still always open Screen A --
      // D-09 treats any resubmission as a fresh setup, never an in-place
      // edit (this path is unchanged).
      if (lastBotSetupStatus && lastBotSetupStatus.status === "active") {
        showScreen("botSetupDone");
        return;
      }
      showScreen("botSetupInstructions");
    });
  }

  // --- White-label per-blogger bot token-handoff flow (Phase 5 Plan 06,
  // 05-UI-SPEC.md Screens A-D) -------------------------------------------

  // The platform bot's own username, read straight off the bot-setup-status
  // poll response (Screen B's "Открыть чат с ботом"). Quick task 260804-psh:
  // previously derived from the Settings response's page URL -- wrong,
  // because the Settings response is only fetched from the Settings screen,
  // and its page URL is null until a slug exists, which only happens at
  // publish() (the final onboarding step). During Шаг 2 the link was always
  // null, so the button fell through to closing the Mini App instead.
  // lastBotSetupStatus is already populated before Screen A/B ever renders
  // (set before showScreen("botSetupInstructions") on the onboarding entry
  // path, and again on every poll) -- shared by platformBotChatLink() below
  // and the open-chat click handler's alert fallback.
  function platformBotUsername() {
    return (lastBotSetupStatus && lastBotSetupStatus.platform_bot_username) || null;
  }

  function platformBotChatLink() {
    var username = platformBotUsername();
    return username ? "https://t.me/" + username : null;
  }

  // Deep-links to the blogger's own channel via Telegram's "t.me/c/<id>"
  // convention (strips the "-100" supergroup/channel prefix) -- reliable
  // for a user who is already a member, which the blogger always is (they
  // are the channel's admin/creator). No dedicated invite-link endpoint
  // exists for the blogger's own channel (unlike the subscriber-facing
  // mint_invite_link flow), so this reuses the already-known channel_chat_id
  // from GET /api/blogger/settings rather than adding new backend surface.
  function channelDeepLink(chatId) {
    if (chatId == null) {
      return null;
    }
    var idStr = String(chatId);
    return idStr.indexOf("-100") === 0 ? "https://t.me/c/" + idStr.slice(4) : null;
  }

  function clearBotSetupPoll() {
    if (botSetupPollTimer) {
      clearTimeout(botSetupPollTimer);
      botSetupPollTimer = null;
    }
  }

  function pollBotSetupStatus() {
    apiFetch("/api/blogger/bot-setup-status")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        lastBotSetupStatus = data;
        if (currentScreen === "botSetupWaiting" && data.status === "active") {
          showScreen("botSetupAdmin");
          return;
        }
        if (currentScreen === "botSetupAdmin" && data.bot_is_channel_admin) {
          if (botSetupAdminBadge) {
            botSetupAdminBadge.className = "status-badge status-badge--success";
            botSetupAdminBadge.textContent = "Готово";
          }
          clearBotSetupPoll();
          // Brief "Готово" confirmation beat before auto-advancing
          // (05-UI-SPEC.md Screen Inventory row C), mirrors the existing
          // hapticNotify-then-navigate rhythm used elsewhere in this file.
          hapticNotify("success");
          setTimeout(function () {
            showScreen("botSetupDone");
          }, 900);
          return;
        }
        // Screen B validation-failure copy (bot-setup-status carries no
        // distinct "invalid token" signal today -- app/api/blogger.py's
        // BotSetupStatusOut only exposes status/bot_username/
        // bot_is_channel_admin, and an invalid submission leaves status at
        // "none" exactly like "not yet sent". #bot-setup-token-error stays
        // wired for whenever a future backend revision adds such a signal;
        // the blogger already sees the bot's own chat reply describing the
        // failure (app/bot/handlers.py::on_bot_token, Plan 03) in the
        // meantime, so this is a display-only gap, not a functional one.
        if (currentScreen === "botSetupWaiting" || currentScreen === "botSetupAdmin") {
          botSetupPollTimer = setTimeout(pollBotSetupStatus, 2500);
        }
      })
      .catch(function () {
        if (currentScreen === "botSetupWaiting" || currentScreen === "botSetupAdmin") {
          botSetupPollTimer = setTimeout(pollBotSetupStatus, 2500);
        }
      });
  }

  function startBotSetupPoll() {
    clearBotSetupPoll();
    pollBotSetupStatus();
  }

  function renderBotSetupAdminScreen() {
    // Quick task 260803-ng7: during onboarding no channel is linked yet
    // (channel_chat_id is NULL) -- the channel-specific copy/card/deep-link
    // have nothing to show, so render the generic bot-only variant instead.
    // Defensive OR on the missing-channel check mirrors this file's
    // existing defensive-fallback idiom (e.g. resolveNonBloggerEntry's
    // network-failure fallbacks) -- covers a botSetupEntry mismatch without
    // ever showing a broken channel card.
    var noChannelLinked = !(lastSettings && lastSettings.channel_chat_id);
    var showGeneric = botSetupEntry === "onboarding" || noChannelLinked;

    if (botSetupAdminGenericCopy) {
      botSetupAdminGenericCopy.classList.toggle("hidden", !showGeneric);
    }
    if (botSetupAdminGenericUsername) {
      botSetupAdminGenericUsername.textContent =
        lastBotSetupStatus && lastBotSetupStatus.bot_username
          ? "@" + lastBotSetupStatus.bot_username
          : "@—";
    }
    if (botSetupAdminChannelCopy) {
      botSetupAdminChannelCopy.classList.toggle("hidden", showGeneric);
    }
    if (botSetupAdminChannelList) {
      botSetupAdminChannelList.classList.toggle("hidden", showGeneric);
    }
    if (botSetupOpenChannel) {
      botSetupOpenChannel.classList.toggle("hidden", showGeneric);
    }

    if (!showGeneric) {
      // Restores today's behavior exactly -- channel-specific title/photo
      // population untouched.
      if (botSetupAdminUsername) {
        botSetupAdminUsername.textContent =
          lastBotSetupStatus && lastBotSetupStatus.bot_username
            ? "@" + lastBotSetupStatus.bot_username
            : "@—";
      }
      var channelName = (lastSettings && lastSettings.channel_title) || "—";
      if (botSetupAdminChannelName) {
        botSetupAdminChannelName.textContent = channelName;
      }
      if (botSetupAdminChannelTitle) {
        botSetupAdminChannelTitle.textContent = channelName;
      }
      if (botSetupAdminChannelPhoto) {
        botSetupAdminChannelPhoto.classList.remove("invisible");
        if (lastSettings && lastSettings.channel_photo_data_uri) {
          botSetupAdminChannelPhoto.classList.remove("hidden");
          botSetupAdminChannelPhoto.src = lastSettings.channel_photo_data_uri;
        } else {
          botSetupAdminChannelPhoto.classList.add("hidden");
        }
      }
    }

    // Badge reset runs in both cases.
    if (botSetupAdminBadge) {
      botSetupAdminBadge.className = "status-badge status-badge--warning";
      botSetupAdminBadge.textContent = "Ожидаем добавления";
    }
  }

  if (botSetupOpenBotfather) {
    botSetupOpenBotfather.addEventListener("click", function () {
      hapticImpact("light");
      if (tg && tg.openTelegramLink) {
        tg.openTelegramLink("https://t.me/BotFather");
      } else {
        window.open("https://t.me/BotFather", "_blank");
      }
    });
  }

  if (botSetupArmButton) {
    botSetupArmButton.addEventListener("click", function () {
      hapticImpact("medium");
      botSetupArmButton.disabled = true;
      apiFetch("/api/blogger/bot-setup/arm", { method: "POST" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function () {
          botSetupArmButton.disabled = false;
          showScreen("botSetupWaiting");
        })
        .catch(function () {
          botSetupArmButton.disabled = false;
          hapticNotify("error");
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось начать настройку. Попробуйте ещё раз.");
          }
        });
    });
  }

  if (botSetupOpenBotChat) {
    botSetupOpenBotChat.addEventListener("click", function () {
      hapticImpact("light");
      var link = platformBotChatLink();
      if (link && tg && tg.openTelegramLink) {
        tg.openTelegramLink(link);
      } else if (tg && tg.showAlert) {
        // Quick task 260804-psh: closing the Mini App is never a sensible
        // outcome for an "open chat" affordance -- mirrors
        // botSetupOpenChannel's alert fallback below.
        var username = platformBotUsername();
        tg.showAlert(
          username
            ? "Откройте чат с @" + username + " в списке чатов Telegram."
            : "Откройте чат с этим ботом в списке чатов Telegram."
        );
      }
    });
  }

  if (botSetupOpenChannel) {
    botSetupOpenChannel.addEventListener("click", function () {
      hapticImpact("light");
      // Quick task 260803-ng7: belt-and-braces -- the button is already
      // hidden when no channel is linked (renderBotSetupAdminScreen()), but
      // guard the handler itself too rather than firing showAlert with an
      // empty channel name in the string.
      if (!(lastSettings && lastSettings.channel_chat_id)) {
        return;
      }
      var link = channelDeepLink(lastSettings && lastSettings.channel_chat_id);
      if (link && tg && tg.openTelegramLink) {
        tg.openTelegramLink(link);
      } else if (tg && tg.showAlert) {
        tg.showAlert(
          "Откройте канал «" + ((lastSettings && lastSettings.channel_title) || "") + "» в списке чатов Telegram."
        );
      }
    });
  }

  if (botSetupDoneButton) {
    botSetupDoneButton.addEventListener("click", function () {
      hapticImpact("light");
      // Quick task 260803-ng7: onboarding advances FORWARD to the channel
      // picker here (Шаг 3 -> Шаг 4) -- the same flash-free
      // fetch->render->show order already used by goBack()'s
      // settings/published branch and by resolveNonBloggerEntry().
      if (botSetupEntry === "onboarding") {
        apiFetch("/api/blogger/channels")
          .then(function (response) {
            if (!response.ok) {
              throw new Error("Request failed: " + response.status);
            }
            return response.json();
          })
          .then(function (channels) {
            renderChannels(channels);
            showScreen("channels");
          })
          .catch(function () {
            renderChannels([]);
            showScreen("channels");
          });
        return;
      }
      showScreen("settings");
    });
  }

  // Mirrors loadChannelPreview's authenticated-fetch pattern (Screen 3) so
  // Settings shows the same connected channel photo+title (01-UAT.md test 6).
  function loadSettingsChannel(data) {
    if (!settingsChannelCard) {
      return;
    }
    if (!data.channel_chat_id) {
      settingsChannelCard.classList.add("hidden");
      return;
    }
    settingsChannelCard.classList.remove("hidden");
    settingsChannelTitle.textContent = data.channel_title || "Ваш канал";
    // channel_photo_data_uri is embedded directly in the /api/blogger/settings
    // response (no second fetch to /media/channel/{chat_id}) -- that extra
    // round-trip was the visible gap between the row appearing and its photo
    // showing (confirmed live/frustrating to the user across many sessions).
    settingsChannelPhoto.classList.remove("skeleton", "invisible");
    if (data.channel_photo_data_uri) {
      settingsChannelPhoto.classList.remove("hidden");
      settingsChannelPhoto.src = data.channel_photo_data_uri;
    } else {
      settingsChannelPhoto.classList.add("hidden");
    }
    lastSettingsChannelChatId = data.channel_chat_id;
  }

  // Tribute-inspired setup-checklist card (Quick Task 260722-6of) -- driven
  // ONLY by fields already present on the /api/blogger/settings response
  // (price/about/payments_ready/published), no new backend surface. Shows
  // progress across the 4 tracked steps and hides itself entirely once all
  // are done. While visible, it force-hides the standalone
  // #compliance-banner so the same payments_ready gap is never nudged
  // twice (see complianceBanner.classList.toggle above).
  //
  // Quick task 260803-ng7: deliberately NOT touched by the onboarding 1-7
  // renumbering -- this "<n> из 4" progress label is a Settings-screen
  // widget for already-published bloggers, entirely separate from the
  // onboarding step sequence. Do not "finish the renumbering" here.
  function renderSetupChecklist(data) {
    if (!setupChecklist) {
      return;
    }
    var stepsDone = {
      price: data.price != null,
      about: !!(data.about && String(data.about).trim()),
      compliance: !!data.payments_ready,
      published: !!data.published,
    };
    var doneCount = 0;
    Array.prototype.forEach.call(setupSteps, function (stepEl) {
      var done = !!stepsDone[stepEl.dataset.step];
      stepEl.classList.toggle("setup-step--done", done);
      if (done) {
        doneCount += 1;
      }
    });
    if (setupChecklistProgress) {
      setupChecklistProgress.textContent = doneCount + " из 4";
    }
    var allDone = doneCount >= 4;
    setupChecklist.classList.toggle("hidden", allDone);
    if (!allDone && complianceBanner) {
      complianceBanner.classList.add("hidden");
    }
  }

  Array.prototype.forEach.call(setupSteps, function (stepEl) {
    stepEl.addEventListener("click", function () {
      if (stepEl.classList.contains("setup-step--done")) {
        return;
      }
      hapticImpact("light");
      var step = stepEl.dataset.step;
      if (step === "price") {
        showScreen("priceEdit");
      } else if (step === "about") {
        showScreen("aboutEdit");
      } else if (step === "compliance") {
        showScreen("settingsCompliance");
      }
      // "published" has no reachable incomplete state from Settings --
      // Settings is only ever shown for an already-published blogger
      // (see initApp()'s published-flag gate), so this step is always
      // already --done by the time it could be clicked; left as a no-op
      // haptic-only tap rather than routing to the unrelated onboarding
      // "compliance" screen (which doesn't reuse Settings' saved field
      // state and would regress UX for the one case that can't occur).
    });
  });

  if (settingsPriceRow) {
    settingsPriceRow.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("priceEdit");
    });
  }

  if (settingsAboutRow) {
    settingsAboutRow.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("aboutEdit");
    });
  }

  if (settingsLinkRow) {
    settingsLinkRow.addEventListener("click", function () {
      hapticImpact("light");
      if (!lastSettings || !lastSettings.page_url) {
        return;
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(lastSettings.page_url).then(function () {
          hapticNotify("success");
          if (tg && tg.showAlert) {
            tg.showAlert("Ссылка скопирована");
          }
        });
      } else if (tg && tg.showAlert) {
        tg.showAlert(lastSettings.page_url);
      }
    });
  }

  if (complianceBanner) {
    complianceBanner.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("settingsCompliance");
    });
  }

  // Persistent Settings row -- unlike complianceBanner (hides once
  // payments_ready is true), this row always navigates to settingsCompliance
  // regardless of setup state, so a blogger can re-open/fix payment info
  // any time (quick-260720-0sb).
  if (settingsPaymentRow) {
    settingsPaymentRow.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("settingsCompliance");
    });
  }

  // "Мой профиль" -- lets a blogger preview exactly what a subscriber sees
  // after opening their invite link (Quick Task 260720-prv). Reuses the real
  // subscriber offer/payment flow verbatim via enterProfilePreview().
  if (settingsProfilePreviewRow) {
    settingsProfilePreviewRow.addEventListener("click", function () {
      hapticImpact("light");
      enterProfilePreview();
    });
  }

  // --- Screen reached from "Фон страницы" -- background upload (quick task
  // 260722-6z0) ------------------------------------------------------------

  if (settingsBackgroundRow) {
    settingsBackgroundRow.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("backgroundEdit");
    });
  }

  // Pre-fills the preview from lastSettings.background_image_data_uri and
  // toggles the remove button + upload label based on whether an image is
  // currently set -- mirrors loadSettingsChannel's .invisible/.hidden
  // convention (no layout-shift while the decision is pending on first
  // paint; here the value is already known synchronously from lastSettings).
  function renderBackgroundPreview(dataUri) {
    if (!settingsBackgroundPreview) {
      return;
    }
    settingsBackgroundPreview.classList.remove("invisible");
    if (dataUri) {
      settingsBackgroundPreview.classList.remove("hidden");
      settingsBackgroundPreview.src = dataUri;
      if (settingsBackgroundUpload) {
        settingsBackgroundUpload.textContent = "Заменить фон";
      }
      if (settingsBackgroundRemove) {
        settingsBackgroundRemove.classList.remove("hidden");
      }
    } else {
      settingsBackgroundPreview.classList.add("hidden");
      if (settingsBackgroundUpload) {
        settingsBackgroundUpload.textContent = "Загрузить фон";
      }
      if (settingsBackgroundRemove) {
        settingsBackgroundRemove.classList.add("hidden");
      }
    }
  }

  if (settingsBackgroundUpload && settingsBackgroundFile) {
    settingsBackgroundUpload.addEventListener("click", function () {
      hapticImpact("light");
      settingsBackgroundFile.click();
    });
  }

  if (settingsBackgroundFile) {
    settingsBackgroundFile.addEventListener("change", function () {
      var file = settingsBackgroundFile.files && settingsBackgroundFile.files[0];
      if (!file) {
        return;
      }
      hapticImpact("medium");
      settingsBackgroundUpload.disabled = true;

      // Raw body upload, NOT FormData -- POST /api/blogger/background reads
      // request.body() directly (mirrors media_channel_photo's raw-bytes
      // handling on the serve side; python-multipart/UploadFile is not a
      // dependency of this project).
      apiFetch("/api/blogger/background", {
        method: "POST",
        headers: { "Content-Type": file.type },
        body: file,
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          lastSettings = data;
          settingsBackgroundUpload.disabled = false;
          settingsBackgroundFile.value = "";
          showScreen("settings");
        })
        .catch(function () {
          hapticNotify("error");
          settingsBackgroundUpload.disabled = false;
          settingsBackgroundFile.value = "";
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось загрузить фон. Проверьте формат (JPG/PNG/WebP) и размер файла (до 5 МБ).");
          }
        });
    });
  }

  if (settingsBackgroundRemove) {
    settingsBackgroundRemove.addEventListener("click", function () {
      hapticImpact("medium");
      settingsBackgroundRemove.disabled = true;

      apiFetch("/api/blogger/background", { method: "DELETE" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          lastSettings = data;
          settingsBackgroundRemove.disabled = false;
          showScreen("settings");
        })
        .catch(function () {
          hapticNotify("error");
          settingsBackgroundRemove.disabled = false;
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось удалить фон. Попробуйте ещё раз.");
          }
        });
    });
  }

  // --- Screen 5a: price edit sub-screen (PRICE-01, PRICE-02) --------------

  if (settingsPriceSave) {
    settingsPriceSave.addEventListener("click", function () {
      var price = parseFloat(settingsPriceInput.value);
      hapticImpact("medium");
      if (!(price > 0)) {
        hapticNotify("error");
        settingsPriceError.classList.remove("hidden");
        return;
      }
      settingsPriceError.classList.add("hidden");
      settingsPriceSave.disabled = true;

      apiFetch("/api/blogger/price", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ price: price }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          lastSettings = data;
          settingsPriceSave.disabled = false;
          showScreen("settings");
        })
        .catch(function () {
          hapticNotify("error");
          settingsPriceSave.disabled = false;
          settingsPriceError.classList.remove("hidden");
        });
    });
  }

  // --- Screen 5b: about edit sub-screen (gap 2 closure, 01-05-PLAN) -------
  // Reuses the shared paste-safe 300-char limiter from Task 1 and the same
  // POST /api/blogger/onboarding-details endpoint the onboarding about
  // screen uses (about-only save never overwrites an already-set price).

  attachAboutLimit(settingsAboutInput, settingsAboutCounter, settingsAboutError);

  if (settingsAboutSave) {
    settingsAboutSave.addEventListener("click", function () {
      hapticImpact("medium");
      settingsAboutSave.disabled = true;

      apiFetch("/api/blogger/onboarding-details", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ about: settingsAboutInput.value }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          lastSettings = data;
          settingsAboutSave.disabled = false;
          showScreen("settings");
        })
        .catch(function () {
          hapticNotify("error");
          settingsAboutSave.disabled = false;
          settingsAboutError.classList.remove("hidden");
        });
    });
  }

  // --- Settings compliance banner target -----------------------------------

  if (settingsInnInput && settingsInnError) {
    settingsInnInput.addEventListener("blur", function () {
      var value = settingsInnInput.value.trim();
      if (!value) {
        settingsInnError.classList.add("hidden");
        return;
      }
      // Inline format-only check (D-01) — NEVER disables the CTA (D-09).
      var isValidFormat = /^(\d{10}|\d{12})$/.test(value);
      settingsInnError.classList.toggle("hidden", isValidFormat);
    });
  }

  // Soft, non-blocking plausibility hint for the payment-link field
  // (quick-260720-0sb). Purely client-side display; never blocks Save and
  // never touches normalize_payment_link()/backend validation.
  function updatePaymentLinkWarning() {
    if (!settingsPaymentLinkInput || !settingsPaymentLinkWarning) {
      return;
    }
    var value = settingsPaymentLinkInput.value.trim();
    if (!value) {
      settingsPaymentLinkWarning.classList.add("hidden");
      return;
    }
    var withoutScheme = value.replace(/^https?:\/\//i, "");
    var looksImplausible = withoutScheme.length > 0 && withoutScheme.indexOf(".") === -1;
    settingsPaymentLinkWarning.classList.toggle("hidden", !looksImplausible);
  }

  if (settingsPaymentLinkInput) {
    settingsPaymentLinkInput.addEventListener("input", updatePaymentLinkWarning);
  }

  // Soft, non-blocking hint near the ФИО получателя field (quick-260722-8av).
  // Shown while the field is empty (bank-transfer receipts will need manual
  // review without it), hidden the instant any value is typed. Purely
  // client-side display; never blocks Publish/Save and never touches
  // recipient_full_name in the PATCH/publish payloads.
  function updateRecipientNameHint(inputEl, hintEl) {
    if (!inputEl || !hintEl) {
      return;
    }
    var value = inputEl.value.trim();
    hintEl.classList.toggle("hidden", !!value);
  }

  if (recipientNameInput && recipientNameHint) {
    recipientNameInput.addEventListener("input", function () {
      updateRecipientNameHint(recipientNameInput, recipientNameHint);
    });
  }

  if (settingsRecipientNameInput && settingsRecipientNameHint) {
    settingsRecipientNameInput.addEventListener("input", function () {
      updateRecipientNameHint(settingsRecipientNameInput, settingsRecipientNameHint);
    });
  }

  if (settingsComplianceSave) {
    settingsComplianceSave.addEventListener("click", function () {
      hapticImpact("medium");
      settingsComplianceSave.disabled = true;

      apiFetch("/api/blogger/compliance", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          inn: settingsInnInput.value.trim(),
          attested: settingsAttestedCheckbox.checked,
          payment_link: settingsPaymentLinkInput.value.trim(),
          recipient_full_name: settingsRecipientNameInput.value.trim(),
        }),
      })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          lastSettings = data;
          settingsComplianceSave.disabled = false;
          showScreen("settings");
        })
        .catch(function () {
          hapticNotify("error");
          settingsComplianceSave.disabled = false;
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось сохранить. Попробуйте ещё раз.");
          }
        });
    });
  }

  // --- Blogger Dashboard (DASH-01..04, D-01, Phase 4 Plan 01) -------------
  // Reached from the Settings "Дашборд" row; back returns to "settings"
  // (standard back button, mirrors priceEdit/aboutEdit -- see goBack()).

  var MONTH_NAMES_RU = [
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
  ];

  function startOfMonth(date) {
    return new Date(date.getFullYear(), date.getMonth(), 1);
  }

  function isCurrentCalendarMonth(date) {
    var now = new Date();
    return date.getFullYear() === now.getFullYear() && date.getMonth() === now.getMonth();
  }

  function monthLabel(date) {
    return MONTH_NAMES_RU[date.getMonth()] + " " + date.getFullYear();
  }

  function periodParamsForMonth(date) {
    var start = new Date(Date.UTC(date.getFullYear(), date.getMonth(), 1));
    var end = new Date(Date.UTC(date.getFullYear(), date.getMonth() + 1, 1));
    return { period_start: start.toISOString(), period_end: end.toISOString() };
  }

  function periodParamsForRange(fromValue, toValue) {
    // <input type="date"> values are YYYY-MM-DD, "До" is inclusive of that
    // whole day -- the request's period_end is exclusive, so add one day.
    var start = new Date(fromValue + "T00:00:00Z");
    var endExclusive = new Date(toValue + "T00:00:00Z");
    endExclusive.setUTCDate(endExclusive.getUTCDate() + 1);
    return { period_start: start.toISOString(), period_end: endExclusive.toISOString() };
  }

  function formatRangeLabel(fromValue, toValue) {
    function shortDate(value) {
      var parts = value.split("-"); // YYYY-MM-DD
      return parts[2] + "." + parts[1];
    }
    var toParts = toValue.split("-");
    return shortDate(fromValue) + "–" + shortDate(toValue) + "." + toParts[0];
  }

  function toQueryString(params) {
    return Object.keys(params)
      .map(function (key) {
        return encodeURIComponent(key) + "=" + encodeURIComponent(params[key]);
      })
      .join("&");
  }

  function updateDashboardPeriodUI() {
    if (dashboardMode === "month") {
      dashboardMonthRow.classList.remove("hidden");
      dashboardCustomToggle.classList.remove("hidden");
      dashboardRangeRow.classList.add("hidden");
      dashboardMonthLabel.textContent = monthLabel(dashboardMonthDate);
      dashboardMonthNext.disabled = isCurrentCalendarMonth(dashboardMonthDate);
    } else {
      dashboardMonthRow.classList.add("hidden");
      dashboardCustomToggle.classList.add("hidden");
      dashboardRangeRow.classList.remove("hidden");
    }
  }

  function updateDashboardHeaderSubtitle() {
    if (currentScreen !== "dashboard" || !headerSubtitle) {
      return;
    }
    if (dashboardMode === "range" && dashboardRangeFromValue && dashboardRangeToValue) {
      var rangeLabel = formatRangeLabel(dashboardRangeFromValue, dashboardRangeToValue);
      headerSubtitle.textContent = rangeLabel;
      if (dashboardHeroPill) {
        dashboardHeroPill.textContent = rangeLabel;
      }
    } else if (dashboardMode !== "range") {
      var currentMonthLabel = monthLabel(dashboardMonthDate);
      headerSubtitle.textContent = currentMonthLabel;
      if (dashboardHeroPill) {
        dashboardHeroPill.textContent = currentMonthLabel;
      }
    }
  }

  var DASHBOARD_LEFT_BADGE_VARIANTS = {
    cancelled: { text: "Не продлит", badgeClass: "status-badge--neutral" },
    revoked: { text: "Закрыт", badgeClass: "status-badge--destructive" },
  };

  // Fixed local palette of avatar gradients (mirrors prototype_bot.html's
  // КАТЕГОРИЯ 5 sub-pic2 examples) -- NEVER interpolated from server data
  // (T-1t8-01), only used to pick a deterministic index from item.name.
  var DASHBOARD_AVATAR_GRADIENTS = [
    "linear-gradient(135deg, #34d399, #059669)", // green
    "linear-gradient(135deg, #60a5fa, #2563eb)", // blue
    "linear-gradient(135deg, #a78bfa, #7c3aed)", // purple
    "linear-gradient(135deg, #9ca3af, #6b7280)", // gray
    "linear-gradient(135deg, #2dd4bf, #0d9488)", // teal
    "linear-gradient(135deg, #fbbf24, #d97706)", // amber
  ];

  function dashboardAvatarBackground(name) {
    var value = name || "";
    var sum = 0;
    for (var i = 0; i < value.length; i++) {
      sum += value.charCodeAt(i);
    }
    var index = sum % DASHBOARD_AVATAR_GRADIENTS.length;
    return DASHBOARD_AVATAR_GRADIENTS[index];
  }

  // Row shape: colored circular initial-avatar + name + optional date/badge,
  // grouped inside a single .dashboard-sub-list card per section (DASH-02/03:
  // read-only, no drill-in). item.name is always the literal "Подписчик
  // #{id}" label (no stored username) -- the "П" initial is a documented
  // stand-in, never derived from data that doesn't exist.
  function renderDashboardListRow(item, options) {
    var li = document.createElement("li");
    li.className = "dashboard-sub-row";

    var avatar = document.createElement("div");
    avatar.className = "dashboard-avatar";
    // Inline box-model as a belt-and-suspenders guard alongside the
    // .dashboard-avatar CSS rule (quick-260717 dashboard-avatar-stretch
    // bug: reproduced even in a plain desktop browser with the exact same
    // markup/CSS, cause not isolated before context ran out -- inline
    // styles win regardless of whatever cascade issue is at play, so this
    // makes the fix unconditional rather than leaving the visual broken).
    avatar.style.cssText =
      "width:28px;height:28px;min-width:28px;max-width:28px;flex:0 0 28px;" +
      "border-radius:50%;display:flex;align-items:center;justify-content:center;" +
      "background:" + dashboardAvatarBackground(item.name) + ";";
    avatar.textContent = "П";
    li.appendChild(avatar);

    var name = document.createElement("span");
    name.className = "dashboard-sub-row__name";
    name.textContent = item.name;
    li.appendChild(name);

    var accessory = document.createElement("div");
    accessory.className = "dashboard-sub-row__accessory";

    if (options && options.metaPrefix) {
      var date = document.createElement("span");
      date.className = "dashboard-sub-row__date";
      date.textContent = options.metaPrefix + formatCabinetExpiryDate(item.date);
      accessory.appendChild(date);
    }

    if (options && options.badge) {
      var badge = document.createElement("span");
      badge.className = "status-badge " + options.badge.badgeClass;
      badge.textContent = options.badge.text;
      accessory.appendChild(badge);
    }

    if (accessory.childNodes.length) li.appendChild(accessory);

    return li;
  }

  function renderDashboardSection(listEl, emptyEl, items, rowOptionsFn) {
    listEl.innerHTML = "";
    if (!items || !items.length) {
      listEl.classList.add("hidden");
      emptyEl.classList.remove("hidden");
      return;
    }
    items.forEach(function (item) {
      listEl.appendChild(renderDashboardListRow(item, rowOptionsFn(item)));
    });
    listEl.classList.remove("hidden");
    emptyEl.classList.add("hidden");
  }

  function renderDashboard(data) {
    dashboardRevenueValue.textContent = data.revenue + " ₽";
    dashboardRevenueCaption.textContent = data.confirmed_count + " подтверждённых оплат";

    if (dashboardMetricJoined) {
      dashboardMetricJoined.textContent = String(data.joined.length);
    }
    if (dashboardMetricLeft) {
      dashboardMetricLeft.textContent = String(data.left.length);
    }

    renderDashboardSection(dashboardJoinedList, dashboardJoinedEmpty, data.joined, function () {
      return { badge: { text: "Активен", badgeClass: "status-badge--neutral" }, metaPrefix: "с " };
    });
    renderDashboardSection(dashboardLeftList, dashboardLeftEmpty, data.left, function (item) {
      var variant = DASHBOARD_LEFT_BADGE_VARIANTS[item.reason] || DASHBOARD_LEFT_BADGE_VARIANTS.revoked;
      return { badge: variant, metaPrefix: "с " };
    });
    renderDashboardSection(dashboardExpiringList, dashboardExpiringEmpty, data.expiring_soon, function () {
      return { badge: { text: "Истекает", badgeClass: "status-badge--warning" }, metaPrefix: "до " };
    });
  }

  function loadDashboard() {
    var params = dashboardMode === "range"
      ? periodParamsForRange(dashboardRangeFromValue, dashboardRangeToValue)
      : periodParamsForMonth(dashboardMonthDate);

    apiFetch("/api/blogger/dashboard?" + toQueryString(params))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(renderDashboard)
      .catch(function () {
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось загрузить дашборд. Попробуйте ещё раз.");
        }
      });
  }

  // --- "Подписчики" screen (NJ1-SUBSCRIBERS-SCREEN, Quick Task 260719-nj1) --
  // a NEW screen listing ALL currently-active subscribers with a real
  // name/username fallback chain and a human join duration. Deliberately
  // separate from the Dashboard's own joined/left/expiring_soon lists.

  // Russian pluralization helper (день/дня/дней, месяц/месяца/месяцев) --
  // standard "1/few/many" rule: 11-14 always "many"; else last digit 1 ->
  // "one", 2-4 -> "few", else -> "many".
  function ruPlural(n, forms) {
    var mod100 = Math.abs(n) % 100;
    var mod10 = mod100 % 10;
    if (mod100 > 10 && mod100 < 20) {
      return forms[2];
    }
    if (mod10 === 1) {
      return forms[0];
    }
    if (mod10 >= 2 && mod10 <= 4) {
      return forms[1];
    }
    return forms[2];
  }

  // Human Russian duration from joined_at to now -- days if < ~30 days,
  // otherwise whole months.
  function computeSubscriptionDuration(joinedIso) {
    if (!joinedIso) {
      return "";
    }
    var joined = new Date(joinedIso);
    if (isNaN(joined.getTime())) {
      return "";
    }
    var diffMs = Date.now() - joined.getTime();
    var diffDays = Math.max(0, Math.floor(diffMs / (1000 * 60 * 60 * 24)));
    if (diffDays < 30) {
      return diffDays + " " + ruPlural(diffDays, ["день", "дня", "дней"]);
    }
    var months = Math.max(1, Math.floor(diffDays / 30));
    return months + " " + ruPlural(months, ["месяц", "месяца", "месяцев"]);
  }

  // Display-name fallback chain (T-nj1 UI spec): full name -> "@username"
  // -> "Подписчик #{id}" placeholder (the same shape DashboardListItemOut
  // uses for a subscriber whose name was never captured).
  function subscriberDisplayName(item) {
    var full = ((item.first_name || "") + " " + (item.last_name || "")).trim();
    if (full) {
      return full;
    }
    if (item.username) {
      return "@" + item.username;
    }
    return "Подписчик #" + item.subscriber_id;
  }

  // Dedicated row renderer (reuses .dashboard-sub-row/.dashboard-avatar/
  // .dashboard-sub-row__name/.dashboard-sub-row__date classes verbatim,
  // rather than renderDashboardListRow, which hardcodes the "П" initial
  // for the Dashboard's own name-less "Подписчик #{id}" rows -- this
  // screen's avatar initial must reflect the real computed display name).
  function renderSubscriberRow(item) {
    var li = document.createElement("li");
    li.className = "dashboard-sub-row";

    var displayName = subscriberDisplayName(item);

    var avatar = document.createElement("div");
    avatar.className = "dashboard-avatar";
    // Inline box-model guard, same belt-and-suspenders reasoning as
    // renderDashboardListRow's own avatar (quick-260717 dashboard-avatar
    // bug).
    avatar.style.cssText =
      "width:28px;height:28px;min-width:28px;max-width:28px;flex:0 0 28px;" +
      "border-radius:50%;display:flex;align-items:center;justify-content:center;" +
      "background:" + dashboardAvatarBackground(displayName) + ";";
    avatar.textContent = displayName.charAt(0) || "П";
    li.appendChild(avatar);

    var name = document.createElement("span");
    name.className = "dashboard-sub-row__name";
    name.textContent = displayName;
    li.appendChild(name);

    var accessory = document.createElement("div");
    accessory.className = "dashboard-sub-row__accessory";

    var date = document.createElement("span");
    date.className = "dashboard-sub-row__date";
    var dateText = "с " + formatCabinetExpiryDate(item.joined_at);
    var duration = computeSubscriptionDuration(item.joined_at);
    if (duration) {
      dateText += " (" + duration + ")";
    }
    date.textContent = dateText;
    accessory.appendChild(date);
    li.appendChild(accessory);

    return li;
  }

  function renderSubscribers(data) {
    var items = data.subscribers;
    subscribersList.innerHTML = "";
    if (!items || !items.length) {
      subscribersList.classList.add("hidden");
      subscribersEmpty.classList.remove("hidden");
      return;
    }
    items.forEach(function (item) {
      subscribersList.appendChild(renderSubscriberRow(item));
    });
    subscribersList.classList.remove("hidden");
    subscribersEmpty.classList.add("hidden");
  }

  function loadSubscribers() {
    apiFetch("/api/blogger/subscribers")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(renderSubscribers)
      .catch(function () {
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось загрузить список подписчиков. Попробуйте ещё раз.");
        }
      });
  }

  if (dashboardSubscribersLink) {
    dashboardSubscribersLink.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("subscribers");
    });
  }

  if (settingsDashboardRow) {
    settingsDashboardRow.addEventListener("click", function () {
      hapticImpact("light");
      showScreen("dashboard");
    });
  }

  if (dashboardMonthPrev) {
    dashboardMonthPrev.addEventListener("click", function () {
      hapticImpact("light");
      dashboardMonthDate = new Date(
        dashboardMonthDate.getFullYear(), dashboardMonthDate.getMonth() - 1, 1
      );
      updateDashboardPeriodUI();
      updateDashboardHeaderSubtitle();
      loadDashboard();
    });
  }

  if (dashboardMonthNext) {
    dashboardMonthNext.addEventListener("click", function () {
      if (dashboardMonthNext.disabled) {
        return;
      }
      hapticImpact("light");
      dashboardMonthDate = new Date(
        dashboardMonthDate.getFullYear(), dashboardMonthDate.getMonth() + 1, 1
      );
      updateDashboardPeriodUI();
      updateDashboardHeaderSubtitle();
      loadDashboard();
    });
  }

  if (dashboardCustomToggle) {
    dashboardCustomToggle.addEventListener("click", function () {
      hapticImpact("light");
      dashboardMode = "range";
      updateDashboardPeriodUI();
    });
  }

  if (dashboardRangeBack) {
    dashboardRangeBack.addEventListener("click", function () {
      hapticImpact("light");
      dashboardMode = "month";
      updateDashboardPeriodUI();
      updateDashboardHeaderSubtitle();
      loadDashboard();
    });
  }

  function updateDashboardRangeApplyState() {
    var from = dashboardRangeFrom.value;
    var to = dashboardRangeTo.value;
    dashboardRangeApply.disabled = !(from && to && from <= to);
  }

  if (dashboardRangeFrom) {
    dashboardRangeFrom.addEventListener("input", updateDashboardRangeApplyState);
  }
  if (dashboardRangeTo) {
    dashboardRangeTo.addEventListener("input", updateDashboardRangeApplyState);
  }

  if (dashboardRangeApply) {
    dashboardRangeApply.addEventListener("click", function () {
      if (dashboardRangeApply.disabled) {
        return;
      }
      hapticImpact("medium");
      dashboardRangeFromValue = dashboardRangeFrom.value;
      dashboardRangeToValue = dashboardRangeTo.value;
      updateDashboardHeaderSubtitle();
      loadDashboard();
    });
  }

  // --- Support screen (SUPP-01, SUPP-02, D-04, Phase 4 Plan 02) -----------
  // One-way relay -- a single textarea + counter + submit, mirrors the
  // About-text screen's shape exactly (attachAboutLimit, .about-textarea/
  // .char-counter/.field-error). No inbox/history screen exists to receive
  // the blogger's reply -- it arrives as an ordinary bot chat message
  // (D-04). Reached only from a "Написать в поддержку" secondary link on
  // the Payment/Status/Subscription screens, wherever subscriberSlug is
  // already resolved.

  attachAboutLimit(supportInput, supportCounter, supportError, 500);

  function updateSupportSubmitState() {
    if (!supportInput || !supportSubmitButton) {
      return;
    }
    supportSubmitButton.disabled = !supportInput.value.trim();
  }

  if (supportInput) {
    supportInput.addEventListener("input", updateSupportSubmitState);
  }

  function openSupportScreen() {
    if (!subscriberSlug) {
      return;
    }
    hapticImpact("light");
    supportContext = "subscriber";
    supportReturnScreen = currentScreen;
    // Best-effort blogger display name for the header title (04-UI-SPEC.md
    // "title = the blogger's channel_name") -- only known client-side when
    // opened from the Subscription detail screen; Payment/Status fall back
    // to the generic "Поддержка" title (SCREEN_META.support default).
    SCREEN_META.support.title =
      (currentScreen === "subscription" &&
        lastSubscriptionDetail &&
        lastSubscriptionDetail.blogger_name) ||
      "Поддержка";
    supportInput.value = "";
    supportCounter.textContent = "0";
    supportError.classList.add("hidden");
    updateSupportSubmitState();
    showScreen("support");
  }

  [paymentSupportLink, statusSupportLink, subscriptionSupportLink].forEach(function (link) {
    if (link) {
      link.addEventListener("click", openSupportScreen);
    }
  });

  // Quick task 260721-kxc: blogger -> platform-admin one-way support entry
  // point from the Settings row. Deliberately NOT openSupportScreen() above
  // -- that function early-returns on `!subscriberSlug`, which a blogger
  // session never has. Returns to "settings" (supportReturnScreen), not
  // "payment" -- the subscriber path is completely untouched.
  function openBloggerSupportScreen() {
    hapticImpact("light");
    supportContext = "blogger";
    supportReturnScreen = "settings";
    SCREEN_META.support.title = "Поддержка";
    supportInput.value = "";
    supportCounter.textContent = "0";
    supportError.classList.add("hidden");
    updateSupportSubmitState();
    showScreen("support");
  }

  if (settingsSupportRow) {
    settingsSupportRow.addEventListener("click", openBloggerSupportScreen);
  }

  if (supportSubmitButton) {
    supportSubmitButton.addEventListener("click", function () {
      var messageText = supportInput.value;
      if (!messageText.trim()) {
        return;
      }
      hapticImpact("medium");
      supportError.classList.add("hidden");
      supportSubmitButton.disabled = true;

      // Quick task 260721-kxc: blogger context posts to a different
      // endpoint with no blogger_slug -- the subscriber branch below is
      // byte-for-byte unchanged.
      var supportRequestUrl =
        supportContext === "blogger"
          ? "/api/blogger/support"
          : "/api/subscriber/support?blogger_slug=" + encodeURIComponent(subscriberSlug);

      apiFetch(supportRequestUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message_text: messageText }),
      })
        .then(function (response) {
          if (response.status === 429) {
            return response.json().then(function (data) {
              throw {
                rateLimited: true,
                detail:
                  (data && data.detail) ||
                  "Подождите несколько минут, прежде чем отправить новое " +
                    "сообщение в поддержку.",
              };
            });
          }
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function () {
          hapticNotify("success");
          updateSupportSubmitState();
          if (tg && tg.showAlert) {
            tg.showAlert(
              supportContext === "blogger"
                ? "Сообщение отправлено в поддержку."
                : "Сообщение отправлено. Блогер ответит вам в этом чате."
            );
          }
          goBack();
        })
        .catch(function (error) {
          hapticNotify("error");
          updateSupportSubmitState();
          if (error && error.rateLimited) {
            // Inline field-error -- do NOT clear the typed text, so the
            // subscriber can retry once the window passes (04-UI-SPEC.md).
            // supportContext "blogger" never receives a 429 (no rate limit
            // on that endpoint), so this branch is unreachable there.
            supportError.textContent = error.detail;
            supportError.classList.remove("hidden");
            return;
          }
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось отправить сообщение. Попробуйте ещё раз.");
          }
        });
    });
  }

  // --- Subscriber Screen 1/1a: Offer (OFFER-01, OFFER-02) -----------------

  if (offerFulltextLink) {
    offerFulltextLink.addEventListener("click", function (event) {
      event.preventDefault();
      hapticImpact("light");
      showScreen("offerFulltext");
    });
  }

  if (offerConfirmCheckbox) {
    offerConfirmCheckbox.addEventListener("change", function () {
      if (offerAcceptButton) {
        offerAcceptButton.disabled = !offerConfirmCheckbox.checked;
      }
    });
  }

  if (offerAcceptButton) {
    offerAcceptButton.addEventListener("click", function () {
      // Quick Task 260720-prv: while a blogger is previewing their own
      // offer screen, this button must NEVER call the real accept-offer API
      // or record acceptance -- bail out before anything else runs.
      if (previewMode) {
        hapticImpact("light");
        if (tg && tg.showAlert) {
          tg.showAlert("Это предпросмотр — в реальном приложении подписчик нажал бы «Принимаю» и перешёл к оплате.");
        }
        return;
      }
      hapticImpact("medium");
      offerAcceptButton.disabled = true;
      apiFetch("/api/subscriber/accept-offer", { method: "POST" })
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function () {
          hapticNotify("success");
          offerAcceptButton.disabled = false;
          // OFFER-02: acceptance is never re-shown once set. The server
          // already recorded it — advance straight to Screen 2 rather than
          // re-querying /state.
          showScreen("payment");
        })
        .catch(function () {
          hapticNotify("error");
          offerAcceptButton.disabled = false;
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось принять оферту. Попробуйте ещё раз.");
          }
        });
    });
  }

  // --- Subscriber Screen 2: Payment instructions (PAY-01) -----------------

  function openPaymentLink() {
    var link = paymentLinkCard.dataset.paymentLink;
    if (!link) {
      return;
    }
    // Defense-in-depth (02-06 gap closure, T-02-06-02): the server already
    // normalizes payment_link's scheme at save time, but a legacy/malformed
    // stored value could still predate that normalization. Refuse to
    // navigate rather than send the subscriber to the Mini App's own 404.
    try {
      // eslint-disable-next-line no-new
      new URL(link);
    } catch (error) {
      hapticNotify("error");
      if (tg && tg.showAlert) {
        tg.showAlert("Ссылка на оплату указана некорректно. Обратитесь к автору канала.");
      }
      return;
    }
    // External browser, not an in-app webview — payment happens outside the
    // bot's control (project's core payment constraint).
    if (tg && tg.openLink) {
      tg.openLink(link);
    } else {
      window.open(link, "_blank");
    }
  }

  if (paymentLinkCard) {
    paymentLinkCard.addEventListener("click", function (event) {
      event.preventDefault();
      hapticImpact("light");
      openPaymentLink();
    });
  }

  if (paymentCtaButton) {
    paymentCtaButton.addEventListener("click", function () {
      hapticImpact("medium");
      openPaymentLink();
    });
  }

  function loadPaymentInfo() {
    paymentContent.classList.add("hidden");
    paymentBlocked.classList.add("hidden");

    apiFetch(
      "/api/subscriber/payment-info?blogger_slug=" + encodeURIComponent(subscriberSlug)
    )
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        // eligible is the only authority — mirrors payments_ready (D-03,
        // T-04-02). payment_link is only ever present when eligible is true.
        if (!data.eligible) {
          paymentBlocked.classList.remove("hidden");
          return;
        }
        paymentPriceValue.textContent = data.price + " ₽";
        paymentInstructionPrice.textContent = data.price;
        paymentLinkCard.dataset.paymentLink = data.payment_link || "";
        paymentContent.classList.remove("hidden");
      })
      .catch(function () {
        paymentBlocked.classList.remove("hidden");
      });
  }

  // --- Subscriber Screen 3: Access & Review status -- Provisional (PAY-04),
  // Confirmed (PAY-05), Rejected/resubmission (PAY-06) variants
  // (ACCESS-01/02). Plan 04 adds the terminal Revoked variant. Copy exactly
  // matches 02-UI-SPEC.md's Screen 3 state-variant table; the Confirmed/
  // Rejected body lines omit an {expiry_date}/violation-reason placeholder
  // this backend has no data for yet (same "do not invent Phase 3 data"
  // discretion already applied to the Provisional variant's DM copy). ---

  var STATUS_VARIANTS = {
    provisional: {
      badge: "На проверке",
      badgeClass: "status-badge--warning",
      body: "Доступ уже открыт. Финальную проверку блогер завершит в течение 24 часов.",
      showHero: true,
      ctaText: "Перейти в канал",
      ctaClass: "",
      ctaAction: "open-invite",
    },
    confirmed: {
      badge: "Активна",
      badgeClass: "status-badge--success",
      body: "Оплата подтверждена. Доступ активен.",
      showHero: true,
      ctaText: "Перейти в канал",
      ctaClass: "green",
      ctaAction: "fetch-invite-link",
    },
    rejected: {
      badge: "Нужно повторить чек",
      badgeClass: "status-badge--warning",
      body:
        "Оплата не подтверждена. У вас есть 24 часа, чтобы прислать корректный чек — " +
        "иначе доступ к каналу будет закрыт.",
      showHero: false,
      ctaText: "Отправить чек ещё раз",
      ctaClass: "",
      ctaAction: "close",
    },
  };

  function renderStatusScreen() {
    var status = (lastSubscriberState && lastSubscriberState.status) || "provisional";
    var variant = STATUS_VARIANTS[status] || STATUS_VARIANTS.provisional;

    statusBadge.textContent = variant.badge;
    statusBadge.className = "status-badge " + variant.badgeClass;
    statusBody.textContent = variant.body;

    if (statusCheck) {
      statusCheck.classList.toggle("hidden", !variant.showHero);
    }

    statusCtaButton.textContent = variant.ctaText;
    statusCtaButton.className = "cta-button" + (variant.ctaClass ? " " + variant.ctaClass : "");
    statusCtaButton.dataset.action = variant.ctaAction;
    var inviteLink = (lastSubscriberState && lastSubscriberState.invite_link) || "";
    statusCtaButton.dataset.inviteLink = inviteLink;
  }

  if (statusCtaButton) {
    statusCtaButton.addEventListener("click", function () {
      hapticImpact("medium");
      if (statusCtaButton.dataset.action === "close") {
        // Rejected variant: "Отправить чек ещё раз" returns the subscriber
        // to the bot chat, where receipt intake actually happens (receipt
        // upload is never a Mini App form field, 02-RESEARCH.md Hard
        // Problem 1) -- not an in-app action.
        if (tg && tg.close) {
          tg.close();
        }
        return;
      }
      if (statusCtaButton.dataset.action === "fetch-invite-link") {
        // Confirmed variant: the stored invite_link is a single-use link
        // that Telegram already revoked the instant this subscriber first
        // joined (revoke_invite_link fires on join) -- mint a fresh one on
        // demand instead of opening a dead link (closes 02-UAT.md gap).
        statusCtaButton.disabled = true;
        apiFetch(
          "/api/subscriber/invite-link?blogger_slug=" + encodeURIComponent(subscriberSlug),
          { method: "POST" }
        )
          .then(function (response) {
            if (!response.ok) {
              throw new Error("Request failed: " + response.status);
            }
            return response.json();
          })
          .then(function (data) {
            statusCtaButton.disabled = false;
            if (data.invite_link) {
              hapticNotify("success");
              if (tg && tg.openTelegramLink) {
                tg.openTelegramLink(data.invite_link);
              } else {
                window.open(data.invite_link, "_blank");
              }
            } else if (data.already_member) {
              if (tg && tg.showAlert) {
                tg.showAlert("Вы уже в канале — откройте его в списке чатов Telegram.");
              }
            } else {
              hapticNotify("error");
              if (tg && tg.showAlert) {
                tg.showAlert("Не удалось создать ссылку. Попробуйте ещё раз.");
              }
            }
          })
          .catch(function () {
            hapticNotify("error");
            statusCtaButton.disabled = false;
            if (tg && tg.showAlert) {
              tg.showAlert("Не удалось создать ссылку. Попробуйте ещё раз.");
            }
          });
        return;
      }
      var link = statusCtaButton.dataset.inviteLink;
      if (!link) {
        return;
      }
      if (tg && tg.openTelegramLink) {
        tg.openTelegramLink(link);
      } else {
        window.open(link, "_blank");
      }
    });
  }

  // --- Subscriber cabinet — cross-blogger "Мои подписки" list (CAB-01,
  // CAB-05, D-04). Badge map follows the exact same shape as
  // STATUS_VARIANTS above; the client only ever maps the server-provided
  // `state` string to a badge, it never computes the state itself
  // (03-UI-SPEC.md Screen A/B state table, server-driven routing pattern). ---

  var CABINET_BADGE_VARIANTS = {
    active: { badge: "Активна", badgeClass: "status-badge--success" },
    expiring: { badge: "Истекает", badgeClass: "status-badge--warning" },
    grace: { badge: "Грейс-период", badgeClass: "status-badge--warning" },
    cancelled: { badge: "Без напоминания", badgeClass: "status-badge--neutral" },
    revoked: { badge: "Доступ закрыт", badgeClass: "status-badge--destructive" },
  };

  function formatCabinetExpiryDate(isoString) {
    if (!isoString) {
      return "";
    }
    var date = new Date(isoString);
    if (isNaN(date.getTime())) {
      return "";
    }
    var day = String(date.getDate()).padStart(2, "0");
    var month = String(date.getMonth() + 1).padStart(2, "0");
    return day + "." + month + "." + date.getFullYear();
  }

  function cabinetMetaText(item) {
    var formatted = formatCabinetExpiryDate(item.expires_at);
    if (!formatted) {
      return "";
    }
    // 03-UI-SPEC.md Screen A field spec — "до {expiry_date}" for
    // active/expiring/grace/cancelled, "истёк {expiry_date}" for revoked.
    return item.state === "revoked" ? "истёк " + formatted : "до " + formatted;
  }

  function renderCabinetCard(item) {
    var li = document.createElement("li");
    li.className = "card-white cabinet-card";
    if (item.blogger_slug) {
      li.addEventListener("click", function () {
        hapticImpact("light");
        loadSubscriptionDetail(item.blogger_slug);
      });
    }

    var content = document.createElement("div");
    content.className = "cabinet-card__content";

    var name = document.createElement("span");
    name.className = "list-row__name";
    name.textContent = item.blogger_name;
    content.appendChild(name);

    var meta = document.createElement("span");
    meta.className = "cabinet-card__meta";
    meta.textContent = cabinetMetaText(item);
    content.appendChild(meta);

    li.appendChild(content);

    // Trailing accessory group -- badge and chevron share one vertical
    // anchor against the two-line name+expiry content block instead of the
    // badge sitting inline on the name's first line (CAB-ALIGN-01).
    var accessory = document.createElement("span");
    accessory.className = "cabinet-card__accessory";

    var variant = CABINET_BADGE_VARIANTS[item.state] || CABINET_BADGE_VARIANTS.active;
    var badge = document.createElement("span");
    badge.className = "status-badge " + variant.badgeClass;
    badge.textContent = variant.badge;
    accessory.appendChild(badge);

    var chev = document.createElement("span");
    chev.className = "list-row__chev";
    chev.setAttribute("aria-hidden", "true");
    // Fixed, non-user-controlled markup literal (no interpolated data) --
    // matches the static SVG chevron markup in index.html (quick-260720-chv).
    chev.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false"><path d="M9 6l6 6-6 6"/></svg>';
    accessory.appendChild(chev);

    li.appendChild(accessory);

    return li;
  }

  function renderCabinetList(data) {
    lastCabinetData = data;
    var subscriptions = (data && data.subscriptions) || [];

    if (!subscriptions.length) {
      showScreen("cabinet-empty");
      return;
    }

    cabinetListEl.innerHTML = "";
    subscriptions.forEach(function (item) {
      cabinetListEl.appendChild(renderCabinetCard(item));
    });
    showScreen("cabinet");
  }

  function loadCabinet() {
    apiFetch("/api/subscriber/cabinet")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(renderCabinetList)
      .catch(function () {
        // Network/auth failure: render the empty state rather than
        // fabricating a client-side subscriptions list.
        renderCabinetList({ subscriptions: [] });
      });
  }

  // --- Subscription detail — Screen B (CAB-01 detail, CAB-02/03/04,
  // RENEW-01..03 display). Follows STATUS_VARIANTS' exact shape (badge
  // text+class, body copy, hero flag, CTA text/action, now extended with
  // the toggle row's visible/enabled flags) -- the client only ever maps
  // the server-provided `state` (and, for "expiring", the server-provided
  // `auto_renew` flag) to a
  // variant, it never computes the state itself. ---

  var SUBSCRIPTION_STATE_VARIANTS = {
    active: {
      badge: "Активна",
      badgeClass: "status-badge--success",
      showHero: true,
      body: function (item) {
        return "Подписка активна до " + formatCabinetExpiryDate(item.expires_at) + ".";
      },
      toggleVisible: true,
      toggleEnabled: true,
      cta: function () {
        return null;
      },
    },
    expiring: {
      badge: "Истекает",
      badgeClass: "status-badge--warning",
      showHero: false,
      body: function (item) {
        var date = formatCabinetExpiryDate(item.expires_at);
        if (item.auto_renew) {
          return (
            "Подписка действует до " + date +
            ". За день до окончания мы пришлём напоминание — продлить нужно вручную."
          );
        }
        return (
          "Подписка заканчивается " + date +
          ". Напоминание выключено — чтобы сохранить доступ, продлите вручную."
        );
      },
      toggleVisible: true,
      toggleEnabled: true,
      cta: function (item) {
        if (item.auto_renew) {
          return null;
        }
        return { text: "Продлить", action: "renew" };
      },
    },
    grace: {
      badge: "Грейс-период",
      badgeClass: "status-badge--warning",
      showHero: false,
      body: function (item) {
        var hours = item.hours_left != null ? item.hours_left : 0;
        return (
          "Не удалось продлить вовремя. Доступ сохранён ещё " + hours +
          " ч. — пришлите чек, чтобы не потерять канал."
        );
      },
      toggleVisible: true,
      toggleEnabled: false,
      cta: function () {
        return { text: "Продлить", action: "renew" };
      },
    },
    cancelled: {
      badge: "Без напоминания",
      badgeClass: "status-badge--neutral",
      showHero: false,
      body: function (item) {
        return "Напоминание о продлении выключено. Подписка действует до " + formatCabinetExpiryDate(item.expires_at) + ", кнопка продления появится за 3 дня до окончания.";
      },
      toggleVisible: true,
      toggleEnabled: true,
      cta: function () {
        return null;
      },
    },
    revoked: {
      badge: "Доступ закрыт",
      badgeClass: "status-badge--destructive",
      showHero: false,
      body: function () {
        return "Доступ к каналу закрыт: подписка не была продлена вовремя.";
      },
      toggleVisible: false,
      toggleEnabled: false,
      cta: function () {
        return { text: "Оформить заново", action: "resubscribe" };
      },
    },
  };

  function renderSubscriptionDetail(item) {
    lastSubscriptionDetail = item;
    var variant = SUBSCRIPTION_STATE_VARIANTS[item.state] || SUBSCRIPTION_STATE_VARIANTS.active;

    SCREEN_META.subscription.title = item.blogger_name || "Подписка";
    if (currentScreen === "subscription" && headerTitle) {
      headerTitle.textContent = SCREEN_META.subscription.title;
    }

    subscriptionBadge.textContent = variant.badge;
    subscriptionBadge.className = "status-badge " + variant.badgeClass;
    subscriptionBody.textContent = variant.body(item);
    if (subscriptionCheck) {
      subscriptionCheck.classList.toggle("hidden", !variant.showHero);
    }

    var cta = variant.cta(item);
    if (cta) {
      subscriptionCtaButton.textContent = cta.text;
      subscriptionCtaButton.dataset.action = cta.action;
      subscriptionCtaButton.classList.remove("hidden");
    } else {
      subscriptionCtaButton.textContent = "";
      subscriptionCtaButton.dataset.action = "";
      subscriptionCtaButton.classList.add("hidden");
    }

    if (subscriptionToggleRow) {
      subscriptionToggleRow.classList.toggle("hidden", !variant.toggleVisible);
    }
    if (subscriptionToggle) {
      subscriptionToggle.classList.toggle("toggle--on", !!item.auto_renew);
      subscriptionToggle.classList.toggle("toggle--disabled", !variant.toggleEnabled);
      subscriptionToggle.setAttribute("aria-checked", String(!!item.auto_renew));
    }
  }

  function loadSubscriptionDetail(bloggerSlug) {
    subscriberSlug = bloggerSlug;
    apiFetch("/api/subscriber/subscription/" + encodeURIComponent(bloggerSlug))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        renderSubscriptionDetail(data);
        showScreen("subscription");
      })
      .catch(function () {
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось загрузить подписку. Попробуйте ещё раз.");
        }
      });
  }

  if (subscriptionToggle) {
    subscriptionToggle.addEventListener("click", function () {
      if (!lastSubscriptionDetail || !lastSubscriptionDetail.blogger_slug) {
        return;
      }
      var variant =
        SUBSCRIPTION_STATE_VARIANTS[lastSubscriptionDetail.state] ||
        SUBSCRIPTION_STATE_VARIANTS.active;
      if (!variant.toggleEnabled) {
        // Grace state: the toggle is disabled -- no PATCH fired.
        return;
      }

      hapticImpact("light");
      var previousValue = !!lastSubscriptionDetail.auto_renew;
      var nextValue = !previousValue;

      // Optimistic UI: flip the knob immediately, before the PATCH resolves.
      lastSubscriptionDetail.auto_renew = nextValue;
      subscriptionToggle.classList.toggle("toggle--on", nextValue);
      subscriptionToggle.setAttribute("aria-checked", String(nextValue));

      apiFetch(
        "/api/subscriber/subscription/" +
          encodeURIComponent(lastSubscriptionDetail.blogger_slug) +
          "/auto-renew",
        {
          method: "PATCH",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ auto_renew: nextValue }),
        }
      )
        .then(function (response) {
          if (!response.ok) {
            throw new Error("Request failed: " + response.status);
          }
          return response.json();
        })
        .then(function (data) {
          hapticNotify("success");
          renderSubscriptionDetail(data);
        })
        .catch(function () {
          // Revert the optimistic toggle -- the server is authoritative.
          hapticNotify("error");
          lastSubscriptionDetail.auto_renew = previousValue;
          subscriptionToggle.classList.toggle("toggle--on", previousValue);
          subscriptionToggle.setAttribute("aria-checked", String(previousValue));
          if (tg && tg.showAlert) {
            tg.showAlert("Не удалось изменить напоминание. Попробуйте ещё раз.");
          }
        });
    });
  }

  if (subscriptionCtaButton) {
    subscriptionCtaButton.addEventListener("click", function () {
      var action = subscriptionCtaButton.dataset.action;
      if (action !== "renew" && action !== "resubscribe") {
        return;
      }
      hapticImpact("medium");
      // CAB-02: reuses the existing subscriber payment/receipt flow for
      // this blogger (Phase 2 PAY-01) rather than a new renewal-payment
      // screen -- a renewal is the same receipt flow at the blogger's
      // current price.
      if (!lastSubscriptionDetail || !lastSubscriptionDetail.blogger_slug) {
        hapticNotify("error");
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось начать продление. Попробуйте ещё раз.");
        }
        return;
      }
      try {
        enterSubscriberFlow(lastSubscriptionDetail.blogger_slug);
      } catch (error) {
        hapticNotify("error");
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось начать продление. Попробуйте ещё раз.");
        }
      }
    });
  }

  // --- Subscriber flow entry: server-driven routing (OFFER-01/02, T-02-01-02) ---

  // Quick Task 260720-prv: shows/hides the "Мой профиль" preview banners on
  // the offer/payment screens. Only visible while previewMode is true AND
  // the screen just shown matches the banner's own section -- never shown
  // for a real subscriber session.
  function updatePreviewBanners(screenName) {
    if (offerPreviewBanner) {
      offerPreviewBanner.classList.toggle("hidden", !previewMode || screenName !== "offer");
    }
    if (paymentPreviewBanner) {
      paymentPreviewBanner.classList.toggle("hidden", !previewMode || screenName !== "payment");
    }
  }

  // quick-260720-off: paints the offer screen's channel-identity block
  // (photo/title/about) from the same /api/subscriber/state response that
  // drives screen routing -- mirrors loadSettingsChannel's .invisible/
  // .hidden convention (Task 04-quick-260716-s4i/tr4) so this doesn't
  // reintroduce the sideways-text-jump layout-shift bug: .invisible keeps
  // the photo's box in layout while loaded/not-loaded is undecided, .hidden
  // (display:none) is reserved for the genuinely-final "no photo" outcome.
  function paintOfferIdentity(data) {
    if (!offerChannelTitle) {
      return;
    }
    offerChannelTitle.textContent = data.channel_title || "Канал";
    offerChannelPhoto.classList.remove("skeleton", "invisible");
    if (data.channel_photo_data_uri) {
      offerChannelPhoto.classList.remove("hidden");
      offerChannelPhoto.src = data.channel_photo_data_uri;
    } else {
      offerChannelPhoto.classList.add("hidden");
    }
    if (data.about) {
      offerAbout.textContent = data.about;
      offerAboutBlock.classList.remove("hidden");
    } else {
      offerAbout.textContent = "";
      offerAboutBlock.classList.add("hidden");
    }
    if (offerConfirmCheckbox) {
      offerConfirmCheckbox.checked = false;
    }
    if (offerAcceptButton) {
      offerAcceptButton.disabled = true;
    }

    // Quick task 260722-6z0: custom page background -- falls back to the
    // default page background when unset.
    //
    // quick-260722-pe9: #offer-section is still display:none (class="hidden")
    // at this point in the call order -- paintOfferIdentity() always runs
    // BEFORE showScreen() reveals the section (see loadSubscriberState()
    // below). Assigning a network `url(...)` background-image while the
    // element is display:none defers the browser's subresource fetch, and
    // Telegram's in-app WKWebView does not reliably trigger that deferred
    // fetch/repaint once the element becomes visible afterward -- so the
    // background silently never appeared. Every OTHER image in this app
    // (channel photos, Settings' background preview) uses a base64 data:
    // URI and has no such fetch to defer, which is why only this one was
    // affected. Fix: preload via `new Image()` -- decoding is independent
    // of DOM visibility -- and only assign the style/class on a confirmed
    // load, so the paint always happens against real, ready-to-display
    // image bytes regardless of when #offer-section becomes visible.
    if (offerSection) {
      var bgUrl = data.background_url;
      offerSection.style.backgroundImage = "";
      offerSection.classList.remove("offer-section--has-bg");
      if (bgUrl) {
        var bgProbe = new Image();
        bgProbe.onload = function () {
          // Guard against a stale/late load resolving after the state was
          // re-painted (e.g. background changed/cleared) or the URL no
          // longer matches the current state.
          if (lastSubscriberState && lastSubscriberState.background_url === bgUrl) {
            offerSection.style.backgroundImage = 'url("' + bgUrl + '")';
            offerSection.classList.add("offer-section--has-bg");
          }
        };
        bgProbe.onerror = function () {
          // Leave the default background -- do not add the has-bg class,
          // do not throw.
        };
        bgProbe.src = bgUrl;
      }
    }
  }

  function loadSubscriberState() {
    apiFetch("/api/subscriber/state?blogger_slug=" + encodeURIComponent(subscriberSlug))
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        // The client never decides the gated screen itself — it only
        // renders whichever screen the server names.
        lastSubscriberState = data;
        paintOfferIdentity(data);
        var screenName;
        if (data.screen === "status") {
          screenName = "status";
        } else if (data.screen === "payment") {
          screenName = "payment";
        } else {
          screenName = "offer";
        }
        showScreen(screenName);
        updatePreviewBanners(screenName);
      })
      .catch(function () {
        // Network/auth failure: fall back to the offer screen rather than
        // fabricating a client-side "already accepted" assumption.
        showScreen("offer");
        updatePreviewBanners("offer");
      });
  }

  function enterSubscriberFlow(slug) {
    // Defensive reset (Quick Task 260720-prv): this is a REAL subscriber
    // entry point (every genuine subscriber session reaches loadSubscriberState
    // through here) -- guarantees a stale "Мой профиль" preview session can
    // never leak into a real subscriber's view if the same WebView instance
    // were somehow reused.
    previewMode = false;
    previewEntry = null;
    // Quick Task 260803-9ex: same defensive reset for cabinetEntry -- this is
    // a REAL subscriber entry point, so a stale "channelsLink" value here
    // could put a back button on a genuine subscriber's entry-point cabinet
    // whose back target (channels screen) is blogger onboarding, which a
    // real subscriber should never see.
    cabinetEntry = null;
    subscriberSlug = slug;
    loadSubscriberState();
  }

  // Quick Task 260803-48l: shared by enterProfilePreview() and
  // enterBloggerBotEntry() -- returns the decoded startapp slug from a
  // GET /api/blogger/settings body when the blogger is published and has a
  // usable page_url, otherwise null.
  function previewSlugFromSettings(data) {
    var slugMatch = data && data.page_url ? data.page_url.match(/[?&]startapp=([^&]+)/) : null;
    if (!data || !data.published || !slugMatch) {
      return null;
    }
    return decodeURIComponent(slugMatch[1]);
  }

  // Quick Task 260720-prv: lets a blogger preview exactly what a subscriber
  // sees after opening their invite link -- reuses the real subscriber flow
  // verbatim (loadSubscriberState()), entered with the blogger's own slug.
  // The "Принимаю" button is guarded separately (see offerAcceptButton's
  // click handler) so it never mutates data while previewMode is true.
  function enterProfilePreview() {
    // Even with the redundant /api/blogger/settings round-trip removed
    // (quick-260802-3dd), loadSubscriberState() below still makes ONE
    // necessary network call (GET /api/subscriber/state) -- it reflects live
    // subscription/offer state that genuinely cannot be read from
    // lastSettings, unlike every other Settings row which calls showScreen()
    // synchronously with zero network wait. Pulsing this row's icon bridges
    // that unavoidable gap with continuous feedback instead of a dead pause
    // between tap and the screen appearing.
    if (settingsProfilePreviewIcon) {
      settingsProfilePreviewIcon.classList.add("skeleton");
    }

    function proceed(data) {
      var slug = previewSlugFromSettings(data);
      if (!slug) {
        if (settingsProfilePreviewIcon) {
          settingsProfilePreviewIcon.classList.remove("skeleton");
        }
        if (tg && tg.showAlert) {
          tg.showAlert("Сначала опубликуйте страницу — тогда появится, что видят подписчики.");
        }
        return;
      }
      previewMode = true;
      previewEntry = "settings";
      subscriberSlug = slug;
      loadSubscriberState();
    }

    if (lastSettings) {
      // Fast path: page_url/published are already in memory (populated by
      // loadSettings every time the Settings screen is shown), so open the
      // preview synchronously like every other Settings row — no network call.
      proceed(lastSettings);
      return;
    }

    // Defensive fallback: only reachable if this handler somehow fires before
    // lastSettings is populated (e.g. a Menu-Button entry point).
    apiFetch("/api/blogger/settings")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(proceed)
      .catch(function () {
        if (settingsProfilePreviewIcon) {
          settingsProfilePreviewIcon.classList.remove("skeleton");
        }
        if (tg && tg.showAlert) {
          tg.showAlert("Не удалось загрузить предпросмотр. Попробуйте ещё раз.");
        }
      });
  }

  // --- App entry: decide subscriber-vs-blogger context --------------------

  // Quick Task 260803-9ex: since Phase 5 every blogger has their own,
  // separate subscriber-facing bot -- this bot (the platform bot, "Portal")
  // is reached via its Menu Button only by people who want to BECOME
  // authors, never by subscribers (they use the blogger's own bot instead).
  // So its Menu Button entry always means author onboarding: render whatever
  // GET /api/blogger/channels returns and show the channels screen, whether
  // that is a populated list (still onboarding, unchanged Phase 1 behavior)
  // or an empty one -- renderChannels([]) already switches to
  // #empty-state-section with the add-admin instructions, so an empty list
  // is a fully-handled state, not a fallback into the subscriber cabinet.
  // The cabinet is now reached from the «Мои подписки» footnote link on that
  // screen instead (see channelsCabinetLink / channelsEmptyCabinetLink
  // handlers below).
  // Quick task 260803-ng7 (Task 2 point 5): the channels fetch→render→show
  // step this function ran unconditionally before this task -- now only the
  // tail of resolveNonBloggerEntry(), reached once bot setup is confirmed
  // "active" (or the new bot-setup-status probe itself failed, D-03: never
  // trap a blogger behind a screen because one status probe hiccuped).
  // Extracted verbatim (not rewritten) so its existing behavior, including
  // the loadChannels() fallback, is unchanged.
  function _resolveNonBloggerEntryToChannels() {
    apiFetch("/api/blogger/channels")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (channels) {
        renderChannels(channels);
        showScreen("channels");
      })
      .catch(function () {
        // Network/auth failure on the channels check: fall back to the
        // add-admin instructions rather than guessing subscriber-vs-blogger.
        loadChannels();
      });
  }

  function resolveNonBloggerEntry() {
    // Quick task 260803-ng7 (D-02/D-03): fetch bot-setup-status BEFORE the
    // channels fetch -- a first-time blogger (own bot not yet "active")
    // lands on the own-bot setup instructions screen (Шаг 1) instead of the
    // channel picker, so they only ever grant channel-admin rights to their
    // OWN bot, never Portal. Mandatory, no skip/opt-out branch (D-03).
    apiFetch("/api/blogger/bot-setup-status")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        lastBotSetupStatus = data;
        if (data && data.status !== "active") {
          botSetupEntry = "onboarding";
          showScreen("botSetupInstructions");
          return;
        }
        _resolveNonBloggerEntryToChannels();
      })
      .catch(function () {
        // Network/auth failure on the bot-setup-status probe: fail OPEN --
        // fall through to today's channels path exactly as before this
        // task, never guessing/trapping the blogger on a broken probe.
        _resolveNonBloggerEntryToChannels();
      });
  }

  // Quick Task 260803-48l: the Menu Button entry point for a blogger's OWN
  // per-blogger (subscriber-facing) bot. Never routes to showScreen("settings")
  // and never falls through to resolveNonBloggerEntry() -- the channel-picker
  // branch there is blogger ONBOARDING, which has no place inside a bot whose
  // whole purpose is to face subscribers. loadCabinet() is the single
  // fallback for every non-preview outcome (non-ok response, unpublished/
  // missing body, parse failure, network rejection) because it already
  // renders its own empty state for a user with no subscriptions.
  function enterBloggerBotEntry() {
    // Quick Task 260803-9ex: defensive reset -- this is a REAL subscriber
    // entry point (the per-blogger bot's own Menu Button), covering both of
    // this function's cabinet fallbacks below. Guarantees a stale
    // "channelsLink" value can never put a back button on this cabinet,
    // whose back target (channels screen) is blogger onboarding and must
    // never show here (that is exactly the 260803-48l bug this function
    // exists to prevent).
    cabinetEntry = null;
    apiFetch("/api/blogger/settings")
      .then(function (response) {
        if (!response.ok) {
          throw new Error("Request failed: " + response.status);
        }
        return response.json();
      })
      .then(function (data) {
        var slug = previewSlugFromSettings(data);
        if (slug) {
          previewMode = true;
          previewEntry = "bloggerBot";
          subscriberSlug = slug;
          loadSubscriberState();
        } else {
          loadCabinet();
        }
      })
      .catch(function () {
        loadCabinet();
      });
  }

  function initApp() {
    var startParam = tg && tg.initDataUnsafe && tg.initDataUnsafe.start_param;
    if (!startParam) {
      // No start_param (e.g. opened via the bot's Menu Button). Blogger
      // identity is resolved FIRST (published settings) — a RETURNING,
      // PUBLISHED blogger (slug set, published=true) shouldn't restart the
      // channel-picker (01-UAT.md test 5) and keeps the existing Settings
      // flow (D-05: blogger flow wins, but only for a real published
      // blogger). A 200 response alone is NOT sufficient here: GET
      // /api/blogger/settings auto-creates a blank Blogger row for any
      // Telegram user on first touch (get_or_create_blogger), so it always
      // returns 200 even for a brand-new subscriber — that was making
      // response.ok always true and permanently misrouting every
      // non-blogger to Settings (Quick Task 260717-0sr). Instead we parse
      // the body and branch on the server-computed `published` flag
      // (blogger.slug is not None). An established-but-unpublished blogger
      // (blank auto-created row, mid-onboarding, or a pure subscriber)
      // falls through to resolveNonBloggerEntry(), which then distinguishes
      // has-bot-admin-channels (channel picker) from no-channels (subscriber
      // cabinet). A non-ok response or a network/parse error also falls
      // through to resolveNonBloggerEntry(), exactly as before.
      //
      // Quick Task 260803-48l: checked INSIDE this no-start_param branch,
      // not above it -- a start_param present means a real subscriber
      // arrived at the blogger's page_url deep link, and that routing must
      // stay exactly as today regardless of which bot served the session.
      // Only the Menu Button entry (no start_param) needs to distinguish
      // per-blogger-bot from platform-bot.
      if (openedViaBloggerBot) {
        enterBloggerBotEntry();
        return;
      }
      apiFetch("/api/blogger/settings")
        .then(function (response) {
          if (!response.ok) {
            resolveNonBloggerEntry();
            return;
          }
          response
            .json()
            .then(function (data) {
              if (data && data.published) {
                showScreen("settings");
              } else {
                resolveNonBloggerEntry();
              }
            })
            .catch(function () {
              resolveNonBloggerEntry();
            });
        })
        .catch(function () {
          resolveNonBloggerEntry();
        });
      return;
    }

    // A start_param slug is present. Reuse GET /api/blogger/settings'
    // ownership resolution (resolve_own_blogger) to decide who is opening
    // this link: 200 means the authenticated Telegram user owns this slug
    // (the blogger revisiting their own page) and keeps the existing
    // onboarding/settings flow; 403/404 means they don't (any other
    // Telegram user opening the shared subscription link) and enters the
    // gated subscriber flow instead. This never mutates data for a
    // non-owner (resolve_own_blogger's start_param branch is read-only).
    //
    // Quick task 260803-ng7: deliberately LEFT UNCHANGED. This branch fires
    // for a blogger opening their own already-published page_url; they
    // necessarily have a channel already, so routing them into bot setup
    // here would be a regression (D-01 explicitly puts this case out of
    // scope).
    apiFetch("/api/blogger/settings")
      .then(function (response) {
        if (response.ok) {
          // 260721-3ow: route through showScreen("channels") instead of a bare
          // loadChannels() (which skipped hideAllSections/header/back-button
          // management and only rendered correctly by coincidence). Mirrors the
          // established flash-free fetch→render→show order in goBack()'s
          // settings/published branch and resolveNonBloggerEntry().
          apiFetch("/api/blogger/channels")
            .then(function (channelsResponse) {
              if (!channelsResponse.ok) {
                throw new Error("Request failed: " + channelsResponse.status);
              }
              return channelsResponse.json();
            })
            .then(function (channels) {
              renderChannels(channels);
              showScreen("channels");
            })
            .catch(function () {
              renderChannels([]);
              showScreen("channels");
            });
        } else {
          enterSubscriberFlow(startParam);
        }
      })
      .catch(function () {
        enterSubscriberFlow(startParam);
      });
  }

  initApp();
})();
