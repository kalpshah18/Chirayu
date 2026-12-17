"""Detector tests (PLAN §5 B1). Behaviour changed from the pre-finale detector:
1-minute resampling, Huber fit with MAD sigma, CUSUM that resets after every alarm,
and false alarms counted as merged episodes rather than alarming samples."""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from attacks.inject import AttackSpec, inject
from data.synth import make_synthetic_node_month
from ledger.divergence import (
    calibrate,
    check_calibration,
    cusum,
    episodes,
    fit_divergence,
    gap_alarm,
    resample_minutes,
    zscores,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = sorted((ROOT / "tests" / "fixtures" / "summit").glob("sample_*.parquet"))


def _tuned() -> dict:
    p = ROOT / "artifacts" / "tamper" / "summary.json"
    if not p.exists():
        return {"h": 20.0, "sigma_floor_w": 0.0}
    return json.loads(p.read_text())


def _tuned_h() -> float:
    return float(_tuned()["h"])


def _floor() -> float:
    return float(_tuned().get("sigma_floor_w", 0.0))


def _synthetic_minutes(seed=1, days=2):
    df = make_synthetic_node_month(n_steps=days * 8640, seed=seed)
    df["timestamp"] = pd.to_datetime(df["timestamp"]).dt.tz_localize(None)
    return resample_minutes(df)


def test_cusum_resets_after_alarm():
    z = np.full(40, 2.0)  # constant shift: s_hi grows by 1.5 per step with k = 0.5
    s_hi, s_lo, alarm = cusum(z, k=0.5, h=5.0)
    idx = np.flatnonzero(alarm)
    assert idx.tolist() == [3, 7, 11, 15, 19, 23, 27, 31, 35, 39]  # 1.5 * 4 = 6 > 5, then reset
    assert s_hi[3] == pytest.approx(6.0)
    assert s_hi[4] == pytest.approx(1.5)  # restarted from zero after the alarm
    assert np.all(s_lo == 0.0)


def test_cusum_skips_missing_minutes():
    z = np.array([2.0, np.nan, np.nan, 2.0, 2.0, 2.0])
    s_hi, _, _ = cusum(z, k=0.5, h=100.0)
    assert s_hi.tolist() == [1.5, 1.5, 1.5, 3.0, 4.5, 6.0]


def test_episode_counting_merges_alarms_under_30_minutes():
    alarm = np.zeros(300, dtype=bool)
    alarm[[0, 10, 39, 80, 81, 200, 229, 260]] = True
    assert episodes(alarm, merge_minutes=30) == [(0, 39), (80, 81), (200, 229), (260, 260)]
    assert episodes(np.zeros(10, dtype=bool)) == []


def test_power_spoof_k06_detected_on_synthetic_fixture():
    m = _synthetic_minutes(seed=2)
    fit = calibrate(m.iloc[:1440], None, sigma_floor=_floor())
    assert check_calibration(fit).ok
    attacked, _ = inject(m, AttackSpec("underreport_load", 0.6), 1440 + 300, 1440 + 660)
    z = zscores(fit, attacked)
    z[:1440] = np.nan
    _, _, alarm = cusum(z, 0.5, _tuned_h())
    hits = np.flatnonzero(alarm[1740:2100])
    assert hits.size > 0 and hits[0] <= 60


def test_clean_synthetic_fixture_has_no_alarms_at_tuned_h():
    m = _synthetic_minutes(seed=3)
    fit = calibrate(m.iloc[:1440], None, sigma_floor=_floor())
    z = zscores(fit, m)
    z[:1440] = np.nan
    _, _, alarm = cusum(z, 0.5, _tuned_h())
    assert len(episodes(alarm)) == 0


def test_gap_check_flags_dropped_data():
    m = _synthetic_minutes(seed=4, days=1)
    attacked, mask = inject(m, AttackSpec("drop_data", 0.0), 100, 160)
    assert gap_alarm(attacked)[mask].all()
    assert not gap_alarm(attacked)[~mask].any()


@pytest.mark.skipif(not FIXTURES, reason="Summit sample fixture missing")
def test_real_summit_sample_calibrates_and_catches_k06():
    for path in FIXTURES:
        m = resample_minutes(pd.read_parquet(path))
        fit = fit_divergence(m.iloc[:1440])
        assert 0.8 <= fit.beta <= 1.5
        t = _tuned()
        gains = (t["fleet_gains"]["beta"], t["fleet_gains"]["gamma"]) if "fleet_gains" in t else None
        fit = calibrate(m.iloc[:1440], gains, sigma_floor=_floor(), gain_mode=t.get("gain_mode", "own"))
        # attack the busiest 6 h after calibration: at idle a spoof hides almost no wear (and no watts)
        load = m["gpu_sum"].rolling(360).mean().to_numpy()
        end = int(np.nanargmax(load[1560 + 359:])) + 1560 + 360
        start = end - 360
        attacked, _ = inject(m, AttackSpec("underreport_load", 0.6), start, end)
        z = zscores(fit, attacked)
        z[:1440] = np.nan
        _, _, alarm = cusum(z, 0.5, _tuned_h())
        assert alarm[start:end].any()
