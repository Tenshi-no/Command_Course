import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent            # backend/
DB_PATH = Path(os.getenv("PCC_DB", BASE_DIR / "data" / "pcc.sqlite3"))
CORS_ORIGINS = [o.strip() for o in os.getenv("PCC_CORS", "*").split(",")]
# Если рядом с backend/ лежит index.html фронтенда — он будет отдаваться с корня сервера
FRONTEND_DIR = Path(os.getenv("PCC_FRONTEND", BASE_DIR.parent))
AUTOSEED = os.getenv("PCC_AUTOSEED", "1") == "1"             # заполнить пустой каталог демо-данными
TOKEN_TTL_DAYS = 30
