"""Month-12 residual forecasts and month-35 inspection policies on paired asset paths."""
from __future__ import annotations

from dataclasses import fields
from types import SimpleNamespace

import numpy as np

from risk.paired_cashflows import AssetOutcomes, simulate_cashflows

SIGNALS = ("market_age", "operating_hours", "gsu")
MARKS = ("market_observed", "market_before_return", "market_at_return")


def sample_assets(cohorts, eco, market, inputs, scenario, n_paths, seed):
    shape = (n_paths, sum(c.count for c in cohorts))
    panel = SimpleNamespace()
    for field in fields(AssetOutcomes):
        name = field.name
        if name == "start":
            continue
        dtype = (np.bool_ if name.startswith("alive") else
                 np.uint8 if name in ("paid", "settlement") else
                 np.float64 if name in (*MARKS, "paid_gsu", "terminal_value") else np.float32)
        setattr(panel, name, np.empty((n_paths, 1) if name in MARKS else shape, dtype=dtype))

    def record(batch):
        columns = slice(batch.start, batch.start + batch.paid.shape[1])
        for name, dest in vars(panel).items():
            if name in MARKS:
                dest[:] = getattr(batch, name)
            else:
                dest[:, columns] = getattr(batch, name)

    flows = simulate_cashflows(cohorts, eco, market, **inputs, scenario=scenario, n_paths=n_paths, seed=seed,
                               observe_assets=record)
    return panel, flows


def features(panel, policy, month12, multiplier=1):
    usage = panel.reported_hours_observed if month12 else panel.reported_hours_before_return
    stress = panel.gsu_observed if month12 else panel.gsu_before_return
    ref = 10_000 if month12 else 30_000
    basis = [np.ones(usage.shape, dtype=np.float32)]
    if policy != "market_age":
        hours = np.log1p(usage / ref)
        basis.extend((hours, hours ** 2))
    if policy == "gsu":
        wear = np.log1p(stress * multiplier / ref)
        basis.extend((wear, wear ** 2))
    return basis


def regress(basis, eligible, target):
    x = np.column_stack([column[eligible] for column in basis]).astype(np.float64)
    return np.linalg.lstsq(x, target[eligible], rcond=None)[0]


def predict(basis, coefficients):
    return sum(coef * col.astype(np.float64) for coef, col in zip(coefficients, basis, strict=True))


def paired_interval(num, den, cfg):
    """Bootstrap entire portfolio paths so shared market and borrower shocks stay paired."""
    rng = np.random.default_rng(cfg["bootstrap_seed"])
    draws = rng.integers(0, len(num), (cfg["bootstrap_replicates"], len(num)), dtype=np.int32)
    return np.quantile(num[draws].sum(axis=1) / den[draws].sum(axis=1), [0.025, 0.975]).tolist()


def forecast_fit(dev, observation_month):
    eligible = dev.alive_observed & (dev.settlement > observation_month)
    target = dev.terminal_value / dev.market_at_return
    return {policy: regress(features(dev, policy, True), eligible, target) for policy in SIGNALS}


def forecast_evaluate(panel, coefs, market_growth, obs, cfg, reporting=1):
    eligible = panel.alive_observed & (panel.settlement > obs)
    totals, rows = {}, {}
    counts = eligible.sum(axis=1)
    for name, beta in coefs.items():
        fitted = np.clip(predict(features(panel, name, True, reporting), beta), 0, 1)
        error = fitted * panel.market_observed * market_growth - panel.terminal_value
        total = np.sum(np.abs(error), axis=1, where=eligible)
        totals[name] = total
        rows[name] = {"mae_usd": float(total.sum() / counts.sum()),
                      "rmse_usd": float(np.sqrt(np.square(error).sum(where=eligible) / counts.sum())),
                      "mae_95_interval_usd": paired_interval(total, counts, cfg)}
    return {"eligible_assets": int(counts.sum()), "models": rows,
            "gsu_minus_hours_mae_95_usd": paired_interval(totals["gsu"] - totals["operating_hours"], counts, cfg),
            "gsu_minus_market_mae_95_usd": paired_interval(totals["gsu"] - totals["market_age"], counts, cfg)}


def inspection_truth(panel, term, cfg):
    eligible = panel.alive_before_return & (panel.paid >= term - 1)
    haircut = 1 - panel.terminal_value / panel.market_at_return
    adverse = eligible & (~panel.alive_at_return | (haircut >= cfg["adverse_condition_haircut_fraction"]))
    # A failed card and a default generate no inspection benefit.
    recoverable = np.where(adverse & panel.alive_at_return & (panel.paid == term),
                           cfg["recoverable_haircut_fraction"] * haircut, 0)
    return eligible, adverse, recoverable


