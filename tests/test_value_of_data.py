"""Value-of-data helpers (PLAN §5 C6)."""
import numpy as np

from risk.tranching import attachment_point
from risk.value_of_data import counts_for, mixture_stats, weighted_quantile


def test_weighted_quantile_matches_plain_quantile_for_one_sample():
    x = np.random.default_rng(0).normal(size=10_001)
    assert abs(weighted_quantile([x], [1.0], 0.99) - np.quantile(x, 0.99)) < 0.01


def test_mixture_quantile_sits_between_components():
    rng = np.random.default_rng(1)
    a, b = rng.normal(0, 1, 50_000), rng.normal(5, 1, 50_000)
    q = weighted_quantile([a, b], [0.5, 0.5], 0.5)
    assert 0.0 < q < 5.0
    assert weighted_quantile([a, b], [1.0, 0.0], 0.99) == attachment_point(a, 0.01) or \
        abs(weighted_quantile([a, b], [1.0, 0.0], 0.99) - attachment_point(a, 0.01)) < 0.02


def test_ce_and_advance_are_complements():
    x = np.random.default_rng(2).gamma(2.0, 1e5, size=20_000)
    s = mixture_stats([x], [1.0], notional=1.5e7, exposure=3e6, pi=0.005)
    assert abs(s["ce"] + s["advance"] - 1.0) < 1e-12
    assert s["var99"] <= s["cvar99"]


def test_counts_sum_to_book_size():
    assert sum(counts_for([0.05, 0.25, 0.70], 500)) == 500
    assert counts_for([0.05, 0.25, 0.70], 500) == [25, 125, 350]
