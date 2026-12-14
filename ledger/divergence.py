"""Detector 1: power divergence against an independent witness (PLAN §4.5).

1. Resample reported and witness channels to 1-minute means.
2. Calibrate on the node's first 24 h with a Huber regression
   P_psu = alpha + beta * sum P_gpu + gamma * sum P_cpu.
3. sigma = 1.4826 x MAD of the calibration residuals.
4. Two-sided CUSUM on z = resid / sigma with allowance k = 0.5.
5. After an alarm both sums reset to 0. Alarms less than 30 min apart are
   merged into one episode; a clean false alarm is one episode.
6. The threshold h is tuned on tuning nodes only (eval/tamper_eval.py).

The fit is an offset-and-gain model, not an equality check: PSU input power
also carries memory, fans, network and conversion loss, and Summit's PSU
sums differ from facility meters by ~11% (Shin et al. SC21).

Calibration-quality check (replaces the old "assume the window is clean"):

- the 24 h window must have >= 90% of its minutes;
- the gains must be identifiable: the GPU-power spread (p95 - p5) must be
  >= ``MIN_GPU_SPREAD_W`` and both gains must lie in the physical band
  [0.8, 1.5] (AC input >= DC load, PSU efficiency >= ~67%). A node that sat
  near idle for its whole calibration day cannot identify beta and gamma
  (they are collinear); it falls back to the *fleet* gains (median over
  tuning nodes whose own fit passed) and Huber-fits only its offset alpha.
  The fallback is recorded per node (``fit.fallback``).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

GPU_POWER = [f"gpu{i}_power" for i in range(6)]
CPU_POWER = ["cpu0_power", "cpu1_power"]
PSU_POWER = ["ps0_input_power", "ps1_input_power"]
GPU_TEMP = [f"gpu{i}_core_temp" for i in range(6)]

try:  # numba is optional; the pure-Python loop gives identical results, just slower
    from numba import njit
except ImportError:  # pragma: no cover
    def njit(*a, **k):
        def wrap(f):
            return f
        return wrap(a[0]) if a and callable(a[0]) else wrap


@dataclass
class DivergenceFit:
    alpha: float
    beta: float
    gamma: float
    sigma: float
    n_minutes: int
    r2: float
    frac_beyond_6sigma: float
    gpu_spread_w: float = float("nan")
    fallback: bool = False
    sigma_mad: float = float("nan")   # 1.4826 x MAD before the floor
    sigma_floor: float = 0.0

    def predict(self, gpu_sum, cpu_sum):
        return self.alpha + self.beta * np.asarray(gpu_sum) + self.gamma * np.asarray(cpu_sum)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class CalibrationCheck:
    ok: bool
    reason: str


def resample_minutes(df: pd.DataFrame) -> pd.DataFrame:
    """1-min means of every numeric channel, plus the summed channels the detector uses.
    A minute with no reported GPU power (dropped data) stays NaN in ``gpu_sum``."""
    cols = [c for c in GPU_POWER + CPU_POWER + PSU_POWER + GPU_TEMP if c in df.columns]
    m = df.set_index("timestamp")[cols].resample("1min").mean()
    out = pd.DataFrame(index=m.index)
    out["gpu_sum"] = m[[c for c in GPU_POWER if c in m]].sum(axis=1, min_count=len([c for c in GPU_POWER if c in m]))
    out["cpu_sum"] = m[[c for c in CPU_POWER if c in m]].sum(axis=1, min_count=1) if any(c in m for c in CPU_POWER) else 0.0
    out["psu"] = m[[c for c in PSU_POWER if c in m]].sum(axis=1, min_count=len([c for c in PSU_POWER if c in m]))
    for c in cols:
        out[c] = m[c]
    return out.reset_index()


MIN_GPU_SPREAD_W = 250.0
GAIN_BAND = (0.8, 1.5)


def _calibration_frame(cal: pd.DataFrame) -> pd.DataFrame:
    d = cal[["gpu_sum", "cpu_sum", "psu"]].dropna()
    d = d[d["psu"] > 0]
    if len(d) < 60:
        raise ValueError("not enough clean minutes to calibrate the divergence model")
    return d


def _finish(d: pd.DataFrame, alpha: float, beta: float, gamma: float, fallback: bool) -> DivergenceFit:
    resid = d["psu"].to_numpy(float) - (alpha + beta * d["gpu_sum"].to_numpy(float) + gamma * d["cpu_sum"].to_numpy(float))
    mad = float(np.median(np.abs(resid - np.median(resid))))
    sigma = 1.4826 * mad if mad > 0 else (float(np.std(resid)) or 1.0)
    y = d["psu"].to_numpy(float)
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(np.sum(resid ** 2)) / ss_tot if ss_tot > 0 else float("nan")
    spread = float(np.percentile(d["gpu_sum"], 95) - np.percentile(d["gpu_sum"], 5))
    return DivergenceFit(alpha=alpha, beta=beta, gamma=gamma, sigma=sigma, n_minutes=len(d), r2=r2,
                         frac_beyond_6sigma=float(np.mean(np.abs(resid) > 6 * sigma)),
                         gpu_spread_w=spread, fallback=fallback)


def fit_divergence(cal: pd.DataFrame) -> DivergenceFit:
    """Per-node Huber fit (sklearn HuberRegressor) on 1-minute calibration data."""
    from sklearn.linear_model import HuberRegressor

    d = _calibration_frame(cal)
    x = d[["gpu_sum", "cpu_sum"]].to_numpy(dtype=float) / 1000.0
    y = d["psu"].to_numpy(dtype=float) / 1000.0
    hub = HuberRegressor(epsilon=1.35, alpha=0.0, max_iter=2000).fit(x, y)
    return _finish(d, float(hub.intercept_) * 1000.0, float(hub.coef_[0]), float(hub.coef_[1]), fallback=False)


def fit_offset_only(cal: pd.DataFrame, beta: float, gamma: float) -> DivergenceFit:
    """Fleet gains, per-node Huber offset (the Huber location of the residual)."""
    from sklearn.linear_model import HuberRegressor

    d = _calibration_frame(cal)
    r = (d["psu"] - beta * d["gpu_sum"] - gamma * d["cpu_sum"]).to_numpy(float) / 1000.0
    hub = HuberRegressor(epsilon=1.35, alpha=0.0, fit_intercept=True, max_iter=2000).fit(np.zeros((len(r), 1)), r)
    return _finish(d, float(hub.intercept_) * 1000.0, beta, gamma, fallback=True)


def gains_identifiable(fit: DivergenceFit) -> bool:
    return (fit.gpu_spread_w >= MIN_GPU_SPREAD_W and GAIN_BAND[0] <= fit.beta <= GAIN_BAND[1]
            and GAIN_BAND[0] <= fit.gamma <= GAIN_BAND[1])


def calibrate(cal: pd.DataFrame, fleet_gains: tuple[float, float] | None, sigma_floor: float = 0.0,
              gain_mode: str = "own") -> DivergenceFit:
    """Per-node calibration.

    gain_mode "own": the node's own Huber gains, falling back to fleet gains when they are not
    identifiable; "fleet": fleet gains with a per-node Huber offset. ``sigma_floor`` (W) bounds the
    noise scale from below: sigma = max(1.4826 MAD, floor). With allowance k = 0.5 sigma this makes
    the CUSUM ignore residual drifts smaller than k x floor watts, the scale of unmetered node load
    (memory, NIC, PSU non-linearity) that a 1-minute MAD on a quiet calibration day cannot see.
    Both the floor and the gain mode are chosen on tuning nodes only (eval/tamper_eval.py).
    """
    if gain_mode == "fleet" and fleet_gains is not None:
        fit = fit_offset_only(cal, *fleet_gains)
    else:
        fit = fit_divergence(cal)
        if not gains_identifiable(fit) and fleet_gains is not None:
            fit = fit_offset_only(cal, *fleet_gains)
    fit.sigma_mad = fit.sigma
    fit.sigma_floor = float(sigma_floor)
    fit.sigma = max(fit.sigma, float(sigma_floor))
    return fit


def check_calibration(fit: DivergenceFit) -> CalibrationCheck:
    if fit.n_minutes < 0.9 * 24 * 60:
        return CalibrationCheck(False, "fewer than 90% of calibration minutes present")
    if not GAIN_BAND[0] <= fit.beta <= GAIN_BAND[1]:
        return CalibrationCheck(False, f"GPU gain {fit.beta:.2f} outside {GAIN_BAND}")
    return CalibrationCheck(True, "fleet gains" if fit.fallback else "ok")


def zscores(fit: DivergenceFit, m: pd.DataFrame) -> np.ndarray:
    """z = (witness - predicted) / sigma; NaN where either channel is missing."""
    z = (m["psu"].to_numpy(dtype=float) - fit.predict(m["gpu_sum"].to_numpy(dtype=float),
                                                       m["cpu_sum"].to_numpy(dtype=float))) / fit.sigma
    return z


@njit(cache=True)
def _cusum_reset(z, k, h):
    n = z.shape[0]
    s_hi = np.zeros(n)
    s_lo = np.zeros(n)
    alarm = np.zeros(n, dtype=np.bool_)
    hi = 0.0
    lo = 0.0
    for i in range(n):
        zi = z[i]
        if zi == zi:  # not NaN: a missing minute leaves the sums unchanged
            hi = max(0.0, hi + zi - k)
            lo = min(0.0, lo + zi + k)
        s_hi[i] = hi
        s_lo[i] = lo
        if hi > h or lo < -h:
            alarm[i] = True
            hi = 0.0
            lo = 0.0
    return s_hi, s_lo, alarm


def cusum(z: np.ndarray, k: float = 0.5, h: float = 5.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Two-sided CUSUM that resets both sums after every alarm.
    Returns (s_hi, s_lo, alarm) with alarm[i] True at the minute an alarm is raised."""
    return _cusum_reset(np.ascontiguousarray(z, dtype=np.float64), float(k), float(h))


