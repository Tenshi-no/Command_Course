import itertools

import pytest

from app.benchmarks import enrich
from app.recommender import Engine, InfeasibleError
from app.seed import build_parts

PARTS = [enrich(p) for p in build_parts()]
BY_NAME = {p["name"]: p for p in PARTS}
ENGINE = Engine([dict(p) for p in PARTS])


def check_build(res, budget, need_gpu=True):
    """Независимая проверка совместимости по возвращённым названиям."""
    parts = {c["category"]: BY_NAME[c["name"]] for c in res["components"]}
    assert res["total_price"] <= budget
    assert res["total_price"] == sum(c["price"] for c in res["components"])
    cpu, mb, ram = parts["Процессор"], parts["Материнская плата"], parts["Оперативная память"]
    assert cpu["specs"]["socket"] == mb["specs"]["socket"]
    assert mb["specs"]["ram_type"] == ram["specs"]["type"]
    assert mb["specs"]["ram_type"] in cpu["specs"]["ram_types"]
    case, psu = parts["Корпус"], parts["Блок питания"]
    assert mb["specs"]["form_factor"] in case["specs"]["forms"]
    gpu = parts.get("Видеокарта")
    if gpu is None:
        assert cpu["specs"]["igpu"], "без видеокарты нужна встроенная графика"
    else:
        assert psu["specs"]["watts"] >= gpu["specs"]["psu_rec"]
        assert gpu["specs"]["length_mm"] <= case["specs"]["max_gpu_mm"]
    if "Охлаждение" in parts:
        assert cpu["specs"]["socket"] in parts["Охлаждение"]["specs"]["sockets"]
        assert parts["Охлаждение"]["specs"]["tdp"] >= cpu["specs"]["tdp"]
    else:
        assert cpu["specs"]["cooler_included"]


@pytest.mark.parametrize("purpose,budget", list(itertools.product(
    ["gaming", "work", "streaming", "universal", "office"], [40_000, 70_000, 120_000, 250_000, 600_000])))
def test_builds_are_valid(purpose, budget):
    res = ENGINE.recommend({"budget": budget, "purpose": purpose, "resolution": "1080p", "need_gpu": True})
    check_build(res, budget)


def test_more_money_means_stronger_gpu_for_gaming():
    perf = lambda b: BY_NAME[next(c["name"] for c in ENGINE.recommend(
        {"budget": b, "purpose": "gaming", "need_gpu": True})["components"] if c["category"] == "Видеокарта")]["specs"]["perf"]
    assert perf(60_000) < perf(120_000) < perf(300_000)


def test_office_uses_igpu():
    res = ENGINE.recommend({"budget": 40_000, "purpose": "office", "need_gpu": True})
    assert all(c["category"] != "Видеокарта" for c in res["components"])


def test_extras_included_and_within_budget():
    res = ENGINE.recommend({"budget": 150_000, "purpose": "gaming", "need_os": True, "need_peripherals": True})
    cats = {c["category"] for c in res["components"]}
    assert {"ОС", "Монитор", "Клавиатура + мышь"} <= cats
    assert res["total_price"] <= 150_000


def test_cpu_brand_filter():
    res = ENGINE.recommend({"budget": 100_000, "purpose": "gaming", "cpu_brand": "intel"})
    assert "Intel" in next(c["name"] for c in res["components"] if c["category"] == "Процессор")


def test_wifi_requirement():
    res = ENGINE.recommend({"budget": 120_000, "purpose": "gaming", "need_wifi": True})
    mb = BY_NAME[next(c["name"] for c in res["components"] if c["category"] == "Материнская плата")]
    assert mb["specs"]["wifi"]


def test_infeasible_budget_reports_minimum():
    with pytest.raises(InfeasibleError) as e:
        ENGINE.recommend({"budget": 15_000, "purpose": "gaming", "need_os": True, "need_peripherals": True})
    assert e.value.min_total > 15_000


def test_stock_filter_respected():
    parts = [dict(p) for p in PARTS if "RTX 5090" not in p["name"]]
    res = Engine(parts).recommend({"budget": 900_000, "purpose": "gaming", "resolution": "2160p"})
    assert all("5090" not in c["name"] for c in res["components"])
