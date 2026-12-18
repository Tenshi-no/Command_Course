"""Приведение «сырых» товаров (из парсера или JSON-файла) к записям каталога."""
import hashlib
import re

from .specs import guess_brand, parse_specs

PREFIXES = ("Процессор", "Видеокарта", "Материнская плата", "Оперативная память", "Блок питания", "Корпус",
            "Кулер для процессора", "Кулер", "Система охлаждения", "Монитор")


def clean_name(title: str) -> str:
    t = re.sub(r"\s*\[[^\]]*,[^\]]*\]\s*$", "", title.strip())      # хвост «[AM5, 6 x 3.8 ГГц, ...]»
    for p in PREFIXES:
        if t.startswith(p + " "):
            t = t[len(p) + 1:]
            break
    return t.strip()


def normalize_item(raw: dict) -> dict | None:
    """raw: {category, name, price, url?, image?, description?, id?, specs?}"""
    try:
        cat, title, price = raw["category"], raw["name"], float(raw["price"])
    except (KeyError, TypeError, ValueError):
        return None
    if price <= 0:
        return None
    specs = parse_specs(cat, title, raw.get("description", ""))
    specs.update(raw.get("specs") or {})
    if cat == "ram" and specs.get("sodimm"):
        return None                                               # ноутбучная память не подходит
    pid = str(raw.get("id") or hashlib.sha1((raw.get("url") or title).encode()).hexdigest()[:16])
    return {"id": pid, "category": cat, "name": clean_name(title), "price": price, "url": raw.get("url"),
            "image": raw.get("image"), "brand": raw.get("brand") or guess_brand(title), "specs": specs}
