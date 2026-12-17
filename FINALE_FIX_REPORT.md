# Chirayu Grand Finale validation

This report records the original matched-portfolio validation. The [final decision study](FINAL_DECISION_REPORT.md) adds inspection, forecasting and optimized escrow comparisons used in the current presentation.

Use the [final PowerPoint](docs/finale/Chirayu-GIFT-FutureLab-Finale.pptx) and [58-second offline walkthrough](docs/finale/videos/Chirayu-GIFT-FutureLab-Demo.mp4). The [versioned results](artifacts/finale_validation.json) are the source for the deck and dashboard comparison. Historical reliability, recorded telemetry replay and synthetic finance are three distinct sources of evidence.

## P0.1 · Matched finance

500 synthetic 36-month leases on $30,000 GPUs ($15m purchase cost). The borrower exposures retain the existing 220 steady, 150 bursty and 130 light leases. Pricing and evaluation use separate runs of 20,000 paths each. Within a run every contract sees the same market, workload, failure, default and recovery draws.

| Scenario | Mean shortfall | 95th percentile | 99th percentile | Worst 1% mean | Illustrative advance | Gross effective IRR | Mean lessee payments | Mean refund |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Flat rent | 4.267% | 16.088% | 24.893% | 30.418% | 71.233% | 12.565% | $28,686 | $0 |
| Forecast only | 4.267% | 16.088% | 24.893% | 30.418% | 71.233% | 12.565% | $28,686 | $0 |
| Fixed escrow, pooled wear | 4.251% | 15.968% | 24.599% | 30.012% | 71.657% | 12.582% | $30,003 | $4,046 |
| Condition forecast and escrow | 4.256% | 16.163% | 25.060% | 30.246% | 71.097% | 12.577% | $29,572 | $6,693 |

Shortfalls are percentages of purchase cost. Payments and refunds are nominal per GPU over the simulated lease. IRR annualises the average realised cash-flow stream. It is a gross model return before tax, funding, servicing, maintenance or escrow administration costs. It is distinct from an average of individual realised returns.

- The purchase cost is paid at inception. Rent is collected monthly while active. The restricted lessee deposit is held without interest for settlement at maturity or repossession. Deposits accrue only in paid months. The lessor keeps the lesser of deposits collected and the applicable tariff times stress. The remainder is refunded. Fixed escrow substitutes a fixed pool rate for each paid month. Condition escrow uses modeled paid-period GSU. The common tariff comes from the existing discounted local residual derivative at pooled expected use. The monthly deposit is set at 1.5 times the pooled monthly charge, an illustrative sizing choice. Forecast-only preserves every flat cash-flow path exactly.
- If a borrower defaults in month t, rent and deposits stop before t. The lessor recovers the common modeled asset value with wear through t, less 10% repossession cost, and settles escrow in t using stress from paid periods. Performing assets are sold at maturity. Failure affects proceeds through 5% salvage on the market mark. The simplified lease does not separately model service interruption, replacement or the ability to collect fees following a dispute.
- For each design, set rent so that expected PV of rent plus retained escrow plus asset proceeds equals the $15m outlay in the independent pricing run. The hurdle is 1% monthly, 12% nominal annually and 12.6825% effective annually. Gross deposited cash is never booked as lessor receipts. Loss is max(0, purchase cost minus PV of all lessor receipts) after offsetting lease gains and shortfalls at pool level. The historical metric summed separate lease shortfalls against residual and default targets without this cash-flow netting. The new evaluation mean signed gap is about 0.18% for each design.
- Conditions improve month-12 residual forecast MAE in held-out simulated paths from $4,407 to $3,415 (RMSE $5,602 to $4,571). Both forecasts see the same market and known failure status. The simulator generating the target also defines the assumed condition link. These errors measure internal scenario performance.
- Condition escrow minus flat is −0.0115 percentage points in mean shortfall, about $1,729 on this pool. A 250-replicate paired 95% bootstrap gives [−0.0177, −0.0057] pp for mean, [−0.250, +0.364] pp for p99, [−0.356, −0.019] pp for worst-1% mean and [−0.604, +0.407] pp for advance. Resampling holds prices and model inputs fixed. This represents simulation uncertainty only. Compared with fixed escrow, incremental mean is +0.0050 pp [−0.0010, +0.0112] and p99 is +0.461 pp [+0.088, +0.686]. That control gives no basis for attributing the flat-to-condition cash result to extra information.
- Condition escrow raises modeled expected lessee payments by $886 nominal and approximately $1,655 in PV per GPU versus flat. A fully performing example at 10,000 GSU pays $691.49 monthly rent and $347.91 monthly deposit. Of $12,524.78 held, $2,266.27 is retained ($0.226627 per GSU) and $10,258.51 refunded. Net lease payments are $27,159.87 versus $29,598.00 flat for this example. Estimates use full-precision terms before rounding.
- Identical illustrative cover pays min($12,000, max(0, $12,000 minus pre-credit maturity resale/salvage)) at month 36. Pure expected payout discounted at 1% monthly and marked up by the existing configured loading gives $4,458 per GPU in both designs. This assumes the same terminal physical exposure, term, strike and limit, excludes default as a cover trigger and stays outside the main cash-flow experiment.

