"""Reproduce the CPU decision, contract and review studies for the final jury deck."""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from eval.tamper_eval import stratum
from risk.paired_cashflows import Scenario, simulate_cashflows
from tools.artifacts import ROOT, read_artifact

from .finale_escrow import diagnose_legacy, locked_escrow, optimize
from .finale_signals import forecast_evaluate, forecast_fit, inspection_evaluate, inspection_fit, sample_assets
from .finale_titan_holdout import SOURCE
from .finale_titan_holdout import experiment as titan_holdout
from .finale_validation import study

CONFIG = ROOT / "configs/finale_decisions.json"
SOURCES = (
    "analysis/finale_decisions.py", "analysis/finale_signals.py", "analysis/finale_escrow.py",
    "analysis/finale_titan_holdout.py", "risk/paired_cashflows.py", "configs/finale_decisions.json",
    "artifacts/finale_validation.json", "artifacts/archetypes.json", "configs/finale_validation.json",
    "artifacts/tamper/per_event.parquet", "artifacts/tamper/per_node.parquet",
)


def worked_quote(baseline):
    case = baseline["main_obligor_case"]
    original = case["worked_lease"]
    base, flat = original["rent_monthly_usd"], original["flat_monthly_usd"]
    deposit, term = original["deposit_monthly_usd"], original["term_months"]
    tariff = original["tariff_usd_per_gsu"]
    total_deposit = term * deposit
    monthly = baseline["model_inputs"]["nominal_hurdle_pct"] / 1200
    d = (1 + monthly) ** -np.arange(1, term + 1)
    pv_flat = flat * d.sum()
    pv_condition = (base + deposit) * d.sum() - original["refund_usd"] * d[-1]
    nominal_threshold = (flat - base) * term
    discounted_threshold = total_deposit - (base + deposit - flat) * d.sum() / d[-1]
    thresholds = {k: float(v / tariff) if tariff and 0 <= v <= total_deposit else None for k, v in
                  (("nominal", nominal_threshold), ("discounted", discounted_threshold))}
    return {**original, "condition_monthly_cash_usd": base + deposit,
            "monthly_upfront_premium_pct": 100 * ((base + deposit) / flat - 1),
            "peak_escrow_usd": total_deposit, "monthly_discount_rate": monthly, "flat_pv_usd": float(pv_flat),
            "condition_pv_usd_at_worked_gsu": float(pv_condition), "break_even_gsu": thresholds,
            "expected_paid_nominal_usd": {k: case["scenarios"][k]["paid_usd_per_gpu"]
                                          for k in ("flat", "conditional_escrow")},
            "expected_paid_pv_usd": {k: case["scenarios"][k]["paid_pv_usd_per_gpu"]
                                     for k in ("flat", "conditional_escrow")}}


def review_study(baseline, cfg):
    settings = cfg["reporting"]
    nodes = pd.read_parquet(ROOT / "artifacts/tamper/per_node.parquet").set_index("host")
    events = pd.read_parquet(ROOT / "artifacts/tamper/per_event.parquet")
    draws = events[(events.kind == "underreport_load") & (events.severity == .8)].set_index("host").sort_index()
    clean = nodes.loc[draws.index]
    rate = 1000 * clean.clean_episodes.sum() / clean.node_days.sum()
    assert np.isclose(rate, baseline["telemetry"]["false_alerts_per_1000_node_days"])
    group = draws.load_frac.map(stratum)
    first = draws.delay_min.fillna(360).to_numpy()
    detected = draws.det_window.to_numpy(dtype=float)
    recoverable = np.clip(1 - first / 360, 0, 1) * detected
    rng = np.random.default_rng(cfg["bootstrap_seed"])
    idx = rng.integers(0, len(draws), (cfg["bootstrap_replicates"], len(draws)))
    boot_far = 1000 * clean.clean_episodes.to_numpy()[idx].sum(axis=1) / clean.node_days.to_numpy()[idx].sum(axis=1)
    strata, detection, remainder = {}, [], []
    for s in ("<25%", "25-60%", ">60%"):
        take = (group == s).to_numpy()
        detection.append(detected[take].mean())
        remainder.append(recoverable[take].mean())
        strata[s] = {"detected_by_6h": float(detection[-1]), "actionable_fraction_after_delays": float(remainder[-1]),
                     "detected_by_1h": float(draws.det_1h[take].mean()), "nodes": int(take.sum()),
                     "median_alarm_minutes_when_detected": float(np.median(first[take & detected.astype(bool)]))}
    mix_out = {}
    for key, mix in settings["load_mixes"].items():
        boot_det, boot_gain = np.zeros(len(idx)), np.zeros(len(idx))
        for w, s in zip(mix, strata, strict=True):
            selected = (group == s).to_numpy()[idx]
            counts = selected.sum(axis=1)
            boot_det += w * detected[idx].sum(axis=1, where=selected) / counts
            boot_gain += w * recoverable[idx].sum(axis=1, where=selected) / counts
        p, before_mitigation = np.dot(mix, detection), np.dot(mix, remainder)
        rows = []
        for prevalence in settings["event_prevalence_per_1000_node_days"]:
            for cost in settings["review_cost_usd"]:
                for amount in settings["exposure_usd_per_event"]:
                    for effect in settings["mitigation_fraction"]:
                        uplift = amount * effect * before_mitigation - cost * p
                        net = prevalence * uplift - cost * rate
                        net_once = prevalence * (amount * effect * boot_gain - cost * boot_det) - cost * boot_far
                        rows.append({
                            "events_per_1000_node_days": prevalence, "review_cost_usd": cost,
                            "exposed_usd_per_incident": amount, "mitigation_fraction_of_remaining_exposure": effect,
                            "reviews_per_1000_node_days": float(rate + p * prevalence),
                            "net_usd_per_1000_node_days": float(net),
                            "net_95_node_bootstrap_usd": np.quantile(net_once, [0.025, 0.975]).tolist(),
                            "break_even_events_per_1000_node_days": float(rate * cost / uplift) if uplift > 0 else None,
                            "break_even_exposure_usd_per_incident": float(
                                (rate + p * prevalence) * cost / (prevalence * effect * before_mitigation)),
                        })
        mix_out[key] = {"weights": mix, "detection_within_6h": float(p),
                        "remaining_exposure_fraction_before_mitigation": float(before_mitigation), "scenarios": rows}
    return {"clean_alerts_per_1000_node_days": float(rate), "strata": strata, "mixes": mix_out}


