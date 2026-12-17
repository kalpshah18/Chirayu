"""Pricing engine tests (PLAN §5 C4). Behaviour changed from the pre-finale engine:
market value at lease end is K m_T (not the PV of rent over the term), the reserve
derivative is analytic at the expected end-of-term age, and the flat rent is priced
on the pool prior with no reserve (the old 1.5 x max "worst case" is gone)."""
import json
from pathlib import Path

import numpy as np
import pytest

from risk.hazard import Weibull, eta_from_annual
from risk.pricing import (
    PricingInputs,
    price_archetype,
    price_book,
    pv_of_lease,
    reserve_rate,
    titan_mode_rents,
)
from risk.residual import (
    ResidualModel,
    d_expected_residual_dg,
    expected_residual,
    fit_lambda_from_haircut,
)

ROOT = Path(__file__).resolve().parents[1]


def _inputs(term=36):
    w = Weibull(kappa=4.0, eta=eta_from_annual(4.0, 0.03, 7446.0, 3.0))
    lam = fit_lambda_from_haircut(20000, 0.20)
    return PricingInputs(cost=30_000.0, term_months=term, annual_yield=0.12, m_bar=0.40,
                         model=ResidualModel(lam=lam, salvage=0.05, weibull=w))


@pytest.mark.parametrize("q", [0.5, 1.0, 1.6])
@pytest.mark.parametrize("term", [24, 36])
def test_pv_round_trip_returns_cost(q, term):
    inp = _inputs(term)
    p = price_archetype(inp, q)
    pv = pv_of_lease(inp, p["B"], p["r"], p["gsu_month"], p["ev_T"])
    assert pv == pytest.approx(inp.cost, abs=1e-6)


def test_reserve_rate_positive():
    inp = _inputs()
    for q in (0.3, 1.0, 2.0):
        assert price_archetype(inp, q)["r"] > 0


def test_analytic_derivative_matches_finite_difference():
    inp = _inputs()
    g, eps = 22_000.0, 1e-2
    fd = (expected_residual(inp.m_T, g + eps, inp.model) - expected_residual(inp.m_T, g - eps, inp.model)) / (2 * eps)
    assert float(d_expected_residual_dg(inp.m_T, g, inp.model)) == pytest.approx(float(fd), rel=1e-6)
    assert reserve_rate(inp, g) > 0


def test_effective_cost_ordered_cool_flat_hot():
    inp = _inputs()
    book = price_book(inp, {"cool": 0.7, "mid": 1.0, "hot": 1.4}, {"cool": 0.3, "mid": 0.4, "hot": 0.3})
    pa = book["per_archetype"]
    assert pa["cool"]["effective_m"] < book["flat"] < pa["hot"]["effective_m"]
    assert pa["cool"]["diff_term"] > 0 > pa["hot"]["diff_term"]


def test_titan_mode_golden_matches_shortlist():
    res = json.loads((ROOT / "analysis" / "out" / "results.json").read_text())
    surv = res["survival_by_cage"]
    pf = {c: 1 - surv[c]["surv_3y"] for c in ("0", "1", "2")}
    w = {c: surv[c]["n_gpus"] for c in ("0", "1", "2")}
    rents = titan_mode_rents(pf, w)
    for c, target in (("0", 790), ("1", 803), ("2", 827), ("flat", 810)):
        assert rents[c] == pytest.approx(target, abs=1.0)
    # and to the cent against the shortlist's own computation
    for c in ("0", "1", "2"):
        assert rents[c] == pytest.approx(res["pricing"][c]["rent"], abs=1e-6)
    assert rents["flat"] == pytest.approx(res["pricing"]["flat"]["rent"], abs=1e-6)


def test_more_wear_lower_residual():
    inp = _inputs()
    ev = expected_residual(inp.m_T, np.array([0.0, 10_000.0, 30_000.0]), inp.model)
    assert ev[0] > ev[1] > ev[2] > 0
