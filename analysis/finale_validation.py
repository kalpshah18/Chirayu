"""Reproduce the CPU financial audit using committed calibration and workload artifacts."""
from __future__ import annotations

import argparse
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import beta, chi2

from eval.tamper_eval import CAL_MIN, stratum
from risk.book import lessees, load_archetypes
from risk.market import default_market
from risk.montecarlo import default_economics
from risk.paired_cashflows import Cohort, Scenario, bootstrap_differences, quote_rents, simulate_cashflows, summarize
from risk.pricing import default_inputs, reserve_rate
from tools.artifacts import ROOT, param, read_artifact

CONFIG = ROOT / "configs/finale_validation.json"
SUMMIT_SPLIT = "artifacts/tamper/split.json"
INPUTS = (
    "configs/finale_validation.json", "configs/lessees.yaml", "configs/risk_params.yaml", "configs/wear_params.yaml",
    "artifacts/archetypes.json", "artifacts/calibration/titan_aft.json", "artifacts/calibration/market.json",
    "artifacts/structuring.json", "artifacts/pricer.json", "artifacts/book.json",
    "artifacts/tamper/summary.json", "artifacts/tamper/tuning_grid.csv", "artifacts/tamper/per_event.parquet",
    "artifacts/tamper/per_node.parquet", SUMMIT_SPLIT,
    "analysis/finale_validation.py", "risk/paired_cashflows.py", "eval/tamper_eval.py",
    "risk/hazard.py", "risk/market.py", "risk/montecarlo.py", "risk/pricing.py", "risk/residual.py",
    "ledger/divergence.py",
)


def study():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    arch = load_archetypes()
    cohorts = [Cohort(c["id"], c["n_gpus"], arch[c["archetype"]]["samples"], c["archetype"]) for c in lessees()]
    eco, market = default_economics(), default_market()
    cost = float(param("risk_params", "asset.cost_usd"))
    size = sum(c.count for c in cohorts)
    pooled_mean = sum(c.count * c.samples.mean() for c in cohorts) / size
    term = cfg["term_months"]
    quote = default_inputs(term_months=term)
    monthly_usage = quote.gsu_per_month(pooled_mean)
    tariff = max(float(reserve_rate(quote, term * monthly_usage)), 0.0)
    deposit = float(tariff * monthly_usage * cfg["escrow_multiple"])
    inputs = {"term": term, "observe": cfg["observation_month"], "cost": cost, "tariff": tariff, "deposit": deposit,
              "cover_strike": cfg["cover_strike_usd"], "cover_limit": cfg["cover_limit_usd"]}
    return cfg, cohorts, eco, market, inputs


def compare(cfg, cohorts, eco, market, inputs, scenario, *, sensitivity=False):
    n_paths = cfg["sensitivity_paths"] if sensitivity else cfg["evaluation_paths"]
    pricing_paths = cfg["sensitivity_paths"] if sensitivity else cfg["pricing_paths"]
    train = simulate_cashflows(cohorts, eco, market, **inputs, n_paths=pricing_paths, seed=cfg["pricing_seed"],
                               scenario=scenario)
    evaluation = simulate_cashflows(cohorts, eco, market, **inputs, n_paths=n_paths, seed=cfg["evaluation_seed"],
                                    scenario=scenario, forecast=None if sensitivity else train)
    size = sum(c.count for c in cohorts)
    notional = size * inputs["cost"]
    discount = (1 + eco.annual_yield / 12) ** -np.arange(inputs["term"] + 1)
    q = float(param("risk_params", "value_of_data.senior_exceedance_pi"))
    rents = quote_rents(train, discount, notional)
    rows, losses, signed = summarize(evaluation, train, rents, discount, notional, size, inputs["deposit"], q)
    premium = float(evaluation.insurance_claim.mean() * discount[-1] * (
        1 + param("risk_params", "insurance.loading_theta")) / size)
    quote = {}
    for c in cohorts:
        group = train.group_pricing[c.obligor]
        quote[c.archetype] = (c.count * inputs["cost"] - group["asset_pv"] - group["retained_pv"]) / group["annuity"]
    return {
        "scenarios": rows,
        "forecast": {name: {"mae_usd": float(x[0]), "rmse_usd": float(np.sqrt(x[1]))}
                     for name, x in zip(("pooled", "condition"), evaluation.forecast_errors, strict=True)}
        if not sensitivity else {},
        "fixed_cover_premium_usd_per_gpu": {"flat": premium, "conditional_escrow": premium},
        "default_rate_cost_weighted": float(evaluation.defaulted_cost.mean() / notional),
        "physical_failure_rate_at_maturity": evaluation.failure_count / (size * n_paths),
        "diagnostic_standalone_cohort_base_rent_usd_month": quote,
    }, evaluation, losses, signed


