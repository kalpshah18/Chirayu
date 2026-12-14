"""C8: the lessee's power-cap lever (PLAN §5 C8).

1. Thermal model T = T_in + R P, R fitted on the A1 Summit data: per GPU, OLS of hourly-mean
   temperature on hourly-mean power over the node's whole trace; median over the node's GPUs,
   then median over nodes. Labelled as Summit-fitted (liquid-cooled V100 SXM2): an air-cooled
   card has a larger R, so this understates the cooling a cap buys (the conservative side).
2. Every MIT Supercloud job is re-run under a cap c x TDP: P' = min(P, c TDP) and
   T' = T - R lag_tau(P - P') (first-order lag, tau from the Summit thermal fit); GSU/h is recomputed exactly as in wear/archetypes.py
   (Arrhenius x power term on 1 s samples plus the job's own rainflow cycles), then bridged to
   H100 GSU/h with the same uncapped median as the archetypes (relative index x 1.0).
3. Archetype GSU/h under each cap = mean over its jobs. Throughput penalties per cap come from
   configs/wear_params.yaml power_cap.throughput_penalty (Zhao et al. 2024 or labelled
   assumptions).

Writes artifacts/powercap.json; risk/pricer_artifact.py adds the cap dimension to pricer.json.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd
from scipy.signal import lfilter

from tools.artifacts import ROOT, artifact_exists, param, read_artifact, write_artifact
from wear.gsu import GsuParams, gsu

SUPERCLOUD = ROOT / "data" / "reduced" / "supercloud"
SUMMIT = ROOT / "data" / "reduced" / "summit"


def fit_r_summit(max_nodes: int | None = None) -> dict:
    files = sorted(p for p in SUMMIT.glob("*.parquet"))[:max_nodes]
    per_node = []
    for f in files:
        d = pd.read_parquet(f, columns=["timestamp"] + [f"gpu{g}_{c}" for g in range(6) for c in ("power", "core_temp")])
        d["hour"] = pd.to_datetime(d["timestamp"]).dt.floor("h")
        hm = d.drop(columns="timestamp").groupby("hour").mean()
        rs = []
        for g in range(6):
            x, y = hm[f"gpu{g}_power"].to_numpy(float), hm[f"gpu{g}_core_temp"].to_numpy(float)
            ok = np.isfinite(x) & np.isfinite(y)
            if ok.sum() >= 12 and np.ptp(x[ok]) >= 30:
                rs.append(np.polyfit(x[ok], y[ok], 1)[0])
        if rs:
            per_node.append(float(np.median(rs)))
    r = np.asarray(per_node)
    return {"r_c_per_w": float(np.median(r)), "p10": float(np.quantile(r, 0.1)), "p90": float(np.quantile(r, 0.9)),
            "n_nodes": len(r), "source": "A1 Summit data (OLCF, CC BY 4.0), data/reduced/summit/*.parquet",
            "method": "per GPU OLS of hourly-mean core temperature on hourly-mean power (GPUs with >= 12 h and a "
                      ">= 30 W spread); median over GPUs, then over nodes"}


def lagged(x: np.ndarray, tau_s: float) -> np.ndarray:
    """First-order lag (EWMA with time constant tau_s samples): the die cools over minutes, not at once."""
    a = 1.0 / max(tau_s, 1.0)
    return lfilter([a], [1.0, -(1.0 - a)], x, zi=[(1.0 - a) * x[0]])[0]


def job_gsu_h(path, caps: list[float], tdp: float, r: float, tau_s: float, params: GsuParams) -> dict[float, float]:
    d = pd.read_parquet(path)
    tot = {c: 0.0 for c in caps}
    hours = 0.0
    for _, g in d.groupby(["node", "gpu_index"]):
        g = g.sort_values("timestamp")  # same sort as wear/archetypes.py
        t = g["temperature_gpu"].to_numpy(float)
        p = g["power_draw_W"].to_numpy(float)
        ok = np.isfinite(t) & np.isfinite(p)
        t, p = t[ok], p[ok]
        if len(t) < 60:
            continue
        dt = np.full(len(t), 1.0 / 3600.0)
        hours += dt.sum()
        for c in caps:
            pc = np.minimum(p, c * tdp)
            cut = p - pc
            tot[c] += gsu(t - r * lagged(cut, tau_s) if cut.any() else t, pc, dt, params=params)["gsu"]
    return {c: (tot[c] / hours if hours > 0 else np.nan) for c in caps}


def build() -> dict:
    from joblib import Parallel, delayed

    tdp = param("wear_params", "tdp_w.V100_PCIe")
    params = GsuParams.from_yaml(tdp_w=tdp)
    levels = [float(c) for c in param("wear_params", "power_cap.levels_frac_tdp")]
    caps = [1.0, *levels]
    rfit = fit_r_summit()
    r = rfit["r_c_per_w"]
    index = pd.read_csv(SUPERCLOUD / "index.csv", dtype={"job": str})
    tau_min = float(read_artifact("tamper/thermal.json")["median_tau_min"])
    rows = Parallel(n_jobs=8)(delayed(job_gsu_h)(SUPERCLOUD / x.file, caps, tdp, r, 60.0 * tau_min, params)
                              for x in index.itertuples())
    rows = [x for x in rows if np.isfinite(x[1.0])]
    summary = pd.read_csv(ROOT / "artifacts" / "archetype_jobs_summary.csv")
    v1 = np.array([x[1.0] for x in rows])
    if len(v1) != len(summary):
        raise SystemExit("powercap: job count differs from archetype_jobs_summary.csv")
    repro = np.abs(v1 / summary["gsu_per_hour_v100"].to_numpy() - 1.0)
    if np.median(repro) > 1e-3:  # systematic mismatch; single jobs vary with the order of duplicate timestamps
        raise SystemExit(f"powercap: uncapped job GSU/h does not reproduce the archetypes (median {np.median(repro):.3%})")
    arch = read_artifact("archetypes.json")
    ids = [a["id"] for a in arch["archetypes"]]
    pen = param("wear_params", "power_cap.throughput_penalty")
    out_levels = {}
    for c in levels:
        # each job's capped/uncapped ratio applied to its archetype-run GSU/h (removes the small rainflow
        # differences from ties in the timestamp sort; see reproduction below)
        rel = np.array([x[c] / x[1.0] for x in rows]) * summary["gsu_h_h100"].to_numpy()
        gsu_h = {a: float(rel[summary["archetype"].to_numpy() == a].mean()) for a in ids}
        base = {a: next(z["gsu_h_mean"] for z in arch["archetypes"] if z["id"] == a) for a in ids}
        out_levels[f"{c:g}"] = {
            "cap_frac_tdp": c, "cap_w_v100": c * tdp, "gsu_h": gsu_h,
            "gsu_h_change_pct": {a: 100.0 * (gsu_h[a] / base[a] - 1.0) for a in ids},
            "throughput_penalty": pen[f"{c:g}"]["value"],
            "throughput_source": pen[f"{c:g}"].get("source") or ("assumption: " + pen[f"{c:g}"].get("note", "")),
            "throughput_assumption": bool(pen[f"{c:g}"].get("assumption", False)),
        }
    out = {
        "thermal_model": {"form": "T = T_in + R P, temperature follows a capped power cut through a first-order lag",
                          "tau_min": tau_min, "tau_source": "artifacts/tamper/thermal.json median_tau_min (Summit, B6 fit)",
                          **rfit,
                          "label": "R fitted on Summit (liquid-cooled V100 SXM2); applied to the Supercloud V100 PCIe "
                                   "traces as is. Air-cooled cards have a larger R, so the GSU saving is understated"},
        "levels": out_levels,
        "uncapped_gsu_h": {a: next(z["gsu_h_mean"] for z in arch["archetypes"] if z["id"] == a) for a in ids},
        "method": "P' = min(P, c TDP), T' = T - R lag_tau(P - P') on 1 s samples; GSU/h recomputed per job (wear/gsu.py), "
                  "bridged to H100 with the uncapped median job (archetypes.json bridge); archetype = mean over its jobs",
        "source_throughput": "Zhao et al. 2024, Sustainable Supercomputing for AI: GPU Power Capping at HPC Scale "
                             "(arXiv 2402.18593)",
        "n_jobs": len(rows),
        "reproduction": {"max_rel_diff": float(repro.max()), "median_rel_diff": float(np.median(repro)),
                         "note": "uncapped GSU/h recomputed here vs archetype_jobs_summary.csv; a few jobs have duplicate "
                                 "timestamps whose sort order changes rainflow counts, so each job's cap effect is "
                                 "taken as a ratio on one sorted trace"},
    }
    write_artifact("powercap.json", out, seed=None,
                   inputs=["data/reduced/supercloud/index.csv", "data/reduced/summit", "artifacts/archetypes.json",
                           "artifacts/archetype_jobs_summary.csv", "artifacts/tamper/thermal.json",
                           "configs/wear_params.yaml"])
    print(f"R = {r:.4f} C/W over {rfit['n_nodes']} Summit nodes (p10 {rfit['p10']:.4f}, p90 {rfit['p90']:.4f})")
    for c, lv in out_levels.items():
        print(f"cap {c}: " + "  ".join(f"{a} {lv['gsu_h'][a]:.2f} ({lv['gsu_h_change_pct'][a]:+.0f}%)" for a in ids)
              + f"  throughput -{100 * lv['throughput_penalty']:.1f}%")
    return out


def main() -> int:
    if not (SUPERCLOUD / "index.csv").exists() or not any(SUMMIT.glob("*.parquet")):
        if artifact_exists("powercap.json"):
            print("powercap: no reduced data; keeping cached artifacts/powercap.json")
            return 0
        print("powercap: needs data/reduced/supercloud and data/reduced/summit")
        return 1
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
