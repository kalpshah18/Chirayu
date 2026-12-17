# Chirayu final decision and submission report

The strongest case for Chirayu is **asset valuation and selective inspection**. In the reference simulation, adding GPU Stress Units (GSU) to a market-and-operating-hours model reduced residual forecast error from $4,478 to $3,820 and added $15.63 per GPU to one modeled inspection decision. Inspection value fell to $4.67 with a different wear model and reversed when wear had no effect. No optimized condition-escrow policy established a robust tail advantage over the optimized fixed control. The evidence supports a shadow pilot to test these decisions against operating results.

[Final PowerPoint](docs/finale/Chirayu-GIFT-FutureLab-Finale-58s.pptx) · [58-second walkthrough](docs/finale/videos/Chirayu-GIFT-FutureLab-Demo.mp4) · [Machine-readable results](artifacts/finale_decisions.json) · [Original matched portfolio study](FINALE_FIX_REPORT.md)

## 1. Inspect before resale

At month 35, a lessor chooses which active, working GPUs to inspect and reroute before planned sale at month 36. The action costs an assumed $125 when performed. For a surviving, performing card with a condition haircut of at least 20%, inspection and resale routing can recover an assumed 12% of that haircut. Units that subsequently fail or default generate zero benefit. All policies have a 20% per-path inspection capacity, rounded down. The market/age policy uses the decision-date mark and common age/SKU. Hours use a noisy synthetic active-time proxy. GSU adds modeled operating stress to the hours policy. A perfect-information oracle can choose from the actual recoveries but pays the same costs. Train models and choose a threshold (including no action) on 4,000 paths. Evaluate locked choices on 8,000 new paired paths. Inputs to decisions stop at month 35.

| Reference simulation | Net PV/GPU | Net PV/500 GPUs | Inspections | Inspections with zero recovery | Missed adverse outcomes | Break-even cost per inspection |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Market/age | $7.12 | $3,559 | 49.91 | 26.42 | 150.54 | $226 |
| Operating hours | $15.34 | $7,671 | 60.71 | 20.04 | 132.44 | $304 |
| Hours + GSU | $30.98 | $15,488 | 68.73 | 3.75 | 106.04 | $444 |
| Perfect information | $33.05 | $16,526 | 67.49 | 0 | 107.28 | $472 |

Figures are per portfolio or per GPU as indicated. The average portfolio has 360.70 eligible and 174.77 adverse units. A missed adverse unit may be irrecoverable or outside capacity. The oracle maximises net recovery, so it can skip an adverse case with a small payoff. Adding GSU to hours yields **$15.63/GPU or $7,817/portfolio**, with paired 95% intervals of $15.43–$15.86 and $7,715–$7,929 respectively. The $444 break-even holds inspections fixed and divides modeled recovery by inspections. The $10/GPU incremental materiality screen passes in the reference and imperfect-reporting scenarios only. Recovery and costs require partner evidence. Inspection economics do not enter the escrow loss calculations.

## 2. Month-12 forecasts and historical evidence

All forecasts start with the same month-12 market input and a development-only growth estimate. They predict the modeled maturity residual, including salvage, for assets alive and active at observation. Residuals after subsequent default are counterfactual maturity marks. Polynomials in hours and/or GSU are fitted only on development outcomes. The earlier $4,407 → $3,415 MAE was a different masked comparison using a structural forecast and no hours comparator.

| Locked holdout world | Market/age MAE | Hours MAE | Hours + GSU MAE | GSU minus hours MAE, paired 95% | Inspection PV increment/GPU, paired 95% |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reference | $4,670 | $4,478 | $3,820 | −$670 to −$647 | +$15.63 [+15.43, +15.86] |
| Weaker wear | $4,991 | $4,803 | $4,430 | −$381 to −$366 | +$8.33 [+8.17, +8.52] |
| Zero wear dependence | $5,719 | $5,907 | $6,331 | +$417 to +$431 | −$1.75 [−1.84, −1.65] |
| Alternative wear | $4,761 | $4,607 | $4,101 | −$517 to −$495 | +$4.67 [+4.56, +4.79] |
| Imperfect reporting | $4,670 | $4,478 | $3,842 | −$651 to −$623 | +$15.30 [+15.11, +15.52] |

Weak and zero cases vary both resale and failure condition dependence, keeping a baseline age-related hazard. The alternative has saturating resale stress and a latent quality factor (log SD 0.35). The reporting sensitivity assumes a persistent 20% GSU reduction on 20% of randomly selected synthetic assets, with true hours and physical wear unchanged. It does not add benefits from manual alerts. Bootstrap intervals resample whole paths, preserving shared market and credit shocks. They omit structural uncertainty. [Forecast and inspection evidence chart](docs/finale/fig/decision-evidence.png)