## P0.2 · Wear and market robustness

One GSU is one hour at 70 °C and 70% of board-rated power without cycling or remaps (490 W for H100 SXM, 210 W for Summit V100 SXM). For each finite sample sum hours × exp[(Ea/kB)(1/Tref − 1/T)] × max(P/Pref, 10⁻⁶)^1.5, using absolute temperatures. Ea is 0.30 eV below 60 °C and 0.60 eV at or above. Add 0.02 GSU × Σ rainflow cycle counts × (ΔT/20 °C)^2 and 0.01 GSU per remapped row. The cooling boundary is informed by Summit. The reference and acceleration/weight parameters are assumptions. MIT Supercloud V100 workloads supply measured profiles, transferred to H100-relative stress. The scenario uses 620.5 utilised hours/month, persistent workload mix and two period averages approximating lognormal monthly variation (log σ = 0.15).

Weibull survival is exp[−(effective GSU/40,350)^4.047]. Shape comes from the right-censored 30,207-card Titan K20X AFT fit with cage, node slot and batch (95% shape CI 3.958–4.137). The 13.8× hazard ratio (95% CI 12.6–15.0) comes from the adjusted Cox comparison in that fleet. The modern scale is anchored to an assumed 3% annual reference probability over three years. The hazard ratio is not used as an H100 multiplier. The model's 24.7% portfolio maturity failure rate is a scenario output, including stressed workloads and counterfactual full-term survival. It needs modern fleet calibration.

The uninsured resale mark is cost × (36-month residual anchor)^(month/36) × shared market index × exp(−0.00001116 × GSU) when surviving. Salvage replaces the last factor when failed. The resale coefficient comes from reseller haircut guidance, the two-regime index from the dispersion of industry estimates, and salvage from a fixed assumption. These do not supply longitudinal resale or failure validation. [Wear parameters](configs/wear_params.yaml) · [Titan AFT artifact](artifacts/calibration/titan_aft.json) · [Market artifact](artifacts/calibration/market.json)

**Wear grid.** Each cell shows condition escrow minus flat rent, mean / p99 in percentage points. Each cell uses 8,000 pricing and 8,000 test paths with shared seeds across cells. The tariff and deposit are held fixed, with rent recalculated at the same hurdle. The hazard clock each period is reference hours × (actual GSU rate / reference hours)^multiplier. Zero failure multiplier is age-only with the reference failure curve. Zero resale multiplier leaves surviving market resale independent of wear.

| Resale multiplier ↓ / failure multiplier → | 0 | 0.5 | 1 | 1.5 |
| --- | ---: | ---: | ---: | ---: |
| 0 | **−0.017 / +0.200** | −0.018 / −0.012 | −0.019 / +0.080 | −0.018 / +0.238 |
| 0.5 | −0.017 / +0.105 | −0.019 / +0.004 | −0.019 / −0.189 | −0.018 / +0.185 |
| 1 | −0.017 / +0.055 | −0.018 / −0.146 | **−0.018 / −0.099** | −0.018 / +0.135 |
| 1.5 | −0.017 / +0.189 | −0.018 / +0.066 | −0.018 / +0.161 | −0.018 / +0.142 |

[Slide-ready heatmap](docs/finale/fig/condition-sensitivity.png)

The small mean difference persists even at zero wear effect because the settlement rule changes cash allocation. P99 worsens in most cells, and even the current assumption cell flips sign against the larger primary run. A monotonic break-even is unsupported. Estimated incremental mean versus fixed escrow also changes sign between the 8,000 and 20,000-path current cases. The independently priced steady-minus-light base quote ranges from −$67.91 to +$0.32 a month across the wear grid (−$14.98 at 1×/1×). That diagnostic holds tariff and deposit fixed and excludes the lessee's subsequent settlement. The sign and size of a steady/light quote gap are model-dependent.

