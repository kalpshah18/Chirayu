"""Development-priced escrow alternatives with a locked paired holdout."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from itertools import product

import numpy as np

from risk.paired_cashflows import accumulate, implied_return, metrics, quote_rents, summarize

from .finale_signals import paired_interval


@dataclass(frozen=True)
class Contract:
    formula: str
    deposit: float
    tariff_fraction: float
    staged: bool
    admin: float


def cohort_rates(cohorts, hours):
    rates = np.concatenate([np.full(c.count, c.samples.mean() * hours) for c in cohorts])
    return rates, rates.mean()


def escrow_terms(panel, policy, rates, pooled, checkpoint, release_fraction, reporting=1):
    """Cash earned during term, cash earned at return/default, and restricted-cash refund."""
    paid = panel.paid.astype(float)
    deposited = paid * policy.deposit
    assess = policy.tariff_fraction * policy.deposit
    elapsed = np.minimum(paid, checkpoint)
    if policy.formula in ("fixed", "cohort_fixed"):
        reference = 1 if policy.formula == "fixed" else rates / pooled
        charged = assess * paid * reference
        early = assess * elapsed * reference
    else:
        stress = panel.paid_gsu * reporting / pooled
        early = np.where(paid < checkpoint, stress, panel.gsu_observed * reporting / pooled)
        if policy.formula == "condition_linear":
            charged = assess * stress
        elif policy.formula == "condition_nonlinear":
            ratio = stress / np.maximum(1, paid)
            charged = assess * stress * (.65 + .35 * ratio) * np.sqrt(rates / pooled)
        elif policy.formula == "condition_reassessed":
            # Once month 12 is paid, lock a cheaper or dearer tariff on later increments.
            adjustment = np.clip(.75 + .25 * early / checkpoint, .75, 1.35)
            charged = assess * (early + np.maximum(stress - early, 0) * adjustment)
        else:
            raise ValueError(policy.formula)
        early = assess * early
    interim = (np.minimum(early, policy.deposit * checkpoint * release_fraction) * (paid >= checkpoint)
               if policy.staged else np.zeros((), dtype=float))
    retained = np.minimum(np.maximum(charged, interim), deposited)
    refund = deposited - retained
    return interim, retained - interim, refund


def escrow_summary(panel, policy, rates, pooled, checkpoint, term, settings, monthly, reporting=1, details=False):
    interim, last, refund = escrow_terms(panel, policy, rates, pooled, checkpoint,
                                        settings["partial_release_fraction"], reporting)
    pv = (1 + monthly) ** -np.arange(term + 1)
    settle_pv = pv[panel.settlement]
    income = interim.sum(axis=1) * pv[checkpoint] if policy.staged else 0.0
    retained_pv = income + (last * settle_pv).sum(axis=1)
    refund_pv = (refund * settle_pv).sum(axis=1)
    if not details:
        return retained_pv, refund_pv
    receipts = np.zeros((len(panel.paid), len(pv)))
    accumulate(receipts, panel.settlement, last)
    if policy.staged:
        receipts[:, checkpoint] += interim.sum(axis=1)
    peak = np.maximum(np.minimum(panel.paid, checkpoint) * policy.deposit, panel.paid * policy.deposit - interim)
    return retained_pv, refund_pv, receipts, peak, refund


def evaluation_core(flows, discount):
    return (flows.active @ discount, flows.asset @ discount)


def optimize(panel, flows, inputs, eco, cohorts, cfg):
    settings = cfg["escrow"]
    assets = panel.paid.shape[1]
    notional = assets * inputs["cost"]
    rates, pooled = cohort_rates(cohorts, eco.hours_per_month * eco.utilisation)
    term, obs, monthly = inputs["term"], inputs["observe"], eco.annual_yield / 12
    discount = (1 + monthly) ** -np.arange(term + 1)
    annuity, asset = evaluation_core(flows, discount)
    flat_rent = (notional - asset.mean()) / annuity.mean()
    candidates = {}
    for family, formulas, admin in (
        ("fixed", ("fixed", "cohort_fixed"), settings["fixed_admin_cost_usd_at_origination"]),
        ("condition", ("condition_linear", "condition_nonlinear", "condition_reassessed"),
         settings["condition_admin_cost_usd_at_origination"]),
    ):
        candidates[family] = []
        for formula, deposit, fraction, staged in product(
            formulas, settings["monthly_deposit_grid_usd"], settings["settlement_fraction_grid"], (False, True)
        ):
            policy = Contract(formula, float(deposit), fraction, staged, admin)
            retained, refund = escrow_summary(panel, policy, rates, pooled, obs, term, settings, monthly)
            rent = flat_rent + (assets * admin - retained.mean()) / annuity.mean()
            loss = np.maximum(notional + assets * admin - (asset + rent * annuity + retained), 0)
            premium = (((rent + deposit - flat_rent) * annuity - refund).mean() / assets)
            es99 = metrics(loss, notional, 0.005)["es99_pct"]
            candidates[family].append({"policy": asdict(policy), "rent": float(rent),
                                       "lessee_pv_premium_usd": float(premium), "es99_pct": es99})
    choices = {}
    frontier = {}
    eval_limit = settings["lessee_pv_premium_limit_usd"]
    for name, rows in candidates.items():
        eligible = [r for r in rows if r["rent"] >= 0 and r["lessee_pv_premium_usd"] <= eval_limit]
        choices[name] = min(eligible, key=lambda r: (r["es99_pct"], r["lessee_pv_premium_usd"]))
        frontier[name] = []
        best = np.inf
        for row in sorted(rows, key=lambda r: (r["lessee_pv_premium_usd"], r["es99_pct"])):
            if row["es99_pct"] < best and row["rent"] >= 0:
                frontier[name].append(row)
                best = row["es99_pct"]
    return choices, candidates, frontier


def paired_quantile_intervals(first, second, notional, cfg):
    rng = np.random.default_rng(cfg["bootstrap_seed"])
    keys = ("mean_pct", "p99_pct", "es99_pct")
    deltas = []
    for _ in range(cfg["bootstrap_replicates"]):
        ix = rng.integers(0, len(first), len(first))
        a, b = metrics(first[ix], notional, 0.005), metrics(second[ix], notional, 0.005)
        deltas.append([b[k] - a[k] for k in keys])
    return dict(zip(keys, np.quantile(deltas, [0.025, 0.975], axis=0).T.tolist(), strict=True))


def locked_escrow(panel, flows, choices, inputs, eco, cohorts, cfg, *, reporting=1):
    n_paths, assets = panel.paid.shape
    notional = assets * inputs["cost"]
    term, obs, monthly = inputs["term"], inputs["observe"], eco.annual_yield / 12
    disc = (1 + monthly) ** -np.arange(term + 1)
    rates, pooled = cohort_rates(cohorts, eco.hours_per_month * eco.utilisation)
    annuity, asset = evaluation_core(flows, disc)
    paid, losses, rows = {}, {}, {}
    for name, quote in choices.items():
        contract = Contract(**quote["policy"])
        outlay = notional + assets * contract.admin
        r = quote["rent"]
        retained, refund_pv, receipts, peak, refund = escrow_summary(
            panel, contract, rates, pooled, obs, term, cfg["escrow"], monthly,
            reporting if name == "condition" else 1, details=True)
        loss = np.maximum(outlay - asset - r * annuity - retained, 0)
        lessee_pv = ((r + contract.deposit) * annuity - refund_pv) / assets
        nominal = ((r + contract.deposit) * flows.active.sum(axis=1) - refund.sum(axis=1)) / assets
        finance = {}
        for a in cfg["escrow"]["lessee_nominal_annual_rates"]:
            alt = (1 + a / 12) ** -np.arange(term + 1)
            alt_cash = (r + contract.deposit) * (flows.active @ alt)
            alt_cash -= (refund * alt[panel.settlement]).sum(axis=1)
            finance[str(a)] = float(alt_cash.mean() / assets)
        rows[name] = {**metrics(loss, notional, 0.005), "lessor_irr_after_modeled_admin_pct": 100 * implied_return(
            (flows.asset + r * flows.active + receipts).mean(axis=0), outlay),
            "mean_lessee_paid_nominal_usd": float(nominal.mean()),
            "mean_lessee_pv_usd": float(lessee_pv.mean()),
            "mean_lessee_pv_by_nominal_annual_rate_usd": finance,
            "mean_peak_escrow_usd_per_gpu": float(np.mean(peak)),
            "max_contract_escrow_usd_per_gpu": float(contract.deposit * term),
            "mean_refund_usd_per_gpu": float(refund.sum() / (assets * n_paths)),
            "modeled_admin_usd_per_gpu": contract.admin}
        paid[name], losses[name] = lessee_pv, loss
    diffs = {k: rows["condition"][k] - rows["fixed"][k] for k in
             ("mean_pct", "p99_pct", "es99_pct", "mean_lessee_pv_usd", "mean_peak_escrow_usd_per_gpu")}
    intervals = paired_quantile_intervals(losses["fixed"], losses["condition"], notional, cfg)
    intervals["mean_lessee_pv_usd"] = paired_interval(paid["condition"] - paid["fixed"], np.ones(n_paths), cfg)
    return {"scenarios": rows, "condition_minus_fixed": diffs, "paired_95_intervals": intervals}


def diagnose_legacy(flows, train, inputs, eco, assets):
    term = inputs["term"]
    discount = (1 + eco.annual_yield / 12) ** -np.arange(term + 1)
    notional = inputs["cost"] * assets
    rent = quote_rents(train, discount, notional)
    rows, loss, _ = summarize(flows, train, rent, discount, notional, assets, inputs["deposit"], 0.005)
    fixed, condition = "pooled_escrow", "conditional_escrow"
    annuity = flows.active @ discount
    retention_delta = (flows.retained[condition] - flows.retained[fixed]) @ discount
    rent_delta = (rent[condition] - rent[fixed]) * annuity
    timing_delta = (flows.retained[condition].sum(axis=1) - flows.retained[fixed].sum(axis=1)) * discount[-1]
    tail = np.argsort(-loss[fixed], kind="stable")[:(len(annuity) + 99) // 100]
    bad_market = flows.market_terminal <= np.quantile(flows.market_terminal, .10)
    groups = {
        "all": np.arange(len(annuity)), "fixed_worst_1pct": tail, "no_default": flows.defaulted_cost == 0,
        "any_default": flows.defaulted_cost > 0, "market_bottom_decile": bad_market,
    }
    return {"rows": {k: rows[k] for k in (fixed, condition)}, "economic_decomposition_usd_per_gpu": {
        key: {"retained_at_maturity_pv_delta": float(np.mean(timing_delta[ix]) / assets),
              "early_timing_effect_pv_delta": float(np.mean((retention_delta - timing_delta)[ix]) / assets),
              "rent_pv_delta": float(np.mean(rent_delta[ix]) / assets),
              "total_lessor_receipt_pv_delta": float(np.mean((retention_delta + rent_delta)[ix]) / assets)}
        for key, ix in groups.items()}}
