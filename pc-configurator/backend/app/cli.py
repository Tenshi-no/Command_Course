"""
python -m app.cli seed                       # демо-каталог
python -m app.cli import parts.json          # свой JSON: [{category,name,price,url,image,description?}, ...]
python -m app.cli scrape [--category cpu gpu] [--pages 3] [--manual] [--headless] [--dry-run]
python -m app.cli stats
"""
import argparse
import json
import sys

from . import catalog, db, seed
from .ingest import normalize_item


def main(argv=None):
    ap = argparse.ArgumentParser(prog="app.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    sub.add_parser("stats")
    imp = sub.add_parser("import")
    imp.add_argument("file")
    sc = sub.add_parser("scrape")
    sc.add_argument("--category", nargs="*")
    sc.add_argument("--pages", type=int, default=2)
    sc.add_argument("--manual", action="store_true", help="дать пройти антибот-проверку вручную")
    sc.add_argument("--headless", action="store_true", help="без окна (DNS обычно блокирует)")
    sc.add_argument("--dry-run", action="store_true", help="только показать, что распозналось")
    a = ap.parse_args(argv)

    db.init()
    if a.cmd == "seed":
        print("Загружено демо-позиций:", seed.seed_db())
    elif a.cmd == "stats":
        print(json.dumps(catalog.stats(), ensure_ascii=False, indent=2))
    elif a.cmd == "import":
        raw = json.load(open(a.file, encoding="utf-8"))
        items = [i for i in (normalize_item(r) for r in raw) if i]
        n = catalog.upsert_parts(items, source="import")
        for cat in {i["category"] for i in items}:
            catalog.drop_source("seed", cat)
        print(f"Импортировано {n} из {len(raw)}")
    elif a.cmd == "scrape":
        from .scraper.dns import scrape
        try:
            print(scrape(a.category, a.pages, a.headless, a.manual, a.dry_run))
        except RuntimeError as e:
            print("Ошибка:", e, file=sys.stderr)
            sys.exit(1)


if __name__ == "__main__":
    main()
