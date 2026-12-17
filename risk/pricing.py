"""Lease pricing with a GSU wear reserve (PLAN §4.2).

Per archetype (expected GSU/h ``q``):

    E[GSU_m] = q x 730 h x utilisation,      g_T = T E[GSU_m]
    r = -(1+y_m)^-T dE[V_T]/dg |_(g = g_T)            (reserve, USD per GSU)
    K = B a(T, y_m) + sum_m r E[GSU_m] / (1+y_m)^m + E[V_T | g_T] / (1+y_m)^T

Flat rent (the "no data" lessor): one rent F for everyone, no reserve, priced
on the pool prior, i.e. the book-weighted mix of archetypes:

    K = F a(T, y_m) + sum_j w_j E[V_T | g_T,j] / (1+y_m)^T

Effective monthly cost of a lessee = B + r E[GSU_m]. Difference vs flat per
month = F - effective; over the term = 36 x that (undiscounted, as in the
shortlist).

Titan mode (golden test): cage -> p_f directly, lambda = 0, no reserve,
M_T = 0.30 K, s = 0.05/0.30, K = $30k, y = 12%, T = 36. It reproduces the
shortlist rents $790 / $803 / $827 and flat $810.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np

from .hazard import Weibull, default_weibull
from .residual import ResidualModel, d_expected_residual_dg, expected_residual


@dataclass(frozen=True)
class PricingInputs:
    cost: float               # K, USD
    term_months: int          # T
    annual_yield: float       # y (monthly compounding, y_m = y / 12)
    m_bar: float              # market residual fraction at the end of the term
    model: ResidualModel
    utilisation: float = 0.85
    hours_per_month: float = 730.0

    @property
    def y_m(self) -> float:
        return self.annual_yield / 12.0

    @property
    def m_T(self) -> float:
        return self.cost * self.m_bar

    def discount(self, months) -> np.ndarray:
        return (1.0 + self.y_m) ** -np.asarray(months, dtype=float)

    def annuity(self) -> float:
        return float(np.sum(self.discount(np.arange(1, self.term_months + 1))))

    def gsu_per_month(self, gsu_per_hour: float) -> float:
        return gsu_per_hour * self.hours_per_month * self.utilisation


def default_inputs(term_months: int | None = None, m_bar: float | None = None,
                   weibull: Weibull | None = None, lam: float | None = None) -> PricingInputs:
    from tools.artifacts import param

    return PricingInputs(
        cost=param("risk_params", "asset.cost_usd"),
        term_months=int(term_months or param("risk_params", "lease.term_months")),
        annual_yield=param("risk_params", "lease.annual_yield"),
        m_bar=m_bar if m_bar is not None else param("risk_params", "residual.market_residual_frac"),
        model=ResidualModel(lam=lam if lam is not None else param("wear_params", "condition_factor.lambda_per_gsu"),
                            salvage=param("risk_params", "residual.salvage_frac"),
                            weibull=weibull or default_weibull()),
        utilisation=param("risk_params", "lease.utilisation"),
        hours_per_month=param("risk_params", "lease.hours_per_month"),
    )


def solve_base_rent(inp: PricingInputs, reserve_rate: float, gsu_month: float, ev_T: float) -> float:
    """Closed form for B in K = B a + sum_m r E[GSU_m] d_m + E[V_T] d_T."""
    months = np.arange(1, inp.term_months + 1)
    reserve_pv = reserve_rate * gsu_month * float(np.sum(inp.discount(months)))
    terminal_pv = ev_T * float(inp.discount(inp.term_months))
    return (inp.cost - reserve_pv - terminal_pv) / inp.annuity()


def pv_of_lease(inp: PricingInputs, base_rent: float, reserve_rate: float, gsu_month: float, ev_T: float) -> float:
    months = np.arange(1, inp.term_months + 1)
    d = inp.discount(months)
    return float(np.sum((base_rent + reserve_rate * gsu_month) * d) + ev_T * inp.discount(inp.term_months))


def reserve_rate(inp: PricingInputs, g_T: float) -> float:
    return float(-inp.discount(inp.term_months) * d_expected_residual_dg(inp.m_T, g_T, inp.model))


def price_archetype(inp: PricingInputs, gsu_per_hour: float) -> dict:
    gm = inp.gsu_per_month(gsu_per_hour)
    g_T = gm * inp.term_months
    ev_T = float(expected_residual(inp.m_T, g_T, inp.model))
    r = reserve_rate(inp, g_T)
    B = solve_base_rent(inp, r, gm, ev_T)
    return {"gsu_h": gsu_per_hour, "gsu_month": gm, "g_T": g_T, "p_fail_T": float(inp.model.weibull.p_fail(g_T)),
            "ev_T": ev_T, "B": B, "r": r, "reserve_m": r * gm, "effective_m": B + r * gm}


def flat_rent(inp: PricingInputs, gsu_per_hour: list[float], weights: list[float]) -> dict:
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    g_T = np.array([inp.gsu_per_month(q) * inp.term_months for q in gsu_per_hour])
    ev_pool = float(np.sum(w * expected_residual(inp.m_T, g_T, inp.model)))
    F = solve_base_rent(inp, 0.0, 0.0, ev_pool)
    return {"flat": F, "ev_T_pool": ev_pool}


def price_book(inp: PricingInputs, archetypes: dict[str, float], weights: dict[str, float]) -> dict:
    """Per-archetype B, r, reserve, effective cost, flat rent and differences."""
    ids = list(archetypes)
    flat = flat_rent(inp, [archetypes[i] for i in ids], [weights[i] for i in ids])
    out = {}
    for i in ids:
        p = price_archetype(inp, archetypes[i])
        p["flat"] = flat["flat"]
        p["diff_m"] = flat["flat"] - p["effective_m"]     # > 0: the lessee pays less than flat
        p["diff_term"] = p["diff_m"] * inp.term_months
        out[i] = p
    return {"per_archetype": out, "flat": flat["flat"], "ev_T_pool": flat["ev_T_pool"]}


# ---- Titan mode (golden test) ---------------------------------------------------------------

def titan_mode_rents(p_fail_by_cage: dict[str, float], weights: dict[str, float], cost: float = 30_000.0,
                     annual_yield: float = 0.12, term_months: int = 36, healthy_frac: float = 0.30,
                     salvage_frac_of_cost: float = 0.05) -> dict:
    """Same engine with cage -> p_f, lambda = 0 and no reserve (PLAN §4.2 golden check)."""
    inp = PricingInputs(cost=cost, term_months=term_months, annual_yield=annual_yield, m_bar=healthy_frac,
                        model=ResidualModel(lam=0.0, salvage=salvage_frac_of_cost / healthy_frac, weibull=None))
    ev = {c: float(expected_residual(inp.m_T, 0.0, inp.model, p_fail=pf)) for c, pf in p_fail_by_cage.items()}
    rents = {c: solve_base_rent(inp, 0.0, 0.0, ev[c]) for c in ev}
    w = np.array([weights[c] for c in ev], dtype=float)
    ev_pool = float(np.sum(w / w.sum() * np.array(list(ev.values()))))
    rents["flat"] = solve_base_rent(inp, 0.0, 0.0, ev_pool)
    return rents


def with_m_bar(inp: PricingInputs, m_bar: float) -> PricingInputs:
    return replace(inp, m_bar=m_bar)
