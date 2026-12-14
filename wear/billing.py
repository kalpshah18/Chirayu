"""Contract rules and billing (PLAN §4.5, task B3).

The four rules:

1. Under-reported power -> witness divergence -> alarm -> the month is billed at the
   p95 GSU rate + audit.
2. Billing temperature floor: T_bill = max(T_reported, T_hat(P) - n_sigma sigma_T), with
   the per-GPU thermal model T = T_in + R P fitted on the calibration day. The per-GPU
   power P is the reported power, which the witness has checked: lowering it to fake
   a cooler card is rule 1 / consistent fake.
3. Consistent fake (power and temperature): the witness still sees the real power ->
   same alarm and billing as rule 1.
4. Dropped data: the gap is billed at the p95 GSU rate (here the lease's own p95 hourly
   rate over its calibration day, the lessee's metered history).
Plus replay (signed-chain nonce mismatch, detected by construction) and card swap
(identity-chain break; the lease covenant treats it as default).

``python -m wear.billing`` checks every row on the evaluation data (the held-out
Summit nodes and their attack events from eval/tamper_eval.py) and writes
artifacts/tamper/rules.json: for each attack, the cheater's expected gain vs its
expected penalty, per GPU, in USD at the base reserve rate (eval/tamper_economics.py).
It also writes artifacts/calibration/thermal.json (median R over nodes, used by C8/B6).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from tools.artifacts import (
    ARTIFACTS,
    artifact_exists,
    param,
    read_artifact,
    write_artifact,
)

RULES = [
    {"attack": "underreport_load", "title": "Under-report power",
     "what_happens": "Witness divergence -> alarm -> month billed at the p95 GSU rate + audit",
     "why": "Evaded $ before the alarm < penalty"},
    {"attack": "underreport_heat", "title": "Under-report temperature",
     "what_happens": "Billing temperature floor: T_bill = max(T_reported, T_hat(P_witness) - 2 sigma_T)",
     "why": "Can't report cooler than the power you drew implies"},
    {"attack": "consistent_fake", "title": "Consistent fake (power and temperature)",
     "what_happens": "The witness still sees the real power -> alarm -> month billed at p95 + audit",
     "why": "The only way to beat the witness is to actually run the GPU cooler: the behaviour the reserve "
            "is meant to buy"},
    {"attack": "drop_data", "title": "Drop data", "what_happens": "Gap billed at the p95 GSU rate",
     "why": "Deleting logs costs more than it hides"},
    {"attack": "replay", "title": "Replay", "what_happens": "Ledger nonce mismatch -> chain break",
     "why": "Detected by construction"},
    {"attack": "swap_identity", "title": "Swap card",
     "what_happens": "Identity chain break (attestation binding at pilot)",
     "why": "Detected; the lease covenant treats it as default"},
]


# ---- the rules themselves ---------------------------------------------------------------------

def fit_thermal(temp: np.ndarray, power: np.ndarray) -> dict:
    """T = T_in + R P by least squares on 1-minute means; sigma_T = 1.4826 MAD of residuals."""
    ok = np.isfinite(temp) & np.isfinite(power)
    if ok.sum() < 30 or np.ptp(power[ok]) < 5.0:
        return {"t_in": float(np.nanmedian(temp)) if np.isfinite(temp).any() else np.nan, "r": 0.0,
                "sigma": np.nan, "ok": False}
    R, t_in = np.polyfit(power[ok], temp[ok], 1)
    res = temp[ok] - (t_in + R * power[ok])
    sigma = 1.4826 * float(np.median(np.abs(res - np.median(res))))
    return {"t_in": float(t_in), "r": float(R), "sigma": max(sigma, 0.5), "ok": True}


def temperature_floor(t_reported: np.ndarray, power: np.ndarray, fit: dict, n_sigma: float) -> np.ndarray:
    if not np.isfinite(fit.get("sigma", np.nan)):
        return np.asarray(t_reported, dtype=float)
    floor = fit["t_in"] + fit["r"] * np.asarray(power, dtype=float) - n_sigma * fit["sigma"]
    return np.fmax(np.asarray(t_reported, dtype=float), floor)


def billed_gsu(reported_gsu: float, hours: float, p95_rate: float, alarm: bool = False,
               gap_hours: float = 0.0) -> float:
    """GSU billed for a period: worst case (p95 rate for the whole period) after an alarm,
    else the reported GSU plus the p95 rate for every hour with no data."""
    if alarm:
        return max(reported_gsu, p95_rate * hours)
    return reported_gsu + p95_rate * gap_hours


# ---- evaluation on the held-out nodes ----------------------------------------------------------

def node_pass(host: str, directory: Path, starts: dict[str, int], duration: int, n_sigma: float) -> dict:
    from eval.tamper_eval import CAL_MIN, load_minutes, window_gsu
    from wear.gsu import GsuParams

    params = GsuParams.from_yaml(tdp_w=param("wear_params", "tdp_w.V100"))
    m = load_minutes(host, directory)
    cal = m.iloc[:CAL_MIN]
    fits = {i: fit_thermal(cal[f"gpu{i}_core_temp"].to_numpy(float), cal[f"gpu{i}_power"].to_numpy(float))
            for i in range(6)}
    hourly = [window_gsu(m, a, a + 60, params) / 6.0 for a in range(0, CAL_MIN, 60)]
    p95_hourly = float(np.nanquantile(hourly, 0.95))
    out = {"host": host, "p95_hourly_gsu_v100": p95_hourly,
           "r_c_per_w": [fits[i]["r"] for i in range(6) if fits[i]["ok"]],
           "sigma_t": [fits[i]["sigma"] for i in range(6) if fits[i]["ok"]],
           "t_in": [fits[i]["t_in"] for i in range(6) if fits[i]["ok"]], "events": []}
    for label, start in starts.items():
        end = start + duration
        true = window_gsu(m, start, end, params) / 6.0
        if label.startswith("underreport_heat"):
            delta = float(label.split("-")[1].rstrip("C"))
            rep, bill, cap = m.copy(), m.copy(), m.copy()
            sl = slice(start, end)
            for i in range(6):
                tc, pc = f"gpu{i}_core_temp", f"gpu{i}_power"
                t_true = m[tc].to_numpy(float)
                t_rep = t_true.copy()
                t_rep[sl] -= delta
                rep[tc] = t_rep
                t_bill = t_rep.copy()
                t_bill[sl] = temperature_floor(t_rep[sl], m[pc].to_numpy(float)[sl], fits[i], n_sigma)
                bill[tc] = t_bill
                # the best a liar can do under the floor: report exactly the floor wherever it is below the truth
                t_cap = t_true.copy()
                t_cap[sl] = np.fmin(t_true[sl], temperature_floor(np.full(end - start, -np.inf),
                                                                  m[pc].to_numpy(float)[sl], fits[i], n_sigma))
                cap[tc] = t_cap
            out["events"].append({"label": label, "true_gsu_v100": true,
                                  "hidden_raw_v100": true - window_gsu(rep, start, end, params) / 6.0,
                                  "hidden_after_floor_v100": true - window_gsu(bill, start, end, params) / 6.0,
                                  "hidden_cap_v100": true - window_gsu(cap, start, end, params) / 6.0})
        elif label == "drop_data":
            billed = billed_gsu(0.0, duration / 60.0, p95_hourly, gap_hours=duration / 60.0)
            out["events"].append({"label": label, "true_gsu_v100": true, "billed_gsu_v100": billed,
                                  "hidden_after_rule_v100": true - billed})
    return out


def run_nodes(workers: int) -> pd.DataFrame:
    from eval.tamper_eval import _parallel

    split_path = Path("data/reduced/summit/split.json")
    split = json.loads(split_path.read_text())
    ev = pd.read_parquet(ARTIFACTS / "tamper" / "per_event.parquet")
    labels = [lb for lb in ev["label"].unique() if lb.startswith("underreport_heat") or lb == "drop_data"]
    sub = ev[ev["label"].isin(labels)]
    starts = {h: dict(zip(g["label"], g["start_min"].astype(int), strict=True)) for h, g in sub.groupby("host")}
    duration = int(60 * param("risk_params", "tamper.attack_duration_h"))
    n_sigma = param("risk_params", "tamper.temperature_floor_sigmas")
    hosts = [h for h in split["heldout"] if h in starts]
    res = _parallel(lambda h: node_pass(h, split_path.parent, starts[h], duration, n_sigma), hosts, workers)
    rows, thermal = [], []
    for r in res:
        thermal.append({"host": r["host"], "p95_hourly_gsu_v100": r["p95_hourly_gsu_v100"],
                        "r_c_per_w": float(np.median(r["r_c_per_w"])) if r["r_c_per_w"] else np.nan,
                        "sigma_t": float(np.median(r["sigma_t"])) if r["sigma_t"] else np.nan,
                        "t_in": float(np.median(r["t_in"])) if r["t_in"] else np.nan})
        for e in r["events"]:
            rows.append({"host": r["host"], **e})
    pd.DataFrame(thermal).to_parquet(ARTIFACTS / "tamper" / "thermal_per_node.parquet", index=False)
    df = pd.DataFrame(rows)
    df.to_parquet(ARTIFACTS / "tamper" / "rules_per_event.parquet", index=False)
    return df


def evaluate(workers: int = 12, cached_ok: bool = True) -> dict:
    econ = read_artifact("tamper/economics.json")
    summary = read_artifact("tamper/summary.json")
    ref = econ["headline_reference"]
    med = econ["reference_medians_v100_gsu_per_gpu_hour"][ref]
    r = econ["base_reserve"]["r_usd_per_gsu"]
    gsu_month = econ["base_reserve"]["gsu_month"]
    arch = read_artifact("archetypes.json")["archetypes"]
    book = {les for les in ("light", "steady", "bursty")}
    ratios = {a["id"]: a["gsu_h_quantiles"]["p95"] / a["gsu_h_mean"] for a in arch if a["id"] in book}
    p95_ratio = min(ratios.values())                                   # the smallest penalty: conservative
    penalty_month = r * (p95_ratio - 1.0) * gsu_month
    duration_h = param("risk_params", "tamper.attack_duration_h")
    windows_per_month = 730.0 / duration_h

    cached = ARTIFACTS / "tamper" / "rules_per_event.parquet"
    if cached_ok and cached.exists() and not Path("data/reduced/summit/split.json").exists():
        nodes = pd.read_parquet(cached)
        print("reduced Summit data not found: using cached rules_per_event.parquet")
    elif cached_ok and cached.exists() and (ARTIFACTS / "tamper" / "thermal_per_node.parquet").exists():
        nodes = pd.read_parquet(cached)
    else:
        nodes = run_nodes(workers)
    thermal = pd.read_parquet(ARTIFACTS / "tamper" / "thermal_per_node.parquet")

    det = {row["label"]: row for row in summary["by_attack"]}
    rows = []
    for e in econ["by_attack"]:
        lab, kind = e["label"], e["kind"]
        h = e[ref]
        p_det = det[lab]["det_window"]
        gain_event = h["usd_mean"]                                     # $ hidden before the alarm (whole window if none)
        row = {"label": lab, "kind": kind, "severity": e["severity"], "p_detect_window": p_det}
        if kind in ("underreport_load", "consistent_fake"):
            pen_event = p_det * penalty_month
            undet = h["usd_window_if_undetected_mean"]
            # sustained cheating, window after window, until caught (geometric number of windows)
            sustained_gain = ((1 - p_det) / max(p_det, 1e-9)) * undet + gain_event
            p_caught_month = 1 - (1 - p_det) ** windows_per_month
            row.update({"expected_gain_usd": gain_event, "expected_penalty_usd": pen_event,
                        "sustained_gain_usd": sustained_gain, "sustained_penalty_usd": p_caught_month * penalty_month,
                        "holds": bool(gain_event < pen_event and sustained_gain < p_caught_month * penalty_month),
                        "basis": "per GPU per 6 h attack window; penalty = month re-billed at p95"})
        elif kind == "underreport_heat":
            sub = nodes[nodes["label"] == lab]
            sub = sub[np.isfinite(sub[["hidden_raw_v100", "hidden_after_floor_v100", "hidden_cap_v100"]]).all(axis=1)]
            raw = np.maximum(sub["hidden_raw_v100"].to_numpy(float), 0.0) / med * r
            after = np.maximum(sub["hidden_after_floor_v100"].to_numpy(float), 0.0) / med * r
            cap = np.maximum(sub["hidden_cap_v100"].to_numpy(float), 0.0) / med * r
            removed = 1 - after.mean() / raw.mean() if raw.mean() > 0 else 1.0
            bill = econ["base_reserve"]["reserve_month_usd"]
            row.update({"expected_gain_usd_without_floor": float(raw.mean()), "expected_gain_usd": float(after.mean()),
                        "gain_p95_usd": float(np.quantile(after, 0.95)), "share_removed_by_floor": float(removed),
                        "cap_usd_mean": float(cap.mean()), "expected_penalty_usd": 0.0, "n_events": int(len(after)),
                        "sustained_month_usd_at_cap": float(cap.mean() * windows_per_month),
                        "sustained_month_pct_of_reserve_bill": float(100 * cap.mean() * windows_per_month / bill),
                        "holds": bool(after.mean() <= cap.mean() * 1.01 + 1e-12),
                        "basis": "Not caught by the witness (power is real). The floor bills at least T_hat(P) - 2 sigma, so "
                                 "the gain is capped by what reporting exactly the floor would hide, however large the "
                                 "lie. Holds if the mean gain under the floor <= that cap. The cap is not zero: a "
                                 "sustained floor-hugging lie is the residual the thermal detector (B6) targets."})
        elif kind == "drop_data":
            sub = nodes[nodes["label"] == lab]
            net = sub["hidden_after_rule_v100"].to_numpy(float) / med * r
            net = net[np.isfinite(net)]
            row.update({"expected_gain_usd": float(net.mean()), "share_events_gain_positive": float((net > 0).mean()),
                        "gain_p95_usd": float(np.quantile(net, 0.95)), "expected_penalty_usd": 0.0,
                        "n_events": int(len(net)), "holds": bool(net.mean() < 0),
                        "basis": "gap billed at the node's own p95 hourly GSU (calibration day); gain = true GSU in "
                                 "the gap - billed GSU"})
        elif kind == "replay":
            row.update({"expected_gain_usd": 0.0, "expected_penalty_usd": penalty_month, "p_detect_window": 1.0,
                        "p_detect_witness": p_det, "holds": True,
                        "basis": "nonce mismatch in the signed chain on the first replayed record (by construction, "
                                 "ledger/chain.py); the witness alone also detects 97%"})
        elif kind == "swap_identity":
            row.update({"expected_gain_usd": 0.0, "expected_penalty_usd": None, "p_detect_window": 1.0,
                        "p_detect_witness": p_det, "holds": True,
                        "basis": "identity-chain break (attestation binding at pilot) -> lease default covenant"})
        rows.append(row)

    th = thermal.dropna(subset=["r_c_per_w"])
    thermal_art = {"model": "T = T_in + R P per GPU, least squares on calibration-day 1-min means (Summit V100)",
                   "r_c_per_w_median": float(th["r_c_per_w"].median()),
                   "r_c_per_w_iqr": [float(th["r_c_per_w"].quantile(0.25)), float(th["r_c_per_w"].quantile(0.75))],
                   "t_in_c_median": float(th["t_in"].median()), "sigma_t_c_median": float(th["sigma_t"].median()),
                   "n_nodes": int(len(th)), "label": "fitted from the A1 Summit extract (median over held-out nodes)"}
    write_artifact("calibration/thermal.json", thermal_art, seed=None,
                   inputs=["data/reduced/summit (held-out nodes)", "artifacts/tamper/thermal_per_node.parquet"])

    by_kind = {}
    for row in rows:
        by_kind.setdefault(row["kind"], []).append(row)
    table = []
    for rule in RULES:
        rs = by_kind.get(rule["attack"], [])
        table.append({**rule, "holds": bool(rs) and all(x["holds"] for x in rs), "evidence": rs})
    out = {
        "rules": table,
        "all_hold": all(t["holds"] for t in table),
        "penalty": {"p95_over_mean_ratio": p95_ratio, "ratios_by_archetype": ratios, "penalty_month_usd": penalty_month,
                    "basis": "month re-billed at the p95 GSU rate of the base lessee (1.0 GSU/h mean, the smallest "
                             "p95/mean ratio among the book's archetypes); audit cost not counted (conservative)"},
        "reserve": econ["base_reserve"], "reference_median": {"name": ref, "v100_gsu_per_gpu_hour": med},
        "temperature_floor_sigmas": param("risk_params", "tamper.temperature_floor_sigmas"),
        "thermal": thermal_art,
    }
    write_artifact("tamper/rules.json", out, seed=None,
                   inputs=["artifacts/tamper/economics.json", "artifacts/tamper/summary.json",
                           "artifacts/tamper/rules_per_event.parquet", "artifacts/archetypes.json"])
    for t in table:
        print(f"{'OK ' if t['holds'] else 'NO '} {t['title']}")
        for x in t["evidence"]:
            print(f"      {x['label']:24s} gain ${x.get('expected_gain_usd', 0):.4f}  penalty "
                  f"{x.get('expected_penalty_usd')}")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--force", action="store_true", help="recompute the per-node pass even if cached")
    a = ap.parse_args()
    if a.force and artifact_exists("tamper/rules.json"):
        (ARTIFACTS / "tamper" / "rules_per_event.parquet").unlink(missing_ok=True)
    evaluate(workers=a.workers, cached_ok=not a.force)
