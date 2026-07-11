/**
 * Screen 1 — Channel picker (ONBD-01, D-04/D-05).
 *
 * Reads Telegram.WebApp.initData and sends it as the auth header on every
 * API call (X-Telegram-Init-Data — matches app/api/deps.py). Renders the
 * admin-channel list with a green checkmark, or (when empty) only the
 * add-admin instructions — never a blank list, per D-05.
 */
(function () {
  "use strict";

  var tg = window.Telegram && window.Telegram.WebApp;
  if (tg) {
    tg.ready();
    tg.expand();
    // Screen 1 is the entry point of onboarding — nothing to go back to yet.
    tg.BackButton.hide();
  }

  var backButton = document.getElementById("back-button");
  if (backButton) {
    backButton.addEventListener("click", function () {
      if (tg && tg.BackButton) {
        tg.BackButton.onClick(function () {
          tg.close();
        });
      }
    });
  }

  var listSection = document.getElementById("channel-list-section");
  var listEl = document.getElementById("channel-list");
  var emptySection = document.getElementById("empty-state-section");
  var addAdminRow = document.getElementById("add-admin-row");

  function getInitData() {
    if (tg && tg.initData) {
      return tg.initData;
    }
    return "";
  }

  function renderChannelRow(channel) {
    var li = document.createElement("li");
    li.className = "channel-row";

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

    return li;
  }

  function renderChannels(channels) {
    if (!channels || channels.length === 0) {
      listSection.classList.add("hidden");
      emptySection.classList.remove("hidden");
      return;
    }

    listEl.innerHTML = "";
    channels.forEach(function (channel) {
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

  function loadChannels() {
    fetch("/api/blogger/channels", {
      headers: {
        "X-Telegram-Init-Data": getInitData(),
      },
    })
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

  loadChannels();
})();