def condition_grid(cfg, cohorts, eco, market, inputs):
    def cell(condition, failure, market_eco):
        result, _, _, _ = compare(cfg, cohorts, market_eco, market, inputs,
                                  Scenario(condition=condition, failure=failure, credit="obligor"), sensitivity=True)
        flat, pooled, full = (result["scenarios"][p] for p in ("flat", "pooled_escrow", "conditional_escrow"))
        quote = result["diagnostic_standalone_cohort_base_rent_usd_month"]
        return {
            "resale_multiplier": condition, "failure_multiplier": failure, "market_residual": market_eco.m_bar,
            "flat": {k: flat[k] for k in ("mean_pct", "p99_pct", "es99_pct", "advance_pct")},
            "full": {k: full[k] for k in ("mean_pct", "p99_pct", "es99_pct", "advance_pct")},
            "full_minus_flat_pp": {k: full[k] - flat[k] for k in ("mean_pct", "p99_pct", "es99_pct", "advance_pct")},
            "full_minus_pooled_pp": {k: full[k] - pooled[k] for k in ("mean_pct", "p99_pct", "es99_pct")},
            "steady_minus_light_diagnostic_base_rent_usd_month": quote["steady"] - quote["light"],
        }

    by_wear = [cell(c, f, eco) for c in cfg["condition_strengths"] for f in cfg["condition_strengths"]]
    baseline = next(r for r in by_wear if r["resale_multiplier"] == r["failure_multiplier"] == 1)
    by_market = [baseline if m == eco.m_bar else cell(1, 1, replace(eco, m_bar=m))
                 for m in cfg["market_residual_fractions"]]
    return {"by_wear": by_wear, "by_market_residual": by_market}


def tail_breakdown(flows, losses, notional):
    bad_market = flows.market_terminal <= np.quantile(flows.market_terminal, 0.10)
    result = {}
    for name in ("flat", "conditional_escrow"):
        loss = losses[name]
        count = (len(loss) + 99) // 100
        worst = np.argsort(-loss, kind="stable")[:count]
        result[name] = {
            "paths": count, "default_in_any_obligor_share": float(np.mean(flows.defaulted_cost[worst] > 0)),
            "market_bottom_decile_share": float(np.mean(bad_market[worst])),
            "mean_defaulted_cost_share": float(np.mean(flows.defaulted_cost[worst]) / notional),
        }
    return result


