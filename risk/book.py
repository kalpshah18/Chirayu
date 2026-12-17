"""Synthetic 500-lease H100 book, its Monte Carlo and the lender marks (PLAN §4.3, task C5).

Book (all USD, H100-class only, $30k per GPU):

- one GPU per lease; lessees from configs/lessees.yaml, n_gpus leases each
  (220 / 150 / 130 = 500), in that order, so lease ids are stable;
- term 24 or 36 months (book.term_weights), age at the reporting date uniform
  on 0..T-1 (assumption), both drawn with book.seed;
- the lease's metered GSU/h to date is one draw from its archetype's empirical
  distribution (artifacts/archetypes.json), the same quantity the Monte Carlo
  uses as the lease-level mean.

Pricing per (archetype, term) uses risk/pricing.py at the archetype mean GSU/h,
with the 36-month market residual m_bar scaled geometrically to the term
(m_bar_T = m_bar^(T/36)).

Marks at the reporting date (no market move assumed, I = I_0):

- mark = E[V | g_age] = K m_bar^(age/36) [C(g) S(g) + (1 - S(g)) s];
- worst-case mark: the same at the archetype's p95 GSU/h since the start (the
  contract's tamper/gap billing rate, PLAN §4.5);
- unrecovered balance U = PV at the lease yield of the remaining rent and
  reserve payments and the priced residual;
- senior loan = advance x U, with advance = 1 - CE and CE = Q_(1-pi)(L)/(N K)
  from this book's own loss distribution (pi = value_of_data.senior_exceedance_pi);
- LTV = loan / mark.

Writes artifacts/book.json and artifacts/loss_attribution.json.
"""
from __future__ import annotations

import time

import numpy as np

from tools.artifacts import load_config, param, read_artifact, write_artifact

from .market import MarketModel, default_market
from .montecarlo import (
    Economics,
    Leases,
    McConfig,
    McResult,
    default_economics,
    simulate,
)
from .pricing import default_inputs, price_archetype, with_m_bar
from .residual import expected_residual

REF_TERM = 36


def load_archetypes() -> dict[str, dict]:
    arts = read_artifact("archetypes.json")["archetypes"]
    return {a["id"]: {"mean": float(a["gsu_h_mean"]), "p95": float(a["gsu_h_quantiles"]["p95"]),
                      "samples": np.sort(np.asarray(a["gsu_h_samples"], dtype=float)), "name": a["name"]}
            for a in arts}


def lessees() -> list[dict]:
    cfg = load_config("lessees")["lessees"]
    return [{"id": k, "name": v["name"]["value"], "archetype": v["archetype"]["value"],
             "n_gpus": int(v["n_gpus"]["value"])} for k, v in cfg.items()]


def price_table(archetypes: dict[str, dict], terms: list[int]) -> dict[tuple[str, int], dict]:
    m_bar = param("risk_params", "residual.market_residual_frac")
    out = {}
    for T in terms:
        inp = with_m_bar(default_inputs(term_months=T), m_bar ** (T / REF_TERM))
        for a, d in archetypes.items():
            out[(a, T)] = price_archetype(inp, d["mean"])
    return out


def build_book(archetypes: dict[str, dict], seed: int | None = None) -> list[dict]:
    seed = int(seed if seed is not None else param("risk_params", "book.seed"))
    rng = np.random.default_rng(seed)
    terms = [int(t) for t in param("risk_params", "book.terms_months")]
    tw = np.asarray(param("risk_params", "book.term_weights"), dtype=float)
    book = []
    for les in lessees():
        for _ in range(les["n_gpus"]):
            T = int(rng.choice(terms, p=tw / tw.sum()))
            age = int(rng.integers(0, T))
            q = float(np.quantile(archetypes[les["archetype"]]["samples"], rng.random()))
            book.append({"id": f"L{len(book):04d}", "lessee": les["id"], "lessee_name": les["name"],
                         "archetype": les["archetype"], "term": T, "age": age, "gsu_h": q})
    return book


