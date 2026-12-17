"""Lease-book Monte Carlo (PLAN §4.3, task C5). All values in USD.

Per lease i and path p:

1. Market: regime-switching log rental index shared by the book
   (risk/market.py); m_T(p) = m_bar_T I_T(p)/I_0, M_T = K m_T, where
   m_bar_T = m_bar^(T/36) (geometric depreciation; m_bar is the 36-month residual).
2. Wear: a persistent lease-level mean GSU/h q_i drawn from the archetype's
   empirical distribution (artifacts/archetypes.json), plus monthly lognormal
   noise; g_T is the sum over the term. The sum of T monthly draws is taken
   by its normal approximation, exact in mean and variance.
3. Failure: Bernoulli(p_f(g_T)) from the GSU Weibull (risk/hazard.py).
4. Value at the end of the term: V_T = M_T C(g_T) if the card survives, else s M_T.
5. Reserve: R_i = r_i g_T with data, 0 without.
6. Residual shortfall: max(0, RV_i - V_T - R_i^off), RV_i = the residual assumed
   at pricing. ``reserve_accounting``:
   - "excess" (default): R_i^off = r_i (g_T - g_bar_i). The expected reserve
     r_i g_bar_i is already counted as lessor income in the rent equation
     (risk/pricing.py), so only wear above (or below) the priced level moves
     the reserve available against the shortfall. This avoids counting the
     reserve twice (docs/finale/DECISIONS.md, C5).
   - "gross": R_i^off = r_i g_T (the plan's literal formula; kept for comparison).
7. Default: one-factor Gaussian copula, Z = sqrt(rho) F + sqrt(1-rho) eps, F the
   Gaussian score (rank-based, exactly N(0,1)) of the log index change over the
   term (a falling market lowers Z);
   default if Phi(Z) < PD_T; default month tau ~ U{1..T}. Loss =
   max(0, PV_tau(remaining rent + reserves + RV_i) - (1 - c_repo) V_tau - R_tau),
   R_tau the reserve-account balance held at tau (same accounting as step 6), with
   V_tau = K m_bar^(tau/36) (I_tau/I_0) C(g_tau) (0 if the card has already
   failed). A defaulted lease has no separate residual shortfall.
8. Pool loss L(p) = sum_i loss_i(p); no netting of gains across leases.

Sources can be switched off for loss attribution: market fixed at its median
path, condition at the archetype mean (no wear dispersion, expected-value
failure), no defaults.
"""
from __future__ import annotations

import argparse
import time
from dataclasses import dataclass, field

import numpy as np
from scipy.special import ndtr, ndtri

from .hazard import Weibull
from .market import MarketModel
from .residual import condition_factor

CHUNK = 50
CELLS_PER_CHUNK = 1_000_000


@dataclass
class Leases:
    """Vectorised lease book (one entry per lease)."""
    cost: np.ndarray        # K
    term: np.ndarray        # T, months
    arch: np.ndarray        # archetype index into ``samples``
    rent: np.ndarray        # base rent B (or flat rent F)
    reserve_rate: np.ndarray  # r (0 without data)
    rv: np.ndarray          # residual assumed at pricing
    gsu_month: np.ndarray   # E[GSU_m] used at pricing
    g_bar: np.ndarray       # E[g_T] used at pricing

    def __len__(self) -> int:
        return len(self.cost)


@dataclass
class McConfig:
    n_paths: int = 20_000
    seed: int = 20261214
    market: bool = True
    condition: bool = True
    defaults: bool = True
    reserves: bool = True
    reserve_accounting: str = "excess"


@dataclass
class Economics:
    m_bar: float
    lam: float
    salvage: float
    weibull: Weibull
    annual_yield: float
    utilisation: float
    hours_per_month: float
    noise_sigma: float
    pd_annual: float
    rho: float
    repo_cost: float
    ref_term: int = 36      # m_bar is the residual at ref_term months; m_bar_T = m_bar^(T/ref_term)


