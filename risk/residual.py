"""Residual value given wear (PLAN §4.2).

    E[V_T | g] = M_T [ C(g) S(g) + (1 - S(g)) s ]

M_T = K m_T is the market value of a healthy card at the end of the term,
C(g) = exp(-lambda g) the condition (resale haircut) factor, S(g) the GSU
survival curve (risk/hazard.py) and s the salvage value of a failed card as a
fraction of M_T.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .hazard import Weibull


@dataclass(frozen=True)
class ResidualModel:
    lam: float          # lambda in C(g) = exp(-lambda g), per GSU
    salvage: float      # s, fraction of M_T
    weibull: Weibull | None  # None: survival handled by an explicit p_fail (Titan mode)


def fit_lambda_from_haircut(hours: float, haircut: float, gsu_per_hour: float = 1.0) -> float:
    """lambda such that C(hours x gsu_per_hour) = 1 - haircut."""
    g = hours * gsu_per_hour
    if g <= 0 or not 0.0 < haircut < 1.0:
        raise ValueError("invalid calibration inputs")
    return float(-np.log1p(-haircut) / g)


def condition_factor(g, lam: float):
    return np.exp(-lam * np.asarray(g, dtype=float))


def expected_residual(m_T, g, model: ResidualModel, p_fail=None):
    """E[V_T | g]. ``p_fail`` overrides the Weibull (Titan mode: cage -> p_f)."""
    c = condition_factor(g, model.lam)
    surv = 1.0 - np.asarray(p_fail, dtype=float) if p_fail is not None else model.weibull.survival(g)
    return np.asarray(m_T, dtype=float) * (c * surv + (1.0 - surv) * model.salvage)


def d_expected_residual_dg(m_T, g, model: ResidualModel):
    """Analytic dE[V_T]/dg = M_T [C' S + C S' - s S'], C' = -lambda C."""
    c = condition_factor(g, model.lam)
    surv = model.weibull.survival(g)
    d_surv = model.weibull.d_survival(g)
    return np.asarray(m_T, dtype=float) * (-model.lam * c * surv + c * d_surv - model.salvage * d_surv)
