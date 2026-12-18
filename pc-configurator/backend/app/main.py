import threading
import uuid
import json
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, catalog, config, db, seed
from .recommender import Engine, InfeasibleError
from .schemas import BuildIn, BuildRequest, LoginIn, PasswordIn, ProfilePatch, RegisterIn

_engine: Engine | None = None
_stamp = None
_lock = threading.Lock()


def get_engine() -> Engine:
    """Движок пересобирается (sklearn: scaler + Ridge), только когда изменился каталог."""
    global _engine, _stamp
    st = catalog.stamp()
    with _lock:
        if _engine is None or st != _stamp:
            _engine = Engine(catalog.load_parts())
            _stamp = st
    return _engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init()
    if config.AUTOSEED and catalog.stamp()[0] == 0:
        seed.seed_db()
    yield


app = FastAPI(title="PC Configurator API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=config.CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])


# Фронтенд ждёт ошибки в виде {"error": "..."}
@app.exception_handler(HTTPException)
async def http_error(_: Request, exc: HTTPException):
    return JSONResponse({"error": str(exc.detail)}, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(_: Request, exc: RequestValidationError):
    err = exc.errors()[0] if exc.errors() else {}
    field = err.get("loc", [""])[-1]
    msgs = {"budget": "Бюджет должен быть от 15 000 до 1 000 000 ₽", "email": "Некорректный email",
            "password": "Пароль: от 6 до 128 символов", "new_password": "Новый пароль минимум 6 символов",
            "name": "Имя: от 1 до 60 символов", "avatar": "Аватар слишком большой"}
    return JSONResponse({"error": msgs.get(field, f"Некорректные данные в поле «{field}»")}, status_code=422)


# ── Система ───────────────────────────────────────────────────────────────────
@app.get("/api/health")
def health():
    n, updated = catalog.stamp()
    return {"status": "ok", "parts": n, "catalog_updated_at": updated}


@app.get("/api/catalog")
def catalog_stats():
    return catalog.stats()


# ── Подбор сборки ─────────────────────────────────────────────────────────────
@app.post("/api/build")
def build(req: BuildRequest):
    engine = get_engine()
    try:
        result = engine.recommend(req.model_dump())
    except InfeasibleError as e:
        raise HTTPException(422, f"Бюджет слишком мал для такой конфигурации: по текущему каталогу минимум около "
                                 f"{round(e.min_total):,} ₽".replace(",", " "))
    result["catalog_updated_at"] = catalog.stamp()[1]
    return result


# ── Аккаунт ───────────────────────────────────────────────────────────────────
def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@app.post("/api/auth/register")
def register(body: RegisterIn):
    email = body.email.strip().lower()
    uid = "u" + uuid.uuid4().hex[:12]
    with db.conn() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise HTTPException(409, "Пользователь с таким email уже существует")
        c.execute("INSERT INTO users(id,email,name,password_hash,created_at) VALUES(?,?,?,?,?)",
                  (uid, email, body.name.strip(), auth.hash_password(body.password), _now()))
        row = c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return {"user": auth.public_user(row), "token": auth.issue_token(uid)}


@app.post("/api/auth/login")
def login(body: LoginIn):
    with db.conn() as c:
        row = c.execute("SELECT * FROM users WHERE email=?", (body.email.strip().lower(),)).fetchone()
    if not row or not auth.verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Неверный email или пароль")
    return {"user": auth.public_user(row), "token": auth.issue_token(row["id"])}


@app.get("/api/auth/me")
def me(user=Depends(auth.current_user)):
    return {"user": auth.public_user(user)}


@app.patch("/api/auth/me")
def update_me(body: ProfilePatch, user=Depends(auth.current_user)):
    patch = body.model_dump(exclude_unset=True)
    if "email" in patch:
        patch["email"] = patch["email"].strip().lower()
    if "name" in patch:
        patch["name"] = patch["name"].strip()
    if "avatar" in patch and patch["avatar"] and not patch["avatar"].startswith("data:image/"):
        raise HTTPException(422, "Аватар должен быть изображением")
    with db.conn() as c:
        if "email" in patch and patch["email"] != user["email"]:
            if c.execute("SELECT 1 FROM users WHERE email=? AND id<>?", (patch["email"], user["id"])).fetchone():
                raise HTTPException(409, "Этот email уже занят")
        for k, v in patch.items():
            c.execute(f"UPDATE users SET {k}=? WHERE id=?", (v, user["id"]))   # k — только из белого списка полей схемы
        row = c.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
    return {"user": auth.public_user(row)}


@app.post("/api/auth/password")
def change_password(body: PasswordIn, user=Depends(auth.current_user)):
    if not auth.verify_password(body.old_password, user["password_hash"]):
        raise HTTPException(400, "Текущий пароль неверен")
    with db.conn() as c:
        c.execute("UPDATE users SET password_hash=? WHERE id=?", (auth.hash_password(body.new_password), user["id"]))
        c.execute("DELETE FROM tokens WHERE user_id=? AND token<>?", (user["id"], user["_token"]))
    return {"ok": True}


@app.delete("/api/auth/me")
def delete_me(user=Depends(auth.current_user)):
    with db.conn() as c:
        c.execute("DELETE FROM users WHERE id=?", (user["id"],))      # tokens и builds удалятся каскадом
    return {"ok": True}


# ── Сохранённые сборки ────────────────────────────────────────────────────────
@app.get("/api/builds")
def list_builds(user=Depends(auth.current_user)):
    with db.conn() as c:
        rows = c.execute("SELECT * FROM builds WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    return [{"id": r["id"], "created_at": r["created_at"], **json.loads(r["data"])} for r in rows]


@app.post("/api/builds")
def save_build(body: BuildIn, user=Depends(auth.current_user)):
    bid, now = "b" + uuid.uuid4().hex[:12], _now()
    with db.conn() as c:
        c.execute("INSERT INTO builds(id,user_id,data,created_at) VALUES(?,?,?,?)",
                  (bid, user["id"], body.model_dump_json(), now))
    return {"id": bid, "created_at": now, **body.model_dump()}


@app.delete("/api/builds/{build_id}")
def delete_build(build_id: str, user=Depends(auth.current_user)):
    with db.conn() as c:
        cur = c.execute("DELETE FROM builds WHERE id=? AND user_id=?", (build_id, user["id"]))
    if cur.rowcount == 0:
        raise HTTPException(404, "Сборка не найдена")
    return {"ok": True}


# ── Фронтенд (если лежит рядом): отдаём только нужные файлы, а не всю папку проекта ──
_fe = config.FRONTEND_DIR
if (_fe / "index.html").exists():
    @app.get("/", include_in_schema=False)
    def _index():
        return FileResponse(_fe / "index.html")

    @app.get("/index.html", include_in_schema=False)
    def _index2():
        return FileResponse(_fe / "index.html")

    @app.get("/account.html", include_in_schema=False)
    def _account():
        return FileResponse(_fe / "account.html")

    for _d in ("css", "js", "img"):
        if (_fe / _d).is_dir():
            app.mount(f"/{_d}", StaticFiles(directory=_fe / _d), name=_d)
