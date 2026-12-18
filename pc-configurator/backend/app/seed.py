"""
Демо-каталог. Названия — реальные модели, но ЦЕНЫ ПРИБЛИЗИТЕЛЬНЫЕ и не из DNS: это заглушка,
чтобы алгоритм работал «из коробки». Настоящие данные: `python -m app.cli scrape` или
`python -m app.cli import file.json`.
"""
import re
from urllib.parse import quote

ALL_SOCKETS = ["AM4", "AM5", "LGA1700", "LGA1200", "LGA1851"]
_PREFIX = {"cpu": "Процессор", "motherboard": "Материнская плата", "ram": "Оперативная память",
           "gpu": "Видеокарта", "ssd": "SSD", "psu": "Блок питания", "case": "Корпус",
           "cooler": "Кулер", "os": "ОС", "monitor": "Монитор", "peripherals": "Клавиатура + мышь"}


def _p(cat, name, price, **specs):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    brand = specs.pop("brand", None)
    return {"id": f"seed-{cat}-{slug}", "category": cat, "name": name, "price": price, "brand": brand,
            "url": "https://www.dns-shop.ru/search/?q=" + quote(name), "image": None, "specs": specs}


def build_parts() -> list[dict]:
    P = []
    # ── Процессоры: (имя, цена, сокет, ядра, потоки, base, boost, tdp, DDR, igpu, кулер в комплекте)
    for n, pr, sk, c, t, b, bo, tdp, ddr, ig, cool in [
        ("Intel Core i3-12100F", 7500, "LGA1700", 4, 8, 3.3, 4.3, 58, ["DDR4", "DDR5"], False, True),
        ("Intel Core i3-14100", 13500, "LGA1700", 4, 8, 3.5, 4.7, 60, ["DDR4", "DDR5"], True, True),
        ("Intel Core i5-12400F", 11500, "LGA1700", 6, 12, 2.5, 4.4, 65, ["DDR4", "DDR5"], False, True),
        ("Intel Core i5-13400F", 17000, "LGA1700", 10, 16, 2.5, 4.6, 65, ["DDR4", "DDR5"], False, True),
        ("Intel Core i5-14600KF", 28500, "LGA1700", 14, 20, 3.5, 5.3, 125, ["DDR4", "DDR5"], False, False),
        ("Intel Core i7-14700KF", 39500, "LGA1700", 20, 28, 3.4, 5.6, 125, ["DDR4", "DDR5"], False, False),
        ("Intel Core i9-14900K", 56000, "LGA1700", 24, 32, 3.2, 6.0, 125, ["DDR4", "DDR5"], True, False),
        ("AMD Ryzen 5 5500", 8000, "AM4", 6, 12, 3.6, 4.2, 65, ["DDR4"], False, True),
        ("AMD Ryzen 5 5600", 10500, "AM4", 6, 12, 3.5, 4.4, 65, ["DDR4"], False, True),
        ("AMD Ryzen 5 5700G", 12500, "AM4", 6, 12, 3.8, 4.6, 65, ["DDR4"], True, True),
        ("AMD Ryzen 7 5700X", 15500, "AM4", 8, 16, 3.4, 4.6, 65, ["DDR4"], False, False),
        ("AMD Ryzen 7 5800X3D", 27000, "AM4", 8, 16, 3.4, 4.5, 105, ["DDR4"], False, False),
        ("AMD Ryzen 5 7500F", 15000, "AM5", 6, 12, 3.7, 5.0, 65, ["DDR5"], False, False),
        ("AMD Ryzen 5 7600", 19500, "AM5", 6, 12, 3.8, 5.1, 65, ["DDR5"], True, True),
        ("AMD Ryzen 5 9600X", 24500, "AM5", 6, 12, 3.9, 5.4, 65, ["DDR5"], True, False),
        ("AMD Ryzen 7 7700", 26500, "AM5", 8, 16, 3.8, 5.3, 65, ["DDR5"], True, True),
        ("AMD Ryzen 7 9700X", 34500, "AM5", 8, 16, 3.8, 5.5, 65, ["DDR5"], True, False),
        ("AMD Ryzen 7 7800X3D", 41500, "AM5", 8, 16, 4.2, 5.0, 120, ["DDR5"], True, False),
        ("AMD Ryzen 9 7900", 36500, "AM5", 12, 24, 3.7, 5.4, 65, ["DDR5"], True, True),
        ("AMD Ryzen 9 7950X", 52000, "AM5", 16, 32, 4.5, 5.7, 170, ["DDR5"], True, False),
    ]:
        P.append(_p("cpu", n, pr, socket=sk, cores=c, threads=t, base_ghz=b, boost_ghz=bo, tdp=tdp,
                    ram_types=ddr, igpu=ig, cooler_included=cool, brand="amd" if "AMD" in n else "intel"))
    # ── Материнские платы: (имя, цена, сокет, чипсет, форм-фактор, DDR, wifi, M.2)
    for n, pr, sk, ch, ff, dd, wf, m2 in [
        ("ASRock A520M-HDV", 5200, "AM4", "A520", "mATX", "DDR4", False, 1),
        ("GIGABYTE B450M DS3H V2", 6000, "AM4", "B450", "mATX", "DDR4", False, 1),
        ("GIGABYTE B550M DS3H", 8800, "AM4", "B550", "mATX", "DDR4", False, 2),
        ("GIGABYTE B550 AORUS ELITE AX V2", 14500, "AM4", "B550", "ATX", "DDR4", True, 2),
        ("MSI MAG X570S TOMAHAWK MAX WIFI", 24500, "AM4", "X570", "ATX", "DDR4", True, 3),
        ("ASRock A620M-HDV/M.2", 7300, "AM5", "A620", "mATX", "DDR5", False, 1),
        ("GIGABYTE B650M K", 10800, "AM5", "B650", "mATX", "DDR5", False, 2),
        ("MSI PRO B650M-A WIFI", 14800, "AM5", "B650", "mATX", "DDR5", True, 2),
        ("ASUS TUF GAMING B650-PLUS WIFI", 19800, "AM5", "B650", "ATX", "DDR5", True, 3),
        ("GIGABYTE B650 AORUS ELITE AX", 21800, "AM5", "B650", "ATX", "DDR5", True, 3),
        ("ASUS PRIME B850M-A WIFI", 17500, "AM5", "B850", "mATX", "DDR5", True, 2),
        ("MSI MAG X870 TOMAHAWK WIFI", 32500, "AM5", "X870", "ATX", "DDR5", True, 3),
        ("ASUS ROG STRIX X670E-E GAMING WIFI", 43000, "AM5", "X670", "ATX", "DDR5", True, 4),
        ("ASUS PRIME H610M-K D4", 6600, "LGA1700", "H610", "mATX", "DDR4", False, 1),
        ("GIGABYTE B660M DS3H DDR4", 9300, "LGA1700", "B660", "mATX", "DDR4", False, 2),
        ("MSI PRO B760M-E DDR4", 9800, "LGA1700", "B760", "mATX", "DDR4", False, 2),
        ("ASUS PRIME B760M-A WIFI D4", 14500, "LGA1700", "B760", "mATX", "DDR4", True, 2),
        ("ASUS TUF GAMING B760-PLUS WIFI D4", 17500, "LGA1700", "B760", "ATX", "DDR4", True, 3),
        ("MSI PRO B760M-P DDR5", 11800, "LGA1700", "B760", "mATX", "DDR5", False, 2),
        ("MSI MAG B760M MORTAR WIFI II", 17800, "LGA1700", "B760", "mATX", "DDR5", True, 3),
        ("ASUS PRIME Z790-P WIFI", 24500, "LGA1700", "Z790", "ATX", "DDR5", True, 3),
        ("MSI MAG Z790 TOMAHAWK WIFI", 31500, "LGA1700", "Z790", "ATX", "DDR5", True, 4),
        ("ASUS ROG STRIX Z790-E GAMING WIFI", 49000, "LGA1700", "Z790", "ATX", "DDR5", True, 4),
    ]:
        P.append(_p("motherboard", n, pr, socket=sk, chipset=ch, form_factor=ff, ram_type=dd, wifi=wf, m2_slots=m2))
    # ── ОЗУ: (имя, цена, тип, объём, частота)
    for n, pr, ty, cap, fr in [
        ("Crucial 8 ГБ DDR4 3200 МГц", 2300, "DDR4", 8, 3200),
        ("Kingston FURY Beast 16 ГБ DDR4 3200 МГц (2x8)", 3900, "DDR4", 16, 3200),
        ("Kingston FURY Beast 32 ГБ DDR4 3200 МГц (2x16)", 7600, "DDR4", 32, 3200),
        ("G.Skill Ripjaws V 32 ГБ DDR4 3600 МГц (2x16)", 8800, "DDR4", 32, 3600),
        ("Kingston FURY Beast 16 ГБ DDR5 5600 МГц (2x8)", 5900, "DDR5", 16, 5600),
        ("Crucial Pro 32 ГБ DDR5 5600 МГц (2x16)", 9900, "DDR5", 32, 5600),
        ("Kingston FURY Beast 32 ГБ DDR5 6000 МГц (2x16)", 10600, "DDR5", 32, 6000),
        ("G.Skill Trident Z5 RGB 32 ГБ DDR5 6000 МГц (2x16)", 12700, "DDR5", 32, 6000),
        ("Kingston FURY Renegade 32 ГБ DDR5 6400 МГц (2x16)", 12200, "DDR5", 32, 6400),
        ("Corsair Vengeance 64 ГБ DDR5 6000 МГц (2x32)", 20500, "DDR5", 64, 6000),
        ("Corsair Dominator Titanium 64 ГБ DDR5 6400 МГц (2x32)", 29500, "DDR5", 64, 6400),
    ]:
        P.append(_p("ram", n, pr, type=ty, capacity_gb=cap, freq_mhz=fr))
    # ── Видеокарты: (имя, цена, VRAM)
    for n, pr, v in [
        ("GIGABYTE Radeon RX 6500 XT 4 ГБ", 12500, 4),
        ("Palit GeForce RTX 3050 6 ГБ", 17500, 6),
        ("GIGABYTE Radeon RX 7600 GAMING OC 8 ГБ", 27500, 8),
        ("MSI GeForce RTX 4060 VENTUS 2X BLACK 8 ГБ", 30500, 8),
        ("Palit GeForce RTX 5060 8 ГБ", 33500, 8),
        ("MSI GeForce RTX 4060 Ti 8 ГБ", 41000, 8),
        ("GIGABYTE Radeon RX 7600 XT 16 ГБ", 34000, 16),
        ("Sapphire Radeon RX 9060 XT 16 ГБ", 42500, 16),
        ("GIGABYTE GeForce RTX 5060 Ti 16 ГБ", 50500, 16),
        ("Sapphire Radeon RX 7700 XT 12 ГБ", 44500, 12),
        ("ASUS Radeon RX 7800 XT 16 ГБ", 56500, 16),
        ("MSI GeForce RTX 4070 SUPER 12 ГБ", 68500, 12),
        ("GIGABYTE GeForce RTX 5070 12 ГБ", 65500, 12),
        ("Sapphire Radeon RX 9070 XT 16 ГБ", 78500, 16),
        ("MSI GeForce RTX 5070 Ti 16 ГБ", 98500, 16),
        ("ASUS Radeon RX 7900 XTX 24 ГБ", 101000, 24),
        ("MSI GeForce RTX 5080 16 ГБ", 135000, 16),
        ("MSI GeForce RTX 4090 24 ГБ", 230000, 24),
        ("ASUS ROG STRIX GeForce RTX 5090 32 ГБ", 320000, 32),
    ]:
        P.append(_p("gpu", n, pr, vram_gb=v, length_mm=300 if pr < 60000 else 330))
    # ── SSD: (имя, цена, объём ГБ, интерфейс, чтение МБ/с)
    for n, pr, cap, itf, rd in [
        ("Crucial BX500 500 ГБ SATA", 3300, 500, "sata", 540),
        ("Samsung 870 EVO 1 ТБ SATA", 8000, 1000, "sata", 560),
        ("Kingston NV2 500 ГБ M.2 NVMe", 3500, 500, "nvme", 3500),
        ("Kingston NV2 1 ТБ M.2 NVMe", 5800, 1000, "nvme", 3500),
        ("Kingston NV2 2 ТБ M.2 NVMe", 10500, 2000, "nvme", 3500),
        ("WD Blue SN580 1 ТБ M.2 NVMe", 7200, 1000, "nvme", 4150),
        ("Samsung 990 EVO 1 ТБ M.2 NVMe", 9000, 1000, "nvme", 5000),
        ("WD Black SN850X 2 ТБ M.2 NVMe", 17000, 2000, "nvme", 7300),
        ("Samsung 990 PRO 2 ТБ M.2 NVMe", 18500, 2000, "nvme", 7450),
        ("Samsung 990 PRO 4 ТБ M.2 NVMe", 39000, 4000, "nvme", 7450),
        ("Crucial T705 2 ТБ M.2 NVMe (PCIe 5.0)", 33000, 2000, "nvme", 14500),
    ]:
        P.append(_p("ssd", n, pr, capacity_gb=cap, interface=itf, read_mb_s=rd))
    # ── БП: (имя, цена, Вт, сертификат)
    for n, pr, w, ef in [
        ("DEEPCOOL PF450 450W", 3300, 450, "white"), ("DEEPCOOL PK500D 500W", 3900, 500, "bronze"),
        ("DEEPCOOL PK550D 550W", 4400, 550, "bronze"), ("DEEPCOOL PK650D 650W", 5400, 650, "bronze"),
        ("Cooler Master MWE Bronze 750 V2", 7600, 750, "bronze"),
        ("Thermaltake Toughpower GF 650W", 8300, 650, "gold"), ("Corsair RM750e 750W", 11500, 750, "gold"),
        ("MSI MAG A850GL PCIE5 850W", 12800, 850, "gold"), ("Corsair RM1000e 1000W", 17500, 1000, "gold"),
        ("be quiet! Straight Power 12 1200W", 28000, 1200, "platinum"),
    ]:
        P.append(_p("psu", n, pr, watts=w, efficiency=ef))
    # ── Корпуса: (имя, цена, форм-факторы, макс. длина видеокарты, вентиляторы, стекло)
    for n, pr, forms, gl, fans, glass in [
        ("DEEPCOOL MATREXX 30", 2800, ["mATX", "ITX"], 300, 1, False),
        ("DEEPCOOL MATREXX 40 3FS", 3700, ["mATX", "ITX"], 330, 3, True),
        ("DEEPCOOL CC560", 4800, ["ATX", "mATX", "ITX"], 370, 4, True),
        ("Montech AIR 903 MAX", 6200, ["ATX", "mATX", "ITX"], 400, 4, True),
        ("Cooler Master MasterBox MB520 ARGB", 5900, ["ATX", "mATX", "ITX"], 410, 3, True),
        ("NZXT H5 Flow", 9500, ["ATX", "mATX", "ITX"], 365, 2, True),
        ("Lian Li LANCOOL 216", 10500, ["ATX", "mATX", "ITX"], 392, 3, True),
        ("Fractal Design North", 14500, ["ATX", "mATX", "ITX"], 355, 2, True),
        ("Cooler Master NR200P", 11000, ["ITX"], 330, 2, True),
    ]:
        P.append(_p("case", n, pr, forms=forms, max_gpu_mm=gl, fans=fans, glass=glass))
    # ── Кулеры: (имя, цена, TDP, СЖО)
    for n, pr, tdp, aio in [
        ("DEEPCOOL AG200", 900, 100, False), ("ID-COOLING SE-214-XT", 1900, 180, False),
        ("DEEPCOOL AK400", 2600, 220, False), ("Thermalright Peerless Assassin 120 SE", 3400, 245, False),
        ("DEEPCOOL AK620", 5600, 260, False), ("DEEPCOOL LE520 240 мм (СЖО)", 6400, 250, True),
        ("ARCTIC Liquid Freezer III 360 (СЖО)", 11500, 300, True), ("DEEPCOOL LT720 360 мм (СЖО)", 12500, 320, True),
    ]:
        P.append(_p("cooler", n, pr, sockets=ALL_SOCKETS, tdp=tdp, aio=aio))
    # ── ОС
    P.append(_p("os", "Microsoft Windows 11 Home (электронный ключ)", 12500))
    P.append(_p("os", "Microsoft Windows 11 Pro (электронный ключ)", 17500))
    # ── Мониторы: (имя, цена, диагональ, w, h, Гц)
    for n, pr, d, w, h, hz in [
        ("AOC 24B2XH 23.8\" IPS 75 Гц", 8500, 23.8, 1920, 1080, 75),
        ("MSI G2412 23.8\" IPS 170 Гц", 12500, 23.8, 1920, 1080, 170),
        ("AOC 27G2SPAE 27\" IPS 165 Гц", 15500, 27, 1920, 1080, 165),
        ("MSI G274QPF-QD 27\" 1440p 170 Гц", 21000, 27, 2560, 1440, 170),
        ("GIGABYTE M27Q X 27\" 1440p 240 Гц", 28000, 27, 2560, 1440, 240),
        ("LG 27UP850 27\" 4K 60 Гц", 32000, 27, 3840, 2160, 60),
        ("GIGABYTE M32U 32\" 4K 144 Гц", 48000, 32, 3840, 2160, 144),
        ("ASUS ROG Swift PG27AQDM 27\" OLED 1440p 240 Гц", 78000, 27, 2560, 1440, 240),
    ]:
        P.append(_p("monitor", n, pr, diag=d, width=w, height=h, hz=hz))
    # ── Клавиатура + мышь
    for n, pr in [("Logitech MK270 (офисный комплект)", 2600), ("Redragon S101 (игровой комплект)", 3200),
                  ("HyperX Alloy Core + Pulsefire Core", 6500), ("Logitech MX Keys S + MX Master 3S", 21000)]:
        P.append(_p("peripherals", n, pr))
    return P


def seed_db() -> int:
    from .catalog import upsert_parts
    return upsert_parts(build_parts(), source="seed")
