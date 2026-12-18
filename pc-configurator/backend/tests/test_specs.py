from app.ingest import normalize_item
from app.specs import parse_specs


def test_cpu_name_with_brackets():
    s = parse_specs("cpu", "Процессор AMD Ryzen 5 7600 BOX [AM5, 6 x 3.8 ГГц, L2 - 6 МБ, L3 - 32 МБ, 2 х DDR5-5200 МГц, TDP 65 Вт]")
    assert (s["socket"], s["cores"], s["tdp"], s["ram_types"], s["igpu"]) == ("AM5", 6, 65, ["DDR5"], True)


def test_intel_f_has_no_igpu_and_hybrid_threads():
    s = parse_specs("cpu", "Процессор Intel Core i5-13400F OEM [LGA 1700, 10 (6P + 4E) x 2.5 ГГц, TDP 65 Вт]")
    assert s["igpu"] is False and s["threads"] == 16 and s["socket"] == "LGA1700"


def test_ram_kit_capacity():
    assert parse_specs("ram", "Оперативная память Kingston FURY [KF560] [DDR5, 2 x 16 ГБ, 6000 МГц]")["capacity_gb"] == 32


def test_sodimm_is_skipped():
    assert normalize_item({"category": "ram", "name": "Оперативная память SO-DIMM 8 ГБ DDR4 3200 МГц", "price": 2000}) is None


def test_ssd_and_psu():
    s = parse_specs("ssd", "1000 ГБ M.2 NVMe накопитель Kingston NV2 [PCIe 4.0 x4, чтение - 3500 Мбайт/сек]")
    assert s["capacity_gb"] == 1000 and s["interface"] == "nvme" and s["read_mb_s"] == 3500
    p = parse_specs("psu", "Блок питания DEEPCOOL PK650D 650W [80 PLUS Bronze]")
    assert p["watts"] == 650 and p["efficiency"] == "bronze"
