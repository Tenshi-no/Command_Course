(() => {
  "use strict";

  const A = window.Auth;

  // Гость → на главную с открытием модалки входа
  if (!A.requireAuth("index.html#login")) return;

  // Проверка токена (если бэк реальный)
  A.verify().then((ok) => {
    if (!ok) window.location.href = "index.html#login";
  });

  const fmt = (n) => new Intl.NumberFormat("ru-RU").format(Math.round(n)) + " ₽";
  const esc = (s = "") => String(s).replace(/[&<>"']/g, (m) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]
  ));
  const $ = (id) => document.getElementById(id);

  // ─── Render user ───
  function renderUser(user) {
    if (!user) { window.location.href = "index.html"; return; }

    window.renderAvatar($("userAvatar"), user);   // шапка
    window.renderAvatar($("ddAvatar"), user);     // выпадающее меню
    window.renderAvatar($("accountAvatar"), user); // профиль (большой)

    $("userName").textContent = user.name || user.email;
    $("ddName").textContent = user.name || "Пользователь";
    $("ddEmail").textContent = user.email || "";
    $("profileName").textContent = user.name || "—";
    $("profileEmail").textContent = user.email || "—";
    $("profileId").textContent = "ID: " + (user.id || "—");

    // не затираем поля, пока пользователь что-то в них печатает
    if (document.activeElement !== $("editName")) $("editName").value = user.name || "";
    if (document.activeElement !== $("editEmail")) $("editEmail").value = user.email || "";
    refreshBadge();
  }

  // Загрузчик аватарки — один раз, на большой аватар в профиле
  new window.AvatarUploader($("accountAvatar"));

  A.onUserChange(renderUser);

  // ─── Dropdown ───
  $("profileBtn").addEventListener("click", (e) => {
    e.stopPropagation();
    $("userDropdown").classList.toggle("hidden");
  });
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".user-menu") || e.target.closest("a.user-dropdown__item")) {
      $("userDropdown").classList.add("hidden");
    }
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") $("userDropdown").classList.add("hidden");
  });

  // ─── Logout ───
  $("logoutBtn").addEventListener("click", () => {
    A.logout(); // renderUser(null) сам сделает редирект
    window.location.href = "index.html";
  });

  // ─── Tabs (hash-роутер) ───
  const tabs = ["profile", "builds", "settings"];
  function showTab(name) {
    if (!tabs.includes(name)) name = "profile";
    document.querySelectorAll(".account-panel").forEach((p) => {
      p.classList.toggle("hidden", p.dataset.panel !== name);
    });
    document.querySelectorAll(".account-nav__item").forEach((a) => {
      a.classList.toggle("account-nav__item--active", a.dataset.tab === name);
    });
    if (name === "builds") renderBuilds();
  }
  window.addEventListener("hashchange", () => showTab(location.hash.slice(1) || "profile"));
  showTab(location.hash.slice(1) || "profile");

  // ─── Badge ───
  async function refreshBadge() {
    try {
      const n = (await A.getBuilds()).length;
      $("buildsBadge").textContent = n;
      $("buildsBadge").classList.toggle("hidden", n === 0);
      $("navBuildsCount").textContent = n;
      $("navBuildsCount").classList.toggle("hidden", n === 0);
    } catch (_) {}
  }

  // ─── Profile form ───
  $("profileForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("editName").value.trim();
    const email = $("editEmail").value.trim();
    if (!name) return status($("profileStatus"), "Укажите имя", "error");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return status($("profileStatus"), "Некорректный email", "error");
    try {
      await A.updateProfile({ name, email });
      status($("profileStatus"), "✓ Сохранено", "ok");
    } catch (err) {
      status($("profileStatus"), err.message, "error");
    }
  });

  // ─── Password form ───
  $("passwordForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData($("passwordForm"));
    try {
      await A.changePassword(fd.get("old"), fd.get("new"));
      $("passwordForm").reset();
      status($("passwordStatus"), "✓ Пароль изменён", "ok");
    } catch (err) {
      status($("passwordStatus"), err.message, "error");
    }
  });

  function status(el, msg, type) {
    el.textContent = msg;
    el.className = "form__status form__status--" + type;
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.add("hidden"), 3500);
  }

  // ─── Builds list ───
  async function renderBuilds() {
    const c = $("buildsContainer");
    c.innerHTML = '<div class="empty-state">Загрузка…</div>';
    try {
      const list = await A.getBuilds();
      refreshBadge();
      if (!list.length) {
        c.innerHTML = `
          <div class="card empty-state">
            <div class="empty-state__icon">📦</div>
            <p>У вас пока нет сохранённых сборок.</p>
            <a href="index.html" class="btn btn--primary btn--sm">Собрать ПК →</a>
          </div>`;
        return;
      }
      c.innerHTML = list.map((b) => `
        <div class="build-card">
          <div class="build-card__info">
            <p class="build-card__title">${esc(b.summary || "Сборка")}</p>
            <div class="build-card__meta">
              ${new Date(b.created_at).toLocaleDateString("ru-RU", { day: "2-digit", month: "short", year: "numeric" })}
              · ${(b.components || []).length} компл.
              ${b.budget ? " · бюджет " + fmt(b.budget) : ""}
            </div>
          </div>
          <div class="build-card__price">${fmt(b.total_price)}</div>
          <div class="build-card__actions">
            <button class="build-card__btn" data-load="${esc(b.id)}" type="button">Открыть</button>
            <button class="build-card__btn build-card__btn--danger" data-del="${esc(b.id)}" type="button">Удалить</button>
          </div>
        </div>
      `).join("");
    } catch (err) {
      c.innerHTML = `<div class="card empty-state">Ошибка: ${esc(err.message)}</div>`;
    }
  }

  $("buildsContainer").addEventListener("click", async (e) => {
    const loadBtn = e.target.closest("[data-load]");
    const delBtn = e.target.closest("[data-del]");

    if (delBtn) {
      if (!confirm("Удалить эту сборку?")) return;
      try { await A.deleteBuild(delBtn.dataset.del); renderBuilds(); }
      catch (err) { alert(err.message); }
    }
    if (loadBtn) {
      const list = await A.getBuilds();
      const b = list.find((x) => String(x.id) === loadBtn.dataset.load);
      if (!b) return;
      sessionStorage.setItem("pcc_open_build", JSON.stringify(b));
      window.location.href = "index.html#build";
    }
  });

  // ─── Delete account ───
  $("deleteAccountBtn").addEventListener("click", async () => {
    if (!confirm("Удалить аккаунт навсегда?")) return;
    if (!confirm("Все сборки будут потеряны. Продолжить?")) return;
    try { await A.deleteAccount(); window.location.href = "index.html"; }
    catch (err) { alert(err.message); }
  });
})();
