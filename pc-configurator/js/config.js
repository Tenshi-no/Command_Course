// ─────────────────────────────────────────────
// Конфигурация фронтенда
// ─────────────────────────────────────────────

// URL бэкенда. Если страницу отдаёт сам бэкенд (uvicorn ... --port 5000) — можно оставить "".
const API_URL = "http://localhost:5000";

// Бэкенд недоступен → показывать демо-сборку (true) или ошибку (false).
const MOCK_ON_FAILURE = true;

// false — вход, профиль, аватар и сохранённые сборки хранятся на сервере (backend/data/pcc.sqlite3).
// true — как раньше: всё в localStorage браузера.
const MOCK_AUTH = false;

window.APP_CONFIG = { API_URL, MOCK_ON_FAILURE, MOCK_AUTH };
