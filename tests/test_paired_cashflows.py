from dataclasses import replace

import numpy as np
import pytest

from risk.market import default_market
from risk.montecarlo import default_economics
from risk.paired_cashflows import (
    Cohort,
    Scenario,
    failure_clock,
    quote_rents,
    reserve_settlement,
    simulate_cashflows,
    summarize,
)


def test_reserve_zero_wear_refund_and_cap():
    retained, refund = reserve_settlement(np.array([0, 4, 10]), np.array([2, 2, 2]), 3, 2)
    np.testing.assert_array_equal(retained, [0, 6, 6])
    np.testing.assert_array_equal(refund, [6, 0, 0])
    np.testing.assert_array_equal(retained + refund, [6, 6, 6])
    np.testing.assert_array_equal(failure_clock([0, 8], 4, 0), [4, 4])
    np.testing.assert_array_equal(failure_clock([0, 8], 4, 1), [0, 8])


def small_pool(annual_pd, credit):
    base = default_economics()
    eco = replace(base, pd_annual=annual_pd, noise_sigma=0, rho=0,
                  weibull=replace(base.weibull, eta=np.inf))
    cohorts = [Cohort("one", 28, np.array([0.5]))]
    flows = simulate_cashflows(cohorts, eco, default_market(), term=4, observe=2, cost=30_000,
                              n_paths=200, seed=7, tariff=1, deposit=100,
                              cover_strike=12_000, cover_limit=12_000, scenario=Scenario(credit=credit))
    return eco, flows


def test_constant_wear_and_no_default_or_failure():
    eco, flows = small_pool(0, "obligor")
    assert flows.failure_count == 0
    assert np.all(flows.defaulted_cost == 0)
    assert np.all(flows.active[:, 1:] == 28)
    assert np.count_nonzero(flows.asset[:, :-1]) == 0
    np.testing.assert_allclose(flows.retained["pooled_escrow"], flows.retained["conditional_escrow"])
    pv = (1 + eco.annual_yield / 12) ** -np.arange(5)
    notional = 28 * 30_000
    rents = quote_rents(flows, pv, notional)
    rows, losses, _ = summarize(flows, flows, rents, pv, notional, 28, 100, 0.005)
    np.testing.assert_array_equal(losses["flat"], losses["information"])
    for row in rows.values():
        assert row["pricing_npv_usd"] == pytest.approx(0, abs=1e-8)
        assert row["irr_expected_receipts_pct"] == pytest.approx(100 * ((1 + eco.annual_yield / 12) ** 12 - 1))
        assert row["escrow_contributed_usd_per_gpu"] == pytest.approx(
            row["refunded_usd_per_gpu"] + row["retained_usd_per_gpu"])


def test_group_default_timing_and_exposure_across_chunks():
    _, grouped = small_pool(0.7, "obligor")
    assert set(grouped.defaulted_cost) == {0, 28 * 30_000}
    for path in np.flatnonzero(grouped.defaulted_cost):
        sale = np.flatnonzero(grouped.asset[path])
        assert len(sale) == 1
        month = sale[0]
        assert np.all(grouped.active[path, 1:month] == 28)
        assert np.all(grouped.active[path, month:] == 0)
        assert (grouped.retained["conditional_escrow"][path].sum()
                + grouped.refunds["conditional_escrow"][path].sum()) == pytest.approx((month - 1) * 28 * 100)
    _, leased = small_pool(0.7, "lease")
    assert np.any((leased.defaulted_cost > 0) & (leased.defaulted_cost < 28 * 30_000))