def telemetry_evidence(directory, cfg):
    split = json.loads((ROOT / SUMMIT_SPLIT).read_text(encoding="utf-8"))
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    tune_hosts, test_hosts = set(split["tuning"]), set(split["heldout"])
    nodes = pd.read_parquet(directory / "per_node.parquet")
    events = pd.read_parquet(directory / "per_event.parquet")
    assert len(tune_hosts) == summary["n_tuning"] == len(split["tuning"])
    assert not tune_hosts & test_hosts
    assert len(test_hosts) == len(nodes) == len(split["heldout"]) and set(nodes.host) == test_hosts
    grid = pd.read_csv(directory / "tuning_grid.csv")
    target = summary["far_target_per_1000_node_days"]
    best = grid[grid.far <= target].sort_values(
        ["tpr_window_k08", "tpr_1h_k08", "far", "sigma_floor_w", "h"],
        ascending=[False, False, True, True, True]).iloc[0]
    assert (best.gain_mode, best.sigma_floor_w, best.h) == (summary["gain_mode"], summary["sigma_floor_w"], summary["h"])
    valid = nodes[nodes.calibration_ok]
    selected = events[(events.kind == "underreport_load") & (events.severity == 0.8)].copy()
    assert len(selected) == len(valid) == summary["n_nodes_heldout"] and set(selected.host) == set(valid.host)
    assert (selected.start_min >= CAL_MIN + summary["min_start_after_calibration_min"]).all()
    assert (selected.detect_min - selected.start_min).equals(selected.delay_min)
    assert (selected.det_1h == selected.delay_min.between(0, 60)).all()
    assert (selected.det_window == selected.delay_min.between(0, summary["attack_duration_min"] - 1)).all()
    selected["load"] = selected.load_frac.map(stratum)
    original = next(a for a in summary["by_attack"] if a["kind"] == "underreport_load" and a["severity"] == 0.8)
    load = {}
    for key in ("all", "<25%", "25-60%", ">60%"):
        group = selected if key == "all" else selected[selected.load == key]
        n, hits = len(group), int(group.det_1h.sum())
        expected = original if key == "all" else original["by_load"][key]
        assert n == expected.get("n", expected.get("n_events")) and np.isclose(hits / n, expected["det_1h"])
        load[key] = {"hits": hits, "events": n, "rate": hits / n, "exact_95_interval": [
            float(beta.ppf(0.025, hits, n - hits + 1)) if hits else 0,
            float(beta.ppf(0.975, hits + 1, n - hits)) if hits < n else 1,
        ]}
    days, count = float(valid.node_days.sum()), int(valid.clean_episodes.sum())
    far = 1000 * count / days
    assert np.isclose(days, summary["clean_node_days_heldout"]) and count == summary["clean_episodes_heldout"]
    assert np.isclose(far, summary["far_per_1000_node_days"])
    economics = []
    for prevalence in cfg["review_events_per_1000_node_days"]:
        for detect in cfg["review_detection_fractions"]:
            for amount in cfg["review_loss_usd_per_event"]:
                true_alerts = prevalence * detect
                gross = true_alerts * amount * cfg["review_mitigation_fraction"]
                reviews = far + true_alerts
                economics.append({"events_per_1000_node_days": prevalence, "conditional_detection": detect,
                                  "loss_per_event_usd": amount, "alert_reviews": reviews, "gross_avoided_usd": gross,
                                  "unmitigated_loss_usd": prevalence * amount - gross,
                                  "break_even_usd_per_review": gross / reviews,
                                  "net_usd_at_review_cost": {
                                      str(c): gross - reviews * c for c in cfg["review_cost_usd"]}})
    return {"validation_seed": summary["meta"]["seed"], "split_seed": split["seed"],
            "tuning_nodes": len(tune_hosts), "heldout_nodes": len(valid),
            "selected": {k: summary[k] for k in ("k", "h", "gain_mode", "sigma_floor_w", "episode_merge_min")},
            "load_detection_within_60_minutes": load, "clean_node_days": days, "clean_episodes": count,
            "false_alerts_per_1000_node_days": far, "target_per_1000_node_days": target,
            "poisson_95_interval_per_1000_node_days": [
                float(500 * chi2.ppf(0.025, 2 * count) / days) if count else 0,
                float(500 * chi2.ppf(0.975, 2 * (count + 1)) / days)],
            "illustrative_review_economics": economics}


