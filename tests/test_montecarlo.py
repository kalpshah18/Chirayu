"""Book Monte Carlo (PLAN §5 C5): convergence, the zero-risk limit, and the reserve account."""
from dataclasses import replace

import numpy as np
import pytest

from risk.book import build_book, load_archetypes, price_table, run_mc, to_leases
from risk.hazard import Weibull
from risk.market import MarketModel, default_market
from risk.montecarlo import Leases, McConfig, default_economics, simulate


@pytest.fixture(scope="module")
def book():
    arch = load_archetypes()
    prices = price_table(arch, [24, 36])
    leases = build_book(arch)
    return arch, to_leases(leases[::5], prices, list(arch))  # 100 leases, every lessee represented


def test_convergence_20k_vs_100k(book):
    arch, leases = book
    eco, mkt = default_economics(), default_market()
    el20 = run_mc(leases, arch, eco, mkt, n_paths=20_000).pool_loss.mean()
    el100 = run_mc(leases, arch, eco, mkt, n_paths=100_000).pool_loss.mean()
    assert abs(el20 - el100) / el100 < 0.02


def test_zero_vol_no_failure_no_default_gives_zero_loss():
    flat_market = MarketModel(drift_normal=0.0, vol_normal=0.0, drift_shock=0.0, vol_ratio_shock=1.0,
                              p_stay_normal=0.95, p_stay_shock=0.7)
    eco = replace(default_economics(), lam=0.0, weibull=Weibull(kappa=4.0, eta=1e12))
    n, K = 40, 30_000.0
    term = np.array([24, 36] * (n // 2))
    rv = K * eco.m_bar ** (term / 36)                       # the residual priced = the market value
    leases = Leases(cost=np.full(n, K), term=term, arch=np.zeros(n, dtype=int), rent=np.full(n, 800.0),
                    reserve_rate=np.zeros(n),  # r = -dE[V]/dg = 0 when lambda = 0 and S = 1
                    rv=rv, gsu_month=np.full(n, 600.0), g_bar=600.0 * term)
    res = simulate(leases, [np.array([0.5, 1.0, 2.0])], eco, flat_market, McConfig(n_paths=2_000, defaults=False))
    assert np.max(np.abs(res.pool_loss)) < 1e-6
    assert res.fail_rate == 0.0


def test_reserves_never_increase_loss_gross_pathwise(book):
    arch, leases = book
    eco, mkt = default_economics(), default_market()
    kw = dict(n_paths=5_000, reserve_accounting="gross")
    on = simulate(leases, [d["samples"] for d in arch.values()], eco, mkt, McConfig(reserves=True, **kw))
    off = simulate(leases, [d["samples"] for d in arch.values()], eco, mkt, McConfig(reserves=False, **kw))
    assert np.all(on.pool_loss <= off.pool_loss + 1e-9)


def test_reserves_do_not_increase_el_excess(book):
    # Under the default "excess" accounting the account is zero-mean around the priced wear, so it lowers EL
    # but is close to neutral in market-driven tail paths (VaR99 within 0.5%); see DECISIONS.md, C5.
    arch, leases = book
    eco, mkt = default_economics(), default_market()
    on = run_mc(leases, arch, eco, mkt, n_paths=20_000, reserves=True)
    off = run_mc(leases, arch, eco, mkt, n_paths=20_000, reserves=False)
    assert on.pool_loss.mean() <= off.pool_loss.mean()
    assert np.quantile(on.pool_loss, 0.99) <= 1.005 * np.quantile(off.pool_loss, 0.99)


def test_default_rate_matches_pd(book):
    arch, leases = book
    eco, mkt = default_economics(), default_market()
    res = run_mc(leases, arch, eco, mkt, n_paths=20_000)
    pd_T = 1 - (1 - eco.pd_annual) ** (leases.term / 12.0)
    assert res.default_rate == pytest.approx(pd_T.mean(), rel=0.05)
