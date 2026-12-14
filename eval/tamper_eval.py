"""Tamper-detection evaluation on real Summit nodes (PLAN §4.5, task B1).

Protocol
- Per node: 1-minute means; calibrate on the first 24 h (ledger.divergence);
  evaluate on the rest (72 h per node in the A1 extract).
- Fleet gains (fallback for nodes whose own gains are not identifiable) and
  the CUSUM threshold h come from the **tuning nodes only**: h is the smallest
  value on the grid whose clean false-alarm rate is <= 10 episodes per 1,000
  node-days.
- Every held-out node gets every attack in ``attacks.ATTACK_GRID``, each
  starting at a random minute >= 2 h after calibration ends, lasting 6 h,
  seeded per (node, attack).
- Metrics: detection within 10 min, 1 h and the 6 h window; median delay;
  load stratum (mean true GPU power during the attack / 1,800 W:
  <25% / 25-60% / >60%); clean false alarms per 1,000 node-days; ROC over h
  (TPR of underreport_load k = 0.8 within 1 h vs false-alarm rate).
- Per event it also records the GSU hidden before the first alarm
  (true - reported, V100 GSU) for the money metric (eval/tamper_economics.py).

Outputs (``--out``): summary.json, roc.json, per_event.parquet, per_node.parquet,
detection_by_attack.png, roc.png, delay_hist.png.

``--cached-ok`` (used by ``make finale``): if the outputs exist and FORCE is
not 1, or the Summit extract is absent, keep the cached results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from attacks.inject import ATTACK_GRID, AttackSpec, inject
from ledger.divergence import (
    calibrate,
    check_calibration,
    cusum,
    episodes,
    fit_divergence,
    gains_identifiable,
    gap_alarm,
    resample_minutes,
    zscores,
)
from tools.artifacts import ROOT, param, write_artifact
from wear.gsu import GsuParams, gsu

CAL_MIN = 24 * 60
GAIN_MODES = ("own", "fleet")
SIGMA_FLOORS = (0.0, 20.0, 30.0, 40.0, 50.0, 60.0, 80.0, 100.0, 120.0, 150.0, 200.0, 250.0, 300.0)
H_GRID = np.round(np.concatenate([np.arange(2, 20, 1.0), np.arange(20, 60, 2.5), np.arange(60, 201, 10.0), np.arange(250, 1001, 50.0)]), 2)
DETECTED_BY = {
    "underreport_load": "power divergence (witness)",
    "underreport_heat": "power divergence (witness)",
    "consistent_fake": "power divergence (witness)",
    "drop_data": "gap check (witness present, meter silent)",
    "replay": "power divergence (witness); also a nonce mismatch in the signed chain by construction",
    "swap_identity": "power divergence (witness); also an identity-chain break by construction",
}


def _seed(*parts) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


def load_minutes(host: str, directory: Path) -> pd.DataFrame:
    return resample_minutes(pd.read_parquet(directory / f"{host}.parquet"))


def thermal_slopes(cal: pd.DataFrame) -> dict[str, float]:
    """Per-GPU steady-state dT/dP on calibration minutes (for the consistent-fake attacker)."""
    out = {}
    for i in range(6):
        p, t = cal[f"gpu{i}_power"].to_numpy(float), cal[f"gpu{i}_core_temp"].to_numpy(float)
        ok = np.isfinite(p) & np.isfinite(t)
        out[f"gpu{i}_power"] = float(np.polyfit(p[ok], t[ok], 1)[0]) if ok.sum() > 10 and np.ptp(p[ok]) > 1 else 0.0
    return out


def window_gsu(m: pd.DataFrame, a: int, b: int, params: GsuParams) -> float:
    """Total V100 GSU over minutes [a, b) summed over the six GPUs (time-at-temperature/power + cycling)."""
    if b <= a:
        return 0.0
    total = 0.0
    dt = np.full(b - a, 1.0 / 60.0)
    for i in range(6):
        t = m[f"gpu{i}_core_temp"].to_numpy(float)[a:b]
        p = m[f"gpu{i}_power"].to_numpy(float)[a:b]
        if np.all(~np.isfinite(t)):
            continue
        total += gsu(t, p, dt, params=params)["gsu"]
    return float(total)


def first_detection(alarm: np.ndarray, start: int, stop: int) -> int | None:
    hits = np.flatnonzero(alarm[start:stop])
    return int(start + hits[0]) if hits.size else None


def fit_node(host: str, directory: Path, fleet_gains, cfg: dict) -> tuple[pd.DataFrame, object]:
    m = load_minutes(host, directory)
    return m, calibrate(m.iloc[:CAL_MIN], fleet_gains, sigma_floor=cfg["sigma_floor"], gain_mode=cfg["gain_mode"])


def tune_node(host: str, directory: Path, fleet_gains, k: float, h_grid, merge: float, duration_min: int,
              gap_min: int, base_seed: int, n_starts: int = 3) -> dict:
    """Clean alarm episodes and k = 0.8 hits within 1 h for every (gain mode, sigma floor, h), tuning node."""
    m = load_minutes(host, directory)
    n = len(m)
    rng = np.random.default_rng(_seed(base_seed, "tune", host))
    starts = rng.integers(CAL_MIN + gap_min, n - duration_min + 1, size=n_starts)
    attacked = [inject(m, AttackSpec("underreport_load", 0.8), s, s + duration_min)[0] for s in starts]
    out = {}
    for mode in GAIN_MODES:
        for floor in SIGMA_FLOORS:
            fit = calibrate(m.iloc[:CAL_MIN], fleet_gains, sigma_floor=floor, gain_mode=mode)
            z = zscores(fit, m)
            z[:CAL_MIN] = np.nan
            zas = []
            for a in attacked:
                za = zscores(fit, a)
                za[:CAL_MIN] = np.nan
                zas.append(za)
            fa, hits, hits_w = {}, {}, {}
            for h in h_grid:
                fa[float(h)] = len(episodes(cusum(z, k, h)[2][CAL_MIN:], merge))
                hs, hw = [], []
                for s, za in zip(starts, zas, strict=True):
                    d = first_detection(cusum(za, k, h)[2], int(s), int(s) + duration_min)
                    hs.append(d is not None and d - s <= 60)
                    hw.append(d is not None)
                hits[float(h)] = hs
                hits_w[float(h)] = hw
            out[(mode, float(floor))] = {"fa": fa, "hits": hits, "hits_w": hits_w}
    node_days = float((n - CAL_MIN)) / 1440.0
    return {"host": host, "node_days": node_days, "grid": out}


def evaluate_node(host: str, directory: Path, fleet_gains, cfg: dict, k: float, h: float, h_grid, merge: float,
                  duration_min: int, gap_min: int, params: GsuParams, base_seed: int) -> dict:
    m, fit = fit_node(host, directory, fleet_gains, cfg)
    chk = check_calibration(fit)
    node = {"host": host, "fallback": fit.fallback, "calibration_ok": chk.ok, "calibration_reason": chk.reason,
            **{f"fit_{key}": val for key, val in fit.to_dict().items()}}
    if not chk.ok:
        return {"node": node, "events": [], "roc": {}}
    n = len(m)
    ev_slice = slice(CAL_MIN, n)
    z = zscores(fit, m)
    z[:CAL_MIN] = np.nan  # monitoring starts when calibration ends
    _, _, alarm_clean = cusum(z, k, h)
    eps = episodes(alarm_clean[ev_slice], merge)
    node_days = float(np.isfinite(z[ev_slice]).sum()) / 1440.0
    node.update({"node_days": node_days, "clean_episodes": len(eps)})
    clean_rate = (window_gsu(m, CAL_MIN, n, params) / 6.0) / ((n - CAL_MIN) / 60.0)
    node["clean_gsu_per_gpu_hour"] = clean_rate

    roc_clean = {float(hh): len(episodes(cusum(z, k, hh)[2][ev_slice], merge)) for hh in h_grid}
    slopes = thermal_slopes(m.iloc[:CAL_MIN])
    events, roc_hits = [], {}
    lo, hi = CAL_MIN + gap_min, n - duration_min
    for spec in ATTACK_GRID:
        rng = np.random.default_rng(_seed(base_seed, host, spec.label))
        start = int(rng.integers(lo, hi + 1))
        end = start + duration_min
        attacked, _ = inject(m, spec, start, end, rng=rng, thermal_slope_c_per_w=slopes)
        za = zscores(fit, attacked)
        za[:CAL_MIN] = np.nan
        _, _, alarm = cusum(za, k, h)
        if spec.kind == "drop_data":
            alarm = alarm | gap_alarm(attacked)
        t_det = first_detection(alarm, start, end)
        delay = None if t_det is None else float(t_det - start)
        true_gpu = m["gpu_sum"].to_numpy(float)[start:end]
        load_frac = float(np.nanmean(true_gpu) / param("risk_params", "tamper.load_reference_w"))
        upto = end if t_det is None else t_det
        hidden = window_gsu(m, start, upto, params) - window_gsu(attacked, start, upto, params)
        hidden_window = window_gsu(m, start, end, params) - window_gsu(attacked, start, end, params)
        events.append({
            "host": host, "kind": spec.kind, "severity": spec.severity, "label": spec.label,
            "start_min": start, "detect_min": t_det, "delay_min": delay,
            "det_10m": delay is not None and delay <= 10, "det_1h": delay is not None and delay <= 60,
            "det_window": delay is not None, "load_frac": load_frac,
            "hidden_gsu_v100_before_alarm": hidden / 6.0, "hidden_gsu_v100_window": hidden_window / 6.0,
        })
        if spec.kind == "underreport_load" and spec.severity == 0.8:
            for hh in h_grid:
                _, _, a2 = cusum(za, k, hh)
                d2 = first_detection(a2, start, end)
                roc_hits[float(hh)] = d2 is not None and (d2 - start) <= 60
    return {"node": node, "events": events, "roc": {"clean": roc_clean, "hit_1h": roc_hits}}


def _parallel(fn, items, workers: int):
    from joblib import Parallel, delayed

    return Parallel(n_jobs=workers, verbose=0)(delayed(fn)(it) for it in items)


def stratum(x: float) -> str:
    return "<25%" if x < 0.25 else ("25-60%" if x <= 0.60 else ">60%")


def run(split_path: Path, out: Path, workers: int = 8) -> dict:
    t0 = time.time()
    split = json.loads(split_path.read_text())
    directory = split_path.parent
    k = param("risk_params", "tamper.cusum_k")
    merge = param("risk_params", "tamper.episode_merge_min")
    target = param("risk_params", "tamper.target_far_per_1000_node_days")
    duration = int(60 * param("risk_params", "tamper.attack_duration_h"))
    gap = int(60 * param("risk_params", "tamper.min_gap_after_calibration_h"))
    base_seed = int(param("risk_params", "monte_carlo.seed"))
    params = GsuParams.from_yaml(tdp_w=param("wear_params", "tdp_w.V100"))

    # 1. Fleet gains from tuning nodes whose own fit is identifiable.
    def own_fit(host):
        return fit_divergence(load_minutes(host, directory).iloc[:CAL_MIN])
    tune_fits = _parallel(own_fit, split["tuning"], workers)
    good = [f for f in tune_fits if gains_identifiable(f)]
    fleet = (float(np.median([f.beta for f in good])), float(np.median([f.gamma for f in good])))
    print(f"fleet gains from {len(good)}/{len(tune_fits)} tuning nodes: beta={fleet[0]:.3f} gamma={fleet[1]:.3f}", flush=True)

    # 2. Tune (gain mode, sigma floor, h) on tuning nodes only: maximise k = 0.8 detection within
    #    the 6 h attack window (then within 1 h) subject to a clean false-alarm rate <= target;
    #    ties go to the lower false-alarm rate.
    tune = _parallel(lambda hst: tune_node(hst, directory, fleet, k, H_GRID, merge, duration, gap, base_seed),
                     split["tuning"], workers)
    tune_days = sum(t["node_days"] for t in tune)
    grid_rows = []
    for mode in GAIN_MODES:
        for floor in SIGMA_FLOORS:
            key = (mode, float(floor))
            for h in H_GRID:
                h = float(h)
                eps_ = sum(t["grid"][key]["fa"][h] for t in tune)
                hits = [x for t in tune for x in t["grid"][key]["hits"][h]]
                hits_w = [x for t in tune for x in t["grid"][key]["hits_w"][h]]
                grid_rows.append({"gain_mode": mode, "sigma_floor_w": float(floor), "h": h,
                                  "far": 1000.0 * eps_ / tune_days, "tpr_1h_k08": float(np.mean(hits)),
                                  "tpr_window_k08": float(np.mean(hits_w))})
    grid = pd.DataFrame(grid_rows)
    feasible = grid[grid["far"] <= target]
    if len(feasible):
        best = feasible.sort_values(["tpr_window_k08", "tpr_1h_k08", "far", "sigma_floor_w", "h"],
                                    ascending=[False, False, True, True, True]).iloc[0]
    else:
        best = grid.sort_values(["far", "tpr_window_k08"], ascending=[True, False]).iloc[0]
    cfg = {"gain_mode": str(best["gain_mode"]), "sigma_floor": float(best["sigma_floor_w"])}
    h_star = float(best["h"])
    spec = grid[(grid["gain_mode"] == "own") & (grid["sigma_floor_w"] == 0.0)]
    spec_feasible = spec[spec["far"] <= target]
    far_tune = {float(r.h): float(r.far) for r in grid[(grid["gain_mode"] == cfg["gain_mode"])
                                                       & (grid["sigma_floor_w"] == cfg["sigma_floor"])].itertuples()}
    print(f"tuned: gain_mode={cfg['gain_mode']} sigma_floor={cfg['sigma_floor']} W h={h_star} "
          f"(tuning FAR {best['far']:.1f}, tuning TPR 6 h {best['tpr_window_k08']:.2f}, 1 h {best['tpr_1h_k08']:.2f}); spec-literal feasible: {len(spec_feasible) > 0}",
          flush=True)

    # 3. Held-out evaluation.
    res = _parallel(lambda hst: evaluate_node(hst, directory, fleet, cfg, k, h_star, H_GRID, merge, duration, gap,
                                              params, base_seed), split["heldout"], workers)
    nodes = pd.DataFrame([r["node"] for r in res])
    ev = pd.DataFrame([e for r in res for e in r["events"]])
    used = nodes[nodes["calibration_ok"]]
    held_days = float(used["node_days"].sum())
    far = 1000.0 * float(used["clean_episodes"].sum()) / held_days
    median_gsu_v100 = float(used["clean_gsu_per_gpu_hour"].median())

    by_attack = []
    for (kind, sev), g in ev.groupby(["kind", "severity"], sort=False):
        d = g["delay_min"].dropna()
        by_load = {}
        for s, gg in g.groupby(g["load_frac"].map(stratum)):
            by_load[s] = {"n": len(gg), "det_10m": float(gg["det_10m"].mean()), "det_1h": float(gg["det_1h"].mean()),
                          "det_window": float(gg["det_window"].mean())}
        by_attack.append({"kind": kind, "severity": float(sev), "label": g["label"].iloc[0], "n_events": len(g),
                          "det_10m": float(g["det_10m"].mean()), "det_1h": float(g["det_1h"].mean()),
                          "det_window": float(g["det_window"].mean()),
                          "median_delay_min": float(d.median()) if len(d) else None,
                          "by_load": by_load, "detected_by": DETECTED_BY[kind]})

    roc_points = []
    for hh in H_GRID:
        hh = float(hh)
        clean_eps = sum(r["roc"]["clean"][hh] for r in res if r["roc"])
        hits = [r["roc"]["hit_1h"][hh] for r in res if r["roc"]]
        roc_points.append({"h": hh, "tpr": float(np.mean(hits)), "far": 1000.0 * clean_eps / held_days,
                           "far_tuning": far_tune[hh]})

    summary = {
        "n_nodes_heldout": int(len(used)), "n_heldout_excluded": int((~nodes["calibration_ok"]).sum()),
        "n_heldout_fleet_gain_fallback": int(used["fallback"].sum()), "n_tuning": len(split["tuning"]),
        "h": h_star, "k": k, "gain_mode": cfg["gain_mode"], "sigma_floor_w": cfg["sigma_floor"],
        "episode_merge_min": merge,
        "tuning_selection": "max detection of underreport_load k=0.8 within the 6 h window (tie-break: within 1 h; "
                            "3 seeded starts per tuning node) subject to tuning FAR <= target; grid over gain mode "
                            "x sigma floor x h; tuning nodes only",
        "tuning_tpr_window_k08": float(best["tpr_window_k08"]), "tuning_tpr_1h_k08": float(best["tpr_1h_k08"]),
        "spec_literal": {"note": "PLAN 4.5 exactly as written: own gains, sigma = 1.4826 MAD, no floor",
                         "feasible_at_target": bool(len(spec_feasible) > 0),
                         "min_far_tuning": float(spec["far"].min()),
                         "tpr_1h_k08_at_min_far": float(spec.sort_values("far").iloc[0]["tpr_1h_k08"]),
                         "tpr_window_k08_at_min_far": float(spec.sort_values("far").iloc[0]["tpr_window_k08"]),
                         "h_at_min_far": float(spec.sort_values("far").iloc[0]["h"])}, "far_target_per_1000_node_days": target,
        "far_tuning_per_1000_node_days": far_tune[h_star], "far_per_1000_node_days": far,
        "clean_node_days_heldout": held_days, "clean_episodes_heldout": int(used["clean_episodes"].sum()),
        "fleet_gains": {"beta": fleet[0], "gamma": fleet[1], "n_tuning_identifiable": len(good)},
        "attack_duration_min": duration, "min_start_after_calibration_min": gap,
        "median_clean_gsu_per_gpu_hour_v100": median_gsu_v100,
        "by_attack": by_attack,
        "data": {"days": split["days"], "source": split["source"]},
    }
    out.mkdir(parents=True, exist_ok=True)
    grid.to_csv(out / "tuning_grid.csv", index=False)
    ev.to_parquet(out / "per_event.parquet", index=False)
    nodes.to_parquet(out / "per_node.parquet", index=False)
    inputs = [str(split_path.relative_to(ROOT) if split_path.is_absolute() else split_path)]
    rel = out.resolve().relative_to(ROOT / "artifacts").as_posix()
    write_artifact(f"{rel}/summary.json", summary, seed=base_seed, inputs=inputs)
    write_artifact(f"{rel}/roc.json", {"attack": "underreport_load k=0.8", "window": "1 h", "points": roc_points},
                   seed=base_seed, inputs=inputs)
    figures(ev, roc_points, h_star, out)
    print(f"done in {time.time() - t0:.0f} s: {len(used)} held-out nodes, FAR {far:.1f} per 1,000 node-days", flush=True)
    return summary


def figures(ev: pd.DataFrame, roc_points: list[dict], h_star: float, out: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    g = ev.groupby("label", sort=False).agg(det_1h=("det_1h", "mean"), det_window=("det_window", "mean"))
    fig, ax = plt.subplots(figsize=(8, 4))
    y = np.arange(len(g))
    ax.barh(y, g["det_window"] * 100, color="#cbd5e0", label="within 6 h")
    ax.barh(y, g["det_1h"] * 100, color="#2b6cb0", label="within 1 h")
    ax.set_yticks(y, g.index)
    ax.invert_yaxis()
    ax.set_xlabel("Attacks detected, % of held-out events")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    fig.savefig(out / "detection_by_attack.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(5, 4))
    far = [p["far"] for p in roc_points]
    tpr = [p["tpr"] * 100 for p in roc_points]
    ax.plot(far, tpr, "-o", ms=3, color="#2b6cb0")
    star = next(p for p in roc_points if p["h"] == h_star)
    ax.plot(star["far"], star["tpr"] * 100, "o", ms=9, color="#c53030", label=f"tuned h = {h_star:g}")
    ax.set_xscale("symlog", linthresh=1)
    ax.set_xlabel("Clean false alarms per 1,000 node-days (held-out)")
    ax.set_ylabel("Under-report by 20% caught within 1 h, %")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out / "roc.png", dpi=150)
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(6, 3.5))
    for lab, col in (("underreport_load k=0.6", "#c53030"), ("underreport_load k=0.8", "#2b6cb0"),
                     ("underreport_load k=0.9", "#a0aec0")):
        d = ev.loc[ev["label"] == lab, "delay_min"].dropna()
        if len(d):
            ax.hist(d, bins=np.arange(0, 361, 10), histtype="step", lw=1.6, color=col, label=lab)
    ax.set_xlabel("Minutes from attack start to alarm")
    ax.set_ylabel("Events")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(out / "delay_hist.png", dpi=150)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--split", type=Path, default=Path("data/reduced/summit/split.json"))
    ap.add_argument("--out", type=Path, default=Path("artifacts/tamper"))
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--cached-ok", action="store_true")
    ap.add_argument("--force", type=int, default=0)
    a = ap.parse_args()
    cached = (a.out / "summary.json").exists()
    if a.cached_ok and cached and (not a.force or not a.split.exists()):
        print(f"tamper evaluation: using cached results in {a.out} (FORCE=1 to recompute)")
        return 0
    if not a.split.exists():
        print(f"no Summit split at {a.split}; run `python -m data.fetch_summit all` first")
        return 0 if (a.cached_ok and cached) else 1
    run(a.split, a.out, a.workers)
    return 0


if __name__ == "__main__":
    sys.exit(main())
