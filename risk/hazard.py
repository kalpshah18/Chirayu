"""GSU as an accelerated-life clock (PLAN §4.1).

A card's age is its accumulated GSU, g. Survival in GSU is Weibull,

    S(g) = exp(-(g/eta)^kappa),    p_f(g) = 1 - S(g),

with the shape kappa from the Weibull AFT fit on Titan
(artifacts/calibration/titan_aft.json) and the scale eta anchored to an
annual failure probability ``a`` of a card run at 1 GSU/h for U hours a year.

Anchor horizon. The plan's formula eta = U / (-ln(1-a))^(1/kappa) anchors the
first year. With kappa ~ 4 (Titan) that year-one anchor implies a 93%
failure probability over a 36-month term at 1 GSU/h, which contradicts the
very ``a`` = 3%/yr it is built from and the 9.1%/yr Llama 3 ceiling. We
therefore read ``a`` as the average annual failure probability over an
anchor horizon of ``h`` years (base: the 3-year lease term):
S(h U) = (1-a)^h, i.e. eta = h U / (-h ln(1-a))^(1/kappa). With h = 1 this
is the plan's formula exactly. Logged in docs/finale/DECISIONS.md (C4).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Weibull:
    kappa: float
    eta: float

    def survival(self, g):
        g = np.maximum(np.asarray(g, dtype=float), 0.0)
        return np.exp(-np.power(g / self.eta, self.kappa))

    def p_fail(self, g):
        return 1.0 - self.survival(g)

    def d_survival(self, g):
        """S'(g) = -(kappa/eta) (g/eta)^(kappa-1) S(g)."""
        g = np.maximum(np.asarray(g, dtype=float), 0.0)
        return -(self.kappa / self.eta) * np.power(g / self.eta, self.kappa - 1.0) * self.survival(g)


def eta_from_annual(kappa: float, annual_fail: float, hours_per_year: float, horizon_years: float = 3.0) -> float:
    """Scale such that a card at 1 GSU/h has S(h U) = (1 - a)^h."""
    if not 0.0 < annual_fail < 1.0:
        raise ValueError("annual failure probability must be in (0, 1)")
    cum_hazard = -horizon_years * np.log1p(-annual_fail)
    return float(horizon_years * hours_per_year / cum_hazard ** (1.0 / kappa))


def default_weibull(kappa: float | None = None, annual_fail: float | None = None,
                    horizon_years: float | None = None) -> Weibull:
    from tools.artifacts import artifact_exists, param, read_artifact

    if kappa is None:
        if artifact_exists("calibration/titan_aft.json"):
            kappa = read_artifact("calibration/titan_aft.json")["kappa"]["est"]
        else:  # pragma: no cover - only before analysis.titan_aft has ever run
            raise FileNotFoundError("run `python -m analysis.titan_aft` first")
    a = annual_fail if annual_fail is not None else param("wear_params", "survival.annual_failure_prob_a")
    u = param("wear_params", "survival.utilisation_hours_per_year")
    h = horizon_years if horizon_years is not None else param("wear_params", "survival.anchor_horizon_years")
    return Weibull(kappa=float(kappa), eta=eta_from_annual(float(kappa), a, u, h))