def to_leases(book: list[dict], prices: dict, arch_ids: list[str], flat: dict[int, float] | None = None,
              rv_flat: dict[int, float] | None = None) -> Leases:
    """Vectorised leases. With ``flat`` the lessor charges flat rent, no reserve (world 0)."""
    K = param("risk_params", "asset.cost_usd")
    rows = []
    for lease in book:
        p = prices[(lease["archetype"], lease["term"])]
        if flat is None:
            rows.append((K, lease["term"], arch_ids.index(lease["archetype"]), p["B"], p["r"], p["ev_T"],
                         p["gsu_month"], p["g_T"]))
        else:
            rows.append((K, lease["term"], arch_ids.index(lease["archetype"]), flat[lease["term"]], 0.0,
                         rv_flat[lease["term"]], p["gsu_month"], p["g_T"]))
    a = np.array(rows, dtype=float)
    return Leases(cost=a[:, 0], term=a[:, 1].astype(int), arch=a[:, 2].astype(int), rent=a[:, 3],
                  reserve_rate=a[:, 4], rv=a[:, 5], gsu_month=a[:, 6], g_bar=a[:, 7])


def run_mc(leases: Leases, archetypes: dict, eco: Economics, mkt: MarketModel, **kw) -> McResult:
    cfg = McConfig(n_paths=int(kw.pop("n_paths", None) or param("risk_params", "monte_carlo.n_paths")),
                   seed=int(param("risk_params", "monte_carlo.seed")),
                   reserve_accounting=param("risk_params", "monte_carlo.reserve_accounting"), **kw)
    return simulate(leases, [d["samples"] for d in archetypes.values()], eco, mkt, cfg)


def tail(L: np.ndarray, notional: float) -> dict:
    var = float(np.quantile(L, 0.99))
    cvar = float(L[L >= var].mean())
    return {"el": float(L.mean()), "var99": var, "cvar99": cvar, "el_pct": 100 * float(L.mean()) / notional,
            "var99_pct": 100 * var / notional, "cvar99_pct": 100 * cvar / notional}


def histogram(L: np.ndarray, notional: float, bins: int = 60) -> dict:
    pct = 100 * L / notional
    counts, edges = np.histogram(pct, bins=bins)
    return {"unit": "% of pool cost", "edges": edges.tolist(), "counts": counts.astype(int).tolist()}


def loss_attribution(leases: Leases, archetypes: dict, eco: Economics, market: MarketModel, n_paths: int,
                     full: McResult, notional: float) -> dict:
    """Stand-alone tail of each source (only that source on, above the all-off floor) and the
    switch-off contribution (full minus full-without-that-source), PLAN §4.3."""
    sources = ("market", "condition", "defaults")
    off = dict.fromkeys(sources, False)
    floor = tail(run_mc(leases, archetypes, eco, market, n_paths=n_paths, **off).pool_loss, notional)
    full_t = tail(full.pool_loss, notional)
    standalone, switch_off = {}, {}
    for s in sources:
        only = tail(run_mc(leases, archetypes, eco, market, n_paths=n_paths, **{**off, s: True}).pool_loss, notional)
        without = tail(run_mc(leases, archetypes, eco, market, n_paths=n_paths, **{s: False}).pool_loss, notional)
        key = "default" if s == "defaults" else s
        standalone[key] = {"var99": only["var99"] - floor["var99"], "cvar99": only["cvar99"] - floor["cvar99"],
                           "el": only["el"] - floor["el"], "raw": only}
        switch_off[key] = {"var99": full_t["var99"] - without["var99"], "cvar99": full_t["cvar99"] - without["cvar99"],
                           "el": full_t["el"] - without["el"], "without": without}
    tot = sum(max(v["var99"], 0.0) for v in standalone.values()) or 1.0
    shares = {k: max(v["var99"], 0.0) / tot for k, v in standalone.items()}
    return {
        "standalone_tail": {k: v["var99"] for k, v in standalone.items()},
        "standalone_share": shares,
        "standalone_detail": standalone,
        "switch_off": switch_off,
        "floor_all_off": floor,
        "full": full_t,
        "unit": "USD of pool loss (VaR99 unless stated)",
        "method": ("Stand-alone: the Monte Carlo re-run with only one source on (market = regime-switching index; "
                   "condition = lease-level wear dispersion and Bernoulli failure; default = copula defaults), the "
                   "others off (market at its median path, wear at the archetype mean with expected-value failure, "
                   "no defaults), minus the run with all three off. Switch-off: full VaR99 minus VaR99 with that "
                   "source off. Tail measures are not additive; shares are of the stand-alone VaR99 sum."),
    }