**Historical test.** The first observed install per Titan serial supplies its starting cage and slot. Train on installs before 1 January 2017, censoring training follow-up at that date, and test first installs from then through 30 July 2018. The endpoint is a first-install DBE or OTB event. Score one-year predictions with censoring-adjusted Brier loss. Other ends are censored and assumed non-informative in this cause-specific calculation. The 8,935 test GPUs include 33 events by one year and 310 censored observations by the horizon. Brier is 0.00376566 for age, 0.00376385 adding slot, and 0.00375977 adding cage. The cage increment has a rack-cluster 95% interval of [−0.00000910, +0.00000170]. The temporal split can share racks across periods. This suggests limited incremental evidence in this holdout and supplies no validation of H100 wear or resale. [ORNL Titan source](https://github.com/olcf/TitanGPULife/tree/5b362886001192f6d03befe3ebaabb119fb2bacc)

## 3. Worked lease

| Full-term lease | Flat | Condition escrow |
| --- | ---: | ---: |
| Monthly cash outflow | $822.17 | $1,039.40 = $691.49 base + $347.91 deposit |
| Peak cash restricted before refund | $0 | $12,524.78 |
| Net nominal payment at 10,000 GSU | $29,598.00 | $27,159.87 |
| Lessee PV at 10,000 GSU | $24,753.38 | $24,123.79 |
| Portfolio mean nominal payments with modeled defaults | $28,685.66 | $29,572.14 |
| Portfolio mean discounted payments with modeled defaults | $24,034.40 | $25,689.61 |

Condition escrow takes 26.4% more cash each month. At 10,000 GSU the refund is $10,258.51. Monthly payments are in arrears and wearing charges are capped at collected cash. The remaining deposit returns in month 36 in the worked example. At full precision the nominal break-even is 20,758 GSU, falling to 13,975 GSU at a 1% monthly discount. [Net cost curve](docs/finale/fig/lease-break-even.png)

## 4. Telemetry review economics

The frozen replay found 151/340 detections within an hour and 24.5 false alerts per 1,000 clean node-days (target 10). At low/mid/high load, six-hour detection was 43.6%/99.2%/100.0% and median alarm delay among detections was 205.5/12/3 minutes. The modeled incident lasts six hours, exposure accrues uniformly and mitigation applies only to what remains after an alert. Misses provide zero recovery. All alerts, including false alerts, consume analyst effort.

| Load mix (low/mid/high) | Reviews per 1,000 node-days | Net per 1,000 node-days | Break-even incidents per 1,000 node-days | Break-even exposure per incident |
| --- | ---: | ---: | ---: | ---: |
| 75/20/5% | 27.39 | −$171 | 9.33 | $428 |
| Held-out Summit mix | 28.13 | −$78 | 6.34 | $306 |
| 15/35/50% | 29.07 | +$70 | 4.20 | $216 |

These rows assume 5 incidents, $250 exposure, 50% mitigation and $15 per review. Ranges are 1/5/20 incidents per 1,000 node-days, $50/$250/$1,000 exposure, 25%/50%/75% mitigation and $5/$15/$25 review cost. The held-out mix paired node bootstrap gives [−$487, +$174] per 1,000 node-days for the stated assumptions. Every illustrated mix interval spans zero. Production prevalence and review cost remain unknown. The detector compares recorded whole-node draw with simulated discrepancies and raises a flag for manual review. The replay leaves invoices unchanged. Review economics are excluded from both inspection and escrow cash flows.

## 5. Escrow diagnosis and fair optimization

The original 20,000-path fixed/condition baseline reproduces mean 4.2508%/4.2557%, p99 24.5988%/25.0603%, and worst-1% average 30.0118%/30.2458%. The deposit and settlement rules match. Condition escrow moves about $1,857/GPU of expected PV into base rent while giving up about $1,850/GPU of retained-charge PV at maturity-equivalent timing. Earlier settlement explains another $6.88/GPU overall and $86.25/GPU in the fixed worst-1% paths. Condition receipts are about $14.80/GPU lower in paths with default and $2.57 higher without it. The retained-charge/rent mix, early settlement and common credit/market shocks change which paths sit in the tail.

The development grids share monthly deposit levels ($75/$150/$250/$347.91), fee fractions (35%/65%/90%), and the same lessee PV premium ceiling ($800 versus flat rent). The lessor hurdle is 1% monthly and modeled administration costs are $15 fixed/$50 condition per GPU at inception. Values and rents lock before testing. The fixed grid allows pooled and cohort-fixed tariffs. Usage-linked candidates include linear, nonlinear cohort-risk-adjusted, and a month-12 reassessment for later use. Both families can retain a capped portion at month 12 or settle at exit. Deposits remain restricted until earned or refunded. Final charges reconcile interim releases, and default stops rent and deposits before settlement. The objective is worst-1% positive NPV shortfall, with a material win requiring an upper paired 95% bound of at least a 0.25 pp reduction, at most $25 extra lessee PV and no higher maximum deposit balance.

| Holdout optimum | Mean shortfall | p99 | Worst 1% mean | Lessor IRR after modeled admin | Mean lessee PV | Mean / maximum peak escrow |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed · $150 deposit, 90% fee fraction | 4.260% | 25.968% | 31.114% | 12.620% | $24,841 | $5,243 / $5,400 |
| Linear condition · $75 deposit, 35% fee fraction | 4.268% | 25.986% | 31.357% | 12.616% | $24,519 | $2,622 / $2,700 |

Both optima settle at exit. Condition escrow costs less to the lessee here and has a higher worst-1% loss, +0.243 pp [0.193, 0.273]. P99 uncertainty spans zero. A secondary development-only selection matched the condition winner's $75 deposit and lower PV ceiling before testing. Worst-1% mean then compared 31.232% fixed to 31.357% condition (+0.125 pp [0.080, 0.154]), with condition costing $35 more per GPU. For the main optimum, about $148/GPU of additional uniform PV to the lessor would be required to reach the 0.25 pp tail target by point estimate, assuming positive tail losses and unchanged ordering. Financing rates of 0%, 12% and 20% nominal annually are reported in the artifact.

Condition-minus-fixed worst-1% gaps are +0.232 pp with weak wear, +0.224 pp with zero wear, +0.248 pp under alternative wear, +0.280 pp with imperfect reports, +0.321 pp in stronger market/credit stress, +0.125 pp under lease-level credit and +0.249 pp with stronger obsolescence. No tested world passes the materiality criterion. A separate hypothetical 25% operator adoption and 10% wear reduction lowers condition worst-1% mean by 0.041 pp against the same locked contract without behaviour change. The assumed intervention cost is $350 per adopter (expected $87.50 per portfolio GPU, outside the lease ledger). This is an assumption on physical response, with no evidence that the tariff causes it. [Development frontier](docs/finale/fig/escrow-frontier.png)

## Reproduce and present

Run from the repository root with the existing dependencies and PowerShell. The runner checks the pinned source SHA-256. The artifact includes models, thresholds, exact seeds, development grids, held-out results, and source hashes.

~~~powershell
$env:OPENBLAS_NUM_THREADS = "1"
$env:OMP_NUM_THREADS = "1"
curl.exe --fail --location "https://raw.githubusercontent.com/olcf/TitanGPULife/5b362886001192f6d03befe3ebaabb119fb2bacc/data/gc_full.csv" -o "$env:TEMP/titan-gc-full.csv"
python -m analysis.finale_decisions --titan "$env:TEMP/titan-gc-full.csv"
python -m analysis.finale_decision_figures
python -m ruff check .
python -m pytest -q
python -m tools.claims --check
~~~

Build and run Playwright from web with the installed local Chromium. The smoke test drives all screens with off-site requests blocked, checks worked cash outflows and refunds, switches the underwriting scenario, verifies the original portfolio metrics and exercises manual review/reset. New tests cover constrained inspection allocation, default settlement and both worked-quote break-evens. The code changes extend the shared cash-flow engine with an outcome observer and add related analysis runners and dashboard views. The prior pricing and replay API paths remain available.

Two independent CPU runs produced byte-identical decision results. All 58 Python tests, Ruff, the claims check and offline Playwright passed. PowerPoint rendered all 12 slides and verified autoplay and seeking on slide 6. The standalone and embedded MP4s are identical, run 58.000 seconds, and decode across all 1,740 frames. The edited title, worked quote, underwriting and escrow figures match the artifact. Both PowerPoint filenames in the repository contain the same verified deck.

Lead with the lessor's asset mark and the modeled inspection decision. Explain the alternative and zero-wear results as limits on when condition helps. Show the immediate escrow cash requirement and the fixed comparator. Ask one institutional lessor and one cloud for a proposed 90-day shadow pilot to compare asset marks, priorities, review burden and integration effort against the incumbent process. Confirm data rights and access, asset provenance, and analyst review and appeals. The pilot needs partner access and live security/integration testing. It cannot validate multi-year residual values. Actual inspections, realised resale prices, modern wear traces and borrower data remain needed. [Rehearsal notes](docs/finale/demo_script.md) · [Jury Q&A](docs/finale/qa.md)
