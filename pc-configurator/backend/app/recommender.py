"""
Подбор сборки под бюджет и назначение.

Идея в трёх шагах:
1. sklearn-часть (Engine._prepare):
   • MinMaxScaler приводит характеристики внутри каждой категории к шкале 0..1;
   • Ridge-регрессия (на log цены) учит «справедливую цену» по характеристикам. Если деталь стоит
     дешевле справедливой — она получает бонус, если дороже (переплата за бренд/RGB) — штраф.
2. Стартовые сборки: перебираем лучшие CPU × GPU в «ценовом коридоре» бюджета, остальное
   добираем жадно по долям бюджета для выбранного назначения (игры/работа/…).
3. Локальный поиск: каждую стартовую сборку улучшаем заменами деталей (с полной проверкой
   совместимости: сокет, DDR, форм-фактор, мощность БП, длина видеокарты, кулер), пока есть выигрыш
   «очки за рубль» и бюджет не исчерпан. Побеждает сборка с лучшим итоговым счётом.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field, replace

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import MinMaxScaler, StandardScaler

LABELS = {
    "cpu": "Процессор", "motherboard": "Материнская плата", "ram": "Оперативная память", "gpu": "Видеокарта",
    "ssd": "Накопитель", "psu": "Блок питания", "case": "Корпус", "cooler": "Охлаждение", "os": "ОС",
    "monitor": "Монитор", "peripherals": "Клавиатура + мышь",
}
ORDER = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler", "os", "monitor", "peripherals"]
CORE = ["cpu", "motherboard", "ram", "gpu", "ssd", "psu", "case", "cooler"]
RIDGE_CATS = {"cpu", "gpu", "ram", "ssd", "motherboard", "psu", "case", "cooler", "monitor"}
EFF = {"none": 0.0, "white": 0.1, "bronze": 0.3, "silver": 0.45, "gold": 0.7, "platinum": 0.9, "titanium": 1.0}
FORM_RANK = {"ITX": 1, "mATX": 2, "ATX": 3, "EATX": 4}
RES_CLASS = {"1080p": 1, "1440p": 2, "2160p": 3}
VRAM_NEED = {"1080p": 6, "1440p": 8, "2160p": 12}

PROFILES = {
    "gaming": dict(label="Игровой ПК", cpu_mix=0.70, balance=0.12,
                   shares=dict(gpu=.38, cpu=.17, motherboard=.10, ram=.07, ssd=.07, psu=.06, case=.06, cooler=.04),
                   weights=dict(gpu=.50, cpu=.22, ram=.06, ssd=.05, motherboard=.06, psu=.05, case=.03, cooler=.03)),
    "universal": dict(label="Универсальный ПК", cpu_mix=0.50, balance=0.06,
                      shares=dict(gpu=.28, cpu=.20, motherboard=.11, ram=.09, ssd=.09, psu=.07, case=.07, cooler=.05),
                      weights=dict(gpu=.34, cpu=.24, ram=.08, ssd=.09, motherboard=.09, psu=.06, case=.05, cooler=.05)),
    "work": dict(label="ПК для работы и учёбы", cpu_mix=0.25, balance=0.02,
                 shares=dict(gpu=.12, cpu=.28, motherboard=.13, ram=.13, ssd=.11, psu=.07, case=.07, cooler=.06),
                 weights=dict(gpu=.10, cpu=.32, ram=.16, ssd=.13, motherboard=.10, psu=.07, case=.05, cooler=.07)),
    "streaming": dict(label="ПК для стриминга и монтажа", cpu_mix=0.35, balance=0.08,
                      shares=dict(gpu=.26, cpu=.26, motherboard=.11, ram=.10, ssd=.09, psu=.07, case=.06, cooler=.05),
                      weights=dict(gpu=.26, cpu=.30, ram=.12, ssd=.08, motherboard=.07, psu=.06, case=.04, cooler=.07)),
    "office": dict(label="Офисный ПК", cpu_mix=0.50, balance=0.0, force_igpu=True,
                   shares=dict(gpu=0.0, cpu=.30, motherboard=.18, ram=.14, ssd=.14, psu=.09, case=.10, cooler=.05),
                   weights=dict(gpu=0.0, cpu=.30, ram=.18, ssd=.20, motherboard=.10, psu=.08, case=.07, cooler=.07)),
}
IGPU_SCORE = 0.15      # условная «оценка» встроенной графики
STOCK_COOLER_SCORE = 0.15


class InfeasibleError(Exception):
    def __init__(self, min_total: float):
        super().__init__(min_total)
        self.min_total = min_total


@dataclass
class Ctx:
    purpose: str
    budget: float
    resolution: str
    cpu_brand: str
    gpu_brand: str | None
    need_wifi: bool
    want_gpu: bool
    use_gpu: bool
    cpu_mix: float
    balance: float
    shares: dict
    weights: dict
    ram_target: int
    vram_need: int
    res_class: int
    scores: dict = field(default_factory=dict)
    core_budget: float = 0.0
    alloc: float = 0.3      # сила «притяжения» к долям бюджета профиля


def _raw(cat: str, p: dict) -> dict:
    s = p["specs"]
    if cat == "cpu":
        boost = s.get("boost_ghz") or s.get("base_ghz", 3.0) * 1.3
        single = boost * s.get("ipc", 1.0)
        threads = s.get("threads") or s.get("cores", 4) * 2
        return dict(single=single, multi=single * threads ** 0.85, cores=s.get("cores", 4), igpu=float(bool(s.get("igpu"))))
    if cat == "gpu":
        return dict(perf=s.get("perf", 10), vram=s.get("vram_gb", 4))
    if cat == "ram":
        return dict(cap=s.get("capacity_gb", 8), freq=s.get("freq_mhz", 2666), ddr5=float(s.get("type") == "DDR5"))
    if cat == "ssd":
        speed = s.get("read_mb_s") or (3000 if s.get("interface") == "nvme" else 500)
        return dict(cap=math.log2(max(s.get("capacity_gb", 256), 64)), speed=speed)
    if cat == "motherboard":
        return dict(tier=s.get("tier", 2), wifi=float(bool(s.get("wifi"))), m2=min(s.get("m2_slots", 1), 4))
    if cat == "psu":
        return dict(watts=s.get("watts", 450), eff=EFF.get(s.get("efficiency", "none"), 0.0))
    if cat == "case":
        size = max((FORM_RANK.get(f, 2) for f in s.get("forms", ["mATX"])), default=2)
        return dict(fans=s.get("fans", 0), glass=float(bool(s.get("glass"))), size=size)
    if cat == "cooler":
        return dict(tdp=s.get("tdp", 100), aio=float(bool(s.get("aio"))))
    if cat == "monitor":
        return dict(px=s.get("width", 1920) * s.get("height", 1080) / 1e6, hz=s.get("hz", 60), diag=s.get("diag", 24))
    return dict(lp=math.log(p["price"]))   # os / peripherals: «дороже = лучше»


class Engine:
    def __init__(self, parts: list[dict]):
        self.cat: dict[str, list[dict]] = {c: [] for c in ORDER}
        for p in parts:
            if p["category"] in self.cat and p["price"] > 0:
                self.cat[p["category"]].append(p)
        for c in self.cat:
            self.cat[c].sort(key=lambda p: p["price"])
        self.prices = {c: [p["price"] for p in lst] for c, lst in self.cat.items()}
        self._prepare()

    # ── sklearn: нормализация признаков и «справедливая цена» ─────────────────
    def _prepare(self):
        for cat, items in self.cat.items():
            if not items:
                continue
            feats = [_raw(cat, p) for p in items]
            names = list(feats[0].keys())
            X = np.array([[f[n] for n in names] for f in feats], dtype=float)
            Xs = MinMaxScaler().fit_transform(X)
            for p, row in zip(items, Xs):
                p["_n"] = dict(zip(names, map(float, row)))
                p["_v"] = 1.0
            if cat in RIDGE_CATS and len(items) >= 8:
                y = np.log([p["price"] for p in items])
                model = make_pipeline(StandardScaler(), Ridge(alpha=2.0)).fit(X, y)
                fair = np.exp(model.predict(X))
                for p, f in zip(items, fair):
                    p["_v"] = float(np.clip(f / p["price"], 0.8, 1.25) ** 0.5)

    # ── контекст запроса ──────────────────────────────────────────────────────
    def _ctx(self, req: dict) -> Ctx:
        purpose = req.get("purpose", "universal")
        prof = PROFILES.get(purpose, PROFILES["universal"])
        budget = float(req["budget"])
        res = req.get("resolution", "1080p")
        shares, weights = dict(prof["shares"]), dict(prof["weights"])
        if purpose in ("gaming", "universal"):          # выше разрешение → больше на видеокарту
            k = {"1080p": 0.0, "1440p": 0.04, "2160p": 0.08}.get(res, 0.0)
            weights["gpu"] += k
            weights["cpu"] -= k
            shares["gpu"] *= 1 + 3 * k
        tot = sum(shares.values())
        shares = {k: v / tot for k, v in shares.items()}
        notes = (req.get("notes") or "").lower()
        gpu_brand = "nvidia" if re_any(notes, ("nvidia", "geforce")) else ("amd" if "radeon" in notes else None)
        if purpose == "office":
            ram_target = 8 if budget < 30000 else 16
        elif purpose == "gaming":
            ram_target = 16 if budget < 90000 else 32
        elif purpose == "universal":
            ram_target = 16 if budget < 80000 else 32
        else:
            ram_target = 16 if budget < 60000 else 32
        want_gpu = bool(req.get("need_gpu", True)) and not prof.get("force_igpu")
        ctx = Ctx(purpose=purpose, budget=budget, resolution=res, cpu_brand=req.get("cpu_brand", "any"),
                  gpu_brand=gpu_brand, need_wifi=bool(req.get("need_wifi")), want_gpu=want_gpu, use_gpu=want_gpu,
                  cpu_mix=prof["cpu_mix"], balance=prof["balance"], shares=shares, weights=weights,
                  ram_target=ram_target, vram_need=VRAM_NEED.get(res, 6), res_class=RES_CLASS.get(res, 1))
        for cat in CORE + ["monitor", "peripherals", "os"]:
            for p in self.cat[cat]:
                ctx.scores[p["id"]] = self._score_part(cat, p, ctx)
        return ctx

    def _score_part(self, cat: str, p: dict, ctx: Ctx) -> float:
        n, s = p["_n"], p["specs"]
        if cat == "cpu":
            b = ctx.cpu_mix * n["single"] + (1 - ctx.cpu_mix) * n["multi"]
        elif cat == "gpu":
            b = n["perf"]
            if s.get("vram_gb", 0) < ctx.vram_need:
                b *= 0.85
            if ctx.gpu_brand and p.get("brand") == ctx.gpu_brand:
                b *= 1.06
        elif cat == "ram":
            cap = s.get("capacity_gb", 8)
            # объём важен до целевого значения, дальше почти не добавляет «очков»
            b = .65 * min(cap / ctx.ram_target, 1.0) + .08 * min(cap / (2 * ctx.ram_target), 1.0) \
                + .15 * n["freq"] + .12 * n["ddr5"]
        elif cat == "ssd":
            cap, rd = s.get("capacity_gb", 256), s.get("read_mb_s") or (3000 if s.get("interface") == "nvme" else 500)
            b = .5 * min(cap / 1000, 1.0) + .05 * min(cap / 2000, 1.0) + .45 * min(rd / 5000, 1.0)
            if cap < 480:
                b *= 0.7
        elif cat == "motherboard":
            b = .6 * n["tier"] + .2 * n["wifi"] + .2 * n["m2"]
        elif cat == "psu":
            b = .6 * EFF.get(s.get("efficiency", "none"), 0.0) + .4 * min(s.get("watts", 450) / 850, 1.0)
        elif cat == "case":
            b = .5 * n["fans"] + .3 * n["glass"] + .2 * n["size"]
        elif cat == "cooler":
            b = .8 * min(s.get("tdp", 100) / 250, 1.0) + .2 * n["aio"]
        elif cat == "monitor":
            b = .4 * n["px"] + .4 * n["hz"] + .2 * n["diag"]
            w = s.get("width", 1920)
            cls = 3 if w >= 3800 else (2 if w >= 2500 else 1)
            b *= 0.7 if cls < ctx.res_class else (0.9 if cls > ctx.res_class else 1.0)
        else:
            b = n.get("lp", 0.5)
        return (0.05 + 0.95 * min(max(b, 0.0), 1.0)) * p["_v"]

    # ── совместимость ─────────────────────────────────────────────────────────
    @staticmethod
    def _psu_need(cpu, gpu) -> int:
        need = ((cpu["specs"].get("tdp", 65) * 1.2 if cpu else 80) + (gpu["specs"].get("tdp", 0) if gpu else 0) + 80) * 1.25
        if gpu:
            need = max(need, gpu["specs"].get("psu_rec", 0))
        return int(max(need, 400))

    def _fits(self, cat: str, p: dict, b: dict, ctx: Ctx) -> bool:
        s = p["specs"]
        cpu, gpu, mb = b.get("cpu"), b.get("gpu"), b.get("motherboard")
        cs = cpu["specs"] if cpu else {}
        if cat == "cpu":
            if ctx.cpu_brand != "any" and p.get("brand") != ctx.cpu_brand:
                return False
            if gpu is None and not s.get("igpu"):
                return False
            return not mb or mb["specs"].get("socket") == s.get("socket")
        if cat == "motherboard":
            if ctx.need_wifi and not s.get("wifi"):
                return False
            if cpu:
                if s.get("socket") != cs.get("socket"):
                    return False
                if cs.get("ram_types") and s.get("ram_type") not in cs["ram_types"]:
                    return False
            return True
        if cat == "ram":
            return not mb or s.get("type") == mb["specs"].get("ram_type")
        if cat == "psu":
            return s.get("watts", 0) >= self._psu_need(cpu, gpu)
        if cat == "case":
            if mb and mb["specs"].get("form_factor") not in s.get("forms", []):
                return False
            gl, gp = s.get("max_gpu_mm"), gpu["specs"].get("length_mm") if gpu else None
            return not (gl and gp and gp > gl)
        if cat == "cooler":
            if cpu and cs.get("socket") not in s.get("sockets", []):
                return False
            return not cpu or s.get("tdp", 0) >= cs.get("tdp", 65)
        return True

    def _valid(self, b: dict, ctx: Ctx) -> bool:
        cpu = b["cpu"]
        for cat in CORE:
            p = b.get(cat)
            if p is None:
                if cat == "cooler" and not cpu["specs"].get("cooler_included"):
                    return False
                if cat == "gpu" and (ctx.use_gpu or not cpu["specs"].get("igpu")):
                    return False
                continue
            if not self._fits(cat, p, b, ctx):
                return False
        return True

    # ── оценка сборки ─────────────────────────────────────────────────────────
    def _build_score(self, b: dict, ctx: Ctx) -> float:
        total = 0.0
        for cat in CORE:
            p = b.get(cat)
            if p is None:
                v = IGPU_SCORE if cat == "gpu" else STOCK_COOLER_SCORE
            else:
                v = ctx.scores[p["id"]]
            total += ctx.weights.get(cat, 0.0) * v
        if ctx.balance and b.get("gpu") and b.get("cpu"):
            total -= ctx.balance * abs(ctx.scores[b["cpu"]["id"]] - ctx.scores[b["gpu"]["id"]])
        if ctx.alloc:
            spent = sum(p["price"] for p in b.values() if p) or 1.0
            dev = sum(abs((b[c]["price"] if b.get(c) else 0.0) / spent - ctx.shares.get(c, 0.0)) for c in CORE)
            total -= ctx.alloc * dev
        return total

    @staticmethod
    def _total(b: dict) -> float:
        return sum(p["price"] for p in b.values() if p)

    # ── поиск ─────────────────────────────────────────────────────────────────
    def _cands(self, cat: str, ctx: Ctx, cap: float, k: int) -> list[dict]:
        ok = [p for p in self.cat[cat] if self._fits(cat, p, {"gpu": None} if (cat == "cpu" and not ctx.use_gpu) else {"gpu": True}, ctx)]
        within = [p for p in ok if p["price"] <= cap]
        top = sorted(within, key=lambda p: -ctx.scores[p["id"]])[:k]
        extra = ok[:1] if ok and ok[0] not in top else []     # самый дешёвый — на случай совсем малого бюджета
        return top + extra

    def _seed(self, ctx: Ctx, cpu: dict, gpu: dict | None) -> dict | None:
        b = {"cpu": cpu, "gpu": gpu}
        for cat in ("motherboard", "ram", "psu", "case", "cooler", "ssd"):
            if cat == "cooler" and cpu["specs"].get("cooler_included"):
                b["cooler"] = None
                continue
            ok = [p for p in self.cat[cat] if self._fits(cat, p, b, ctx)]
            if not ok:
                return None
            cap = ctx.shares.get(cat, 0.05) * ctx.core_budget * 1.3
            within = [p for p in ok if p["price"] <= cap]
            b[cat] = max(within, key=lambda p: ctx.scores[p["id"]]) if within else ok[0]
        return b

    def _neighbors(self, cat: str, b: dict, ctx: Ctx, width: int = 10):
        lst, prices = self.cat[cat], self.prices[cat]
        cur = b.get(cat)
        if cur is None:
            idx = 0
            out = lst[:width]
        else:
            idx = bisect_left(prices, cur["price"])
            out = [p for p in lst[max(0, idx - width): idx + width + 1] if p["id"] != cur["id"]]
        if cat == "cooler" and cur is not None and b["cpu"]["specs"].get("cooler_included"):
            out.append(None)
        return out

    def _climb(self, b: dict, ctx: Ctx, budget: float) -> dict | None:
        total, score = self._total(b), self._build_score(b, ctx)
        cats = [c for c in CORE if c != "gpu" or ctx.use_gpu]
        for _ in range(80):                                   # 1) если выше бюджета — удешевляем
            if total <= budget:
                break
            best = None
            for cat in cats:
                for alt in self._neighbors(cat, b, ctx):
                    price = alt["price"] if alt else 0
                    cur = b.get(cat)
                    saving = (cur["price"] if cur else 0) - price
                    if saving <= 0:
                        continue
                    nb = {**b, cat: alt}
                    if not self._valid(nb, ctx):
                        continue
                    loss = score - self._build_score(nb, ctx)
                    r = loss / saving
                    if best is None or r < best[0]:
                        best = (r, nb)
            if best is None:
                return None
            b = best[1]
            total, score = self._total(b), self._build_score(b, ctx)
        if total > budget:
            return None
        for _ in range(200):                                  # 2) тратим остаток на лучшие апгрейды
            best = None
            for cat in cats:
                for alt in self._neighbors(cat, b, ctx):
                    cur = b.get(cat)
                    extra = (alt["price"] if alt else 0) - (cur["price"] if cur else 0)
                    if total + extra > budget:
                        continue
                    nb = {**b, cat: alt}
                    if not self._valid(nb, ctx):
                        continue
                    gain = self._build_score(nb, ctx) - score
                    if gain <= 1e-9:
                        continue
                    r = gain / max(extra, 1.0)
                    if best is None or r > best[0]:
                        best = (r, nb)
            if best is None:
                break
            b = best[1]
            total, score = self._total(b), self._build_score(b, ctx)
        return b

    def _search_core(self, ctx: Ctx, budget: float) -> dict | None:
        shares = dict(ctx.shares)
        if not ctx.use_gpu:                      # без дискретной видеокарты её долю делим между остальными
            shares["gpu"] = 0.0
            tot = sum(shares.values())
            shares = {k: v / tot for k, v in shares.items()}
        ctx = replace(ctx, core_budget=budget, shares=shares)
        cpu_cap = max(ctx.shares.get("cpu", .2), .12) * budget * 1.8
        cpus = self._cands("cpu", ctx, cpu_cap, 4)
        if ctx.use_gpu:
            gpu_cap = ctx.shares.get("gpu", .3) * budget * 1.8
            gpus = self._cands("gpu", ctx, gpu_cap, 4)
        else:
            gpus = [None]
        best, best_score = None, -1e9
        seen = set()
        for cpu in cpus:
            for gpu in gpus:
                seed = self._seed(ctx, cpu, gpu)
                if seed is None or not self._valid(seed, ctx):
                    continue
                res = self._climb(seed, ctx, budget)
                if res is None:
                    continue
                key = tuple(sorted((c, p["id"] if p else "-") for c, p in res.items()))
                if key in seen:
                    continue
                seen.add(key)
                sc = self._build_score(res, ctx)
                if sc > best_score:
                    best, best_score = res, sc
        return best

    def _min_core(self, ctx: Ctx) -> float:
        """Самая дешёвая совместимая сборка (без видеокарты) — чтобы сказать «минимум X ₽»."""
        ctx = replace(ctx, use_gpu=False)
        best = math.inf
        for cpu in self._cands("cpu", ctx, 0, 0)[:1] or [None]:
            if cpu is None:
                continue
            b = {"cpu": cpu, "gpu": None}
            tot, ok = cpu["price"], True
            for cat in ("motherboard", "ram", "psu", "case", "cooler", "ssd"):
                if cat == "cooler" and cpu["specs"].get("cooler_included"):
                    b[cat] = None
                    continue
                c = [p for p in self.cat[cat] if self._fits(cat, p, b, ctx)]
                if not c:
                    ok = False
                    break
                b[cat] = c[0]
                tot += c[0]["price"]
            if ok:
                best = min(best, tot)
        return best

    def _pick_extra(self, cat: str, cap: float, ctx: Ctx) -> dict | None:
        items = self.cat[cat]
        if not items:
            return None
        within = [p for p in items if p["price"] <= cap]
        return max(within, key=lambda p: ctx.scores[p["id"]]) if within else items[0]

    # ── публичный метод ───────────────────────────────────────────────────────
    def recommend(self, req: dict) -> dict:
        ctx = self._ctx(req)
        budget = ctx.budget
        notes: list[str] = []
        os_part = self.cat["os"][0] if req.get("need_os") and self.cat["os"] else None
        wants_periph = bool(req.get("need_peripherals"))
        plans = [(True, False)] if ctx.want_gpu else []
        plans += [(True, True)] if ctx.want_gpu else []
        plans += [(False, False), (False, True)]
        result = None
        for use_gpu, cheap_extras in plans:
            if use_gpu and not ctx.want_gpu:
                continue
            c = replace(ctx, use_gpu=use_gpu)
            extras = {}
            if os_part:
                extras["os"] = os_part
            if wants_periph:
                extras["monitor"] = self.cat["monitor"][0] if cheap_extras else self._pick_extra("monitor", .14 * budget, c)
                extras["peripherals"] = self.cat["peripherals"][0] if cheap_extras else self._pick_extra("peripherals", .04 * budget, c)
                extras = {k: v for k, v in extras.items() if v}
            core_budget = budget - sum(p["price"] for p in extras.values())
            if core_budget <= 0:
                continue
            core, wifi_relaxed = self._search_core(c, core_budget), False
            if core is None and c.need_wifi:
                core, wifi_relaxed = self._search_core(replace(c, need_wifi=False), core_budget), True
            if core is not None:
                result = (c, core, extras, wifi_relaxed)
                if ctx.want_gpu and not use_gpu:
                    notes.append("Бюджета не хватает на дискретную видеокарту — используется встроенная графика процессора.")
                if cheap_extras and wants_periph:
                    notes.append("Монитор и периферия подобраны самые доступные, чтобы уложиться в бюджет.")
                if wifi_relaxed:
                    notes.append("Материнской платы с Wi-Fi в этом бюджете не нашлось — добавьте Wi-Fi адаптер отдельно.")
                break
        if result is None:
            extras_min = (os_part["price"] if os_part else 0) + (
                (self.cat["monitor"][0]["price"] + self.cat["peripherals"][0]["price"]) if wants_periph and self.cat["monitor"] and self.cat["peripherals"] else 0)
            raise InfeasibleError(self._min_core(ctx) + extras_min)
        c, core, extras, _ = result
        if ctx.purpose == "office":
            notes.append("Для офисных задач используется встроенная графика процессора.")
        if core.get("cooler") is None:
            notes.append("Процессор идёт с боксовым кулером — отдельный не нужен.")
        parts = {**core, **extras}
        comps = []
        for cat in ORDER:
            p = parts.get(cat)
            if p:
                comps.append({"category": LABELS[cat], "name": p["name"], "price": round(p["price"]),
                              "url": p.get("url"), "image": p.get("image")})
        total = round(sum(p["price"] for p in parts.values() if p))
        cpu_n, gpu = core["cpu"]["name"], core.get("gpu")
        prof = PROFILES[ctx.purpose]
        summary = f"{prof['label']} · {ctx.resolution} · {cpu_n}" + (f" + {gpu['name']}" if gpu else " (встроенная графика)")
        remaining = budget - total
        if remaining > 0.1 * budget:
            notes.append(f"Остаётся {round(remaining):,} ₽: в текущем каталоге нет более подходящих совместимых деталей.".replace(",", " "))
        return {"summary": summary, "total_price": total, "budget": round(budget), "remaining": round(remaining),
                "components": comps, "notes": notes}


def re_any(text: str, words) -> bool:
    return any(w in text for w in words)
