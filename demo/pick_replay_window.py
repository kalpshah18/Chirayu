"""Picks the live-replay window for the Trust screen (PLAN §5 B4 step 1).

Scans held-out Summit nodes for a stretch where the GPU load is above 60% of TDP
(6 x 300 W) for at least 45 minutes and the detector (the tuned configuration from
artifacts/tamper/summary.json, calibrated on the node's own first 24 h) behaves as the
demo needs:

- honest replay, looped for >= 10 minutes of real time at 60x (600 machine minutes):
  no alarm;
- a k = 0.8 under-report injected at 10 evenly spaced ticks: an alarm 5-20 machine
  minutes later every time (5-20 s of real time at 60x).

Among the windows that pass: margin from the 5-minute edge first, then length, then the tightest
residual (smallest std of z).
Writes demo/replay_window.json (node, start, fit) and demo/replay_minutes.parquet (the
window's 1-minute means: ClusterWise data, CC BY 4.0), so the demo runs from a clean clone.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from attacks.inject import AttackSpec, inject
from eval.tamper_eval import CAL_MIN, _parallel, load_minutes
from ledger.divergence import calibrate, zscores
from tools.artifacts import param, read_artifact

OUT = Path(__file__).resolve().parent
SPLIT = Path("data/reduced/summit/split.json")
LOAD_FRAC, MIN_BUSY, MAX_LEN = 0.60, 45, 120
HONEST_MIN, N_INJECT, DELAY_LO, DELAY_HI = 600, 10, 5, 20


def cusum_run(z: np.ndarray, k: float, h: float, s0=(0.0, 0.0)) -> tuple[np.ndarray, tuple[float, float]]:
    s_hi, s_lo = s0
    alarm = np.zeros(len(z), dtype=bool)
    for i, x in enumerate(z):
        if not np.isfinite(x):
            continue
        s_hi = max(0.0, s_hi + x - k)
        s_lo = max(0.0, s_lo - x - k)
        if s_hi > h or s_lo > h:
            alarm[i] = True
            s_hi = s_lo = 0.0
    return alarm, (s_hi, s_lo)


def busy_runs(gpu_sum: np.ndarray, thresh: float) -> list[tuple[int, int]]:
    busy = np.nan_to_num(gpu_sum) > thresh
    runs, start = [], None
    for i, b in enumerate(np.append(busy, False)):
        if b and start is None:
            start = i
        elif not b and start is not None:
            if i - start >= MIN_BUSY:
                runs.append((start, i))
            start = None
    return runs


def scan_node(host: str, fleet: tuple[float, float], cfg: dict) -> list[dict]:
    m = load_minutes(host, SPLIT.parent)
    fit = calibrate(m.iloc[:CAL_MIN], fleet, sigma_floor=cfg["floor"], gain_mode=cfg["mode"])
    k, h = cfg["k"], cfg["h"]
    out = []
    for a, b in busy_runs(m["gpu_sum"].to_numpy(float)[CAL_MIN:], LOAD_FRAC * cfg["load_ref"]):
        a, b = a + CAL_MIN, min(b + CAL_MIN, a + CAL_MIN + MAX_LEN)
        w = m.iloc[a:b].reset_index(drop=True)
        z = zscores(fit, w)
        if not np.isfinite(z).all():
            continue
        n = len(w)
        loops = int(np.ceil(HONEST_MIN / n))
        honest, _ = cusum_run(np.tile(z, loops)[:HONEST_MIN], k, h)
        if honest.any():
            continue
        delays = []
        for t0 in np.linspace(0, n - 1, N_INJECT).astype(int):
            # state just before the injection tick, honest from the window start
            _, s0 = cusum_run(z[:t0], k, h)
            rolled = pd.concat([w.iloc[t0:], w, w], ignore_index=True).iloc[:DELAY_HI + 5]
            att, _ = inject(rolled, AttackSpec("underreport_load", 0.8), 0, len(rolled))
            alarm, _ = cusum_run(zscores(fit, att), k, h, s0)
            hit = np.flatnonzero(alarm)
            delays.append(int(hit[0]) + 1 if hit.size else None)
        ok = all(d is not None and DELAY_LO <= d <= DELAY_HI for d in delays)
        out.append({"host": host, "start_min": int(a), "length_min": int(n), "delays_min": delays, "ok": ok,
                    "z_std": float(np.std(z)), "load_frac_mean": float(w["gpu_sum"].mean() / cfg["load_ref"]),
                    "fit": fit.to_dict(), "start_time": str(w["timestamp"].iloc[0]) if "timestamp" in w else None})
    return out


def main() -> dict:
    split = json.loads(SPLIT.read_text())
    s = read_artifact("tamper/summary.json")
    cfg = {"floor": s["sigma_floor_w"], "mode": s["gain_mode"], "k": s["k"], "h": s["h"],
           "load_ref": param("risk_params", "tamper.load_reference_w")}
    fleet = (s["fleet_gains"]["beta"], s["fleet_gains"]["gamma"])
    res = [c for r in _parallel(lambda hst: scan_node(hst, fleet, cfg), split["heldout"], 12) for c in r]
    passing = [c for c in res if c["ok"]]
    print(f"{len(res)} busy windows on held-out nodes; {len(passing)} pass the replay test")
    if not passing:
        raise SystemExit("no window passes; widen the search (see DECISIONS.md)")
    # margin first (no delay at the 5-minute edge), then the longest window, then the tightest residual
    best = min(passing, key=lambda c: (min(c["delays_min"]) < DELAY_LO + 1, -c["length_min"], c["z_std"]))
    print("passing windows (host, start, length, delays):")
    for c in sorted(passing, key=lambda c: -min(c["delays_min"]))[:10]:
        print("  ", c["host"], c["start_min"], c["length_min"], c["delays_min"], round(c["z_std"], 2))
    m = load_minutes(best["host"], SPLIT.parent)
    w = m.iloc[best["start_min"]:best["start_min"] + best["length_min"]].reset_index(drop=True)
    keep = ["timestamp", "gpu_sum", "cpu_sum", "psu"] + [f"gpu{i}_power" for i in range(6)] + \
        [f"gpu{i}_core_temp" for i in range(6)]
    w[[c for c in keep if c in w.columns]].to_parquet(OUT / "replay_minutes.parquet", index=False)
    window = {**best, "detector": cfg, "fleet_gains": fleet, "n_candidates": len(res), "n_passing": len(passing),
              "test": {"honest_minutes": HONEST_MIN, "n_injections": N_INJECT, "delay_range_min": [DELAY_LO, DELAY_HI],
                       "load_threshold_frac": LOAD_FRAC, "min_busy_min": MIN_BUSY},
              "source": "ClusterWise / OLCF Summit, CC BY 4.0 (data/README.md)"}
    (OUT / "replay_window.json").write_text(json.dumps(window, indent=1, default=str), encoding="utf-8")
    print(f"picked {best['host']} @ minute {best['start_min']} ({best['length_min']} min, load "
          f"{best['load_frac_mean']:.0%}), delays {best['delays_min']}")
    return window


if __name__ == "__main__":
    main()
