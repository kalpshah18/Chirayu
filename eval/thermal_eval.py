"""Thermal-consistency results (PLAN §5 B6).

Evaluates `underreport_heat` (3 / 5 / 10 C) with the steady-state thermal detector of
ledger/thermal.py and puts it next to the billing temperature floor (wear/billing.py):

1. Tuning nodes only: choose the sigma floor and CUSUM threshold h (k = 0.5) that maximise
   detection of the heat attacks within the 6 h window subject to a clean false-alarm rate
   <= 10 per 1,000 node-days (episodes merged within 30 min), as for the power detector.
2. Held-out nodes: clean false alarms, and for each heat severity (the same attack windows
   as artifacts/tamper/per_event.parquet) detection within 10 min / 1 h / 6 h and the delay.
   `consistent_fake` is evaluated too: it is consistent by construction, so this detector is
   not expected to see it (the power witness does).

Writes artifacts/tamper/thermal.json. Reported as measured: small offsets may go
undetected; under the floor rule they cannot reduce the bill below the power-implied
temperature minus 2 sigma.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from eval.tamper_eval import CAL_MIN, _parallel, _seed, load_minutes
from ledger.divergence import episodes
from ledger.thermal import cusum_low, fit_node_thermal, node_zscores
from tools.artifacts import ARTIFACTS, param, read_artifact, write_artifact

FLOORS = (1.0, 2.0, 3.0, 4.0, 6.0)
K_GRID = (0.5, 1.0, 1.5, 2.0)
H_GRID = (5.0, 10.0, 20.0, 40.0, 80.0, 160.0, 320.0)
HEAT = (3.0, 5.0, 10.0)
SPLIT = Path("data/reduced/summit/split.json")


def arrays(m: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    t = np.column_stack([m[f"gpu{g}_core_temp"].to_numpy(float) for g in range(6)])
    p = np.column_stack([m[f"gpu{g}_power"].to_numpy(float) for g in range(6)])
    return t, p


def first_hit(alarm: np.ndarray, a: int, b: int) -> int | None:
    h = np.flatnonzero(alarm[a:b])
    return int(h[0]) if h.size else None


def tune_node(host: str, k: float, merge: float, duration: int, gap: int, seed: int) -> dict:
    m = load_minutes(host, SPLIT.parent)
    t, p = arrays(m)
    n = len(m)
    rng = np.random.default_rng(_seed(seed, "thermal-tune", host))
    starts = rng.integers(CAL_MIN + gap, n - duration + 1, size=len(HEAT))
    out = {}
    for floor in FLOORS:
        fit = fit_node_thermal(t[:CAL_MIN], p[:CAL_MIN], sigma_floor=floor)
        z = node_zscores(fit, t, p)
        z[:CAL_MIN] = np.nan
        zas = []
        for d, s in zip(HEAT, starts, strict=True):
            ta = t.copy()
            ta[s:s + duration] -= d
            za = node_zscores(fit, ta, p)
            za[:CAL_MIN] = np.nan
            zas.append((za, int(s)))
        for kk in K_GRID:
            for h in H_GRID:
                fa = len(episodes(cusum_low(z, kk, h)[CAL_MIN:], merge))
                hits = [first_hit(cusum_low(za, kk, h), s, s + duration) is not None for za, s in zas]
                out[(floor, kk, h)] = (fa, hits)
    return {"host": host, "days": (n - CAL_MIN) / 1440.0, "grid": out}


def eval_node(host: str, floor: float, k: float, h: float, merge: float, duration: int, starts: dict) -> dict:
    m = load_minutes(host, SPLIT.parent)
    t, p = arrays(m)
    n = len(m)
    fit = fit_node_thermal(t[:CAL_MIN], p[:CAL_MIN], sigma_floor=floor)
    z = node_zscores(fit, t, p)
    z[:CAL_MIN] = np.nan
    clean = len(episodes(cusum_low(z, k, h)[CAL_MIN:], merge))
    events = []
    for label, s in starts.items():
        ta = t.copy()
        pa = p.copy()
        if label.startswith("underreport_heat"):
            ta[s:s + duration] -= float(label.split("-")[1].rstrip("C"))
        elif label.startswith("consistent_fake"):
            kk = float(label.split("=")[1])
            r_med = np.nanmedian(fit.r)
            pa[s:s + duration] *= kk
            ta[s:s + duration] -= r_med * (1 - kk) * p[s:s + duration]
        za = node_zscores(fit, ta, pa)
        za[:CAL_MIN] = np.nan
        d = first_hit(cusum_low(za, k, h), s, s + duration)
        events.append({"host": host, "label": label, "delay_min": d})
    return {"host": host, "days": (n - CAL_MIN) / 1440.0, "clean_episodes": clean, "tau": fit.tau,
            "sigma_mad": fit.sigma_mad, "events": events}


def run(workers: int) -> dict:
    split = json.loads(SPLIT.read_text())
    k = None  # tuned below, with the sigma floor and h (tuning nodes only)
    merge = param("risk_params", "tamper.episode_merge_min")
    target = param("risk_params", "tamper.target_far_per_1000_node_days")
    duration = int(60 * param("risk_params", "tamper.attack_duration_h"))
    gap = int(60 * param("risk_params", "tamper.min_gap_after_calibration_h"))
    seed = int(param("risk_params", "monte_carlo.seed"))

    tune = _parallel(lambda h: tune_node(h, None, merge, duration, gap, seed), split["tuning"], workers)
    days = sum(x["days"] for x in tune)
    rows = []
    for key in tune[0]["grid"]:
        floor, kk, h = key
        if True:
            fa = sum(x["grid"][key][0] for x in tune)
            hits = np.array([x["grid"][key][1] for x in tune], dtype=float)
            rows.append({"sigma_floor_c": floor, "k": kk, "h": h, "far": 1000 * fa / days,
                         **{f"tpr_heat_{d:g}C": float(hits[:, i].mean()) for i, d in enumerate(HEAT)},
                         "tpr_mean": float(hits.mean())})
    grid = pd.DataFrame(rows)
    feasible = grid[grid["far"] <= target]
    pick = (feasible.sort_values(["tpr_mean", "far"], ascending=[False, True]).iloc[0] if len(feasible)
            else grid.sort_values(["far", "tpr_mean"], ascending=[True, False]).iloc[0])
    floor, k, h = float(pick["sigma_floor_c"]), float(pick["k"]), float(pick["h"])

    ev = pd.read_parquet(ARTIFACTS / "tamper" / "per_event.parquet")
    labels = [lb for lb in ev["label"].unique() if lb.startswith("underreport_heat") or lb.startswith("consistent_fake")]
    sub = ev[ev["label"].isin(labels)]
    starts = {hst: dict(zip(g["label"], g["start_min"].astype(int), strict=True)) for hst, g in sub.groupby("host")}
    held = [hst for hst in split["heldout"] if hst in starts]
    res = _parallel(lambda hst: eval_node(hst, floor, k, h, merge, duration, starts[hst]), held, workers)
    hdays = sum(r["days"] for r in res)
    eps = sum(r["clean_episodes"] for r in res)
    events = pd.DataFrame([e for r in res for e in r["events"]])
    by_attack = []
    for lab in labels:
        d = events.loc[events["label"] == lab, "delay_min"]
        dd = d.dropna().to_numpy(float)
        by_attack.append({"label": lab, "n_events": int(len(d)), "det_10m": float((dd < 10).sum() / len(d)),
                          "det_1h": float((dd < 60).sum() / len(d)), "det_window": float(len(dd) / len(d)),
                          "median_delay_min": float(np.median(dd)) if len(dd) else None})
    rules = read_artifact("tamper/rules.json")
    heat_rule = next(r for r in rules["rules"] if r["attack"] == "underreport_heat")
    floor_rows = [{"label": x["label"], "share_removed_by_floor": x["share_removed_by_floor"],
                   "gain_usd_after_floor": x["expected_gain_usd"], "cap_usd": x["cap_usd_mean"],
                   "sustained_month_pct_of_reserve_bill": x["sustained_month_pct_of_reserve_bill"]}
                  for x in heat_rule["evidence"]]
    out = {
        "detector": {"model": "node mean of per-GPU steady-state residuals T - (a + R EWMA_tau(P)), one-sided lower "
                              "CUSUM (ledger/thermal.py)", "k": k, "h": h, "sigma_floor_c": floor,
                     "selection": "sigma floor, k and h: max mean heat-attack detection within 6 h subject to tuning FAR <= target (tuning nodes only); if no setting meets the target, the lowest-FAR setting",
                     "tuning_far_per_1000_node_days": float(pick["far"]), "tuning_tpr_mean": float(pick["tpr_mean"]),
                     "feasible": bool(len(feasible))},
        "n_nodes_heldout": len(res), "far_per_1000_node_days": 1000 * eps / hdays, "clean_episodes_heldout": int(eps),
        "clean_node_days_heldout": hdays, "far_target_per_1000_node_days": target,
        "median_tau_min": float(np.median([r["tau"] for r in res])),
        "median_sigma_mad_c": float(np.median([r["sigma_mad"] for r in res])),
        "by_attack": by_attack, "billing_floor": floor_rows,
        "statement": "Small temperature offsets may go undetected; under the floor rule they cannot reduce the bill "
                     "below the power-implied temperature minus 2 sigma.",
    }
    far = out["far_per_1000_node_days"]
    out["verdict"] = (
        f"usable as an alarm: held-out FAR {far:.1f} per 1,000 node-days (target {target:g})" if far <= target else
        f"not usable as an alarm on its own: held-out FAR {far:.1f} per 1,000 node-days against a target of {target:g} "
        f"(tuning {float(pick['far']):.1f}); it corroborates large offsets, and the billing temperature floor carries "
        "the heat rule")
    grid.to_csv(ARTIFACTS / "tamper" / "thermal_tuning_grid.csv", index=False)
    write_artifact("tamper/thermal.json", out, seed=seed,
                   inputs=["data/reduced/summit/split.json", "artifacts/tamper/per_event.parquet",
                           "artifacts/tamper/rules.json"])
    print(f"thermal detector: floor {floor} C, h {h}; tuning FAR {pick['far']:.1f}; held-out FAR "
          f"{out['far_per_1000_node_days']:.1f} per 1,000 node-days")
    for b in by_attack:
        print(f"  {b['label']:24s} 1h {b['det_1h']:.2f}  6h {b['det_window']:.2f}  median {b['median_delay_min']}")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--cached-ok", action="store_true")
    a = ap.parse_args()
    if a.cached_ok and (ARTIFACTS / "tamper" / "thermal.json").exists() and not SPLIT.exists():
        print("no reduced Summit data: using cached artifacts/tamper/thermal.json")
        return 0
    run(a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