| 36-month market anchor | Flat mean / p99 | Condition mean / p99 | Steady minus light diagnostic base rent |
| --- | ---: | ---: | ---: |
| 25% | 2.877% / 22.283% | 2.858% / 22.077% | −$34.64 per month |
| 40% | 4.169% / 24.729% | 4.150% / 24.630% | −$14.98 per month |
| 55% | 5.504% / 27.961% | 5.485% / 28.257% | +$4.63 per month |

Higher residual anchors increase sensitivity to market variation even as base rent adjusts to the expected asset proceeds. Commercial value requires credible evidence that condition adds predictive information to a market mark and that a real decision improves enough to cover higher lessee cash commitment, underwriting effort and review cost.

## P0.3 · Obligor concentration

| Credit comparison | Cost-weighted default | Mean flat → condition | p99 flat → condition | Worst 1% mean flat → condition | Advance flat → condition |
| --- | ---: | ---: | ---: | ---: | ---: |
| Lease-level draws, shared market factor, ρ 0.30 | 5.88% | 4.23% → 4.22% | 21.02% → 20.90% | 24.18% → 24.07% | 76.74% → 76.78% |
| Three obligors, ρ 0.30 | 5.90% | 4.27% → 4.26% | 24.89% → 25.06% | 30.42% → 30.25% | 71.23% → 71.10% |
| Three obligors, ρ 0.70 | 5.93% | 4.31% → 4.30% | 31.21% → 31.00% | 38.09% → 37.67% | 63.48% → 64.15% |

The marginal annual PD is 2%, applied through cumulative month-by-month constant hazard. Lease-level draws are conditionally independent given the market factor. Obligor draws use one event per borrower across its associated leases. The rank of the terminal simulated market enters the latent default score, a scenario coupling rather than a live default predictor. The two ρ values are assumptions, with no commercial PD, correlation or recovery calibration.

In the primary run every worst-1% path has a borrower default. In the flat/condition tails respectively, 85.0%/87.5% also fall in the lowest market decile, with 61.8%/60.6% of purchase cost defaulted on average. In stress, both weakest-tail sets are 99% in that market decile and average 85.5% defaulted cost. In performing paths lower base rent can be offset by retained charges. When borrowers default together the lease stops earning rent and escrow settles early. Different patterns of recovery and accrued wear alter the ordering near the 99th percentile even while the worst-1% average can decline. Advance is 1 − Q99.5 of positive cash-flow shortfall / purchase cost, clipped to 0–100%. It is an illustrative model output.

## P0.4 · Recorded telemetry and review economics

The split is 60 development nodes and 340 disjoint held-out Summit nodes from 9–12 August 2020 (split seed 0, discrepancy seed 20261214). One-minute means aggregate reported GPU and CPU power and the recorded PSU channels. Missing GPU or supply minutes remain missing. For each node the first clean 24 hours fit an offset and noise scale. Fleet gains come only from development nodes. The tuning-only grid selected fleet gains, a 200 W noise floor and a two-sided CUSUM with allowance 0.5 and threshold 3. It maximised detection within six hours under the development alert budget, then detection within one hour, then lower false-alert rate. The held-out ROC is diagnostic. The frozen event definition and split were retained in the full CPU replay.

For the 20% simulated GPU reporting discrepancy, one seeded six-hour example starts at least two hours after calibration per held-out node. Detection is first alarm within the interval with elapsed delay ≤60 minutes. Load strata divide mean original GPU power by 1,800 W. Clean episode accounting merges consecutive alarm minutes separated by less than 30 minutes and sums finite post-calibration residual-score minutes / 1,440.

| Load | Within 1 h | Rate | Exact 95% binomial interval |
| --- | ---: | ---: | ---: |
| All | 151/340 | 44.4% | 39.1–49.9% |
| <25% | 25/165 | 15.2% | 10.1–21.5% |
| 25–60% | 82/131 | 62.6% | 53.7–70.9% |
| >60% | 44/44 | 100.0% | 92.0–100.0% |

25 episodes over 1,019.999 clean node-days give **24.5 per 1,000** (Poisson interval 15.9–36.2), above the target of **10**. Intervals summarise sampling under simple count assumptions and omit common workload dependence, drift and future fleet variation. The 44/44 subgroup is small. The supply-power channel is recorded total node draw and includes non-GPU components. The reporting modifications are synthetic. The demonstration uses a selected single-node window and a conservative illustrative mark for manual review. Billing remains untouched.

