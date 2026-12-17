"""Contract rules (PLAN §5 B3)."""
import numpy as np

from wear.billing import billed_gsu, fit_thermal, temperature_floor


def test_thermal_fit_recovers_slope_and_noise():
    rng = np.random.default_rng(0)
    p = rng.uniform(50, 300, 2000)
    t = 26.0 + 0.09 * p + rng.normal(0, 1.0, p.size)
    f = fit_thermal(t, p)
    assert abs(f["r"] - 0.09) < 0.005 and abs(f["t_in"] - 26.0) < 0.5
    assert 0.8 < f["sigma"] < 1.2


def test_floor_never_bills_below_power_implied_temperature():
    fit = {"t_in": 26.0, "r": 0.09, "sigma": 1.0}
    p = np.array([100.0, 200.0, 300.0])
    floor = 26.0 + 0.09 * p - 2.0
    lie = floor - 10.0
    assert np.allclose(temperature_floor(lie, p, fit, 2.0), floor)
    honest = floor + 3.0
    assert np.allclose(temperature_floor(honest, p, fit, 2.0), honest)


def test_alarm_bills_worst_case_and_gaps_bill_p95():
    assert billed_gsu(10.0, 100.0, 1.3, alarm=True) == 130.0
    assert billed_gsu(200.0, 100.0, 1.3, alarm=True) == 200.0
    assert billed_gsu(50.0, 100.0, 1.3, gap_hours=6.0) == 50.0 + 1.3 * 6.0
