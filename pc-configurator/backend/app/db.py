import sqlite3
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
  id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
  password_hash TEXT NOT NULL, avatar TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tokens(
  token TEXT PRIMARY KEY, created_at TEXT NOT NULL,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS builds(
  id TEXT PRIMARY KEY, data TEXT NOT NULL, created_at TEXT NOT NULL,
  user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS parts(
  id TEXT PRIMARY KEY, category TEXT NOT NULL, name TEXT NOT NULL, brand TEXT,
  price REAL NOT NULL, url TEXT, image TEXT, specs TEXT NOT NULL DEFAULT '{}',
  in_stock INTEGER NOT NULL DEFAULT 1, source TEXT NOT NULL DEFAULT 'manual',
  updated_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_parts_cat ON parts(category);
CREATE INDEX IF NOT EXISTS idx_builds_user ON builds(user_id);
"""


@contextmanager
def conn():
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DB_PATH, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def init():
    with conn() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
