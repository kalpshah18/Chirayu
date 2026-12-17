"""Value of condition data, as a lender sees it (PLAN §4.4, task C6).

Two worlds, same 500 H100-class leases of $30k, 36 months:

- World 0 (no condition data): flat rent priced on the pool prior, no reserve.
  The lender cannot see condition, so it underwrites a mixture of books: the
  representative mix (lessee GPU shares) with weight 1 - w and the adverse,
  hot-heavy mix (5 / 25 / 70 cool / middle / hot, the shortlist's) with weight w.
- World 1 (Chirayu): base rent + GSU reserve per archetype; pricing follows
  condition, the reserve account offsets wear-driven shortfall; cheating is
  detected or billed at the worst case (§4.5), so no extra loss is modelled.
  CE is taken as the larger of the representative book and the same w-mixture
  (conservative; DECISIONS.md, C6).

Cool / middle / hot = the lessees' archetypes sorted by mean GSU/h
(light < steady < bursty).

Tranching: CE = Q_(1-pi)(L) / (N K); senior advance = 1 - CE.
Saving (bp of pool per year) = dAdv x (s_sub - s_senior).

Writes artifacts/structuring.json.
"""
from __future__ import annotations

import numpy as np

from tools.artifacts import load_config, param, write_artifact

from .book import lessees, load_archetypes, price_table, run_mc
from .insurance import premium_from_expected_shortfall
from .market import default_market
from .montecarlo import Leases, default_economics
from .pricer_artifact import book_weights
from .pricing import default_inputs, flat_rent

TERM = 36


def weighted_quantile(samples: list[np.ndarray], weights: list[float], q: float) -> float:
    vals = np.concatenate(samples)
    w = np.concatenate([np.full(len(s), wk / len(s)) for s, wk in zip(samples, weights, strict=True)])
    order = np.argsort(vals, kind="stable")
    cw = np.cumsum(w[order]) / w.sum()
    return float(vals[order][min(np.searchsorted(cw, q, side="left"), len(vals) - 1)])


def mixture_stats(samples: list[np.ndarray], weights: list[float], notional: float, exposure: float,
                  pi: float) -> dict:
    el = float(sum(wk * s.mean() for s, wk in zip(samples, weights, strict=True)) / sum(weights))
    var = weighted_quantile(samples, weights, 0.99)
    vals = np.concatenate(samples)
    w = np.concatenate([np.full(len(s), wk / len(s)) for s, wk in zip(samples, weights, strict=True)])
    tail = vals >= var
    cvar = float(np.sum(vals[tail] * w[tail]) / np.sum(w[tail]))
    ce = weighted_quantile(samples, weights, 1 - pi) / notional
    return {"el": el, "var99": var, "cvar99": cvar, "el_pct_pool": 100 * el / notional,
            "var99_pct_pool": 100 * var / notional, "cvar99_pct_pool": 100 * cvar / notional,
            "el_pct_residual": 100 * el / exposure, "var99_pct_residual": 100 * var / exposure,
            "ce": ce, "advance": 1 - ce}


def counts_for(mix: list[float], n: int) -> list[int]:
    c = np.floor(np.asarray(mix) * n).astype(int)
    c[np.argmax(mix)] += n - c.sum()
    return c.tolist()


def make_leases(order: list[str], counts: list[int], arch_ids: list[str], prices: dict,
                flat: dict | None) -> Leases:
    K = param("risk_params", "asset.cost_usd")
    rows = []
    for a, n in zip(order, counts, strict=True):
        p = prices[(a, TERM)]
        for _ in range(n):
            if flat is None:
                rows.append((K, TERM, arch_ids.index(a), p["B"], p["r"], p["ev_T"], p["gsu_month"], p["g_T"]))
            else:
                rows.append((K, TERM, arch_ids.index(a), flat["flat"], 0.0, flat["ev_T_pool"], p["gsu_month"],
                             p["g_T"]))
    x = np.array(rows, dtype=float)
    return Leases(cost=x[:, 0], term=x[:, 1].astype(int), arch=x[:, 2].astype(int), rent=x[:, 3],
                  reserve_rate=x[:, 4], rv=x[:, 5], gsu_month=x[:, 6], g_bar=x[:, 7])


def histograms(world0: tuple[list, list], world1: tuple[list, list], notional: float, bins: int = 60) -> dict:
    hi = max(max(s.max() for s in world0[0]), max(s.max() for s in world1[0])) * 100 / notional
    edges = np.linspace(0.0, hi * 1.001, bins + 1)

    def h(samples, weights):
        p = np.zeros(bins)
        for s, wk in zip(samples, weights, strict=True):
            c, _ = np.histogram(100 * s / notional, bins=edges)
            p += wk / sum(weights) * c / len(s)
        return p.tolist()

    return {"unit": "% of pool cost", "edges": edges.tolist(), "world0_prob": h(*world0), "world1_prob": h(*world1)}


