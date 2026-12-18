import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Header, HTTPException

from . import config
from .db import conn


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def public_user(row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["name"], "avatar": row["avatar"]}


def issue_token(user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    with conn() as c:
        c.execute("INSERT INTO tokens(token,user_id,created_at) VALUES(?,?,?)",
                  (token, user_id, datetime.now(timezone.utc).isoformat()))
    return token


def current_user(authorization: str | None = Header(None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Требуется вход")
    token = authorization[7:].strip()
    with conn() as c:
        row = c.execute("SELECT u.*, t.created_at AS t_created FROM tokens t JOIN users u ON u.id=t.user_id "
                        "WHERE t.token=?", (token,)).fetchone()
        if not row:
            raise HTTPException(401, "Сессия недействительна, войдите заново")
        age = datetime.now(timezone.utc) - datetime.fromisoformat(row["t_created"])
        if age > timedelta(days=config.TOKEN_TTL_DAYS):
            c.execute("DELETE FROM tokens WHERE token=?", (token,))
            raise HTTPException(401, "Сессия истекла, войдите заново")
    d = dict(row)
    d["_token"] = token
    return d