def cusum_stat(s_hi: np.ndarray, s_lo: np.ndarray) -> np.ndarray:
    return np.where(s_hi > -s_lo, s_hi, s_lo)


def episodes(alarm: np.ndarray, merge_minutes: float = 30.0) -> list[tuple[int, int]]:
    """Group alarm minutes into episodes; alarms less than ``merge_minutes`` apart merge."""
    idx = np.flatnonzero(alarm)
    if idx.size == 0:
        return []
    out = []
    start = prev = int(idx[0])
    for i in idx[1:]:
        i = int(i)
        if i - prev < merge_minutes:
            prev = i
            continue
        out.append((start, prev))
        start = prev = i
    out.append((start, prev))
    return out


def gap_alarm(m: pd.DataFrame) -> np.ndarray:
    """Minutes where the witness reports power but the meter reported nothing: billed as a gap."""
    return (m["gpu_sum"].isna() & m["psu"].notna()).to_numpy()


def score(m: pd.DataFrame, fit: DivergenceFit, k: float = 0.5, h: float = 5.0) -> dict:
    """Scores 1-minute data: residual, z, CUSUM statistic and alarm flags."""
    z = zscores(fit, m)
    s_hi, s_lo, alarm = cusum(z, k=k, h=h)
    return {"residual": z * fit.sigma, "z": z, "s_hi": s_hi, "s_lo": s_lo,
            "cusum_stat": cusum_stat(s_hi, s_lo), "alarm": alarm, "gap": gap_alarm(m)}