def experiments(cfg, baseline):
    legacy_cfg, cohorts, eco, market, inputs = study()
    scenario = Scenario(credit="obligor")
    assets = sum(c.count for c in cohorts)
    train_legacy = simulate_cashflows(cohorts, eco, market, **inputs, scenario=scenario,
                                     n_paths=legacy_cfg["pricing_paths"], seed=legacy_cfg["pricing_seed"])
    test_legacy = simulate_cashflows(cohorts, eco, market, **inputs, scenario=scenario,
                                    n_paths=legacy_cfg["evaluation_paths"], seed=legacy_cfg["evaluation_seed"])
    legacy = diagnose_legacy(test_legacy, train_legacy, inputs, eco, assets)
    for name, row in legacy["rows"].items():
        for key in ("mean_pct", "p99_pct", "es99_pct", "paid_pv_usd_per_gpu"):
            assert np.isclose(row[key], baseline["main_obligor_case"]["scenarios"][name][key], atol=1e-9, rtol=0)
    print("Reproduced the canonical fixed and condition escrow baseline.", flush=True)
    term, obs, monthly = inputs["term"], inputs["observe"], eco.annual_yield / 12
    dev, dev_flows = sample_assets(cohorts, eco, market, inputs, scenario,
                                   cfg["development_paths"], cfg["development_seed"])
    coefs = forecast_fit(dev, obs)
    growth = float(np.mean(dev.market_at_return / dev.market_observed))
    policy = inspection_fit(dev, term, monthly, cfg)
    choice, candidates, frontier = optimize(dev, dev_flows, inputs, eco, cohorts, cfg)
    # Secondary comparison under the condition winner's actual cost and deposit limits.
    # Select from the same development grid before accessing any evaluation outcomes.
    limit = choice["condition"]
    matched = [r for r in candidates["fixed"] if r["policy"]["deposit"] <= limit["policy"]["deposit"]
               and r["lessee_pv_premium_usd"] <= limit["lessee_pv_premium_usd"] and r["rent"] >= 0]
    matched_choice = ({"fixed": min(matched, key=lambda r: (r["es99_pct"], r["lessee_pv_premium_usd"])),
                       "condition": limit} if matched else None)
    del dev, dev_flows
    print("Locked forecast coefficients, inspection thresholds, rents and escrow contracts.", flush=True)
    configured = {
        "reference": (scenario, eco, True),
        "weak_wear": (replace(scenario, condition=.5, failure=.5), eco, True),
        "zero_wear": (replace(scenario, condition=0, failure=0), eco, True),
        "alternative_wear": (replace(scenario, alternative_wear=True), eco, True),
        "borrower_market_stress": (scenario, replace(eco, rho=.70), False),
        "lease_credit_diagnostic": (replace(scenario, credit="lease"), eco, False),
        "stronger_market_obsolescence": (scenario, replace(eco, m_bar=.25), False),
        "hypothetical_operator_response": (replace(scenario,
                                                   wear_reduction=cfg["escrow"]["behaviour_gsu_reduction_fraction"],
                                                   adoption=cfg["escrow"]["behaviour_adoption_fraction"]), eco, False),
    }
    outcomes = {}
    matched_result = None

    def score(panel, flows, detailed, reporting=1):
        obj = {"escrow": locked_escrow(panel, flows, choice, inputs, eco, cohorts, cfg, reporting=reporting)}
        if detailed:
            obj["forecast"] = forecast_evaluate(panel, coefs, growth, obs, cfg, reporting)
            obj["inspection"] = inspection_evaluate(panel, policy, term, monthly, cfg, reporting)
        return obj

    for name, (scenario, world, detailed) in configured.items():
        panel, flows = sample_assets(cohorts, world, market, inputs, scenario,
                                     cfg["holdout_paths"], cfg["holdout_seed"])
        outcomes[name] = score(panel, flows, detailed)
        if name == "reference":
            if matched_choice is not None:
                matched_result = locked_escrow(panel, flows, matched_choice, inputs, eco, cohorts, cfg)
            settings = cfg["reporting"]
            shape = panel.paid.shape
            persistent = np.random.default_rng([cfg["holdout_seed"], 20]).random(shape) < settings[
                "corrupted_report_fraction"]
            reporting = np.where(persistent, settings["reported_stress_multiplier"], 1.0)
            outcomes["imperfect_reporting"] = score(panel, flows, True, reporting)
        del panel, flows
        print(f"Evaluated paired holdout: {name}", flush=True)
    materiality = cfg["escrow"]["material_es99_percentage_points"]
    verdict = {}
    for name, outcome in outcomes.items():
        e = outcome["escrow"]
        delta, ci = e["condition_minus_fixed"], e["paired_95_intervals"]
        c, f = (e["scenarios"][k] for k in ("condition", "fixed"))
        verdict[name] = bool(ci["es99_pct"][1] <= -materiality
                             and ci["mean_lessee_pv_usd"][1] <= cfg["escrow"]["max_incremental_lessee_pv_usd"]
                             and c["max_contract_escrow_usd_per_gpu"] <= f["max_contract_escrow_usd_per_gpu"])
        e["additional_uniform_lessor_pv_needed_usd_per_gpu_for_es99_target"] = max(
            0, (delta["es99_pct"] + materiality) / 100 * inputs["cost"])
    behaviour_delta = {k: outcomes["hypothetical_operator_response"]["escrow"]["scenarios"][k]["es99_pct"]
                       - outcomes["reference"]["escrow"]["scenarios"][k]["es99_pct"] for k in choice}
    return {"legacy_reproduction": legacy, "escrow_locked": choice, "escrow_development_grid": candidates,
            "escrow_development_frontier": frontier, "holdout": outcomes, "escrow_passes_materiality_by_world": verdict,
            "escrow_matched_liquidity_reference": {"locked": matched_choice, "holdout": matched_result},
            "behaviour_es99_change_same_contract_pp": behaviour_delta,
            "behaviour_external_cost_usd_per_gpu": (cfg["escrow"]["behaviour_adoption_fraction"]
                                                     * cfg["escrow"]["behaviour_cost_usd_per_adopter"]),
            "forecast_coefficients": {k: v.tolist() for k, v in coefs.items()},
            "inspection_coefficients": {k: v.tolist() for k, v in policy[0].items()},
            "inspection_locked_threshold_usd": policy[1], "forecast_market_growth": growth,
            "inspection_market_growth": policy[2]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--titan", required=True, type=Path, help=f"Pinned public event CSV from {SOURCE}")
    parser.add_argument("--out", type=Path, default=ROOT / "artifacts/finale_decisions.json")
    args = parser.parse_args()
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    baseline = read_artifact("finale_validation.json")
    historical = titan_holdout(args.titan, cfg["bootstrap_seed"], cfg["bootstrap_replicates"])
    print(f"Titan {historical['holdout_gpus']} holdout cards: {historical['holdout_ipcw_brier']}", flush=True)
    result = {"configuration": cfg, "titan_holdout": historical, "worked_quote": worked_quote(baseline),
              "telemetry_review": review_study(baseline, cfg), **experiments(cfg, baseline),
              "source_sha256": {name: hashlib.sha256((ROOT / name).read_bytes() if name.endswith(".parquet") else
                                                   (ROOT / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                                for name in SOURCES}}
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Wrote {args.out}", flush=True)


if __name__ == "__main__":
    main()