def marks(book: list[dict], prices: dict, archetypes: dict, advance: float) -> None:
    from .pricing import default_inputs as _di

    K = param("risk_params", "asset.cost_usd")
    m_bar = param("risk_params", "residual.market_residual_frac")
    alert_ltv = param("risk_params", "book.alert_ltv")
    alert_wear = param("risk_params", "book.alert_wear_ratio")
    inp = _di()
    hm = inp.hours_per_month * inp.utilisation
    y_m = inp.y_m
    for lease in book:
        p = prices[(lease["archetype"], lease["term"])]
        age, T = lease["age"], lease["term"]
        g = lease["gsu_h"] * hm * age
        g_wc = archetypes[lease["archetype"]]["p95"] * hm * age
        m_age = K * m_bar ** (age / REF_TERM)
        mark = float(expected_residual(m_age, g, inp.model))
        mark_wc = float(expected_residual(m_age, g_wc, inp.model))
        rem = T - age
        ann = (1 - (1 + y_m) ** -rem) / y_m if rem > 0 else 0.0
        unrecovered = (p["B"] + p["r"] * p["gsu_month"]) * ann + p["ev_T"] * (1 + y_m) ** -rem
        loan = advance * unrecovered
        ltv = loan / mark
        alerts = []
        if lease["gsu_h"] > alert_wear * archetypes[lease["archetype"]]["mean"]:
            alerts.append("wear_above_priced")
        if ltv > alert_ltv:
            alerts.append("ltv_high")
        lease.update({"g_to_date": g, "mark": mark, "mark_worst_case": mark_wc, "unrecovered": unrecovered,
                      "loan": loan, "ltv": ltv, "ltv_worst_case": loan / mark_wc, "alerts": alerts,
                      "B": p["B"], "r": p["r"], "reserve_m": p["reserve_m"], "effective_m": p["effective_m"]})


