"""
Оценка производительности и справочные данные для комплектующих.

ВАЖНО: DNS не отдаёт бенчмарки. Индексы видеокарт ниже — ПРИБЛИЗИТЕЛЬНЫЕ относительные
значения (RTX 4060 = 100), собранные по общим обзорам; погрешность порядка ±10%.
Для процессоров используется простая формула (частота × «IPC-коэффициент» сокета × число потоков^0.85).
Всё это можно и нужно подкручивать — это единственное место, где живут «знания о железе».
"""
import re

# (regex по названию, perf, TDP Вт, рекомендуемый БП Вт, производитель). Порядок важен: частные случаи выше общих.
GPU_TABLE = [
    (r"RTX\s*5090", 420, 575, 1000, "nvidia"),
    (r"RTX\s*5080", 270, 360, 850, "nvidia"),
    (r"RTX\s*5070\s*TI", 225, 300, 750, "nvidia"),
    (r"RTX\s*5070", 175, 250, 650, "nvidia"),
    (r"RTX\s*5060\s*TI", 130, 180, 650, "nvidia"),
    (r"RTX\s*5060", 112, 145, 550, "nvidia"),
    (r"RTX\s*4090", 360, 450, 850, "nvidia"),
    (r"RTX\s*4080\s*SUPER", 255, 320, 750, "nvidia"),
    (r"RTX\s*4080", 240, 320, 750, "nvidia"),
    (r"RTX\s*4070\s*TI\s*SUPER", 205, 285, 700, "nvidia"),
    (r"RTX\s*4070\s*TI", 180, 285, 700, "nvidia"),
    (r"RTX\s*4070\s*SUPER", 175, 220, 650, "nvidia"),
    (r"RTX\s*4070", 150, 200, 650, "nvidia"),
    (r"RTX\s*4060\s*TI", 118, 160, 550, "nvidia"),
    (r"RTX\s*4060", 100, 115, 550, "nvidia"),
    (r"RTX\s*3060\s*TI", 120, 200, 600, "nvidia"),
    (r"RTX\s*3060", 90, 170, 550, "nvidia"),
    (r"RTX\s*3050", 68, 130, 550, "nvidia"),
    (r"RTX\s*2060", 80, 160, 500, "nvidia"),
    (r"GTX\s*1660", 68, 125, 450, "nvidia"),
    (r"GTX\s*1650", 50, 75, 300, "nvidia"),
    (r"GT\s*1030", 15, 30, 300, "nvidia"),
    (r"RX\s*9070\s*XT", 215, 304, 750, "amd"),
    (r"RX\s*9070", 190, 220, 650, "amd"),
    (r"RX\s*9060\s*XT", 125, 160, 600, "amd"),
    (r"RX\s*7900\s*XTX", 275, 355, 800, "amd"),
    (r"RX\s*7900\s*XT", 230, 315, 750, "amd"),
    (r"RX\s*7900\s*GRE", 195, 260, 700, "amd"),
    (r"RX\s*7800\s*XT", 175, 263, 700, "amd"),
    (r"RX\s*7700\s*XT", 150, 245, 700, "amd"),
    (r"RX\s*7600\s*XT", 113, 190, 600, "amd"),
    (r"RX\s*7600", 100, 165, 550, "amd"),
    (r"RX\s*6650\s*XT", 98, 180, 500, "amd"),
    (r"RX\s*6600", 92, 132, 450, "amd"),
    (r"RX\s*6500\s*XT", 55, 107, 400, "amd"),
    (r"ARC\s*B580", 110, 190, 600, "intel"),
    (r"ARC\s*A750", 95, 225, 600, "intel"),
]

# «IPC-коэффициент» по сокету (грубо: насколько ядро на одном ГГц быстрее базового Zen3)
SOCKET_IPC = {"AM4": 1.0, "AM5": 1.25, "LGA1700": 1.15, "LGA1851": 1.25, "LGA1200": 0.95, "LGA1151": 0.8}

CHIPSET_TIER = {
    "A320": 1, "A520": 1, "A620": 1, "H610": 1, "H410": 1, "H510": 1,
    "B450": 2, "B550": 2, "B650": 2, "B660": 2, "B760": 2, "H670": 2, "B460": 2, "B560": 2, "B840": 2, "H810": 1.5,
    "B850": 2.5, "B860": 2.5,
    "X570": 3, "X670": 3, "X870": 3, "Z690": 3, "Z790": 3, "Z890": 3, "Z590": 3,
}


def _is_no_cooler_cpu(name: str) -> bool:
    return bool(re.search(r"\b\d{4,5}(K|KF|KS|X|X3D|XT)\b", name, re.I))


def enrich(part: dict) -> dict:
    """Дозаполняет specs оценками (не перетирая то, что уже есть)."""
    s = part.setdefault("specs", {})
    name = part.get("name", "")
    up = name.upper()
    cat = part["category"]

    if cat == "cpu":
        s.setdefault("ipc", SOCKET_IPC.get(s.get("socket"), 1.0) * (1.12 if "X3D" in up else 1.0))
        s.setdefault("cores", 4)
        s.setdefault("base_ghz", 3.0)
        s.setdefault("boost_ghz", round(s["base_ghz"] * 1.3, 2))
        s.setdefault("threads", s["cores"] * 2)
        s.setdefault("tdp", 65)
        if "cooler_included" not in s:
            s["cooler_included"] = ("BOX" in up) and not _is_no_cooler_cpu(name)
        if not part.get("brand"):
            part["brand"] = "amd" if "AMD" in up or "RYZEN" in up else "intel"
    elif cat == "gpu":
        for rx, perf, tdp, psu, brand in GPU_TABLE:
            if re.search(rx, up):
                s.setdefault("perf", perf)
                s.setdefault("tdp", tdp)
                s.setdefault("psu_rec", psu)
                part.setdefault("brand", brand)
                break
        vram = s.get("vram_gb", 4)
        s.setdefault("perf", 10 + 5 * vram)       # неизвестная модель: очень грубая оценка
        s.setdefault("tdp", 150)
        s.setdefault("psu_rec", 550)
        if not part.get("brand"):
            part["brand"] = "nvidia" if "GEFORCE" in up or "NVIDIA" in up else ("amd" if "RADEON" in up else "other")
    elif cat == "motherboard":
        if "tier" not in s:
            s["tier"] = CHIPSET_TIER.get((s.get("chipset") or "").upper(), 2)
        s.setdefault("m2_slots", 1)
    return part