@dataclass
class McResult:
    pool_loss: np.ndarray               # (n_paths,)
    lease_mean_loss: np.ndarray         # (n_leases,)
    lease_mean_shortfall: np.ndarray
    lease_mean_default: np.ndarray
    default_rate: float
    fail_rate: float
    extras: dict = field(default_factory=dict)

    def stats(self, notional: float) -> dict:
        L = self.pool_loss
        var = float(np.quantile(L, 0.99))
        tail = L[L >= var]
        return {"el": float(L.mean()), "var99": var, "cvar99": float(tail.mean()) if tail.size else var,
                "el_pct": 100 * float(L.mean()) / notional, "var99_pct": 100 * var / notional,
                "cvar99_pct": 100 * (float(tail.mean()) if tail.size else var) / notional}


def _sample_archetype(u: np.ndarray, sorted_samples: np.ndarray) -> np.ndarray:
    """Inverse empirical CDF with linear interpolation."""
    n = len(sorted_samples)
    pos = u * (n - 1)
    lo = np.floor(pos).astype(int)
    hi = np.minimum(lo + 1, n - 1)
    w = pos - lo
    return sorted_samples[lo] * (1 - w) + sorted_samples[hi] * w


def simulate(leases: Leases, samples: list[np.ndarray], eco: Economics, market: MarketModel,
             cfg: McConfig) -> McResult:
    n, P = len(leases), cfg.n_paths
    t_max = int(leases.term.max())
    root = np.random.default_rng(cfg.seed)
    log_i = market.simulate(t_max, P, np.random.default_rng(root.integers(1 << 62)))
    if not cfg.market:
        log_i = np.broadcast_to(np.median(log_i, axis=0), log_i.shape).copy()
    # systematic factor for the copula: standardised log index change, per term
    f_by_term = {}
    raw_log_i = market.simulate(t_max, P, np.random.default_rng(root.integers(1 << 62))) if not cfg.market else log_i
    for T in np.unique(leases.term):
        # Gaussian score of the log index change: same ordering as the standardised change, but exactly
        # N(0, 1) so Phi(Z) < PD_T defaults at rate PD_T (the regime-switching index is not Gaussian)
        rank = np.argsort(np.argsort(raw_log_i[:, T], kind="stable"), kind="stable")
        f_by_term[int(T)] = ndtri((rank + 0.5) / P)
    pd_term = {int(T): 1.0 - (1.0 - eco.pd_annual) ** (T / 12.0) for T in np.unique(leases.term)}
    y_m = eco.annual_yield / 12.0
    noise_sd = np.sqrt(np.expm1(eco.noise_sigma ** 2))
    sorted_samples = [np.sort(np.asarray(s, dtype=float)) for s in samples]
    arch_mean = np.array([s.mean() for s in sorted_samples])

    pool = np.zeros(P)
    lease_mean = np.zeros(n)
    lease_short = np.zeros(n)
    lease_def = np.zeros(n)
    n_def, n_fail = 0.0, 0.0
    chunk = max(1, min(CHUNK, CELLS_PER_CHUNK // P))
    for c0 in range(0, n, chunk):
        idx = np.arange(c0, min(n, c0 + chunk))
        rng = np.random.default_rng([cfg.seed, c0])
        m = len(idx)
        K = leases.cost[idx][:, None]
        T = leases.term[idx]
        Tm = T[:, None].astype(float)
        hm = eco.hours_per_month * eco.utilisation
        # 2. wear
        if cfg.condition:
            q = np.empty((m, P))
            u = rng.random((m, P))
            for j, a in enumerate(leases.arch[idx]):
                q[j] = _sample_archetype(u[j], sorted_samples[a])
            z = rng.standard_normal((m, P))
            g_T = np.maximum(q * hm * (Tm + np.sqrt(Tm) * noise_sd * z), 0.0)
        else:
            g_T = np.broadcast_to((arch_mean[leases.arch[idx]] * hm * T)[:, None], (m, P)).copy()
        # 1. market at T (and at tau below)
        i_T = np.exp(log_i[:, T].T)                      # (m, P)
        M_T = K * (eco.m_bar ** (Tm / eco.ref_term)) * i_T
        # 3-4. failure and value
        pf = eco.weibull.p_fail(g_T)
        cond = condition_factor(g_T, eco.lam)
        if cfg.condition:
            u_f = rng.random((m, P))
            fails = u_f < pf
            v_T = np.where(fails, eco.salvage * M_T, M_T * cond)
        else:
            fails = np.zeros((m, P), dtype=bool)
            u_f = np.ones((m, P))
            v_T = M_T * (cond * (1 - pf) + pf * eco.salvage)
        # 5-6. reserve and shortfall
        r = leases.reserve_rate[idx][:, None] if cfg.reserves else np.zeros((m, 1))
        if cfg.reserve_accounting == "gross":
            offset = r * g_T
        else:
            offset = r * (g_T - leases.g_bar[idx][:, None])
        shortfall = np.maximum(0.0, leases.rv[idx][:, None] - v_T - offset)
        # 7. default
        if cfg.defaults:
            F = np.stack([f_by_term[int(t)] for t in T])
            zc = np.sqrt(eco.rho) * F + np.sqrt(1 - eco.rho) * rng.standard_normal((m, P))
            pdT = np.array([pd_term[int(t)] for t in T])[:, None]
            dflt = ndtr(zc) < pdT
            tau = np.floor(rng.random((m, P)) * Tm).astype(int) + 1          # U{1..T}
            frac = tau / Tm
            g_tau = g_T * frac
            failed_by_tau = fails & (u_f < eco.weibull.p_fail(g_tau))
            log_i_tau = log_i[np.arange(P)[None, :], tau]                     # (m, P)
            alive_tau = (~failed_by_tau) if cfg.condition else (1.0 - eco.weibull.p_fail(g_tau))
            v_tau = (alive_tau * K * eco.m_bar ** (tau / eco.ref_term) * np.exp(log_i_tau)
                     * condition_factor(g_tau, eco.lam))
            rem = Tm - tau
            ann = np.where(rem > 0, (1 - (1 + y_m) ** -rem) / y_m, 0.0)
            # contracted payments (rent + expected reserve) are owed whether or not the reserve account
            # is used; the account balance held at tau is a recovery, with the same accounting as step 6
            pay = leases.rent[idx][:, None] + leases.reserve_rate[idx][:, None] * leases.gsu_month[idx][:, None]
            exposure = pay * ann + leases.rv[idx][:, None] * (1 + y_m) ** -rem
            if cfg.reserve_accounting == "gross":
                held = r * g_tau
            else:
                held = r * (g_tau - leases.g_bar[idx][:, None] * frac)
            dloss = np.maximum(0.0, exposure - (1 - eco.repo_cost) * v_tau - held)
            loss = np.where(dflt, dloss, shortfall)
            n_def += float(dflt.sum())
            lease_def[idx] = np.where(dflt, dloss, 0.0).mean(axis=1)
        else:
            loss = shortfall
        n_fail += float(fails.sum())
        pool += loss.sum(axis=0)
        lease_mean[idx] = loss.mean(axis=1)
        lease_short[idx] = (loss if not cfg.defaults else np.where(dflt, 0.0, shortfall)).mean(axis=1)
    return McResult(pool_loss=pool, lease_mean_loss=lease_mean, lease_mean_shortfall=lease_short,
                    lease_mean_default=lease_def, default_rate=n_def / (n * P), fail_rate=n_fail / (n * P))


# ---- book-level entry point -------------------------------------------------------------------

def default_economics() -> Economics:
    from tools.artifacts import param

    from .hazard import default_weibull

    return Economics(
        m_bar=param("risk_params", "residual.market_residual_frac"),
        lam=param("wear_params", "condition_factor.lambda_per_gsu"),
        salvage=param("risk_params", "residual.salvage_frac"),
        weibull=default_weibull(),
        annual_yield=param("risk_params", "lease.annual_yield"),
        utilisation=param("risk_params", "lease.utilisation"),
        hours_per_month=param("risk_params", "lease.hours_per_month"),
        noise_sigma=param("wear_params", "monthly_noise.sigma_log"),
        pd_annual=param("risk_params", "credit.lessee_pd_annual"),
        rho=param("risk_params", "credit.copula_rho"),
        repo_cost=param("risk_params", "credit.repo_cost_frac"),
    )


def main() -> None:
    """Runs the book Monte Carlo and writes artifacts/book.json and artifacts/loss_attribution.json."""
    from .book import run_book

    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=None)
    a = ap.parse_args()
    t0 = time.time()
    run_book(n_paths=a.paths)
    print(f"montecarlo done in {time.time() - t0:.1f} s")


if __name__ == "__main__":
    main()
