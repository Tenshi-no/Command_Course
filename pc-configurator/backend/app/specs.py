"""
Разбор характеристик из названия товара DNS.

В DNS название выглядит как «Процессор AMD Ryzen 5 7600 OEM [AM5, 6 x 3.8 ГГц, L2 - 6 МБ, L3 - 32 МБ,
2 х DDR5-5200 МГц, TDP 65 Вт]» — почти все нужные характеристики уже там. Регулярки толерантны
к вариациям, но формат карточек я не мог проверить вживую: прогоните парсер на своих данных
(python -m app.cli scrape --dry-run) и поправьте то, что не распозналось.
"""
import re

_NUM = r"(\d+(?:[.,]\d+)?)"
SOCKET_RE = re.compile(r"\b(LGA\s?\d{3,4}|AM[345]|sTRX4|sTR5|TR4)\b", re.I)
CHIPSET_RE = re.compile(r"\b(A320|B450|B550|X570|A520|A620|B650E?|X670E?|B840|B850|X870E?|H610|B660|H670|B760|"
                        r"Z690|Z790|H810|B860|Z890|H410|B460|H510|B560|Z590)\b", re.I)


def _f(x: str) -> float:
    return float(x.replace(",", "."))


def _clean(t: str) -> str:
    return t.replace("\xa0", " ").replace("\u202f", " ")


def _socket(t):
    m = SOCKET_RE.search(t)
    return re.sub(r"\s", "", m.group(1)).upper() if m else None


def _ddr(t):
    return sorted({"DDR" + d for d in re.findall(r"DDR(\d)", t, re.I)})


def parse_cpu(t: str) -> dict:
    s = {"socket": _socket(t)}
    m = re.search(r"(\d+)\s*(?:\(([^)]*)\))?\s*[xх×]\s*" + _NUM + r"\s*ГГц", t)
    if m:
        s["cores"] = int(m.group(1))
        s["base_ghz"] = _f(m.group(3))
        hyb = m.group(2)
        if hyb:
            p = re.search(r"(\d+)\s*P", hyb)
            e = re.search(r"(\d+)\s*E", hyb)
            if p:
                s["threads"] = int(p.group(1)) * 2 + (int(e.group(1)) if e else 0)
    if "cores" in s and "threads" not in s:
        # в карточке потоков нет — оцениваем: AMD и маленькие Intel = 2 потока на ядро
        s["threads"] = s["cores"] * 2 if ("AMD" in t.upper() or s["cores"] <= 4) else int(s["cores"] * 1.5)
    m = re.search(r"TDP\s*" + _NUM + r"\s*Вт", t, re.I)
    if m:
        s["tdp"] = int(_f(m.group(1)))
    m = re.search(r"(?:Turbo|до|boost)\s*" + _NUM + r"\s*ГГц", t, re.I)
    if m:
        s["boost_ghz"] = _f(m.group(1))
    m = re.search(r"L3\s*-\s*" + _NUM + r"\s*МБ", t)
    if m:
        s["l3_mb"] = _f(m.group(1))
    s["ram_types"] = _ddr(t)
    up = t.upper()
    # встроенная графика: у Intel — если нет суффикса F; у AMD — серия G и все Ryzen на AM5
    if re.search(r"\b\d{4,5}K?F\b", up):
        s["igpu"] = False
    elif "INTEL" in up:
        s["igpu"] = True
    else:
        s["igpu"] = bool(re.search(r"\b\d{4}G[E]?\b", up) or s.get("socket") == "AM5")
    return s


def parse_gpu(t: str) -> dict:
    s = {}
    m = re.search(r"(\d+)\s*ГБ\s*GDDR", t) or re.search(r"\b(\d{1,2})\s*(?:ГБ|GB)\b", t) or re.search(r"\b(\d{1,2})G\b", t)
    if m:
        s["vram_gb"] = int(m.group(1))
    m = re.search(r"(\d{3})\s*мм", t)
    if m:
        s["length_mm"] = int(m.group(1))
    return s


def parse_motherboard(t: str) -> dict:
    s = {"socket": _socket(t)}
    m = CHIPSET_RE.search(t)
    if m:
        s["chipset"] = m.group(1).upper()
    ddr = _ddr(t)
    if ddr:
        s["ram_type"] = ddr[-1] if len(ddr) == 1 else ddr[-1]
    up = t.upper()
    if re.search(r"MICRO-?ATX|MATX|M-ATX", up):
        s["form_factor"] = "mATX"
    elif re.search(r"MINI-?ITX|\bITX\b", up):
        s["form_factor"] = "ITX"
    elif "E-ATX" in up:
        s["form_factor"] = "EATX"
    elif "ATX" in up:
        s["form_factor"] = "ATX"
    s["wifi"] = bool(re.search(r"WI-?FI|WIFI|\bAX\b", up))
    m = re.search(r"(\d+)\s*[xх×]\s*M\.?2", t, re.I)
    if m:
        s["m2_slots"] = int(m.group(1))
    return s


