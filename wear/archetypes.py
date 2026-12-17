"""Lessee archetypes from real GPU job traces (PLAN §4.6, task C3).

Source: the MIT Supercloud labelled DNN jobs fetched by data/fetch_supercloud.py
(1 s, nvidia-smi). For each job, over all of its GPUs:

- mean and p95 GPU temperature;
- mean, p95 and std of power as a fraction of TDP (the cards are V100 PCIe,
  250 W; configs/wear_params.yaml tdp_w.V100_PCIe);
- rainflow cycles per GPU-hour with a temperature range >= 5 C;
- share of time above 80% of TDP;
- GSU per GPU-hour on its own V100 trace (wear/gsu.py).

Jobs are clustered with a Gaussian mixture (k = 3 or 4 by BIC) on the
standardised features and the clusters are named by what they are.

V100 -> H100 bridge (assumption, labelled): relative stress index of a job =
its GSU/h / the median GSU/h over all jobs; an H100 lessee's GSU/h = 1.0 x
that index. Relative behaviour transfers; absolute temperatures do not.

Rank stability (wear/sensitivity.py): the steady-vs-bursty ordering of mean
H100 GSU/h is recomputed for 2,000 draws from the parameter ranges in
configs/wear_params.yaml.

Writes artifacts/archetypes.json. If the reduced Supercloud data is absent
(clean clone), the cached artifact is kept.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from tools.artifacts import ROOT, artifact_exists, param, write_artifact
from wear.gsu import GsuParams, gsu
from wear.rainflow_cycles import rainflow_count

DATA = ROOT / "data" / "reduced" / "supercloud"
FEATURES = ["temp_mean", "temp_p95", "power_mean_frac", "power_p95_frac", "power_std_frac",
            "cycles_per_hour", "share_above_80pct_tdp"]
QUANTILES = [0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95]
SEED = 20261214

FAMILY = {"U3": "U-Net", "U4": "U-Net", "U5": "U-Net", "bert": "BERT", "distilbert": "DistilBERT",
          "vgg": "VGG", "resnet": "ResNet", "inception": "Inception", "dimenet": "GNN", "schnet": "GNN",
          "pna": "GNN", "conv": "GNN"}


def family(label: str) -> str:
    for k, v in FAMILY.items():
        if label.startswith(k):
            return v
    return label


def featurise(job: str, label: str, path: Path, tdp: float, params: GsuParams) -> dict:
    d = pd.read_parquet(path)
    feats: dict = {"job": job, "label": label, "family": family(label)}
    temps, powers, gsu_total, hours = [], [], 0.0, 0.0
    cycles_5c, cycle_ranges, cycle_counts = 0.0, [], []
    minute_rows = []
    for _, g in d.groupby(["node", "gpu_index"]):
        g = g.sort_values("timestamp")
        t = g["temperature_gpu"].to_numpy(float)
        p = g["power_draw_W"].to_numpy(float)
        ok = np.isfinite(t) & np.isfinite(p)
        t, p = t[ok], p[ok]
        if len(t) < 60:
            continue
        dt = np.full(len(t), 1.0 / 3600.0)  # one sample = one second after the 1 s resample
        res = gsu(t, p, dt, params=params)
        gsu_total += res["gsu"]
        hours += dt.sum()
        cyc = rainflow_count(t)
        cycles_5c += sum(c.count for c in cyc if c.range >= 5.0)
        cycle_ranges += [c.range for c in cyc]
        cycle_counts += [c.count for c in cyc]
        temps.append(t)
        powers.append(p)
        mins = pd.DataFrame({"m": (g["timestamp"].to_numpy()[ok] - g["timestamp"].to_numpy()[ok][0]).astype("timedelta64[s]").astype(np.int64) // 60,
                             "t": t, "p": p}).groupby("m").agg(t=("t", "mean"), p=("p", "mean"), n=("t", "size"))
        minute_rows.append(mins)
    if hours <= 0:
        return {}
    T, P = np.concatenate(temps), np.concatenate(powers)
    feats.update({
        "gpu_hours": hours,
        "temp_mean": float(T.mean()), "temp_p95": float(np.percentile(T, 95)),
        "power_mean_frac": float(P.mean() / tdp), "power_p95_frac": float(np.percentile(P, 95) / tdp),
        "power_std_frac": float(P.std() / tdp),
        "cycles_per_hour": float(cycles_5c / hours),
        "share_above_80pct_tdp": float(np.mean(P > 0.8 * tdp)),
        "gsu_per_hour_v100": float(gsu_total / hours),
    })
    mm = pd.concat(minute_rows)
    feats["_minutes"] = {"t": mm["t"].to_numpy(np.float32), "p": mm["p"].to_numpy(np.float32),
                         "h": (mm["n"].to_numpy(np.float32) / 3600.0)}
    feats["_cycles"] = {"r": np.asarray(cycle_ranges, np.float32), "c": np.asarray(cycle_counts, np.float32)}
    return feats


def fit_gmm(x: np.ndarray, seed: int) -> tuple[object, int, dict]:
    from sklearn.mixture import GaussianMixture

    bics, models = {}, {}
    for k in (3, 4):
        gm = GaussianMixture(n_components=k, covariance_type="full", n_init=10, random_state=seed).fit(x)
        bics[k], models[k] = float(gm.bic(x)), gm
    k_best = min(bics, key=bics.get)
    return models[k_best], k_best, bics


def name_clusters(means: pd.DataFrame) -> dict[int, tuple[str, str]]:
    """Names from standardised cluster means: lowest mean power = light; of the rest, most
    variable (power std + cycling) = bursty; the rest are steady (the higher-power one heavy)."""
    left = list(means.index)
    names = {}
    light = means.loc[left, "power_mean_frac"].idxmin()
    names[light] = ("light", "Light load: low average power, inference-like")
    left.remove(light)
    burst_score = means.loc[left, "power_std_frac"] + means.loc[left, "cycles_per_hour"]
    bursty = burst_score.idxmax()
    names[bursty] = ("bursty", "Bursty experimentation: variable power, frequent thermal cycles")
    left.remove(bursty)
    left = sorted(left, key=lambda c: means.loc[c, "power_mean_frac"])
    if len(left) == 1:
        names[left[0]] = ("steady", "Steady training: high, even power")
    else:
        names[left[0]] = ("steady", "Steady training: high, even power")
        names[left[1]] = ("steady_heavy", "Heavy steady training: near-TDP power for long stretches")
    return names


def sensitivity(jobs: list[dict], assign: np.ndarray, ids: list[str], n_draws: int, seed: int) -> dict:
    """Recompute every job's GSU/h for parameter draws from the configured ranges."""
    from tools.artifacts import load_config

    cfg = load_config("wear_params")
    tat = cfg["time_at_temperature_power"]
    rng = np.random.default_rng(seed)

    def draw(node):
        lo, hi = node["range"]
        return rng.uniform(lo, hi, n_draws)

    ea_c, ea_h = draw(tat["activation_energy_ev"]["cool_regime"]), draw(tat["activation_energy_ev"]["hot_regime"])
    n_exp, w_c = draw(tat["power_exponent_n"]), draw(cfg["thermal_cycling"]["weight_w_c"])
    m_exp, dtref = draw(cfg["thermal_cycling"]["exponent_m"]), draw(cfg["thermal_cycling"]["delta_T_ref_c"])
    t_ref, p_ref = draw(cfg["reference"]["T_ref_c"]), draw(cfg["reference"]["P_ref_frac_tdp"])
    kb = tat["boltzmann_ev_per_k"]["value"]
    bound = tat["regime_boundary_c"]["value"]
    tdp = param("wear_params", "tdp_w.V100_PCIe")

    T = np.concatenate([j["_minutes"]["t"] for j in jobs]).astype(float)
    P = np.concatenate([j["_minutes"]["p"] for j in jobs]).astype(float)
    H = np.concatenate([j["_minutes"]["h"] for j in jobs]).astype(float)
    owner = np.concatenate([np.full(len(j["_minutes"]["t"]), i) for i, j in enumerate(jobs)])
    hours = np.bincount(owner, weights=H)
    cr = [j["_cycles"]["r"].astype(float) for j in jobs]
    cc = [j["_cycles"]["c"].astype(float) for j in jobs]
    inv_t = 1.0 / (T + 273.15)
    hot = T >= bound
    logp = np.log(np.clip(P / tdp, 1e-6, None))

    steady_i = ids.index("steady") if "steady" in ids else None
    bursty_i = ids.index("bursty") if "bursty" in ids else None
    base = {"ea_c": tat["activation_energy_ev"]["cool_regime"]["value"],
            "ea_h": tat["activation_energy_ev"]["hot_regime"]["value"],
            "n": tat["power_exponent_n"]["value"], "w_c": cfg["thermal_cycling"]["weight_w_c"]["value"],
            "m": cfg["thermal_cycling"]["exponent_m"]["value"], "dtref": cfg["thermal_cycling"]["delta_T_ref_c"]["value"],
            "t_ref": cfg["reference"]["T_ref_c"]["value"], "p_ref": cfg["reference"]["P_ref_frac_tdp"]["value"]}

    def arch_means(q: dict) -> np.ndarray:
        ea = np.where(hot, q["ea_h"], q["ea_c"])
        rate = np.exp((ea / kb) * (1.0 / (q["t_ref"] + 273.15) - inv_t) + q["n"] * (logp - np.log(q["p_ref"])))
        g = np.bincount(owner, weights=rate * H, minlength=len(jobs))
        g += np.array([q["w_c"] * np.sum(c * (r / q["dtref"]) ** q["m"]) for r, c in zip(cr, cc, strict=True)])
        rel = (g / hours) / np.median(g / hours)
        return np.array([rel[assign == k].mean() for k in range(len(ids))])

    b = arch_means(base)
    base_order = tuple(np.argsort(b))
    base_sign = np.sign(b[bursty_i] - b[steady_i]) if steady_i is not None and bursty_i is not None else 0.0
    same_sb, same_full = 0, 0
    for d in range(n_draws):
        q = {"ea_c": ea_c[d], "ea_h": ea_h[d], "n": n_exp[d], "w_c": w_c[d], "m": m_exp[d], "dtref": dtref[d],
             "t_ref": t_ref[d], "p_ref": p_ref[d]}
        mm = arch_means(q)
        if base_sign:
            same_sb += int(np.sign(mm[bursty_i] - mm[steady_i]) == base_sign)
        same_full += int(tuple(np.argsort(mm)) == base_order)
    return {"n_draws": n_draws, "steady_vs_bursty": same_sb / n_draws if base_sign else None,
            "base_relation": ("bursty > steady" if base_sign > 0 else "steady > bursty") if base_sign else None,
            "full_order": same_full / n_draws, "base_order": [ids[i] for i in base_order],
            "base_means": {ids[i]: float(b[i]) for i in range(len(ids))}}


