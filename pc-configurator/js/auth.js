/**
 * Общий модуль для главной и кабинета.
 * Все запросы к API + fallback на localStorage (MOCK_AUTH).
 */
window.Auth = (() => {
  const { API_URL, MOCK_AUTH } = window.APP_CONFIG;
  const api = (p) => `${API_URL}${p}`;
  const K_USER = "pcc_user";
  const K_TOKEN = "pcc_token";
  const K_BUILDS = "pcc_builds";
  const K_PASS = "pcc_demo_passwords";
  const K_USERS = "pcc_demo_users"; // email -> профиль (имя, аватар, id), чтобы данные не терялись после выхода

  let user = null;
  let token = null;
  const listeners = [];

  function emit() {
    listeners.forEach((cb) => { try { cb(user); } catch (_) {} });
  }
  function load() {
    try {
      const u = localStorage.getItem(K_USER);
      const t = localStorage.getItem(K_TOKEN);
      user = u ? JSON.parse(u) : null;
      token = t || null;
    } catch (_) { user = null; token = null; }
  }
  function persist() {
    try {
      if (user) {
        localStorage.setItem(K_USER, JSON.stringify(user));
        localStorage.setItem(K_TOKEN, token || "demo");
      } else {
        localStorage.removeItem(K_USER);
        localStorage.removeItem(K_TOKEN);
      }
    } catch (e) {
      console.warn("localStorage недоступен или переполнен:", e);
    }
    emit();
  }
  load();

  // ─── Demo-хранилище паролей ───
  const demoPass = () => { try { return JSON.parse(localStorage.getItem(K_PASS) || "{}"); } catch { return {}; } };
  const setDemoPass = (email, pass) => {
    const p = demoPass(); p[email] = pass;
    localStorage.setItem(K_PASS, JSON.stringify(p));
  };
  const demoUsers = () => { try { return JSON.parse(localStorage.getItem(K_USERS) || "{}"); } catch { return {}; } };
  const saveDemoUsers = (u) => localStorage.setItem(K_USERS, JSON.stringify(u));
  const demoId = (email) => "demo-" + btoa(unescape(encodeURIComponent(email))).slice(0, 8);

  // ─── Auth ───
  async function login(email, password) {
    if (!email || !password) throw new Error("Заполните все поля");
    if (MOCK_AUTH) {
      const stored = demoPass()[email];
      if (stored && stored !== password) throw new Error("Неверный пароль");
      const users = demoUsers();
      user = users[email] || { id: demoId(email), email, name: email.split("@")[0] };
      users[email] = user;
      saveDemoUsers(users);
      token = "demo-" + Date.now();
      setDemoPass(email, password);
      persist();
      return { user, token };
    }
    const res = await fetch(api("/api/auth/login"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.error || "Ошибка входа");
    }
    const data = await res.json();
    user = data.user; token = data.token; persist();
    return data;
  }

  async function register(email, password, name) {
    if (!email || !password || !name) throw new Error("Заполните все поля");
    if (password.length < 6) throw new Error("Пароль минимум 6 символов");
    if (MOCK_AUTH) {
      setDemoPass(email, password);
      user = { id: demoId(email), email, name };
      const users = demoUsers(); users[email] = user; saveDemoUsers(users);
      token = "demo-" + Date.now();
      persist();
      return { user, token };
    }
    const res = await fetch(api("/api/auth/register"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password, name }),
    });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.error || "Ошибка регистрации");
    }
    const data = await res.json();
    user = data.user; token = data.token; persist();
    return data;
  }

  function logout() { user = null; token = null; persist(); }

  async function updateProfile(patch) {
    if (MOCK_AUTH) {
      const oldEmail = user.email;
      const users = demoUsers();
      if (patch.email && patch.email !== oldEmail && users[patch.email]) {
        throw new Error("Этот email уже занят");
      }
      user = { ...user, ...patch };
      // email изменился — переносим запись и пароль на новый ключ (id не меняем, сборки остаются)
      if (user.email !== oldEmail) {
        delete users[oldEmail];
        const pass = demoPass();
        if (pass[oldEmail] !== undefined) { pass[user.email] = pass[oldEmail]; delete pass[oldEmail]; localStorage.setItem(K_PASS, JSON.stringify(pass)); }
      }
      users[user.email] = user;
      saveDemoUsers(users);
      persist();
      return user;
    }
    const res = await fetch(api("/api/auth/me"), {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(patch),
    });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.error || "Ошибка обновления");
    }
    const d = await res.json();
    user = d.user; persist();
    return user;
  }

  async function changePassword(oldPassword, newPassword) {
    if (!oldPassword || !newPassword) throw new Error("Заполните оба поля");
    if (newPassword.length < 6) throw new Error("Новый пароль минимум 6 символов");
    if (MOCK_AUTH) {
      if (demoPass()[user.email] !== oldPassword) throw new Error("Текущий пароль неверен");
      setDemoPass(user.email, newPassword);
      return true;
    }
    const res = await fetch(api("/api/auth/password"), {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ old_password: oldPassword, new_password: newPassword }),
    });
    if (!res.ok) {
      const e = await res.json().catch(() => ({}));
      throw new Error(e.error || "Ошибка смены пароля");
    }
    return true;
  }

  async function deleteAccount() {
    if (MOCK_AUTH) {
      localStorage.removeItem(`${K_BUILDS}:${user.id}`);
      const pass = demoPass(); delete pass[user.email]; localStorage.setItem(K_PASS, JSON.stringify(pass));
      const users = demoUsers(); delete users[user.email]; saveDemoUsers(users);
      logout();
      return true;
    }
    const res = await fetch(api("/api/auth/me"), { method: "DELETE", headers: authHeaders() });
    if (!res.ok) throw new Error("Не удалось удалить аккаунт");
    logout();
    return true;
  }

  async function verify() {
    if (!user) return false;
    if (MOCK_AUTH) return true;
    try {
      const res = await fetch(api("/api/auth/me"), { headers: authHeaders() });
      if (res.ok) {
        const d = await res.json();
        if (d.user) { user = d.user; persist(); }
        return true;
      }
      if (res.status === 401) logout();
    } catch (_) {}
    return !!user;
  }

  function authHeaders() { return token ? { Authorization: `Bearer ${token}` } : {}; }
  function requireAuth(redirect = "index.html#login") {
    if (!user) { window.location.href = redirect; return false; }
    return true;
  }
  function onUserChange(cb) { listeners.push(cb); cb(user); }

  // ─── Builds ───
  const buildsKey = () => user ? `${K_BUILDS}:${user.id}` : K_BUILDS;

  async function getBuilds() {
    if (!user) return [];
    if (MOCK_AUTH) {
      try { return JSON.parse(localStorage.getItem(buildsKey()) || "[]"); } catch { return []; }
    }
    const res = await fetch(api("/api/builds"), { headers: authHeaders() });
    if (!res.ok) throw new Error("Не удалось загрузить сборки");
    return await res.json();
  }

  async function saveBuild(build) {
    if (!user) throw new Error("Требуется вход");
    if (MOCK_AUTH) {
      const list = await getBuilds();
      const item = { id: "b" + Date.now(), created_at: new Date().toISOString(), ...build };
      list.unshift(item);
      localStorage.setItem(buildsKey(), JSON.stringify(list));
      return item;
    }
    const res = await fetch(api("/api/builds"), {
      method: "POST",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify(build),
    });
    if (!res.ok) throw new Error("Не удалось сохранить сборку");
    return await res.json();
  }

  async function deleteBuild(id) {
    if (!user) throw new Error("Требуется вход");
    if (MOCK_AUTH) {
      const list = (await getBuilds()).filter((b) => b.id !== id);
      localStorage.setItem(buildsKey(), JSON.stringify(list));
      return;
    }
    const res = await fetch(api(`/api/builds/${id}`), { method: "DELETE", headers: authHeaders() });
    if (!res.ok) throw new Error("Не удалось удалить");
  }

  return {
    getUser: () => user,
    getToken: () => token,
    isLoggedIn: () => !!user,
    login, register, logout,
    updateProfile, changePassword, deleteAccount, verify,
    authHeaders, requireAuth, onUserChange,
    getBuilds, saveBuild, deleteBuild,
  };
})();