def parse_ram(t: str) -> dict:
    s = {}
    ddr = _ddr(t)
    if ddr:
        s["type"] = ddr[0]
    m = re.search(r"(\d+)\s*[xх×]\s*(\d+)\s*ГБ", t)
    if m:
        s["capacity_gb"] = int(m.group(1)) * int(m.group(2))
    else:
        m = re.search(r"(\d+)\s*ГБ", t)
        if m:
            s["capacity_gb"] = int(m.group(1))
    m = re.search(r"(\d{4,5})\s*МГц", t)
    if m:
        s["freq_mhz"] = int(m.group(1))
    s["sodimm"] = bool(re.search(r"SO-?DIMM", t, re.I))
    return s


def parse_ssd(t: str) -> dict:
    s = {}
    m = re.search(_NUM + r"\s*(ГБ|ТБ)", t)
    if m:
        v = _f(m.group(1))
        s["capacity_gb"] = int(v * 1000) if m.group(2) == "ТБ" else int(v)
    s["interface"] = "nvme" if re.search(r"NVMe|M\.?2\s*PCI|PCIe", t, re.I) else "sata"
    m = re.search(r"чтение\s*-\s*(\d+)\s*Мбайт", t, re.I)
    if m:
        s["read_mb_s"] = int(m.group(1))
    return s


def parse_psu(t: str) -> dict:
    s = {}
    m = re.search(r"\b(\d{3,4})\s*(?:W|Вт)\b", t, re.I) or re.search(r"\b[A-Za-z]{2,}\s?(\d{3,4})\b", t)
    if m:
        s["watts"] = int(m.group(1))
    m = re.search(r"80\s*PLUS\s*(White|Bronze|Silver|Gold|Platinum|Titanium)?", t, re.I)
    s["efficiency"] = (m.group(1) or "white").lower() if m else "none"
    return s


def parse_case(t: str) -> dict:
    s = {}
    up = t.upper()
    forms = []
    if re.search(r"\bATX\b", re.sub(r"MICRO-?ATX|MATX", "", up)):
        forms.append("ATX")
    if re.search(r"MICRO-?ATX|MATX|M-ATX", up):
        forms.append("mATX")
    if re.search(r"MINI-?ITX|\bITX\b", up):
        forms.append("ITX")
    if "ATX" in forms:
        forms = sorted(set(forms) | {"mATX", "ITX"})
    s["forms"] = forms or ["ATX", "mATX", "ITX"]
    s["glass"] = bool(re.search(r"стекл|TEMPERED|\bTG\b", t, re.I))
    m = re.search(r"(\d)\s*[xх×]?\s*(?:вентилятор|FAN)", t, re.I)
    s["fans"] = int(m.group(1)) if m else 0
    m = re.search(r"видеокарт\w*[^\d]{0,20}(\d{3})\s*мм", t, re.I)
    if m:
        s["max_gpu_mm"] = int(m.group(1))
    return s


def parse_cooler(t: str) -> dict:
    s = {"sockets": sorted({re.sub(r"\s", "", x).upper() for x in re.findall(r"LGA\s?\d{3,4}|AM[345]", t, re.I)})}
    m = re.search(r"(?:TDP|рассеив\w*)[^\d]{0,15}(\d{2,3})\s*Вт", t, re.I) or re.search(r"(\d{2,3})\s*Вт", t)
    if m:
        s["tdp"] = int(m.group(1))
    s["aio"] = bool(re.search(r"СЖО|жидкостн|водян|AIO", t, re.I))
    return s


def parse_monitor(t: str) -> dict:
    s = {}
    m = re.search(r"(\d{2}(?:[.,]\d)?)\s*(?:\"|”|дюйм)", t)
    if m:
        s["diag"] = _f(m.group(1))
    m = re.search(r"(\d{3,4})\s*[xх×]\s*(\d{3,4})", t)
    if m:
        s["width"], s["height"] = int(m.group(1)), int(m.group(2))
    m = re.search(r"(\d{2,3})\s*Гц", t)
    if m:
        s["hz"] = int(m.group(1))
    return s


PARSERS = {
    "cpu": parse_cpu, "gpu": parse_gpu, "motherboard": parse_motherboard, "ram": parse_ram,
    "ssd": parse_ssd, "psu": parse_psu, "case": parse_case, "cooler": parse_cooler, "monitor": parse_monitor,
}


def parse_specs(category: str, title: str, description: str = "") -> dict:
    fn = PARSERS.get(category)
    return fn(_clean(f"{title} {description}")) if fn else {}


def guess_brand(title: str) -> str | None:
    up = title.upper()
    for key, brand in (("NVIDIA", "nvidia"), ("GEFORCE", "nvidia"), ("RADEON", "amd"), ("AMD", "amd"), ("INTEL", "intel")):
        if key in up:
            return brand
    return None