def build(seed: int = SEED, n_draws: int | None = None) -> dict:
    from joblib import Parallel, delayed
    from sklearn.preprocessing import StandardScaler

    tdp = param("wear_params", "tdp_w.V100_PCIe")
    params = GsuParams.from_yaml(tdp_w=tdp)
    index = pd.read_csv(DATA / "index.csv", dtype={"job": str})
    rows = Parallel(n_jobs=8)(delayed(featurise)(r.job, r.label, DATA / r.file, tdp, params) for r in index.itertuples())
    jobs = [r for r in rows if r]
    feats = pd.DataFrame([{k: v for k, v in j.items() if not k.startswith("_")} for j in jobs])
    x = StandardScaler().fit_transform(feats[FEATURES].to_numpy())
    gm, k, bics = fit_gmm(x, seed)
    assign = gm.predict(x)
    zmeans = pd.DataFrame(x, columns=FEATURES).groupby(assign).mean()
    names = name_clusters(zmeans)
    order = sorted(names, key=lambda c: feats.loc[assign == c, "gsu_per_hour_v100"].mean())
    remap = {c: i for i, c in enumerate(order)}
    assign = np.array([remap[a] for a in assign])
    ids = [names[c][0] for c in order]
    median_v100 = float(feats["gsu_per_hour_v100"].median())
    feats["rel_index"] = feats["gsu_per_hour_v100"] / median_v100
    feats["gsu_h_h100"] = 1.0 * feats["rel_index"]
    feats["archetype"] = [ids[a] for a in assign]

    arch = []
    for i, c in enumerate(order):
        sub = feats[assign == i]
        v = sub["gsu_h_h100"].to_numpy()
        edges = np.linspace(0.0, float(np.ceil(feats["gsu_h_h100"].quantile(0.99) * 2) / 2), 21)
        hist, _ = np.histogram(np.clip(v, 0, edges[-1]), bins=edges)
        arch.append({
            "id": ids[i], "name": names[c][1].split(":")[0], "description": names[c][1],
            "n_jobs": len(sub), "gpu_hours": float(sub["gpu_hours"].sum()),
            "gsu_h_mean": float(v.mean()), "gsu_h_std": float(v.std(ddof=1)) if len(v) > 1 else 0.0,
            "gsu_h_quantiles": {f"p{int(q * 100):02d}": float(np.quantile(v, q)) for q in QUANTILES},
            "gsu_h_samples": sorted(float(a) for a in v),
            "hist": {"edges": edges.tolist(), "counts": hist.tolist()},
            "features": {f: float(sub[f].mean()) for f in [*FEATURES, "gsu_per_hour_v100"]},
            "labels": sub["label"].value_counts().to_dict(),
            "families": sub["family"].value_counts().to_dict(),
            "source": "MIT Supercloud labelled DNN jobs (datacenter-challenge/202201), V100 PCIe traces at 1 s",
        })
    n_draws = n_draws or int(param("wear_params", "sensitivity.n_samples"))
    stab = sensitivity(jobs, assign, ids, n_draws, seed)
    out = {
        "archetypes": arch,
        "rank_stability": {**stab, "target": param("wear_params", "sensitivity.target_rank_stability"),
                           "method": "uniform draws over every ranged parameter in configs/wear_params.yaml "
                                     "(Ea cool/hot, n, w_c, m, dT_ref, T_ref, P_ref); GSU/h recomputed per job "
                                     "on 1-minute means plus the job's own rainflow cycles; rank of archetype mean "
                                     "relative index"},
        "clustering": {"method": "GaussianMixture(full covariance, n_init=10) on standardised features",
                       "features": FEATURES, "k": int(k), "bic": bics, "seed": seed},
        "bridge": {"median_gsu_per_hour_v100": median_v100, "h100_gsu_h_at_median": 1.0,
                   "assumption": True,
                   "note": "H100 GSU/h = 1.0 x (job GSU/h / median job GSU/h); relative behaviour transfers, "
                           "absolute temperatures do not"},
        "data": {"n_jobs": len(feats), "n_labels": int(feats["label"].nunique()), "tdp_w": tdp,
                 "source": "s3://mit-supercloud-dataset/datacenter-challenge/202201/ (labelled jobs)"},
    }
    feats.drop(columns=[c for c in feats.columns if c.startswith("_")]).to_csv(
        ROOT / "artifacts" / "archetype_jobs_summary.csv", index=False, columns=["archetype", "family", *FEATURES,
                                                                               "gsu_per_hour_v100", "gsu_h_h100"])
    write_artifact("archetypes.json", out, seed=seed, inputs=["data/reduced/supercloud/index.csv"])
    for a in arch:
        print(f"{a['id']:<13} n={a['n_jobs']:>3} mean GSU/h {a['gsu_h_mean']:.2f}  p50 {a['gsu_h_quantiles']['p50']:.2f}"
              f"  power {a['features']['power_mean_frac']:.2f} TDP  cycles/h {a['features']['cycles_per_hour']:.1f}")
    print("rank stability:", stab)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draws", type=int, default=None)
    a = ap.parse_args()
    if not (DATA / "index.csv").exists():
        if artifact_exists("archetypes.json"):
            print("archetypes: no reduced Supercloud data; keeping cached artifacts/archetypes.json")
            return 0
        print("no Supercloud data and no cached archetypes; run `python -m data.fetch_supercloud`")
        return 1
    build(n_draws=a.draws)
    return 0


if __name__ == "__main__":
    sys.exit(main())
