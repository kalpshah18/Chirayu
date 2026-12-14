"""Writes artifacts/pricer.json (PLAN §5 C4/C8): the default per-archetype prices and a
precomputed grid over archetype x term x m_bar x power-cap level, so the dashboard never waits.

- Archetype GSU/h: artifacts/archetypes.json (mean of the empirical H100-equivalent distribution).
- Flat rent: one rent, no reserve, priced on the pool prior = the book-weighted archetype mix
  (lessee GPU counts, configs/lessees.yaml).
- m_bar is the 36-month market residual; a T-month lease uses m_bar^(T/36) (geometric shape,
  as in the Monte Carlo).
- Power cap: the cap dimension is filled by wear/powercap.py (C8) when its artifact exists;
  otherwise only the uncapped level (1.0) is written.
"""
from __future__ import annotations

import numpy as np

from tools.artifacts import artifact_exists, param, read_artifact, write_artifact

from .book import REF_TERM, lessees, load_archetypes
from .pricing import default_inputs, price_book, with_m_bar

M_BAR_GRID = [0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80]


def book_weights(arch_ids: list[str]) -> dict[str, float]:
    w = dict.fromkeys(arch_ids, 0.0)
    for les in lessees():
        w[les["archetype"]] += les["n_gpus"]
    return w


def price_at(gsu_h: dict[str, float], weights: dict[str, float], term: int, m_bar36: float) -> dict:
    inp = with_m_bar(default_inputs(term_months=term), m_bar36 ** (term / REF_TERM))
    return price_book(inp, gsu_h, weights)


def cap_levels() -> dict[str, dict[str, float]]:
    """{cap level: {archetype: GSU/h under that cap}} from the C8 artifact, or the uncapped level only."""
    if artifact_exists("powercap.json"):
        pc = read_artifact("powercap.json")
        return {str(k): v["gsu_h"] for k, v in pc["levels"].items()}
    return {}


def main() -> dict:
    arch = load_archetypes()
    ids = list(arch)
    gsu_h = {a: d["mean"] for a, d in arch.items()}
    weights = book_weights(ids)
    T0 = int(param("risk_params", "lease.term_months"))
    m0 = param("risk_params", "residual.market_residual_frac")
    base = price_at(gsu_h, weights, T0, m0)
    keys = ("gsu_h", "gsu_month", "g_T", "p_fail_T", "ev_T", "B", "r", "reserve_m", "effective_m", "flat",
            "diff_m", "diff_term")
    per_archetype = [{"id": a, "name": arch[a]["name"], **{k: base["per_archetype"][a][k] for k in keys}}
                     for a in ids]
    for p in per_archetype:
        # at the archetype mean the card is expected to fail within the term: the marginal GSU no longer
        # lowers E[V_T], so r ~ 0 and the card's value is recovered through the base rent (DECISIONS.md, C4)
        p["saturated"] = p["p_fail_T"] > 0.95
    caps = {"1.0": gsu_h, **cap_levels()}
    grid = []
    terms = [int(t) for t in param("risk_params", "book.terms_months")]
    for cap, q in caps.items():
        for T in terms:
            for m in M_BAR_GRID:
                pb = price_at(q, weights, T, m)
                for a in ids:
                    p = pb["per_archetype"][a]
                    grid.append({"archetype": a, "term": T, "m_bar": m, "cap": float(cap),
                                 **{k: p[k] for k in ("gsu_h", "B", "r", "reserve_m", "effective_m", "flat",
                                                      "diff_m", "diff_term", "p_fail_T")}})
    order = sorted(ids, key=lambda a: gsu_h[a])
    cool, hot = order[0], order[-1]
    pa = base["per_archetype"]
    out = {
        "defaults": {"cost_usd": param("risk_params", "asset.cost_usd"), "term_months": T0, "m_bar": m0,
                     "annual_yield": param("risk_params", "lease.annual_yield"),
                     "utilisation": param("risk_params", "lease.utilisation"),
                     "salvage_frac": param("risk_params", "residual.salvage_frac"),
                     "lambda_per_gsu": param("wear_params", "condition_factor.lambda_per_gsu"),
                     "flat": base["flat"], "ev_T_pool": base["ev_T_pool"], "pool_weights": weights},
        "per_archetype": per_archetype,
        "headline": {"cool": cool, "hot": hot, "cool_saves_term": pa[cool]["diff_term"],
                     "hot_pays_more_term": -pa[hot]["diff_term"], "lessor_yield": param("risk_params", "lease.annual_yield"),
                     "text": (f"{arch[cool]['name']} saves ${pa[cool]['diff_term']:,.0f} over {T0} months; "
                              f"{arch[hot]['name']} pays ${-pa[hot]['diff_term']:,.0f} more; lessor still earns "
                              f"{100 * param('risk_params', 'lease.annual_yield'):.0f}%.")},
        "grid_axes": {"archetype": ids, "term": terms, "m_bar": M_BAR_GRID, "cap": [float(c) for c in caps]},
        "grid": grid,
        "notes": {"flat": "Flat rent: one rent for everyone, no reserve, priced on the book-weighted archetype mix.",
                  "diff": "diff_m = flat - effective monthly cost (> 0: the lessee pays less than flat); "
                          "diff_term = diff_m x term, undiscounted as in the shortlist.",
                  "m_bar": "m_bar is the 36-month market residual; a T-month lease uses m_bar^(T/36)."},
    }
    write_artifact("pricer.json", out, seed=None,
                   inputs=["artifacts/archetypes.json", "artifacts/calibration/titan_aft.json",
                           "configs/risk_params.yaml", "configs/wear_params.yaml", "configs/lessees.yaml"])
    for p in per_archetype:
        print(f"{p['id']:13s} GSU/h {p['gsu_h']:.2f}  B {p['B']:8.2f}  r {p['r']:.4f}  reserve {p['reserve_m']:7.2f}"
              f"  effective {p['effective_m']:8.2f}  flat {p['flat']:.2f}  diff/term {p['diff_term']:9.0f}")
    print(out["headline"]["text"])
    return out


if __name__ == "__main__":
    np.seterr(all="ignore")
    main()
