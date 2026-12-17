"""Controlled operating-lease cash flows. The historical shortfall model is separate."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.special import ndtr, ndtri

from .montecarlo import Economics, _sample_archetype
from .residual import condition_factor

POLICIES = ("flat", "information", "pooled_escrow", "conditional_escrow")
ESCROW_POLICIES = ("pooled_escrow", "conditional_escrow")
CHUNK = 25


@dataclass(frozen=True)
class Cohort:
    obligor: str
    count: int
    samples: np.ndarray
    archetype: str = ""


@dataclass(frozen=True)
class Scenario:
    condition: float = 1.0
    failure: float = 1.0
    credit: str = "lease"
    alternative_wear: bool = False
    wear_reduction: float = 0.0
    adoption: float = 0.0


@dataclass(frozen=True)
class AssetOutcomes:
    """Physical and credit outcomes before applying a contract or inspection decision."""

    start: int
    paid: np.ndarray
    settlement: np.ndarray
    paid_gsu: np.ndarray
    gsu_observed: np.ndarray
    gsu_before_return: np.ndarray
    reported_hours_observed: np.ndarray
    reported_hours_before_return: np.ndarray
    market_observed: np.ndarray
    market_before_return: np.ndarray
    market_at_return: np.ndarray
    alive_observed: np.ndarray
    alive_before_return: np.ndarray
    alive_at_return: np.ndarray
    terminal_value: np.ndarray


def failure_clock(gsu, reference, strength):
    """Positive GSU increment; all strengths agree at reference use."""
    if strength == 0:
        return np.broadcast_to(reference, np.shape(gsu))
    ratio = np.divide(gsu, reference, out=np.zeros_like(gsu, dtype=float), where=np.asarray(reference) > 0)
    return reference * ratio ** strength


def reserve_settlement(gsu, paid_months, deposit, tariff):
    """The collected cash is restricted. The assessment is capped at collected cash."""
    collected = deposit * paid_months
    retained = np.minimum(collected, tariff * gsu)
    return retained, collected - retained


def default_month(market_score, residual_score, rho, annual_pd, term):
    """Constant marginal monthly hazard, with T+1 meaning no default by maturity."""
    latent = np.sqrt(rho) * market_score[:, None] + np.sqrt(1 - rho) * residual_score
    cumulative_pd = 1 - (1 - annual_pd) ** (np.arange(1, term + 1) / 12)
    return np.searchsorted(cumulative_pd, ndtr(latent), side="right") + 1


@dataclass
class CashFlows:
    active: np.ndarray
    asset: np.ndarray
    retained: dict[str, np.ndarray]
    refunds: dict[str, np.ndarray]
    defaulted_cost: np.ndarray
    insurance_claim: np.ndarray
    forecast_errors: np.ndarray
    terminal_factor: float
    market_growth: float
    market_terminal: np.ndarray
    failure_count: int
    group_pricing: dict[str, dict[str, float]]

    def paid(self, policy, rent):
        return self.asset + self.active * rent + self.retained.get(policy, 0.0)


def accumulate(target, months, weights):
    indices = months + np.arange(len(months))[:, None] * target.shape[1]
    target += np.bincount(indices.ravel(), weights=weights.ravel(), minlength=target.size).reshape(target.shape)


def simulate_cashflows(
    cohorts, eco: Economics, market, *, term, observe, cost, n_paths, seed, tariff, deposit,
    cover_strike, cover_limit, scenario=Scenario(), forecast=None, observe_assets=None,
):
    """One set of market, wear, failure and default draws drives every contract."""
    if scenario.credit not in ("lease", "obligor"):
        raise ValueError("credit must be lease or obligor")
    market_index = np.exp(market.simulate(term, n_paths, np.random.default_rng([seed, 0])))
    terminal = market_index[:, -1]
    if np.ptp(terminal) > 0:
        ranks = np.argsort(np.argsort(terminal, kind="stable"), kind="stable")
        market_score = ndtri((ranks + 0.5) / n_paths)
    else:
        market_score = np.random.default_rng([seed, 2]).standard_normal(n_paths)
    discount = (1 + eco.annual_yield / 12) ** -np.arange(term + 1)
    cumulative_discount = np.cumsum(discount) - 1
    active_hist = np.zeros((n_paths, term + 1))
    asset = np.zeros_like(active_hist)
    retained = {p: np.zeros_like(asset) for p in ESCROW_POLICIES}
    refunds = {p: np.zeros_like(asset) for p in ESCROW_POLICIES}
    defaulted_cost = np.zeros(n_paths)
    cover = np.zeros(n_paths)
    errors = np.zeros((2, 2))
    group_pricing = {}
    total_factor, alive_observations, failures = 0.0, 0, 0
    n_assets = sum(c.count for c in cohorts)
    hours = eco.hours_per_month * eco.utilisation
    monthly_sigma = np.sqrt(np.expm1(eco.noise_sigma ** 2))
    pooled_rate = sum(c.count * float(c.samples.mean()) for c in cohorts) * hours / n_assets
    assets_processed = 0
    for obligor_id, cohort in enumerate(cohorts):
        pool_rng = np.random.default_rng([seed, 4, obligor_id])
        group_default = default_month(market_score, pool_rng.standard_normal((n_paths, 1)),
                                      eco.rho, eco.pd_annual, term)
        group = dict(annuity=0.0, asset_pv=0.0, retained_pv=0.0)
        samples = np.sort(cohort.samples)
        for first in range(0, cohort.count, CHUNK):
            size = (n_paths, min(CHUNK, cohort.count - first))
            rng = np.random.default_rng([seed, 1, assets_processed + first])
            use = _sample_archetype(rng.random(size), samples) * hours
            pre_rate = use * np.maximum(1 + monthly_sigma / np.sqrt(observe) * rng.standard_normal(size), 0)
            post_rate = use * np.maximum(1 + monthly_sigma / np.sqrt(term - observe) * rng.standard_normal(size), 0)
            if scenario.wear_reduction:
                adopters = np.random.default_rng([seed, 7, assets_processed + first]).random(size) < scenario.adoption
                pre_rate *= 1 - scenario.wear_reduction * adopters
                post_rate *= 1 - scenario.wear_reduction * adopters
            fail_draw = rng.random(size)
            lease_default = default_month(market_score, rng.standard_normal(size), eco.rho, eco.pd_annual, term)
            event_month = np.broadcast_to(group_default, size) if scenario.credit == "obligor" else lease_default
            dflt = event_month <= term
            settlement = np.minimum(event_month, term)
            paid = np.where(dflt, settlement - 1, term)
            pre_months = np.minimum(settlement, observe)
            post_months = np.maximum(settlement - observe, 0)
            gsu_at_settlement = pre_months * pre_rate + post_months * post_rate
            paid_gsu = np.minimum(paid, observe) * pre_rate + np.maximum(paid - observe, 0) * post_rate

            pre_clock = failure_clock(pre_rate, hours, scenario.failure)
            post_clock = failure_clock(post_rate, hours, scenario.failure)
            terminal_gsu = observe * pre_rate + (term - observe) * post_rate
            if scenario.alternative_wear:
                # An independent latent quality factor and a saturating wear curve.
                latent_rng = np.random.default_rng([seed, 5, assets_processed + first])
                quality = np.exp(latent_rng.normal(-0.35 ** 2 / 2, 0.35, size))
                pre_clock = pre_clock * quality
                post_clock = post_clock * quality
                reference = term * hours
                terminal_gsu = terminal_gsu * quality / (0.6 + 0.4 * terminal_gsu / reference)
                gsu_at_settlement = gsu_at_settlement * quality / (0.6 + 0.4 * gsu_at_settlement / reference)
            terminal_clock = observe * pre_clock + (term - observe) * post_clock
            failed_observed = fail_draw < eco.weibull.p_fail(observe * pre_clock)
            failed_T = fail_draw < eco.weibull.p_fail(terminal_clock)
            failed_settlement = fail_draw < eco.weibull.p_fail(pre_months * pre_clock + post_months * post_clock)
            terminal_factor = np.where(failed_T, eco.salvage, condition_factor(terminal_gsu, eco.lam * scenario.condition))
            settlement_factor = np.where(failed_settlement, eco.salvage,
                                         condition_factor(gsu_at_settlement, eco.lam * scenario.condition))
            maturity_value = cost * eco.m_bar ** (term / eco.ref_term) * market_index[:, -1, None]
            settlement_value = (cost * eco.m_bar ** (settlement / eco.ref_term)
                                * market_index[np.arange(n_paths)[:, None], settlement] * settlement_factor)
            recovery = settlement_value * np.where(dflt, 1 - eco.repo_cost, 1)
            group["annuity"] += float(cumulative_discount[paid].sum() / n_paths)
            group["asset_pv"] += float(np.sum(recovery * discount[settlement]) / n_paths)
            accrue = np.ones(size)
            accumulate(active_hist, paid, accrue)
            accumulate(asset, settlement, recovery)
            defaulted_cost += cost * dflt.sum(axis=1)
            cover += np.minimum(cover_limit, np.maximum(cover_strike - maturity_value * terminal_factor, 0)).sum(axis=1)
            failures += int(failed_T.sum())
            total_factor += float(np.sum(terminal_factor, where=~failed_observed))
            alive_observations += int(np.count_nonzero(~failed_observed))

            for policy, gsu in zip(ESCROW_POLICIES, (paid * pooled_rate, paid_gsu), strict=True):
                use_fee, refund = reserve_settlement(gsu, paid, deposit, tariff)
                accumulate(retained[policy], settlement, use_fee)
                accumulate(refunds[policy], settlement, refund)
                if policy == "conditional_escrow":
                    group["retained_pv"] += float(np.sum(use_fee * discount[settlement]) / n_paths)
            if observe_assets is not None:
                activity_rng = np.random.default_rng([seed, 6, assets_processed + first])
                activity_noise = activity_rng.standard_normal(size)
                # Synthetic active hours are a partial proxy. They leave the physical model unchanged.
                pre_activity = np.clip(0.52 + 0.23 * np.log1p(pre_rate / hours) + 0.13 * activity_noise, .15, .98)
                post_activity = np.clip(0.52 + 0.23 * np.log1p(post_rate / hours) + 0.13 * activity_noise, .15, .98)
                before_return_clock = observe * pre_clock + (term - observe - 1) * post_clock
                observe_assets(AssetOutcomes(
                    assets_processed + first, paid, settlement, paid_gsu, observe * pre_rate,
                    observe * pre_rate + (term - observe - 1) * post_rate,
                    observe * eco.hours_per_month * pre_activity,
                    eco.hours_per_month * (observe * pre_activity + (term - observe - 1) * post_activity),
                    cost * eco.m_bar ** (term / eco.ref_term) * market_index[:, observe, None],
                    cost * eco.m_bar ** (term / eco.ref_term) * market_index[:, -2, None],
                    maturity_value, ~failed_observed, fail_draw >= eco.weibull.p_fail(before_return_clock),
                    ~failed_T, maturity_value * terminal_factor,
                ))
            if forecast is not None:
                market_forecast = (cost * eco.m_bar ** (term / eco.ref_term)
                                   * market_index[:, observe, None] * forecast.market_growth)
                survival_at_observation = eco.weibull.survival(observe * pre_clock)
                survivals = np.divide(eco.weibull.survival(term * pre_clock), survival_at_observation,
                                      out=np.zeros_like(pre_clock), where=survival_at_observation > 0)
                condition_seen = condition_factor(term * pre_rate, eco.lam * scenario.condition)
                # An already failed card is observable for both forecasters at month 12.
                predicted = (forecast.terminal_factor, survivals * condition_seen + (1 - survivals) * eco.salvage)
                for i, factor in enumerate(predicted):
                    delta = market_forecast * np.where(failed_observed, eco.salvage, factor)
                    delta -= maturity_value * terminal_factor
                    errors[i, 0] += np.abs(delta).sum()
                    errors[i, 1] += np.square(delta).sum()
        assets_processed += cohort.count
        group_pricing[cohort.obligor] = group
    active = np.flip(np.cumsum(np.flip(active_hist[:, 1:], axis=1), axis=1), axis=1)
    active = np.column_stack((np.zeros(n_paths), active))
    return CashFlows(active, asset, retained, refunds, defaulted_cost, cover, errors / (n_assets * n_paths),
                     total_factor / max(1, alive_observations),
                     float(np.mean(market_index[:, -1] / market_index[:, observe])),
                     market_index[:, -1], failures, group_pricing)


def quote_rents(flows, discount, cost):
    """Match PV of expected net receipts in an independent pricing run."""
    paid_annuity = np.mean(flows.active @ discount)
    asset_pv = np.mean(flows.asset @ discount)
    flat = (cost - asset_pv) / paid_annuity
    rents = {"flat": float(flat), "information": float(flat)}
    for policy in ESCROW_POLICIES:
        rents[policy] = float((cost - asset_pv - np.mean(flows.retained[policy] @ discount)) / paid_annuity)
    return rents


def metrics(loss, notional, pi):
    """Empirical upper quantiles and worst exactly ceil(1%) mean, even with ties."""
    loss = np.asarray(loss)
    tail_count = (len(loss) + 99) // 100
    upper = np.partition(loss, len(loss) - tail_count)[-tail_count:]
    p95, p99, credit = np.quantile(loss, [0.95, 0.99, 1 - pi])
    return {"mean_pct": float(100 * loss.mean() / notional), "p95_pct": float(100 * p95 / notional),
            "p99_pct": float(100 * p99 / notional), "es99_pct": float(100 * upper.mean() / notional),
            "advance_pct": float(100 * np.clip(1 - credit / notional, 0, 1))}


def implied_return(receipts, initial_outlay):
    """Annual effective IRR on one sequence of nonnegative receipt cash flows."""
    if receipts.sum() <= 0:
        return -1.0
    months = np.arange(len(receipts))

    def pv(rate):
        return float(np.sum(receipts * np.exp(-months * rate)))

    lo, hi = -1.0, 1.0
    while pv(lo) < initial_outlay:
        lo *= 2
    while pv(hi) > initial_outlay:
        hi *= 2
    for _ in range(48):
        mid = (lo + hi) / 2
        if pv(mid) >= initial_outlay:
            lo = mid
        else:
            hi = mid
    return math.expm1(12 * (lo + hi) / 2)


def summarize(flows, training, rents, disc, notional, assets, deposit, pi):
    rows, losses, signed = {}, {}, {}
    for policy, rent in rents.items():
        receipts = flows.paid(policy, rent)
        signed[policy] = notional - receipts @ disc
        losses[policy] = np.maximum(signed[policy], 0)
        escrow = policy in ESCROW_POLICIES
        refund = flows.refunds[policy] if escrow else np.zeros(1)
        contribution = flows.active * deposit if escrow else np.zeros(1)
        outflows = flows.active * rent + contribution - refund
        rows[policy] = {
            **metrics(losses[policy], notional, pi),
            "mean_signed_gap_pct": float(100 * signed[policy].mean() / notional),
            "pricing_npv_usd": float(np.mean(training.paid(policy, rent) @ disc) - notional),
            "base_rent_usd_month": rent,
            "monthly_escrow_usd": deposit if escrow else 0.0,
            "paid_usd_per_gpu": float(outflows.sum(axis=1).mean() / assets),
            "paid_pv_usd_per_gpu": float(np.mean(outflows @ disc) / assets),
            "escrow_contributed_usd_per_gpu": float(contribution.sum() / (len(receipts) * assets)),
            "refunded_usd_per_gpu": float(refund.sum() / (len(receipts) * assets)),
            "retained_usd_per_gpu": float(flows.retained[policy].sum() / (len(receipts) * assets)) if escrow else 0.0,
            "irr_expected_receipts_pct": 100 * implied_return(receipts.mean(axis=0), notional),
        }
    return rows, losses, signed


def bootstrap_differences(losses, notional, pi, replicates, seed):
    pairs = (("flat", "conditional_escrow"), ("flat", "pooled_escrow"), ("pooled_escrow", "conditional_escrow"))
    n = len(losses["flat"])
    rng = np.random.default_rng(seed)
    boot = {f"{b}_minus_{a}": [] for a, b in pairs}
    for _ in range(replicates):
        ix = rng.integers(0, n, n)
        estimates = {name: metrics(loss[ix], notional, pi) for name, loss in losses.items() if name != "information"}
        for a, b in pairs:
            boot[f"{b}_minus_{a}"].append({k: estimates[b][k] - v for k, v in estimates[a].items()})
    return {pair: {key: np.quantile([x[key] for x in rows], [0.025, 0.975]).tolist() for key in rows[0]}
            for pair, rows in boot.items()}