def audit_payload():
    cfg, cohorts, eco, market, inputs = study()
    result, _, losses, _ = compare(cfg, cohorts, eco, market, inputs, Scenario())
    sensitivity = condition_grid(cfg, cohorts, eco, market, inputs)
    main, main_flows, main_losses, _ = compare(cfg, cohorts, eco, market, inputs, Scenario(credit="obligor"))
    stress, stress_flows, stress_losses, _ = compare(
        cfg, cohorts, replace(eco, rho=cfg["market_credit_stress_rho"]),
        market, inputs, Scenario(credit="obligor"))
    n = sum(c.count for c in cohorts)
    notional = n * inputs["cost"]
    assert np.array_equal(losses["flat"], losses["information"])
    assert np.array_equal(main_losses["flat"], main_losses["information"])
    for comparison, paired in ((result, losses), (main, main_losses), (stress, stress_losses)):
        comparison["paired_bootstrap_95_pct_point"] = bootstrap_differences(
            paired, notional, param("risk_params", "value_of_data.senior_exceedance_pi"),
            cfg["bootstrap_replicates"], cfg["bootstrap_seed"])
    main["tail_paths"] = tail_breakdown(main_flows, main_losses, notional)
    stress["tail_paths"] = tail_breakdown(stress_flows, stress_losses, notional)
    full = main["scenarios"]["conditional_escrow"]
    flat = main["scenarios"]["flat"]
    main["worked_lease"] = {
        "term_months": inputs["term"], "asset_cost_usd": inputs["cost"], "flat_monthly_usd": flat["base_rent_usd_month"],
        "rent_monthly_usd": full["base_rent_usd_month"], "deposit_monthly_usd": inputs["deposit"],
        "tariff_usd_per_gsu": inputs["tariff"], "example_ending_gsu": cfg["worked_lease_gsu"],
        "deposit_total_usd": inputs["deposit"] * inputs["term"],
        "retained_usd": min(inputs["deposit"] * inputs["term"], inputs["tariff"] * cfg["worked_lease_gsu"]),
    }
    worked = main["worked_lease"]
    worked["refund_usd"] = worked["deposit_total_usd"] - worked["retained_usd"]
    worked["total_paid_usd"] = worked["rent_monthly_usd"] * inputs["term"] + worked["retained_usd"]
    worked["flat_total_paid_usd"] = worked["flat_monthly_usd"] * inputs["term"]
    main["label"] = "Synthetic 36-month matched portfolio · three obligors"
    telemetry = telemetry_evidence(ROOT / "artifacts/tamper", cfg)
    legacy = read_artifact("structuring.json")
    pricer = read_artifact("pricer.json")
    return {
        "model_version": cfg["version"],
        "configuration": cfg,
        "inputs_sha256": {key: hashlib.sha256(
            (ROOT / key).read_bytes() if key.endswith(".parquet")
            else (ROOT / key).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
                          for key in INPUTS},
        "model_inputs": {
            **inputs, "nominal_hurdle_pct": 100 * eco.annual_yield,
            "effective_hurdle_pct": 100 * ((1 + eco.annual_yield / 12) ** 12 - 1),
            "annual_pd": eco.pd_annual, "market_credit_rho": eco.rho, "repo_cost_fraction": eco.repo_cost,
            "residual_fraction": eco.m_bar, "resale_discount_per_gsu": eco.lam,
            "salvage_fraction_of_market": eco.salvage, "weibull_shape": eco.weibull.kappa,
            "weibull_scale_gsu": eco.weibull.eta, "senior_exceedance_probability": param(
                "risk_params", "value_of_data.senior_exceedance_pi"),
            "monthly_utilized_hours": eco.hours_per_month * eco.utilisation, "monthly_noise_sigma": eco.noise_sigma,
        },
        "portfolio": {"leases": n, "purchase_cost_usd": notional, "obligors": [
            {"id": c.obligor, "leases": c.count, "cost_share": c.count / n, "workload": c.archetype}
            for c in cohorts
        ]},
        "definitions": {
            "mean_pct": "Mean positive pool cash-flow shortfall at origination as percent of purchase cost.",
            "signed_gap": "Purchase cost less discounted receipts, with surplus allowed to offset shortfall.",
            "p95_pct": "95th percentile of positive pool shortfall, percent of purchase cost.",
            "p99_pct": "99th percentile of positive pool shortfall, percent of purchase cost.",
            "es99_pct": "Mean of the largest ceil(1% of paths) pool shortfalls, percent of purchase cost.",
            "advance_pct": "100 × clip(1 − Q(1 − pi) / pool purchase cost, 0, 1); illustrative, not a credit limit.",
            "return": "Annual effective IRR on average modeled cash flows, before tax, funding, and service costs.",
            "paid_usd_per_gpu": "Average nominal rent plus deposits less refunds over the simulated lease.",
            "bootstrap": "Paired path bootstrap 2.5th–97.5th percentiles; pricing fixed, captures simulation error only.",
        },
        "historical_outputs": {
            "status": "Legacy diagnostic, uses distinct residual targets and a different loss definition.",
            "same_mix": {p: legacy["lessor_view"][p]
                         for p in ("flat_representative", "condition_representative")},
            "residual_cover_different_exposures": legacy["representative_cover"],
            "worked_quotes": {row["id"]: row for row in pricer["per_archetype"] if row["id"] in ("light", "steady_heavy")},
            "mixed_term_book": {key: read_artifact("book.json")["kpis"][key]
                                for key in ("el_pct", "var99_pct", "advance", "n_paths")},
        },
        "lease_credit_diagnostic": result,
        "main_obligor_case": main,
        "obligor_market_stress": stress,
        "condition_sensitivity": sensitivity,
        "telemetry": telemetry,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts/finale_validation.json")
    ap.add_argument("--verify-telemetry", type=Path, help="Compare raw detector rerun with frozen evidence")
    args = ap.parse_args()
    if args.verify_telemetry:
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        local_split = ROOT / "data/reduced/summit/split.json"
        if local_split.exists():
            assert json.loads(local_split.read_text(encoding="utf-8")) == json.loads(
                (ROOT / SUMMIT_SPLIT).read_text(encoding="utf-8")), "Local Summit split differs from frozen split"
        frozen = telemetry_evidence(ROOT / "artifacts/tamper", cfg)
        rerun = telemetry_evidence(args.verify_telemetry, cfg)
        assert frozen == rerun, "Raw CPU replay differs from frozen validation evidence"
        print("Raw replay and frozen telemetry evidence agree.")
        return
    result = audit_payload()
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    for policy, row in result["main_obligor_case"]["scenarios"].items():
        print(f"{policy:20} mean={row['mean_pct']:.3f}%  p99={row['p99_pct']:.3f}%  "
              f"ES99={row['es99_pct']:.3f}%  IRR={row['irr_expected_receipts_pct']:.3f}%")
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