def main(n_paths: int | None = None) -> dict:
    vd = load_config("risk_params")["value_of_data"]
    v = {k: leaf["value"] for k, leaf in vd.items()}
    K = param("risk_params", "asset.cost_usd")
    n = int(param("risk_params", "monte_carlo.n_leases"))
    notional = n * K
    arch = load_archetypes()
    ids = list(arch)
    book_arch = sorted({les["archetype"] for les in lessees()}, key=lambda a: arch[a]["mean"])  # cool..hot
    weights = book_weights(ids)
    rep_mix = [weights[a] / sum(weights.values()) for a in book_arch]
    adv_mix = list(v["adverse_mix"])
    prices = price_table(arch, [TERM])
    inp = default_inputs(term_months=TERM)
    flat = flat_rent(inp, [arch[a]["mean"] for a in book_arch], [weights[a] for a in book_arch])
    eco, mkt = default_economics(), default_market()
    n_paths = int(n_paths or param("risk_params", "monte_carlo.n_paths"))

    books = {}
    for world, fl in (("w0", flat), ("w1", None)):
        for mixname, mix in (("rep", rep_mix), ("adv", adv_mix)):
            counts = counts_for(mix, n)
            leases = make_leases(book_arch, counts, ids, prices, fl)
            full = run_mc(leases, arch, eco, mkt, n_paths=n_paths)
            no_def = run_mc(leases, arch, eco, mkt, n_paths=n_paths, defaults=False)
            books[f"{world}_{mixname}"] = {"loss": full.pool_loss, "shortfall": no_def.pool_loss,
                                           "exposure": float(leases.rv.sum()), "counts": dict(zip(book_arch, counts, strict=True)),
                                           "default_rate": full.default_rate, "fail_rate": full.fail_rate}

    def world(w_adv: float, pi: float, name: str) -> dict:
        b_rep, b_adv = books[f"{name}_rep"], books[f"{name}_adv"]
        exposure = (1 - w_adv) * b_rep["exposure"] + w_adv * b_adv["exposure"]
        return mixture_stats([b_rep["loss"], b_adv["loss"]], [1 - w_adv, w_adv], notional, exposure, pi)

    def single(key: str, pi: float) -> dict:
        b = books[key]
        return mixture_stats([b["loss"]], [1.0], notional, b["exposure"], pi)

    def ce_pair(w_adv: float, pi: float) -> tuple[dict, dict, str]:
        w0 = world(w_adv, pi, "w0")
        w1_rep, w1_mix = single("w1_rep", pi), world(w_adv, pi, "w1")
        w1, basis = (w1_mix, "mixture") if w1_mix["ce"] >= w1_rep["ce"] else (w1_rep, "representative")
        return w0, w1, basis

    pi, w_adv = v["senior_exceedance_pi"], v["w_adverse"]
    s_sen, s_sub = v["spread_senior_bp"], v["spread_sub_bp"]
    w0, w1, basis = ce_pair(w_adv, pi)
    d_adv = w0["ce"] - w1["ce"]
    saving_bp = d_adv * (s_sub - s_sen)
    saving_gpu_yr = saving_bp * 1e-4 * K
    programme = v["programme_usd"]
    fee_bp = v["fee_usd_per_gpu_month"] * 12 / K * 1e4

    grid = []
    for p_ in v["pi_grid"]:
        for ss in v["spread_sub_grid_bp"]:
            for ww in v["w_grid"]:
                a0, a1, bb = ce_pair(ww, p_)
                dd = a0["ce"] - a1["ce"]
                grid.append({"pi": p_, "s_sub_bp": ss, "w": ww, "ce0": a0["ce"], "ce1": a1["ce"], "world1_basis": bb,
                             "d_adv_pp": 100 * dd, "saving_bp": dd * (ss - s_sen),
                             "saving_usd_gpu_yr": dd * (ss - s_sen) * 1e-4 * K})

    theta = param("risk_params", "insurance.loading_theta")
    y = param("risk_params", "lease.annual_yield")
    es0 = ((1 - w_adv) * books["w0_rep"]["shortfall"].mean() + w_adv * books["w0_adv"]["shortfall"].mean()) / n
    es1_rep = books["w1_rep"]["shortfall"].mean() / n
    es1_mix = ((1 - w_adv) * books["w1_rep"]["shortfall"].mean() + w_adv * books["w1_adv"]["shortfall"].mean()) / n
    es1 = max(es1_rep, es1_mix)
    insurance = {"theta": theta, "per_gpu_without_data": premium_from_expected_shortfall(es0, theta, y, TERM),
                 "per_gpu_with_data": premium_from_expected_shortfall(es1, theta, y, TERM),
                 "method": "(1 + theta) E[(RV - V_T - reserve offset)^+] / (1 + y_m)^T per GPU, residual only "
                           "(no defaults); world 0 = the same w-mixture of books, world 1 = the larger of its two."}
    insurance["reduction_pct"] = 100 * (1 - insurance["per_gpu_with_data"] / insurance["per_gpu_without_data"])
    representative_cover = {
        "flat_per_gpu": premium_from_expected_shortfall(books["w0_rep"]["shortfall"].mean() / n, theta, y, TERM),
        "condition_per_gpu": premium_from_expected_shortfall(es1_rep, theta, y, TERM),
        "note": "Same portfolio mix, each contract's own modeled residual and reserve terms, residual only.",
    }

    def stack(s):
        eq = s["el"] / notional
        return {"senior": 1 - s["ce"], "mezzanine": s["ce"] - eq, "equity": eq}

    shortlist_like = {k: single(k, pi) for k in ("w0_rep", "w0_adv", "w1_rep", "w1_adv")}
    out = {
        "setup": {"n_leases": n, "cost_usd": K, "term_months": TERM, "pool_cost": notional, "n_paths": n_paths,
                  "archetypes_cool_to_hot": book_arch, "representative_mix": rep_mix, "adverse_mix": adv_mix,
                  "w_adverse": w_adv, "pi": pi, "flat_rent": flat["flat"],
                  "world1_ce_basis": basis,
                  "books": {k: {"counts": b["counts"], "residual_exposure": b["exposure"],
                                "default_rate": b["default_rate"], "fail_rate": b["fail_rate"]} for k, b in books.items()}},
        "world0": w0, "world1": w1,
        "lessor_view": {
            "unit": "EL and VaR99 as % of residual exposure (sum of residuals priced in) and of pool cost",
            "flat_representative": shortlist_like["w0_rep"], "flat_adverse": shortlist_like["w0_adv"],
            "condition_representative": shortlist_like["w1_rep"], "condition_adverse": shortlist_like["w1_adv"],
            "world0_mixture": w0, "world1": w1,
        },
        "lender_view": {"ce0": w0["ce"], "ce1": w1["ce"], "advance0": w0["advance"], "advance1": w1["advance"],
                        "d_adv_pp": 100 * d_adv, "tranches": {"world0": stack(w0), "world1": stack(w1)},
                        "tranche_note": "equity sized at expected loss, mezzanine = CE - EL, senior = 1 - CE (illustrative)"},
        "saving": {"bp_per_year": saving_bp, "usd_per_gpu_year": saving_gpu_yr,
                   "programme_usd": programme, "programme_gpus": programme / K,
                   "programme_usd_per_year": saving_bp * 1e-4 * programme,
                   "formula": "dAdv x (s_sub - s_senior)"},
        "fee": {"usd_per_gpu_month": v["fee_usd_per_gpu_month"], "bp_per_year": fee_bp,
                "saving_to_fee": saving_bp / fee_bp if fee_bp else None},
        "spreads": {"senior_bp": s_sen, "sub_bp": s_sub, "sub_grid_bp": v["spread_sub_grid_bp"],
                    "senior_source": vd["spread_senior_bp"]["source"], "sub_source": vd["spread_sub_bp"]["source"]},
        "sensitivity": grid,
        "insurance": insurance,
        "representative_cover": representative_cover,
        "histograms": histograms(([books["w0_rep"]["loss"], books["w0_adv"]["loss"]], [1 - w_adv, w_adv]),
                                 ([books["w1_rep"]["loss"], books["w1_adv"]["loss"]],
                                  [1 - w_adv, w_adv] if basis == "mixture" else [1.0, 0.0]), notional),
        "notes": {"pi": "Senior target exceedance probabilities are illustrative.",
                  "small": "If the saving is small we show it anyway (PLAN §4.4); parameters are never tuned to enlarge it.",
                  "cheating": "World 1 adds no loss for cheating: attacks are detected or billed at the worst case (rules.json)."},
    }
    write_artifact("structuring.json", out, seed=int(param("risk_params", "monte_carlo.seed")),
                   inputs=["artifacts/archetypes.json", "artifacts/calibration/market.json",
                           "artifacts/calibration/titan_aft.json", "configs/risk_params.yaml", "configs/lessees.yaml"])
    for k, s in shortlist_like.items():
        print(f"{k:7s} EL {s['el_pct_residual']:6.2f}% VaR99 {s['var99_pct_residual']:6.2f}% of residual exposure; "
              f"CE {100 * s['ce']:.2f}%")
    print(f"world0 CE {100 * w0['ce']:.2f}%  world1 CE {100 * w1['ce']:.2f}% ({basis})  dAdv {100 * d_adv:.2f} pp  "
          f"saving {saving_bp:.1f} bp/yr = ${saving_gpu_yr:.0f}/GPU/yr = ${saving_bp * 1e-4 * programme / 1e6:.2f}m/yr "
          f"per $1bn; fee {fee_bp:.0f} bp")
    print(f"insurance per GPU: without ${insurance['per_gpu_without_data']:.0f}, with ${insurance['per_gpu_with_data']:.0f}")
    return out


if __name__ == "__main__":
    main()