The separate hypothetical economics assign 1, 5 or 20 incidents per 1,000 node-days, 25% or 45% conditional detection, $50 or $250 of exposure per incident, 50% mitigation when noticed, and $5 or $25 per alert review. Every true alert and every clean false alert incurs review cost. At 5 incidents, $250 exposure and 45% detection, gross avoidance is $281.25 and expected reviews are 26.76 per 1,000 node-days. Break-even is $10.51 per review. Net benefit is +$147.45 at $5 or −$387.75 at $25. This calculation is separate from credit and lease economics, which exclude reporting losses, reviews and mitigation. A replay detection rate does not establish production incident prevalence or long-term recovery. [All assumptions and scenarios](artifacts/finale_validation.json)

## P0.5 and P1.1 · Submission and pilot

The old deck's 7.71% → 5.87% and 25.27% → 25.49% came from the same-mix portion of the legacy structuring study. Its pro forma rent, reserve and residual terms differed, and its premiums of about $1,760 → $1,298 price different cover exposures. The old recording's 5.9%, 26.7% and 71.4% came from the separate mixed-term register and therefore disagreed beyond rounding. The current Book headline, comparison and worked quote use the new artifact. The register, standalone diagnostics, historical one-pager, claims ledger and its source artifacts preserve the legacy analyses. The register and standalone diagnostics are explicitly labelled in the product. Use the new deck and video for the finale.

The deck explains residual value and refundable escrow before the product demonstration, shows the matched downside and telemetry miss, and closes with one institutional lessor and one GPU cloud for a proposed 90-day shadow pilot subject to agreement. The fee hypothesis is per-GPU or portfolio SaaS. Deliverables are telemetry coverage/quality, review precision and analyst workload, integration effort, quote reproducibility and comparison with the current underwriting process. Agree on authorised access, source and asset identity, missing-data escalation and documented disputes. There is no commercial commitment yet. Partner access, live integration and security testing, longitudinal H100 outcomes and linked resale prices remain outstanding. The [jury Q&A](docs/finale/qa.md) covers these limits.

IFSCA/GN/2026/017 is dated 22 Oct 2026 and effective from Gazette publication on 29 Oct. It recognises operating leases of specified GPUs and connected equipment, including operating/financial lease hybrids, as a financial product in GIFT IFSC. The organiser lists the 22 Dec finale, with no public presentation slot duration found. Rehearse the main pitch at approximately four minutes including the 58-second video and confirm the assigned slot from participant instructions. [IFSCA announcement](https://ifsca.gov.in/CommonDirect/ViewFile?fileName=Press_Release_on_GPU_Leasing_20261106_0607.pdf&id=850da50e42b9c192894a42a7d2d67cc0) · [Organiser](https://iieciitgn.com/gfc/#about)

## CPU reproduction and checks

The finance runner and figure require the checked-in config, calibration, workload and frozen telemetry outputs. They do not need raw telemetry, an internet connection or a GPU. Tested with Python 3.13.4, NumPy 2.2.6, SciPy 1.16.0, pandas 2.3.1 and PyArrow 23.0.1. Pricing seed 2026121501, evaluation seed 2026121502, bootstrap seed 2026121503. Two independent single-threaded CPU invocations regenerated the same JSON byte for byte. The artifact records the model version, source SHA-256s, inputs and full precision.

```powershell
# From the repository root after installing project dependencies.
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
python -m analysis.finale_validation
python -m analysis.finale_figure
python -m pytest -q
python -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

For the full Summit detector rerun, obtain the 400 reduced node files and matching split under data/reduced/summit from the documented fetch workflow if absent, then run below. The rerun checked the frozen selected setting, event counts, exposure and rates. It used the original detector and left all historical outputs unchanged. [Data prerequisites](data/README.md)

```powershell
python -m eval.tamper_eval --out artifacts/finale_replay_check --workers 4
python -m analysis.finale_validation --verify-telemetry artifacts/finale_replay_check
```

Rebuild the offline bundle and run the browser test from web with Node and installed Playwright Chromium. The test blocks off-site requests, compares displayed metrics and quote refunds to the artifact, and checks the review flag, sticky register header, and reset. The committed build also serves directly via Uvicorn.

```powershell
npm.cmd run build
npm.cmd run e2e
```

Changed code is concentrated in the paired cash-flow model, audit and figure runners, three financial identity and grouping tests, and the dashboard's artifact-driven screens. The original pricing API and simulation remain usable. All 55 Python tests passed, along with the offline browser test, static build, legacy claims check and telemetry rerun. PowerPoint exported all 12 slides and autoplayed and sought within the embedded video on slide 6. The embedded video is byte-identical to the standalone 58.000-second 1920×1080 H.264 MP4, which decoded through all 1,740 frames. The Brag/HyperFrames recording is intentionally silent and captioned, with a clean footer from 43 seconds through the close.
