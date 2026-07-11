/**
 * Onboarding flow — Screen 1 (channel picker, ONBD-01, D-04/D-05),
 * Screen 2 (about text, ONBD-02), Screen 3 (price + live preview, ONBD-03/05).
 *
 * Reads Telegram.WebApp.initData and sends it as the auth header on every
 * API call (X-Telegram-Init-Data — matches app/api/deps.py). Screen 3's
 * preview photo is loaded via an authenticated fetch (not a bare <img src>)
 * because /media/channel/<chat_id> requires the same initData header as
 * every other blogger route — never a raw Telegram file URL (Pitfall 3).
 *
 * Screen 3.5 (payment link + compliance) and publish land in Plan 03; this
 * plan's flow ends after Screen 3's "Далее" persists the price.
 */
(function () {
  "use strict";

  var tg = window.Telegram && window.Telegram.WebApp;
  if (tg) {
    tg.ready();
    tg.expand();
  }

  var headerTitle = document.getElementById("header-title");
  var headerSubtitle = document.getElementById("header-subtitle");
  var backButton = document.getElementById("back-button");

  var listSection = document.getElementById("channel-list-section");
  var listEl = document.getElementById("channel-list");
  var emptySection = document.getElementById("empty-state-section");
  var addAdminRow = document.getElementById("add-admin-row");
  var channelContinueButton = document.getElementById("channel-continue");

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

  var selectedChannel = null; // { chat_id, title }
  var currentScreen = "channels";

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
    return fetch(path, options);
  }

  // --- Screen navigation -------------------------------------------------

  var SCREEN_META = {
    channels: { title: "Подключение канала", subtitle: "Шаг 1 из 4" },
    about: { title: "О себе", subtitle: "Шаг 2 из 4" },
    price: { title: "Цена подписки", subtitle: "Шаг 3 из 4" },
  };

  function showScreen(name) {
    currentScreen = name;
    listSection.classList.add("hidden");
    emptySection.classList.add("hidden");
    aboutSection.classList.add("hidden");
    priceSection.classList.add("hidden");

    var meta = SCREEN_META[name];
    if (meta && headerTitle && headerSubtitle) {
      headerTitle.textContent = meta.title;
      headerSubtitle.textContent = meta.subtitle;
    }

    if (tg && tg.BackButton) {
      if (name === "channels") {
        tg.BackButton.hide();
      } else {
        tg.BackButton.show();
      }
    }

    if (name === "channels") {
      renderChannels(lastChannels);
    } else if (name === "about") {
      aboutSection.classList.remove("hidden");
    } else if (name === "price") {
      priceSection.classList.remove("hidden");
      loadChannelPreview();
    }
  }

  if (backButton) {
    backButton.addEventListener("click", function () {
      if (currentScreen === "about") {
        showScreen("channels");
      } else if (currentScreen === "price") {
        showScreen("about");
      } else if (tg) {
        tg.close();
      }
    });
  }
  if (tg && tg.BackButton) {
    tg.BackButton.onClick(function () {
      if (currentScreen === "about") {
        showScreen("channels");
      } else if (currentScreen === "price") {
        showScreen("about");
      }
    });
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
      tg.showAlert(
        "Откройте настройки вашего канала в Telegram → Администраторы → Добавить администратора → выберите этого бота."
      );
    }
  }

  if (addAdminRow) {
    addAdminRow.addEventListener("click", openAddAdminInstructions);
  }

  if (channelContinueButton) {
    channelContinueButton.addEventListener("click", function () {
      if (!selectedChannel) {
        return;
      }
      showScreen("about");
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

  if (aboutInput && aboutCounter) {
    aboutInput.addEventListener("input", function () {
      aboutCounter.textContent = String(aboutInput.value.length);
      aboutError.classList.add("hidden");
    });
  }

  if (aboutContinueButton) {
    aboutContinueButton.addEventListener("click", function () {
      var about = aboutInput.value;
      if (about.length > 300) {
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
          aboutError.classList.remove("hidden");
        });
    });
  }

  // --- Screen 3: price + live preview (ONBD-03, ONBD-05) -----------------

  function loadChannelPreview() {
    if (!selectedChannel) {
      return;
    }

    previewTitle.textContent = "Загрузка...";
    previewPhoto.classList.add("hidden");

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
        previewTitle.textContent = preview.title;
        if (preview.photo_url) {
          return apiFetch(preview.photo_url)
            .then(function (photoResponse) {
              if (!photoResponse.ok) {
                return null;
              }
              return photoResponse.blob();
            })
            .then(function (blob) {
              if (blob) {
                previewPhoto.src = URL.createObjectURL(blob);
                previewPhoto.classList.remove("hidden");
              }
            });
        }
      })
      .catch(function () {
        previewTitle.textContent = selectedChannel.title || "Ваш канал";
      });
  }

  if (priceContinueButton) {
    priceContinueButton.addEventListener("click", function () {
      var rawPrice = priceInput.value;
      var price = parseFloat(rawPrice);
      if (!(price > 0)) {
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
          // Screen 3.5 (payment link + compliance) and publish are Plan 03 —
          // this plan's flow ends here with the price persisted.
          priceContinueButton.textContent = "Сохранено ✓";
          priceContinueButton.disabled = true;
        })
        .catch(function () {
          priceError.classList.remove("hidden");
        });
    });
  }

  loadChannels();
})();