def allocate(scores, eligible, capacity, threshold, tie):
    allowed = np.floor(eligible.sum(axis=1) * capacity).astype(int)
    priority = np.where(eligible, scores + tie, -np.inf)
    order = np.argsort(-priority, axis=1)
    chosen = np.zeros_like(eligible)
    np.put_along_axis(chosen, order, np.arange(scores.shape[1]) < allowed[:, None], axis=1)
    return chosen & eligible & (scores >= threshold)


def inspection_fit(dev, term, monthly, cfg):
    eligible, _, recoverable = inspection_truth(dev, term, cfg["inspection"])
    coefs, thresholds = {}, {}
    growth = float(np.mean(dev.market_at_return / dev.market_before_return))
    c = cfg["inspection"]["cost_usd_at_inspection"]
    capacity = cfg["inspection"]["capacity_fraction"]
    gross = recoverable * dev.market_at_return / (1 + monthly)
    tie = np.random.default_rng(cfg["development_seed"]).random(eligible.shape) * 1e-9
    for name in SIGNALS:
        basis = features(dev, name, False)
        beta = regress(basis, eligible, recoverable)
        coefs[name] = beta
        score = np.maximum(predict(basis, beta), 0) * dev.market_before_return * growth / (1 + monthly)
        thresholds[name] = max(
            (None, *(c * x for x in cfg["inspection"]["threshold_cost_multiples"])),
            key=lambda x: 0.0 if x is None else float((gross - c).sum(where=allocate(
                score, eligible, capacity, x, tie))))
    return coefs, thresholds, growth


def inspection_evaluate(panel, fit, term, monthly, cfg, reporting=1):
    coefs, thresholds, growth = fit
    settings = cfg["inspection"]
    c = settings["cost_usd_at_inspection"]
    eligible, adverse, recoverable = inspection_truth(panel, term, settings)
    gross = recoverable * panel.market_at_return / (1 + monthly)
    tie = np.random.default_rng(cfg["holdout_seed"]).random(eligible.shape) * 1e-9
    net, benefits, counts, rows = {}, {}, {}, {}
    discounted = (1 + monthly) ** -(term - 1)
    paths, assets = eligible.shape
    for name in (*SIGNALS, "oracle"):
        if name == "oracle":
            score, threshold = gross, c
        else:
            score = np.maximum(predict(features(panel, name, False, reporting), coefs[name]), 0)
            score *= panel.market_before_return * growth / (1 + monthly)
            threshold = thresholds[name]
        chosen = (np.zeros_like(eligible) if threshold is None else
                  allocate(score, eligible, settings["capacity_fraction"], threshold, tie))
        inspected = chosen.sum(axis=1)
        recovered = gross.sum(axis=1, where=chosen)
        net[name] = (recovered - inspected * c) * discounted
        counts[name] = inspected
        benefits[name] = recovered
        rows[name] = {
            "threshold_usd": threshold,
            "net_pv_usd_per_gpu": float(net[name].mean() / assets),
            "net_pv_usd_per_portfolio": float(net[name].mean()),
            "mean_inspected_per_portfolio": float(inspected.mean()),
            "mean_nonadverse_inspections_per_portfolio": float(np.sum(chosen & ~adverse) / paths),
            "mean_nonbeneficial_inspections_per_portfolio": float(np.sum(chosen & (gross == 0)) / paths),
            "mean_missed_adverse_per_portfolio": float(np.sum(adverse & ~chosen) / paths),
            "break_even_cost_usd_per_inspection": float(recovered.sum() / inspected.sum()) if inspected.any() else None,
        }
    differences = {}
    for baseline in ("market_age", "operating_hours"):
        delta = net["gsu"] - net[baseline]
        delta_decisions = float((counts["gsu"] - counts[baseline]).sum())
        ci = paired_interval(delta, np.full(paths, assets), cfg)
        differences[f"gsu_minus_{baseline}"] = {
            "net_pv_usd_per_gpu": float(delta.mean() / assets), "net_pv_usd_per_portfolio": float(delta.mean()),
            "net_pv_95_usd_per_gpu": ci, "net_pv_95_usd_per_portfolio": [x * assets for x in ci],
            "incremental_cost_crossing_usd_per_inspection": (
                float((benefits["gsu"] - benefits[baseline]).sum() / delta_decisions) if delta_decisions else None),
        }
    return {"eligible_mean": float(eligible.sum() / paths), "adverse_mean": float(adverse.sum() / paths),
            "models": rows, "incremental": differences}