def run_book(n_paths: int | None = None, write: bool = True) -> dict:
    n_paths = int(n_paths or param("risk_params", "monte_carlo.n_paths"))
    archetypes = load_archetypes()
    arch_ids = list(archetypes)
    terms = [int(t) for t in param("risk_params", "book.terms_months")]
    prices = price_table(archetypes, terms)
    book = build_book(archetypes)
    leases = to_leases(book, prices, arch_ids)
    eco, market = default_economics(), default_market()
    K = param("risk_params", "asset.cost_usd")
    notional = K * len(book)

    t0 = time.perf_counter()
    full = run_mc(leases, archetypes, eco, market, n_paths=n_paths)
    seconds = time.perf_counter() - t0
    big = run_mc(leases, archetypes, eco, market, n_paths=5 * n_paths)
    el_small, el_big = float(full.pool_loss.mean()), float(big.pool_loss.mean())
    convergence = {"n_paths": [n_paths, 5 * n_paths], "el": [el_small, el_big],
                   "var99": [float(np.quantile(full.pool_loss, 0.99)), float(np.quantile(big.pool_loss, 0.99))],
                   "el_rel_diff": abs(el_small - el_big) / el_big,
                   "tolerance": param("risk_params", "monte_carlo.convergence_tolerance")}
    convergence["pass"] = convergence["el_rel_diff"] <= convergence["tolerance"]
    del big
    full_t = tail(full.pool_loss, notional)
    pi = param("risk_params", "value_of_data.senior_exceedance_pi")
    ce = float(np.quantile(full.pool_loss, 1 - pi)) / notional
    advance = 1.0 - ce
    for lease, el in zip(book, full.lease_mean_loss, strict=True):
        lease["el"] = float(el)
    marks(book, prices, archetypes, advance)
    replay_id = param("risk_params", "book.replay_lease_id")
    for lease in book:
        lease["replay_device"] = lease["id"] == replay_id

    attribution = loss_attribution(leases, archetypes, eco, market, n_paths, full, notional)
    loans = sum(x["loan"] for x in book)
    kpis = {"n": len(book), "pool_cost": notional, **full_t, "wltv": loans / sum(x["mark"] for x in book),
            "ce": ce, "advance": advance, "pi": pi, "default_rate": full.default_rate, "fail_rate": full.fail_rate,
            "n_alerts": sum(bool(x["alerts"]) for x in book), "n_paths": n_paths}
    by_lessee = {}
    for les in lessees():
        rows = [x for x in book if x["lessee"] == les["id"]]
        by_lessee[les["id"]] = {"name": les["name"], "archetype": les["archetype"], "n": len(rows),
                                "el": sum(x["el"] for x in rows), "mean_gsu_h": float(np.mean([x["gsu_h"] for x in rows])),
                                "mean_ltv": float(np.mean([x["ltv"] for x in rows]))}
    pricing = {f"{a}|{T}": {k: v for k, v in p.items()} for (a, T), p in prices.items()}
    keep = ("id", "lessee", "lessee_name", "archetype", "term", "age", "gsu_h", "g_to_date", "mark",
            "mark_worst_case", "unrecovered", "loan", "ltv", "ltv_worst_case", "el", "alerts", "B", "r",
            "reserve_m", "effective_m", "replay_device")
    out = {
        "kpis": kpis,
        "leases": [{k: x[k] for k in keep} for x in book],
        "by_lessee": by_lessee,
        "pricing": pricing,
        "histogram": histogram(full.pool_loss, notional),
        "replay_lease_id": replay_id,
        "convergence": convergence,
        "performance": {"seconds_one_run": seconds, "n_leases": len(book), "n_paths": n_paths, "target_seconds": 15},
        "notes": {
            "book": "Synthetic book; lessee behaviour from real MIT Supercloud job traces (archetypes.json).",
            "mark": "E[value | metered GSU to date] at today's index level; worst case = archetype p95 GSU/h since start.",
            "loss": "Pool loss = sum of per-lease losses, no netting of gains across leases (conservative).",
            "advance": f"Senior advance = 1 - CE, CE = loss quantile at 1 - {pi} over pool cost, from this book.",
        },
    }
    if write:
        inputs = ["artifacts/archetypes.json", "artifacts/calibration/market.json",
                  "artifacts/calibration/titan_aft.json", "configs/risk_params.yaml", "configs/lessees.yaml"]
        seed = int(param("risk_params", "monte_carlo.seed"))
        write_artifact("book.json", out, seed=seed, inputs=inputs)
        write_artifact("loss_attribution.json", attribution, seed=seed, inputs=inputs)
    print(f"book: EL {full_t['el_pct']:.2f}%  VaR99 {full_t['var99_pct']:.2f}%  CVaR99 {full_t['cvar99_pct']:.2f}%"
          f"  wLTV {kpis['wltv']:.3f}  advance {advance:.3f}  defaults {full.default_rate:.4f}"
          f"  fails {full.fail_rate:.4f}")
    print(f"one run {seconds:.1f} s; EL 20k vs 100k rel diff {convergence['el_rel_diff']:.4f}")
    print("attribution standalone VaR99 shares", {k: round(v, 3) for k, v in attribution["standalone_share"].items()})
    return {"book": out, "attribution": attribution}


if __name__ == "__main__":
    run_book()
