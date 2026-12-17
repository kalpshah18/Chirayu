from types import SimpleNamespace

import numpy as np

from analysis.finale_decisions import worked_quote
from analysis.finale_escrow import Contract, escrow_terms
from analysis.finale_signals import allocate, inspection_truth
from tools.artifacts import read_artifact


def test_contract_default_before_reassessment_ignores_later_information_and_refunds():
    panel = SimpleNamespace(paid=np.array([[0, 5, 12, 35]], dtype=np.uint8),
                            paid_gsu=np.array([[0., 2000, 7_000, 38_000]]),
                            gsu_observed=np.array([[99999., 99999, 7_000, 11_000]]))
    policy = Contract("condition_reassessed", 150, 0.65, True, 50)
    early, last, refund = escrow_terms(panel, policy, np.full(4, 800), 800, 12, 0.25)
    np.testing.assert_allclose(early + last + refund, panel.paid * 150.0)
    np.testing.assert_allclose(early[0, :2], [0, 0])
    np.testing.assert_allclose(last[0, :2], [0, 243.75])
    assert early[0, 2] == 450
    assert (refund >= 0).all() and (last >= 0).all()


def test_inspections_respect_per_path_capacity_and_eligibility():
    scores = np.array([[1, 4, 3, 9], [2, 4, 3, 11]])
    eligible = np.array([[True, True, True, False], [True, True, False, False]])
    chosen = allocate(scores, eligible, 0.5, 2.5, np.zeros(scores.shape))
    np.testing.assert_array_equal(chosen, [[False, True, False, False], [False, True, False, False]])
    panel = SimpleNamespace(alive_before_return=np.array([[True, True, True]]), paid=np.array([[36, 35, 36]]),
                            terminal_value=np.array([[70., 70., 5.]]), market_at_return=np.full((1, 3), 100.),
                            alive_at_return=np.array([[True, True, False]]))
    _, adverse, recovery = inspection_truth(panel, 36, {"adverse_condition_haircut_fraction": .20,
                                                        "recoverable_haircut_fraction": .12})
    np.testing.assert_array_equal(adverse, [[True, True, True]])
    np.testing.assert_allclose(recovery, [[0.036, 0, 0]])


def test_worked_quote_break_evens_reconcile_cashflows():
    q = worked_quote(read_artifact("finale_validation.json"))
    assert round(q["condition_monthly_cash_usd"], 2) == 1039.40
    discount = (1 + q["monthly_discount_rate"]) ** -np.arange(1, q["term_months"] + 1)
    for kind, rate in (("nominal", np.ones(len(discount))), ("discounted", discount)):
        stress = q["break_even_gsu"][kind]
        refund = q["deposit_total_usd"] - q["tariff_usd_per_gsu"] * stress
        np.testing.assert_allclose(q["condition_monthly_cash_usd"] * rate.sum() - refund * rate[-1],
                                   q["flat_monthly_usd"] * rate.sum())
