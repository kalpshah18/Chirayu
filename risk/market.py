"""Regime-switching log rental index shared across the book (PLAN §4.3 step 1).

Two regimes (normal / shock) with monthly Markov switching; in each month
log I moves by drift/12 + vol/sqrt(12) x N(0, 1) of the current regime.
The shock regime's vol is ``vol_ratio_shock`` x the normal vol. All paths
start in the normal regime with I_0 = 1. The market residual fraction at the
end of a T-month lease on path p is m_T(p) = m_bar x I_T(p) / I_0.

The free parameters (normal drift, shock drift, shock/normal vol ratio) are calibrated by
risk/calibrate_market.py to the *published dispersion of residual
estimates*, not to a price history: 5th-95th percentile of m_T ~ 0.10-0.70
with median ~ 0.40 at T = 36 months.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class MarketModel:
    drift_normal: float
    vol_normal: float
    drift_shock: float
    vol_ratio_shock: float
    p_stay_normal: float
    p_stay_shock: float

    @property
    def vol_shock(self) -> float:
        return self.vol_normal * self.vol_ratio_shock

    def simulate(self, n_months: int, n_paths: int, rng: np.random.Generator) -> np.ndarray:
        """log I, shape (n_paths, n_months + 1), log I_0 = 0."""
        log_i = np.zeros((n_paths, n_months + 1))
        shock = np.zeros(n_paths, dtype=bool)
        u = rng.random((n_paths, n_months))
        e = rng.standard_normal((n_paths, n_months))
        for m in range(n_months):
            stay = np.where(shock, self.p_stay_shock, self.p_stay_normal)
            shock = np.where(u[:, m] < stay, shock, ~shock)
            drift = np.where(shock, self.drift_shock, self.drift_normal) / 12.0
            vol = np.where(shock, self.vol_shock, self.vol_normal) / np.sqrt(12.0)
            log_i[:, m + 1] = log_i[:, m] + drift + vol * e[:, m]
        return log_i


def default_market() -> MarketModel:
    """Calibrated parameters from artifacts/calibration/market.json plus the fixed ones from config."""
    from tools.artifacts import artifact_exists, param, read_artifact

    if not artifact_exists("calibration/market.json"):
        raise FileNotFoundError("run `python -m risk.calibrate_market` first")
    p = read_artifact("calibration/market.json")["params"]
    return MarketModel(drift_normal=p["drift_normal"], vol_normal=param("risk_params", "market.vol_normal"),
                       drift_shock=p["drift_shock"], vol_ratio_shock=p["vol_ratio_shock"],
                       p_stay_normal=param("risk_params", "market.p_stay_normal"),
                       p_stay_shock=param("risk_params", "market.p_stay_shock"))
