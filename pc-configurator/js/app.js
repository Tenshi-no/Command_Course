(() => {
  "use strict";

  const { API_URL, MOCK_ON_FAILURE } = window.APP_CONFIG;
  const A = window.Auth;
  const api = (p) => `${API_URL}${p}`;
  const $ = (id) => document.getElementById(id);

  // ─── DOM ───
  const form = $("buildForm");
  const budget = $("budget");
  const budgetRange = $("budgetRange");
  const budgetHint = $("budgetHint");
  const submitBtn = $("submitBtn");
  const resultsEl = $("results");
  const componentsList = $("componentsList");
  const totalPriceEl = $("totalPrice");
  const remainingEl = $("remaining");
  const subtitleEl = $("resultsSubtitle");
  const errorBox = $("errorBox");
  const apiStatus = $("apiStatus");
  const apiStatusText = $("apiStatusText");
  const loginBtn = $("loginBtn");
  const profileBtn = $("profileBtn");
  const userDropdown = $("userDropdown");
  const buildsBadge = $("buildsBadge");
  const authForm = $("authForm");
  const authSubmit = $("authSubmit");
  const authError = $("authError");
  const saveBuildBtn = $("saveBuildBtn");

  let currentBuild = null;
  let pendingSave = false;
  let authMode = "login";

  const fmt = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n)) + " ₽";
  const esc = (s = "") => String(s).replace(/[&<>"']/g, (m) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]
  ));
  const CAT_ICON = { "Процессор": "🧠", "Материнская плата": "🔌", "Оперативная память": "🧩", "Видеокарта": "🎮",
    "Накопитель": "💽", "Блок питания": "⚡", "Корпус": "🖥", "Охлаждение": "❄", "ОС": "🪟", "Монитор": "🖵", "Клавиатура + мышь": "⌨" };
  const showError = (msg) => { errorBox.textContent = msg; errorBox.classList.remove("hidden"); };

  // ─── Бюджет ───
  const syncBudget = (v) => {
    const n = Math.max(15000, Math.min(500000, Number(v) || 15000));
    budget.value = n; budgetRange.value = n; budgetHint.textContent = fmt(n);
  };
  budget.addEventListener("input", (e) => syncBudget(e.target.value));
  budgetRange.addEventListener("input", (e) => syncBudget(e.target.value));
  syncBudget(100000);

  // ─── API health ───
  (async () => {
    try {
      const r = await fetch(api("/api/health"));
      if (r.ok) {
        apiStatus.classList.add("online");
        apiStatusText.textContent = "API онлайн";
        return;
      }
    } catch (_) {}
    apiStatus.classList.add("offline");
    apiStatusText.textContent = MOCK_ON_FAILURE ? "Демо-режим" : "API офлайн";
  })();

  // ─── Модалки ───
  function openModal(id) { $(id).classList.remove("hidden"); document.body.style.overflow = "hidden"; }
  function closeModal(id) { $(id).classList.add("hidden"); document.body.style.overflow = ""; }
  document.addEventListener("click", (e) => {
    const closeBtn = e.target.closest("[data-close]");
    if (closeBtn) closeModal(closeBtn.dataset.close);
    if (e.target.classList.contains("modal-overlay")) closeModal(e.target.id);
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      document.querySelectorAll(".modal-overlay:not(.hidden)").forEach((m) => closeModal(m.id));
      userDropdown.classList.add("hidden");
    }
  });

  // ─── Auth state через Auth ───
  A.onUserChange((user) => {
    if (!user) {
      loginBtn.classList.remove("hidden");
      profileBtn.classList.add("hidden");
      userDropdown.classList.add("hidden");
      buildsBadge.classList.add("hidden");
      return;
    }
    loginBtn.classList.add("hidden");
    profileBtn.classList.remove("hidden");
    const name = user.name || user.email || "?";
    window.renderAvatar(document.getElementById("headerAvatar"), user);
    profileBtn.querySelector(".user-name").textContent = name;
    window.renderAvatar(userDropdown.querySelector(".user-avatar"), user);
    userDropdown.querySelector(".user-dropdown__name").textContent = user.name || "Пользователь";
    userDropdown.querySelector(".user-dropdown__email").textContent = user.email || "";
    refreshBadge();
    // Аватар меняется в личном кабинете (клик по аватару в профиле)
  });

  async function refreshBadge() {
    try {
      const list = await A.getBuilds();
      buildsBadge.textContent = list.length;
      buildsBadge.classList.toggle("hidden", list.length === 0);
    } catch (_) { buildsBadge.classList.add("hidden"); }
  }

  // ─── Dropdown кнопки ───
  loginBtn.addEventListener("click", () => {
    setAuthMode("login");
    authError.classList.add("hidden");
    openModal("authModal");
  });
  profileBtn.addEventListener("click", (e) => {
    e.stopPropagation();
    userDropdown.classList.toggle("hidden");
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".user-menu")) userDropdown.classList.add("hidden");
  });
  userDropdown.addEventListener("click", (e) => {
    const item = e.target.closest("[data-action]");
    if (!item) return;
    if (item.dataset.action === "logout") {
      userDropdown.classList.add("hidden");
      A.logout();
    }
  });

  // ─── Auth tabs ───
  function setAuthMode(mode) {
    authMode = mode;
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("tab--active", t.dataset.tab === mode));
    document.querySelectorAll("[data-tab-field]").forEach((el) => {
      el.classList.toggle("hidden", el.dataset.tabField !== mode);
    });
    authSubmit.textContent = mode === "register" ? "Зарегистрироваться" : "Войти";
    authError.classList.add("hidden");
  }
  document.querySelectorAll(".tab").forEach((tab) => {
    tab.addEventListener("click", () => setAuthMode(tab.dataset.tab));
  });

  authForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    authError.classList.add("hidden");
    const data = Object.fromEntries(new FormData(authForm));
    try {
      if (authMode === "register") await A.register(data.email, data.password, data.name);
      else await A.login(data.email, data.password);
      closeModal("authModal");
      authForm.reset();
      if (pendingSave && currentBuild) {
        pendingSave = false;
        attemptSaveBuild();
      }
    } catch (err) {
      authError.textContent = err.message;
      authError.classList.remove("hidden");
    }
  });

  // ─── Сохранение сборки ───
  async function attemptSaveBuild() {
    if (!currentBuild) return showError("Сначала подберите сборку.");
    if (!A.isLoggedIn()) {
      pendingSave = true;
      setAuthMode("login");
      openModal("authModal");
      return;
    }
    try {
      await A.saveBuild(currentBuild);
      refreshBadge();
      const orig = saveBuildBtn.textContent;
      saveBuildBtn.textContent = "✓ Сохранено";
      setTimeout(() => (saveBuildBtn.textContent = orig), 1500);
    } catch (err) { showError(err.message); }
  }
  saveBuildBtn.addEventListener("click", attemptSaveBuild);

  // ─── Конфигуратор ───
  function collectPayload() {
    const fd = new FormData(form);
    return {
      budget: Number(budget.value),
      purpose: fd.get("purpose"),
      resolution: fd.get("resolution"),
      cpu_brand: fd.get("cpu_brand"),
      need_gpu: fd.get("need_gpu") === "on",
      need_os: fd.get("need_os") === "on",
      need_peripherals: fd.get("need_peripherals") === "on",
      need_wifi: fd.get("need_wifi") === "on",
      notes: (fd.get("notes") || "").trim(),
    };
  }

  async function fetchBuild(payload) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 8000);
    try {
      const res = await fetch(api("/api/build"), {
        method: "POST",
        headers: { "Content-Type": "application/json", ...A.authHeaders() },
        body: JSON.stringify(payload),
        signal: controller.signal,
      });
      clearTimeout(timer);
      if (!res.ok) {
        // Ответ сервера (например, «бюджет слишком мал») показываем как есть, без подмены демо-данными
        const e = await res.json().catch(() => ({}));
        const err = new Error(e.error || `Сервер вернул ${res.status}`);
        err.fromServer = true;
        throw err;
      }
      return await res.json();
    } catch (err) {
      clearTimeout(timer);
      if (MOCK_ON_FAILURE && !err.fromServer) return MOCK_BUILD(payload);   // демо только если бэкенд недоступен
      throw err;
    }
  }

  function renderResults(data, payload) {
    resultsEl.classList.remove("hidden");
    errorBox.classList.add("hidden");
    const total = data.total_price ?? data.components.reduce((s, c) => s + c.price, 0);
    const remaining = payload.budget - total;
    totalPriceEl.textContent = fmt(total);
    remainingEl.textContent = fmt(remaining);
    remainingEl.style.color = remaining < 0 ? "var(--danger)" : "";
    subtitleEl.textContent = `${data.summary || "Сборка"} · ${data.components.length} комплектующих`
      + (data.notes && data.notes.length ? " — " + data.notes.join(" ") : "");
    componentsList.innerHTML = data.components.map((c) => `
      <article class="component">
        <div class="component__img">${c.image
          ? `<img src="${esc(c.image)}" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.replaceWith(document.createTextNode('${CAT_ICON[c.category] || '📦'}'))">`
          : `<span>${CAT_ICON[c.category] || "📦"}</span>`}</div>
        <span class="component__cat">${esc(c.category)}</span>
        <span class="component__name">${esc(c.name)}</span>
        <div class="component__footer">
          <span class="component__price">${fmt(c.price)}</span>
          ${c.url ? `<a class="component__link" href="${esc(c.url)}" target="_blank" rel="noopener">DNS ↗</a>` : ""}
        </div>
      </article>`).join("");
    currentBuild = { summary: data.summary || "", total_price: total, components: data.components, budget: payload.budget };
    resultsEl.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = collectPayload();
    if (payload.budget < 15000) return showError("Бюджет слишком мал. Минимум — 15 000 ₽.");
    errorBox.classList.add("hidden");
    resultsEl.classList.add("hidden");
    setLoading(true);
    try {
      const data = await fetchBuild(payload);
      renderResults(data, payload);
    } catch (err) {
      showError("Не удалось получить сборку: " + err.message);
    } finally { setLoading(false); }
  });

  function setLoading(loading) {
    submitBtn.disabled = loading;
    submitBtn.querySelector(".btn__label").textContent = loading ? "Подбираем…" : "Подобрать сборку";
    submitBtn.querySelector(".btn__spinner").classList.toggle("hidden", !loading);
  }

  // ─── Копировать / печать ───
  $("copyBtn").addEventListener("click", async () => {
    const text = [...componentsList.querySelectorAll(".component")].map((el) => {
      return `• ${el.querySelector(".component__cat").textContent}: ${el.querySelector(".component__name").textContent} — ${el.querySelector(".component__price").textContent}`;
    }).join("\n") + `\nИтого: ${totalPriceEl.textContent}`;
    try {
      await navigator.clipboard.writeText(text);
      const btn = $("copyBtn");
      const o = btn.textContent;
      btn.textContent = "✓ Скопировано";
      setTimeout(() => (btn.textContent = o), 1500);
    } catch { showError("Не удалось скопировать."); }
  });
  $("printBtn").addEventListener("click", () => window.print());

  // ─── Demo build ───
  function MOCK_BUILD(payload) {
    const b = payload.budget, r = b / 100000;
    const p = (base) => Math.round((base * r) / 100) * 100;
    const comps = [
      { category: "Процессор", name: payload.cpu_brand === "amd" ? "AMD Ryzen 5 7600" : "Intel Core i5-13400F", price: p(18000), url: "https://www.dns-shop.ru/" },
      { category: "Материнская плата", name: "B760 / B650 (DDR5)", price: p(12000), url: "https://www.dns-shop.ru/" },
      { category: "Оперативная память", name: "16 ГБ DDR5 6000 МГц (2×8)", price: p(6500), url: "https://www.dns-shop.ru/" },
      { category: "Накопитель", name: "SSD NVMe 1 ТБ", price: p(6500), url: "https://www.dns-shop.ru/" },
    ];
    if (payload.need_gpu) comps.push({ category: "Видеокарта", name: "RTX 4060 / RX 7600", price: p(30000), url: "https://www.dns-shop.ru/" });
    comps.push(
      { category: "Блок питания", name: "650 Вт 80+ Bronze", price: p(5500), url: "https://www.dns-shop.ru/" },
      { category: "Корпус", name: "ATX Mid-Tower", price: p(4500), url: "https://www.dns-shop.ru/" },
      { category: "Охлаждение", name: "Башенный кулер 120 мм", price: p(2500), url: "https://www.dns-shop.ru/" },
    );
    if (payload.need_os) comps.push({ category: "ОС", name: "Windows 11 Home", price: p(12000), url: "https://www.dns-shop.ru/" });
    if (payload.need_peripherals) comps.push(
      { category: "Монитор", name: "24\" IPS 144 Гц", price: p(14000), url: "https://www.dns-shop.ru/" },
      { category: "Клавиатура + мышь", name: "Игровой комплект", price: p(3000), url: "https://www.dns-shop.ru/" },
    );
    return {
      summary: "Демо-сборка (бэкенд не подключён)",
      total_price: comps.reduce((s, c) => s + c.price, 0),
      components: comps,
    };
  }

  // ─── Обработка хэшей ───
  // #login → открыть модалку входа (после редиректа с кабинета)
  if (location.hash === "#login" && !A.isLoggedIn()) {
    setAuthMode("login");
    openModal("authModal");
  }
  // #build → восстановить сборку, открытую из кабинета
  if (location.hash === "#build") {
    const raw = sessionStorage.getItem("pcc_open_build");
    if (raw) {
      try {
        const b = JSON.parse(raw);
        renderResults(
          { summary: b.summary, total_price: b.total_price, components: b.components },
          { budget: b.budget || b.total_price }
        );
        sessionStorage.removeItem("pcc_open_build");
      } catch (_) {}
    }
    history.replaceState(null, "", "index.html");
  }
})();