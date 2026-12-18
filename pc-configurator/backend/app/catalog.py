"""Каталог комплектующих в SQLite: запись (парсер/импорт/seed) и чтение (рекомендатор)."""
import json
from datetime import datetime, timezone

from .benchmarks import enrich
from .db import conn

CATEGORIES = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler", "os", "monitor", "peripherals"]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def upsert_parts(items: list[dict], source: str = "manual") -> int:
    """items: {id, category, name, price, url?, image?, brand?, specs?, in_stock?}"""
    n = 0
    now = _now()
    with conn() as c:
        for it in items:
            if it.get("category") not in CATEGORIES or not it.get("price") or it["price"] <= 0:
                continue
            c.execute(
                """INSERT INTO parts(id,category,name,brand,price,url,image,specs,in_stock,source,updated_at)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET category=excluded.category, name=excluded.name,
                     brand=excluded.brand, price=excluded.price, url=excluded.url,
                     image=COALESCE(excluded.image, parts.image), specs=excluded.specs,
                     in_stock=excluded.in_stock, source=excluded.source, updated_at=excluded.updated_at""",
                (str(it["id"]), it["category"], it["name"], it.get("brand"), float(it["price"]),
                 it.get("url"), it.get("image"), json.dumps(it.get("specs", {}), ensure_ascii=False),
                 1 if it.get("in_stock", True) else 0, source, now),
            )
            n += 1
    return n


def mark_missing_out_of_stock(source: str, category: str, seen_ids: set[str]):
    """После полного прохода по категории: то, чего не нашли, считаем отсутствующим."""
    with conn() as c:
        rows = c.execute("SELECT id FROM parts WHERE source=? AND category=?", (source, category)).fetchall()
        for r in rows:
            if r["id"] not in seen_ids:
                c.execute("UPDATE parts SET in_stock=0 WHERE id=?", (r["id"],))


def load_parts() -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT * FROM parts WHERE in_stock=1 AND price>0").fetchall()
    parts = []
    for r in rows:
        p = dict(r)
        p["specs"] = json.loads(p["specs"] or "{}")
        parts.append(enrich(p))
    return parts


def stamp() -> tuple[int, str]:
    with conn() as c:
        r = c.execute("SELECT COUNT(*) n, COALESCE(MAX(updated_at),'') u FROM parts WHERE in_stock=1").fetchone()
    return r["n"], r["u"]


def stats() -> dict:
    with conn() as c:
        rows = c.execute(
            "SELECT category, COUNT(*) n, MIN(price) lo, MAX(price) hi, MAX(source) src FROM parts "
            "WHERE in_stock=1 GROUP BY category").fetchall()
    return {r["category"]: {"count": r["n"], "min_price": r["lo"], "max_price": r["hi"], "source": r["src"]} for r in rows}


def drop_source(source: str, category: str) -> int:
    """Удалить демо-данные категории, когда пришли настоящие."""
    with conn() as c:
        return c.execute("DELETE FROM parts WHERE source=? AND category=?", (source, category)).rowcount
