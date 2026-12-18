"""
Парсер каталога DNS (dns-shop.ru) на Playwright.

⚠ Что важно знать
• У DNS нет публичного API, сайт за антибот-защитой Qrator: requests/curl получают 401/403,
  headless-режим обычно блокируется. Поэтому здесь ОКОННЫЙ Chromium с постоянным профилем
  (cookies после прохождения проверки сохраняются) и режим --manual, где вы руками проходите проверку.
• Я не мог открыть dns-shop.ru из своей среды, поэтому селекторы ниже (блок SELECTORS) написаны по
  устройству карточек каталога и НЕ проверены вживую. Если ничего не находится — откройте категорию,
  DevTools → посмотрите классы карточки и поправьте SELECTORS. Запустите с --dry-run, чтобы увидеть, что
  распозналось, не трогая базу.
• Цены зависят от выбранного города; скрипт берёт тот, что выставлен в профиле браузера.
• Соблюдайте условия сайта и не долбите его: между страницами стоит пауза, страниц по умолчанию мало.
"""
from __future__ import annotations

import json
import random
import re
import time
from pathlib import Path

from .. import catalog
from ..ingest import normalize_item

CATEGORIES_FILE = Path(__file__).with_name("categories.json")
PROFILE_DIR = Path(__file__).resolve().parents[2] / "data" / "browser-profile"

SELECTORS = {
    "card": ".catalog-product",
    "name": "a.catalog-product__name",
    "price": ".product-buy__price",
    "image": "picture img, img",
}

EXTRACT_JS = """
(sel) => Array.from(document.querySelectorAll(sel.card)).map(el => {
  const a = el.querySelector(sel.name);
  const pr = el.querySelector(sel.price);
  const img = el.querySelector(sel.image);
  return {
    href: a ? a.href : null,
    title: a ? a.innerText.replace(/\\s+/g, ' ').trim() : null,
    price: pr ? pr.innerText : null,
    image: img ? (img.currentSrc || img.src || img.getAttribute('data-src')) : null,
  };
})
"""


def load_categories() -> dict[str, str]:
    data = json.loads(CATEGORIES_FILE.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def parse_price(text: str | None) -> float | None:
    if not text:
        return None
    first = re.split(r"[\n₽]", text.strip())[0]            # первая цена, если рядом старая перечёркнутая
    digits = re.sub(r"\D", "", first)
    return float(digits) if digits else None


def card_to_raw(category: str, card: dict) -> dict | None:
    if not card.get("title") or not card.get("href"):
        return None
    price = parse_price(card.get("price"))
    if not price:
        return None                                        # нет цены = нет в продаже / аналог
    m = re.search(r"/product/([0-9a-f]{16})/", card["href"])
    img = card.get("image")
    if img and img.startswith("data:"):                    # lazy-load заглушка
        img = None
    return {"id": m.group(1) if m else None, "category": category, "name": card["title"],
            "price": price, "url": card["href"], "image": img}


def _scroll(page, steps: int = 8):
    """Прокрутка, чтобы подгрузились ленивые картинки."""
    for _ in range(steps):
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(350)


def scrape(categories: list[str] | None = None, pages: int = 2, headless: bool = False, manual: bool = False,
           dry_run: bool = False, delay: tuple[float, float] = (3.0, 6.0)) -> dict[str, int]:
    from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright

    cats = load_categories()
    if categories:
        cats = {k: v for k, v in cats.items() if k in categories}
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    result: dict[str, int] = {}

    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(
            str(PROFILE_DIR), headless=headless, locale="ru-RU", viewport={"width": 1366, "height": 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        for cat, url in cats.items():
            items, seen, reached_end = [], set(), False
            for n in range(1, pages + 1):
                u = url if n == 1 else f"{url}{'&' if '?' in url else '?'}p={n}"
                page.goto(u, wait_until="domcontentloaded", timeout=60_000)
                try:
                    page.wait_for_selector(SELECTORS["card"], timeout=25_000)
                except PWTimeout:
                    if manual:
                        input(f"[{cat}] Карточек нет. Пройдите проверку в окне браузера и нажмите Enter… ")
                        try:
                            page.wait_for_selector(SELECTORS["card"], timeout=25_000)
                        except PWTimeout:
                            reached_end = n > 1
                            break
                    elif n > 1:
                        reached_end = True
                        break
                    else:
                        ctx.close()
                        raise RuntimeError(
                            "DNS не отдал каталог (вероятно, антибот Qrator или изменились селекторы). "
                            "Запустите без --headless и с --manual, пройдите проверку вручную.")
                _scroll(page)
                cards = page.evaluate(EXTRACT_JS, SELECTORS)
                new = 0
                for c in cards:
                    raw = card_to_raw(cat, c)
                    item = normalize_item(raw) if raw else None
                    if item and item["id"] not in seen:
                        seen.add(item["id"])
                        items.append(item)
                        new += 1
                print(f"[{cat}] стр. {n}: карточек {len(cards)}, новых товаров {new}")
                if new == 0:
                    reached_end = True
                    break
                time.sleep(random.uniform(*delay))
            result[cat] = len(items)
            if dry_run:
                for it in items[:5]:
                    print("   ", it["name"], it["price"], it["specs"])
                continue
            if items:
                catalog.upsert_parts(items, source="dns")
                catalog.drop_source("seed", cat)
                if reached_end:
                    catalog.mark_missing_out_of_stock("dns", cat, seen)
        ctx.close()
    return result
