"""Calibrates the rental-index model to the dispersion of published residual estimates
(PLAN §4.3 step 1, task C5).

Target, at T = 36 months: m_T = m_bar x I_T / I_0 has 5th / 50th / 95th
percentiles of ~0.10 / 0.40 / 0.70 (risk_params.yaml market.target_*). This is a
calibration to the published spread of residual estimates (lenders' 10-60%,
Silicon Data's ~80% for H100 in Nov 2026), not to a price history, and the
artifact says so. Common random numbers make the objective smooth. The median
is weighted 10x in the objective because pricing assumes m_bar.

Writes artifacts/calibration/market.json (parameters, achieved quantiles,
targets).
"""
from __future__ import annotations

import numpy as np
from scipy.optimize import minimize

from risk.market import MarketModel
from tools.artifacts import param, write_artifact

N_PATHS = 40_000


def quantiles(model: MarketModel, m_bar: float, term: int, seed: int) -> np.ndarray:
    log_i = model.simulate(term, N_PATHS, np.random.default_rng(seed))
    return np.quantile(m_bar * np.exp(log_i[:, term]), [0.05, 0.50, 0.95])


def main() -> dict:
    seed = int(param("risk_params", "monte_carlo.seed"))
    term = int(param("risk_params", "lease.term_months"))
    m_bar = param("risk_params", "residual.market_residual_frac")
    target = np.array([param("risk_params", f"market.target_m_T_{q}") for q in ("p05", "p50", "p95")])
    fixed = {"vol_normal": param("risk_params", "market.vol_normal"),
             "p_stay_normal": param("risk_params", "market.p_stay_normal"),
             "p_stay_shock": param("risk_params", "market.p_stay_shock")}

    def model(x):
        return MarketModel(drift_normal=x[0], vol_ratio_shock=1.0 + abs(x[1]), drift_shock=x[2], **fixed)

    def loss(x):
        q = quantiles(model(x), m_bar, term, seed)
        # the median is weighted 10x: pricing assumes m_bar, so the simulated median must sit on it
        return float(np.sum(np.array([1.0, 10.0, 1.0]) * (np.log(q) - np.log(target)) ** 2))

    best = None
    for x0 in ([0.05, 1.0, -0.60], [0.10, 0.5, -1.0], [0.0, 2.0, -0.3]):
        r = minimize(loss, np.array(x0), method="Nelder-Mead", options={"xatol": 1e-5, "fatol": 1e-10, "maxiter": 2000})
        if best is None or r.fun < best.fun:
            best = r
    mdl = model(best.x)
    q = quantiles(mdl, m_bar, term, seed)
    out = {
        "params": {"drift_normal": mdl.drift_normal, "drift_shock": mdl.drift_shock,
                   "vol_ratio_shock": mdl.vol_ratio_shock, "vol_shock": mdl.vol_shock, **fixed},
        "targets_m_T": {"p05": target[0], "p50": target[1], "p95": target[2]},
        "achieved_m_T": {"p05": float(q[0]), "p50": float(q[1]), "p95": float(q[2])},
        "term_months": term, "m_bar": m_bar, "n_paths": N_PATHS, "objective": float(best.fun),
        "note": "Calibrated to the published dispersion of 3-year H100 residual estimates (lenders 10-60%, "
                "Silicon Data ~80% in Nov 2026), not to a rental-price history.",
    }
    write_artifact("calibration/market.json", out, seed=seed, inputs=["configs/risk_params.yaml#market"])
    print("achieved m_T quantiles", np.round(q, 3), "targets", target, "params", np.round(best.x, 4))
    return out


if __name__ == "__main__":
    main()
