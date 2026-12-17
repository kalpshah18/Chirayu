# Chirayu: Finale Implementation Plan

**GIFT FutureLab Grand Challenge 2026–27 · Grand Finale at IIT Gandhinagar, 22 Dec 2026**
**Team Lal Minar Stock Exchange: Kalp Shah, Harsh Dhru · Repo: `github.com/kalpshah18/Chirayu`**
Written 14 Dec 2026 as a one-shot brief for a Claude agent. Supersedes `IMPLEMENTATION PLAN.md` for the finale; keep the old plan for design reference only.

---

## 0. How to use this document

This is a one-shot brief for one Claude agent session working in the repo.

1. Read §1–§4 once: what exists, what to build, and what "correct" means.
2. Run Phase 0 of §7, which checks the prerequisites in §6. If one fails, stop and say which.
3. Execute phases 1–6 of §7 in order. Every task (A1, B2, C4…) in §5 lists the files it touches, the steps, an acceptance test and a fallback.
4. Finish with the final verification in §12, then report.

Long jobs (downloads, the tamper evaluation) run in the background while independent tasks continue. §7 says which tasks can overlap.

Above all: **never invent a number**. Every number shown to the jury must come from a file in `artifacts/` produced by `make finale`, or from a source listed in Appendix A.

---

## 1. Where we stand (audit of the repo, 14 Dec)

**Already done and solid**

- Signed hash-chained telemetry (`agent/chain.py`), replay backend, NVML backend (mocked), ledger API skeleton, Merkle roots, attack injector, GSU wear engine with rainflow counting, risk modules (pricing, residual, Monte Carlo, tranching, hedge, insurance, optimizer, book).
- 21 tests pass (`pytest -q`, verified 14 Dec).
- **Real result already in hand:** `analysis/titan_condition_pricing.py` on 30,207 Titan K20X GPUs (100,889 GPU-years, 5,089 failures).
  - Cox hazard ratio by cage vs the coolest: **4.3 [4.0, 4.7]** for the middle cage and **13.8 [12.6, 15.0]** for the hottest, controlling for node slot and manufacturing batch; concordance 0.78.
  - Failed by month 36: **1.3% / 8.9% / 22.5%** (cool / middle / hot).
  - Break-even rent **$790 / $803 / $827** vs a flat **$810**; the cool lessee overpays **$724** over the term.
  - Flat rent with a hot-heavy book: expected loss **4.3%** and 99th-percentile loss **7.6%** of residual exposure. Condition-priced: 0.0% and **3.3%**.
- `dead` in the Titan file is `dead_otb | dead_dbe` (off-the-bus or double-bit error). Proactive removals sit in `out` and are not counted as failures, so the analysis is sound on that point.

**Not done (and the jury was promised it)**

The shortlist PDF, which jurors may have read, commits us to four things by the finale:

1. Tamper-detection results on **≥ 200 real Summit nodes** (detection rate, delay, false alarms per node-day).
2. **Lessee archetypes from MIT Supercloud traces**, with a GSU distribution for each.
3. The **value-of-data result in basis points** of funding cost.
4. **Every parameter listed** with its source, or marked as an assumption.

Real Summit and Supercloud data have **not been fetched**. There is **no dashboard** (`web/` does not exist).

**Bugs found in the audit (must fix, a quant juror will find them)**

| File | Problem | Fix (task) |
| --- | --- | --- |
| `risk/montecarlo.py` | Loss counted only when a lessee defaults or the GPU fails, and measured against *acquisition cost*. Pure residual-value shortfall (the risk the whole pitch is about) is never counted. | Rewrite the loss definition (C5) |
| `risk/pricing.py` | Residual uses `market_value_now` (PV of rent over the lease term) as if it were the value at lease end. Reserve derivative taken at `g_T/2`. The "flat worst case" is an arbitrary `1.5×max`. | Rewrite per §4.2 (C4) |
| `risk/book.py` | Costs in INR. GIFT IFSC runs in USD. | USD everywhere (C1) |
| `ledger/divergence.py` + `eval/tamper_eval.py` | CUSUM never resets after an alarm, and false alarms are counted as alarming *samples*, not alarm *episodes*. The false-alarm rate will come out absurd. The calibration window is assumed clean with no check. | Fix per §4.5 (B1) |
| `eval/tamper_eval.py` | Returns a list on one path and a tuple on another. One fixed attack start (30% of the series) for every node. | Fix (B1) |
| `market/`, `.github/workflows/scrape.yml` | Stub. "≥ 14 days of daily scrapes" is no longer achievable. | Cut; replace with a one-time snapshot (C7) |

---

## 2. The winning thesis (decisions, refined)

### 2.1 One line

> **Chirayu is the maintenance-reserve system for GPU leasing.** It meters how hard each leased GPU is run, checks that meter against power the lessee does not control, and turns the result into rent, reserves, monthly marks and loan size for GIFT IFSC lessors and their lenders.

Theme line for the title slide: **"From GPU telemetry to lender trust."** It maps directly onto the challenge theme, "From Technology to Trust".

### 2.2 The story in four beats

1. **A new asset at GIFT.** IFSCA notification IFSCA/GN/2026/017 (dated 22 Oct 2026, announced 6 Nov) made operating leases of GPUs a financial product in IFSC. IFSCA's own consultation paper sizes the opportunity at 650,000–700,000 GPUs and USD 23 billion over five years (an Avendus estimate it cites). Every lease is rent plus a bet on residual value.
2. **The bet nobody can price per unit.**
   - Lenders' 3-year residual estimates for H100s range from 10% to 60%.
   - Even the best market curve missed badly in 2026: Silicon Data's June forward curve implied about $2.57/hr for H100 in late November; the index finished at $3.08. For B200, $4.78 implied vs $7.21 actual.
   - GPU debt is priced on the customer, not the chip. In CoreWeave's newest GPU-backed facility agreement (DDTL 5.5), "residual value", "appraisal", "loan-to-value" and "borrowing base" appear zero times (Wing VC). Investment-grade offtake gets SOFR+225; small neoclouds without it are quoted SOFR+800–900. That is where Indian AI clouds sit.
3. **Market risk vs unit risk.** IFSCA's paper says obsolescence, not physical wear, is the principal determinant of value *for the asset class*. We agree, for the **average** GPU: the market curve sets the level, and compute futures (CME/Silicon Data, ICE/Ornn) will hedge it once the CFTC approves them. But a lessor remarkets **this** card, not the average card. Titan shows identical GPUs in one machine dying at 13.8× the hazard depending on where and how hard they ran. Nobody prices that spread today, and under a flat rent it creates adverse selection.
4. **Chirayu prices it, and makes the price trustworthy.** The tool is the same one aircraft lessors use: maintenance reserves billed per flight hour against a trusted logbook. For GPUs:
   - a **GPU Stress Unit (GSU)** per card;
   - a **witness** power reading the lessee doesn't control;
   - a **risk desk** that turns both into rent, reserves, marks and tranches.

### 2.3 What we changed from the shortlist idea, and why

| Change | Why it raises the win probability |
| --- | --- |
| **Lead with IFSCA's own words.** Quote the paper's line that the lessor is better placed to "price, manage and remarket" the risk. Address its footnote 12 (obsolescence over wear) head-on in the pitch, not in Q&A. | A GIFT/IFSCA juror may have written that paper. Showing we read it, agree where it is right, and extend it is the single strongest relevance signal available. |
| **GSU becomes an "accelerated-life clock".** It is the age of the card in reference hours, calibrated with a Weibull accelerated-failure-time (AFT) fit on Titan (§4.1). | It turns a list of reliability formulas into one coherent, testable idea: a card that accrues 1.4 GSU/hour ages 1.4× faster. Judges remember one idea. |
| **The tamper result is stated in money, not only ROC.** "Max reserve a cheater can evade before the alarm, in $/GPU-month." | Finance jurors do not read ROC curves. They read dollars. |
| **Contract rules close the remaining holes:** missing data billed at the worst-case rate; temperature floor from witnessed power; tamper alarm triggers worst-case billing and an audit (§4.5). | Turns "we detect most attacks" into "every attack is either detected or unprofitable". It is also the mechanism-design angle from the team's GPU-allocation paper. |
| **Value of data is anchored to real 2026 spreads** (SOFR+225 investment-grade vs SOFR+450/550/800–900 below it), not invented ones. | The money slide must survive a banker's first question. |
| **Witness at scale = the colocation provider's metered PDU** (a third party), not new hardware we sell. | Answers "who installs your box in a data centre?" Per-outlet metering already exists in colocation racks. |
| **Hardware-bound logs as identified-asset evidence.** IFSCA's paper (para 9) distinguishes leasing of an *identified* asset from GPU-as-a-Service using the Ind AS 116 test. | Chirayu's logs show the leased asset was the identified one and was not substituted. That is a regulatory hook no other finalist will have. |
| **Cut:** daily scraper, Summit Cox notebook, Postgres, attestation demo, separate hedge and insurance pages. | Five build days. Breadth is the enemy of a polished demo. |
| **Add a physical stage prop (P1, kept only if its acceptance test passes).** A ₹1–1.5k smart plug catches a laptop's "meter agent" lying, live. | Makes "trust" tangible in 45 seconds; jurors remember what they saw happen. Backed by the 200-node result so it is not a toy. |

### 2.4 Claims discipline (both agent and humans)

**Allowed, with these exact qualifiers**

- "Compute futures from CME (Silicon Data index) and ICE (Ornn index) are announced and **awaiting CFTC approval**; CME's launch date is TBD." Do **not** say they trade.
- "We found no product that prices per-use GPU wear during a lease and verifies it against an independent power source." Keep it falsifiable. Never say "first in the world".
- "The book is synthetic; its lessee behaviour comes from real job traces, its failure model from a real 30,207-GPU fleet."
- "Raises the cost of cheating and makes cheating unprofitable." Never say "prevents fraud".
- "Laptop stands in for a GPU server on stage; the protocol is identical; the fleet-scale result is on 200+ real Summit nodes."
- "13.8× the failure hazard (Cox model, controlling for batch and slot)". When you need a plain-language version, use the lease-relevant one: "22.5% vs 1.3% dead within 36 months". Do not say "13.8× the failure rate" without the qualifier: the crude rates per 100 GPU-years in the shortlist table (6.5 vs 3.3) differ by only 2×, and a juror may spot it (Q&A #12).

**Banned**

- Any number that is not in `artifacts/` or Appendix A.
- "First GPU lease at GIFT."
- Any pilot partner, letter of intent or "interest" that has not actually been given in writing.
- "NVIDIA attestation implemented." It is designed and stubbed, not demonstrated.
- "Futures hedge in place."
- Anything implying the Titan K20X results transfer one-to-one to H100. We transfer **relative** effects only; H100 absolute rates come from published H100 studies.

---

## 3. Scope: P0 / P1 / cut

**P0: the finale fails without these**

| # | Deliverable | Task IDs |
| --- | --- | --- |
| 1 | Tamper evaluation on ≥ 200 held-out real Summit nodes, plus $-evaded metric | A1, B1, B2, B3 |
| 2 | Lessee archetypes from real job traces (Supercloud; Summit jobs as fallback) | A2, C3 |
| 3 | Corrected finance engine: GSU clock, pricing, Monte Carlo, loss attribution | C1, C2, C4, C5 |
| 4 | Value of data in bps and $/GPU, with sensitivity | C6 |
| 5 | Parameter table, generated from config | D2 |
| 6 | One-command pipeline producing `artifacts/` with run metadata | D1 |
| 7 | Dashboard: four screens for the four demo moments, offline, keyboard-driven | E1–E5 |
| 8 | Live replay of a Summit node with an injectable spoof | B4 |
| 9 | Deck, backup videos, one-page leave-behind, README results section | F1–F5 |

**P1: do if P0 is on schedule**

- B5: physical witness prop (smart plug).
- B6: thermal-consistency detector results.
- C7: India vs US rental basis snapshot and hedge panel.
- C8: power-cap slider for the lessee.
- E6: identified-equipment register export.
- Live NVML trace from any real NVIDIA GPU (only if `GPU_HOST` is set, §6).

**Cut (say so in `docs/finale/DECISIONS.md`)**

Daily scraper and cron, Summit Cox notebook, Postgres, attestation demo, separate hedge/insurance/optimizer pages, B200 in the default book (keep it as a config option), React pages beyond the four screens.

---

## 4. Technical refinements (what "correct" means)

### 4.1 GSU as an accelerated-life clock

The GSU *rate* stays as implemented in `wear/gsu.py`:

```
γ(t) = exp[(Ea/k)(1/T_ref − 1/T_j(t))] · (P(t)/P_ref)^n  +  cycling term  +  memory term
```

1 GSU = 1 hour at reference conditions (70 °C, 70% TDP, no cycling). The card's **age in GSU** is `g = Σ γ Δt`.

**Survival in GSU (Weibull):**

```
S(g) = exp(−(g/η)^κ)        p_f(g_T) = 1 − S(g_T)
```

- **κ (shape):** take it from a Weibull AFT fit on Titan (task C2). Report the 95% CI and use the CI as the band.
- **η (scale):** anchor so that a card run at 1 GSU/h for `U = 0.85 × 8,760` hours a year has annual failure probability `a`:

  ```
  η = U / (−ln(1 − a))^(1/κ)
  ```

  Use `a` = 3%/yr as base, band 1–5%/yr, labelled **assumption**. The ceiling is the Llama 3 report: (148 faulty-GPU + 72 HBM3 interruptions) / 16,384 GPUs over 54 days ≈ 9.1%/yr annualised. That counts interruptions, not card replacements, so it is an upper bound only.

**Bridge to Titan.** The Weibull AFT gives a *time-acceleration factor* `AF_cage` (how much faster the hot cage ages). Under the GSU model, a hot-cage card must accrue `AF_cage ×` the GSU per hour of a cool-cage card.

- For an assumed cage temperature gap ΔT ∈ [5, 15] °C, back out the implied activation energy:

  ```
  Ea_implied = ln(AF) · k_B / (1/T_cool − 1/T_hot)
  ```

- Report it next to the configured Ea band.
- If it falls outside the band, **say so and widen the band.** Do not tune it away. The honest framing: Titan's acceleration is *stronger* than textbook Arrhenius. That supports measuring condition rather than assuming it.

**Condition factor (resale haircut).** `C(g) = exp(−λg)`, with λ from the 15–25% buyback haircut at 20,000 hours (assume ≈ 1 GSU/h for those hours):

- λ ∈ [8.1e-6, 1.44e-5] per GSU;
- base 1.12e-5.

### 4.2 Residual and pricing

- **Market value at lease end:** `M_T = K · m_T`, where `m_T` is the market residual fraction for an H100-class card at the end of the term.
  - Base `m̄ = 0.40`; scenario band 0.10–0.80.
  - The low end is the lenders' range (10–60%).
  - The high end reflects Silicon Data's Nov 2026 H100 residual estimate of ≈ $24.2k, i.e. ≈ 80% of a $30k cost, after rents rose.
  - In the Monte Carlo, `m_T(p) = m̄ · I_T(p)/I_0`, with `I` the simulated rental index.
- **Expected residual given wear:**

  ```
  E[V_T | g] = M_T · [ C(g)·S(g) + (1 − S(g))·s ]        s = salvage fraction, base 0.05
  ```

- **Reserve rate** at the expected end-of-term age `ḡ_T` of the lessee's archetype (analytic derivative; drop the finite difference):

  ```
  r = −(1+y_m)^−T · ∂E[V_T]/∂g |_(g = ḡ_T)
  ∂E/∂g = M_T [ C'·S + C·S' − s·S' ]     C' = −λC,  S' = −(κ/η)(g/η)^(κ−1) S
  ```

- **Base rent B** solves:

  ```
  K = B·a(T, y_m) + Σ_m r·E[GSU_m]/(1+y_m)^m + E[V_T]/(1+y_m)^T
  ```

  - `y` = 12%/yr (assumption); `a` is the annuity factor.
  - `E[GSU_m]` = archetype GSU/h × 730 h × utilisation (base 0.85).
- **Flat rent (the "no data" lessor):** one rent for everyone, priced on the **pool prior** (book-weighted mix of archetypes), with no reserve. This matches the shortlist's flat-rent definition. Drop the `1.5×max` worst case.
- **Outputs per archetype:**
  - B, r, expected reserve per month, effective monthly cost;
  - flat rent;
  - difference per month and over the term.

**Golden check.** In "Titan mode", the engine must reproduce the shortlist rents ($790 / $803 / $827 / flat $810) within $1. Titan mode means:

- cage → p_f directly, with λ = 0 and no reserve;
- the shortlist's assumptions: K = $30k, y = 12%, T = 36, healthy value at T = 0.30·K, salvage = 0.05·K.

Note that in the main model `s` is a fraction of `M_T`, so Titan mode needs s = 0.05/0.30.

### 4.3 Monte Carlo: what a loss is

Per lease *i*, path *p*, all values in USD:

1. **Market.** A regime-switching log rental index shared across the book. Calibrate it (assumption, documented) so that the 5th–95th percentile of `m_T` spans roughly **0.10–0.70** with median ≈ 0.40. That is calibration to the published dispersion of residual estimates, not to a price history, and we say so.
2. **Wear.** Each lease draws a persistent lease-level mean from its archetype distribution, plus monthly noise; `g_T` is the sum.
3. **Failure.** Bernoulli(`p_f(g_T)`).
4. **Value at the end of the term.** `V_T = M_T·C(g_T)` if the card survives, else `s·M_T`.
5. **Reserve balance.** `R_i = r_i · g_T` with data; 0 without.
6. **Residual shortfall.** `max(0, RV_i − V_T − R_i)`, where `RV_i` is the residual assumed when the lease was priced.
7. **Lessee default.** One-factor Gaussian copula:
   - `Z = √ρ·F + √(1−ρ)·ε`, with `F` = the standardised log index change over the term. A falling market lowers `Z`, so defaults cluster in bad markets;
   - default if `Φ(Z) < PD_T`;
   - base annual PD 2% for an unrated Indian neocloud and ρ = 0.3 (both assumptions);
   - default month τ ~ U(1, T).
   - Default loss = `max(0, PV_τ(remaining rent + reserves + RV_i) − (1 − c_repo)·V_τ)`, with `c_repo` = 10% (repossession and remarketing cost, assumption). A defaulted lease has no separate residual shortfall.
8. **Pool loss.** `L(p) = Σ_i loss_i(p)`. Do not net gains on one lease against losses on another (conservative; say so). Report it as a % of pool cost `N·K`.

**Outputs.**

- EL, VaR99, CVaR99, and the loss histogram.
- **Loss attribution.** Re-run with each source switched off (market fixed at its median / wear at archetype mean / no defaults) and report each source's stand-alone tail contribution. The chart "**where the tail comes from**" (market vs condition vs default) is the bridge to the story:
  - futures will take the market slice;
  - Chirayu takes the condition slice;
  - credit enhancement covers the rest.

**Performance.** 500 leases × 20,000 paths in < 15 s on a laptop, vectorised over paths. EL must agree within ±2% between 20k and 100k paths.

### 4.4 Value of data, as a lender sees it

Two worlds, same 500 H100-class leases of $30k each, 36 months:

| | World 0: no condition data | World 1: Chirayu |
| --- | --- | --- |
| Rent | Flat, pool prior, no reserve | Base rent + GSU reserve per archetype |
| Book mix | Lender can't see condition, so underwrites a **mixture**: representative mix with weight `1−w`, adverse (hot-heavy, 5/25/70 as in the shortlist) with weight `w`, base `w = 0.5` | Any mix; pricing follows condition |
| Reserve account | None | Accumulated reserves offset wear-driven shortfall |
| Cheating | n/a | Detected, or billed at worst case (§4.5); no extra loss |

**Tranching.**

- Credit enhancement at a senior target exceedance probability π: `CE = Q_(1−π)(L)/(N·K)`.
- Senior advance rate = `1 − CE`.
- Base π = 0.5%, band {0.25%, 0.5%, 1%, 2%}. These are illustrative and labelled as such.

**Saving.**

```
ΔAdv = CE_0 − CE_1
Saving (bp of pool per year) = ΔAdv × (s_sub − s_senior)
```

- `s_senior` = 225 bp: investment-grade GPU-backed debt, SOFR+225 (Wing VC).
- `s_sub` base = 550 bp (DDTL 5.5), band {450, 550, 850}. The 850 is the midpoint of the SOFR+800–900 quotes for small neoclouds without investment-grade contracts.

**Report all of these:**

1. Lessor view: EL and VaR99 as % of residual exposure, world 0 vs world 1 (must reproduce the spirit of the shortlist's 4.3% / 7.6% / 3.3%).
2. Lender view: CE and advance rate in each world, ΔAdv in percentage points.
3. Saving in bp/yr of pool, in $/GPU/yr, and for a hypothetical $1 bn GIFT programme (≈ 33,000 GPUs).
4. Chirayu's fee for comparison: $4/GPU-month = **16 bp/yr** of a $30k asset.
5. A sensitivity grid over π × `s_sub` × `w`, shown as a small table, not a heatmap.

**If the number comes out small, show it anyway** and lead with the lessor EL and the lessee saving. An honest small number beats an inflated one in front of bankers. Never tune parameters to enlarge it. Record every run.

### 4.5 Tamper detection and the contract rules

**Detector 1 (divergence), corrected:**

1. Resample both channels to 1-min means.
2. Calibrate on the node's first 24 h with a Huber regression:
   `P_psu = α + β·ΣP_gpu + γ·ΣP_cpu` (`sklearn.linear_model.HuberRegressor`).
3. σ = 1.4826 × MAD of the residuals.
4. Run a two-sided CUSUM on `z = resid/σ`, with allowance k = 0.5.
5. **After an alarm, reset both sums to 0.** Count an alarm *episode* as one false alarm. Merge episodes less than 30 min apart.
6. Pick the threshold `h` on **tuning nodes only** (≥ 60 nodes) for a clean false-alarm rate ≤ 10 per 1,000 node-days.
7. Report everything on **disjoint held-out nodes** (≥ 200).

**Attack protocol.**

- Each held-out node gets every attack in `ATTACK_GRID`.
- Start at a random time ≥ 2 h after calibration ends; duration 6 h.
- Seeds fixed per node.

**Metrics per attack and severity:**

- detection within 10 min, 1 h and the 6 h window;
- median delay in minutes;
- **load stratum**: mean GPU power during the attack as a fraction of 6 × 300 W, bucketed <25% / 25–60% / >60%;
- clean false alarms per 1,000 node-days;
- ROC over `h` (TPR for `underreport_load` k = 0.8 within 1 h vs false-alarm rate).

**Money metric (B2).**

- For each attack event: GSU hidden before the first alarm = `GSU(true) − GSU(reported)` over [start, alarm]. Use the H100 relative-stress mapping of §4.6 so it reads in H100 GSU.
- Multiply by the base-case reserve rate `r` → **$ evaded per event**.
- Report the median and p95, and as a % of the monthly reserve bill.

**Contract rules** (implement in `wear/billing.py`, show on the Trust screen):

| Attack | What happens | Why cheating doesn't pay |
| --- | --- | --- |
| Under-report power | Witness divergence → alarm → month billed at the archetype's p95 GSU rate + audit | Evaded $ before alarm < penalty |
| Under-report temperature | **Billing temperature floor:** `T_bill = max(T_reported, T̂(P_witness) − 2σ_T)`, using the thermal model | Can't report cooler than the power you drew implies |
| Consistent fake (power and temperature) | The witness still sees the real power | **The only way to beat the witness is to actually run the GPU cooler: the behaviour the reserve is meant to buy** |
| Drop data | Gap billed at p95 GSU rate | Deleting logs costs more than it hides |
| Replay | Ledger nonce mismatch → chain break | Detected by construction |
| Swap card | Identity chain break (attestation binding at pilot) | Detected; the lease covenant treats it as default |

Save the bold sentence in the "consistent fake" row for the pitch.

### 4.6 Archetypes and the V100 → H100 bridge

- Featurise each job (Supercloud, or Summit allocations as fallback):
  - mean and p95 temperature;
  - mean, p95 and std of power as a fraction of TDP (V100 TDP = 300 W);
  - rainflow cycle count per hour with ΔT ≥ 5 °C;
  - share of time above 80% TDP.
- Cluster with a GMM (k = 3–4, chosen by BIC) on standardised features. Name the clusters by what they are, e.g. "steady training", "bursty experimentation", "light / inference-like". Use the labels in `labelled_jobids.csv` where they help.
- **Relative stress index** per job = job GSU/h ÷ median GSU/h over all jobs (computed on its own V100 trace).
- **H100 lessee GSU/h** = 1.0 GSU/h × relative index. Label this mapping **assumption**: relative behaviour transfers, absolute temperatures do not.
- **Output:** `artifacts/archetypes.json` with, per archetype: n jobs, empirical distribution (quantiles + histogram) of H100-equivalent GSU/h, feature means, and source.

---

## 5. Workstreams and tasks

Conventions:

- Python ≥ 3.11.
- Every script runnable as `python -m <module>`.
- Every artifact JSON has a `meta` block: `run_id`, `git_sha`, `created_at`, `config_hash`, `seed`, `inputs` (dataset files or source IDs).
- Tests in `tests/`, run by CI.

### Workstream A: real data

**A1. Summit reduced extract.** *(P0 · budget ~4 h of download · start first, in the background)*

Files: `data/fetch_summit.py` (rewrite), `data/check_summit.py` (new), `data/README.md`.

1. Use `huggingface_hub.HfApi().list_repo_tree("MachaParfait/ClusterWise", repo_type="dataset", recursive=True)` to list files and sizes.
   - Top-level folders are `202001 202008 202102 202108 202201`; read `README.md` and `features.txt` there first.
   - Prefer **202008** or **202102**. The old plan notes missing Summit temperatures in spring/early summer 2020, so avoid that period.
2. Download the fewest files that cover **≥ 72 contiguous hours** for all nodes.
   - Use `pip install hf_transfer` with `HF_HUB_ENABLE_HF_TRANSFER=1`, or DuckDB over `hf://datasets/MachaParfait/ClusterWise/<month>/*.parquet` with column projection.
   - Keep only the reduced output. If local bandwidth is too slow, write the script so the team can run it on a Kaggle or Colab CPU session and copy `data/reduced/summit/` back.
3. Columns to keep, by their exact ClusterWise names:
   - `timestamp, hostname, node_state`
   - `p0_gpu0_power p0_gpu1_power p0_gpu2_power p1_gpu0_power p1_gpu1_power p1_gpu2_power`
   - `p0_power p1_power`
   - `gpu0_core_temp … gpu5_core_temp`, `gpu0_mem_temp … gpu5_mem_temp`
   - `ps0_input_power ps1_input_power, label, xid, allocation_id`
4. Standardise:
   - `p0_gpuK_power → gpuK_power` and `p1_gpuK_power → gpu{K+3}_power`;
   - `p0_power → cpu0_power`, `p1_power → cpu1_power`;
   - temperatures keep their names.

   Assert that the socket → GPU-index mapping matches the dataset README. If the README says otherwise, follow the README and note it.
5. Select **≥ 360 nodes**, stratified by cabinet column (hostname letter a–h) and row. Each needs ≥ 72 h with ≥ 90% non-null GPU power and PSU power.
   - Write `data/reduced/summit/<hostname>.parquet`.
   - Write `data/reduced/summit/split.json`: 60 tuning nodes + ≥ 300 held-out nodes, by seeded random split.
6. `data/check_summit.py` prints: nodes, median hours per node, sampling cadence, null rates per column, % rows with `node_state` not normal, and the date range.
7. Update `data/README.md`: files used, row counts, cadence, licence (**CC BY 4.0**), citation (Shin et al. SC21; ClusterWise DOI 10.57967/hf/9384).

**Accept when** `python -m data.check_summit` shows ≥ 360 nodes, ≥ 72 h median, and the split file exists. Add `data/reduced/` to `.gitignore`. Commit only a 2-node sample for tests.

**Fallbacks, in order:**

1. 24 h per node (12 h calibration, 12 h evaluation) across ≥ 360 nodes.
2. Fewer nodes, but never fewer than 200 held-out. If we land below 200, the slide says the real number and the README explains why.

**A2. MIT Supercloud labelled GPU jobs.** *(P0 · budget ~4 h · in the background, in parallel with A1)*

Files: `data/fetch_supercloud.py` (rewrite).

1. `pip install awscli` (or `boto3` with `botocore.UNSIGNED`). Fetch with `--no-sign-request`:
   - `s3://mit-supercloud-dataset/datacenter-challenge/202201/README.md`
   - `.../labelled_jobids.csv`
   - `.../labelled_job_stats.csv`
   - `.../tres-mapping.txt`
2. Read the README to find how GPU time series are laid out under `gpu/`. Do not guess. The full dataset is about 2 TB, so download only GPU series for labelled job IDs.
   - Cap at ~400 jobs, stratified by label, total ≤ 15 GB.
3. Resample to 1 s: mean for power and utilisation, max for temperatures. Write `data/reduced/supercloud/<jobid>.parquet` and `index.csv` (job id, label, duration, GPU count, file).

**Accept when** ≥ 300 jobs, ≥ 3 labels, each with temperature and power columns.

**Fallback** (if one retry strategy fails): build archetypes from Summit jobs (`allocation_id` segments within the A1 extract, per GPU). Disclose it on the slide and in the README: "Supercloud fetch failed for reason X; archetypes from Summit jobs instead."

### Workstream B: trust layer

**B1. Fix and finish the detectors and the evaluation harness.** *(P0 · 6 h)*

Files: `ledger/divergence.py`, `eval/tamper_eval.py`, `attacks/inject.py`, tests.

- Implement §4.5 exactly: Huber fit, MAD σ, 1-min resampling, CUSUM with reset, episode counting with a 30-min merge, threshold tuning on tuning nodes only.
- Attack start: random per node and attack (seeded); duration 6 h.
- Consistent return type. Parallelise over nodes with `joblib` (2–8 workers).
- New tests:
  - CUSUM reset;
  - episode counting;
  - a k = 0.6 power spoof on the synthetic fixture is detected;
  - the clean fixture has 0 alarms at the tuned h.

**Accept when** `python -m eval.tamper_eval --split data/reduced/summit/split.json --out artifacts/tamper/` writes `summary.json`, `roc.json`, `per_event.parquet` and figures (`detection_by_attack.png`, `roc.png`, `delay_hist.png`), with ≥ 200 held-out nodes.

**B2. Money metric.** *(P0 · 2 h, needs C4's reserve rate)*

Implement §4.5's $-evaded calculation. Write `artifacts/tamper/economics.json` with median and p95 evaded $ per event by attack and severity, and the % of the monthly reserve bill.

**B3. Contract rules and billing.** *(P0 · 3 h)*

Files: `wear/billing.py`, tests.

- Implement the four rules of §4.5.
- Show that every row of the table holds on the evaluation data. For each attack, compare the cheater's expected gain with its expected penalty, and write the result to `artifacts/tamper/rules.json`.

**B4. Live replay for the demo.** *(P0 · 5 h)*

Files: `api/replay.py`, `demo/pick_replay_window.py`.

1. `pick_replay_window.py` scans held-out nodes for a window with GPU load > 60% of TDP for ≥ 45 min and a tight residual σ. Save `demo/replay_window.json` (node, start time, fit params).
2. SSE endpoint `GET /api/replay/stream?speed=60` streams one row per tick:
   - time;
   - Σ reported GPU power;
   - witness PSU power;
   - predicted PSU;
   - z;
   - CUSUM statistic;
   - alarm flag;
   - GSU accrued (reported vs true).
3. `POST /api/replay/inject {kind, severity}` applies an attack from the next tick; `POST /api/replay/reset` clears it.
4. On alarm, the endpoint also flags lease `L0142` (mapped to this device in `book.json`). The Book screen shows its mark switching to worst-case.

**Accept when**, at 60× speed, a k = 0.8 under-report raises the alarm within 5–20 s of real time, 10 out of 10 times, and there are no alarms in 10 minutes of honest replay.

**B5. Physical witness prop.** *(P1 · only if the `TAPO_*` variables are set, §6)*

Files: `prop/meter_local.py`, `prop/witness_tapo.py`, `prop/run_prop.py`, `prop/README.md`.

- **Hardware:** a TP-Link Tapo **P110** (or P115) energy-monitoring smart plug, about ₹1–1.5k from Amazon India; any extension cord; a phone hotspot as the network.
- **Witness:** `pip install tapo`. Poll `get_current_power()` every 1 s (credentials in env vars `TAPO_USERNAME`, `TAPO_PASSWORD`, `TAPO_IP`). Sign each reading with the witness's own ed25519 key using the existing `agent/chain.py` primitives.
- **Meter agent on the "lessee" laptop.** Reported power source, in priority order:
  1. NVML (`pynvml`), if the laptop has an NVIDIA GPU;
  2. Linux RAPL (`/sys/class/powercap/intel-rapl:0/energy_uj`);
  3. otherwise a utilisation-based estimate, labelled as such on screen.

  Load is generated by a PyTorch matmul loop on the GPU, or `stress-ng --cpu 0`.
- **Ledger:** reuse the divergence detector. Calibrate online for 120 s at the start, with idle and load phases, then fix the fit. Hotkey `s` toggles the spoof (reported × 0.5).
- **Battery:** charge to 100% first, or use the laptop's charge limit, so charging current doesn't pollute the wall reading. Turn off adaptive brightness.

**Accept when:**

- 3 consecutive runs, each of 10 min honest + spoof: alarm within 15 s of the spoof, zero false alarms.
- It works on the phone hotspot.
- A backup video exists.

If it fails its acceptance test after one fix attempt, skip it and leave it out of every document.

**B6. Thermal-consistency results.** *(P1 · 3 h)*

Evaluate `underreport_heat` (3 / 5 / 10 °C) with `ledger/thermal.py` and the billing temperature floor. Report honestly: small offsets may go undetected, but under the floor rule they can't reduce the bill below the power-implied temperature. Write `artifacts/tamper/thermal.json`.

### Workstream C: finance engine

**C1. Units and config.** *(P0 · 1 h)*

- USD everywhere.
- Default book: **H100-class only**, $30,000 per GPU (source: USD.AI, in the original idea doc), 500 leases, 3 lessees, 24/36-month terms.
- B200 stays a config option, off by default.
- Move every number into `configs/*.yaml`, each with `value`, `range`, `source` or `assumption: true`.

**C2. Titan Weibull AFT calibration.** *(P0 · 3 h)*

File: `analysis/titan_aft.py`.

- `lifelines.WeibullAFTFitter` on `years`, `dead` with covariates cage (dummies), node and batch.
- Output `artifacts/calibration/titan_aft.json`:
  - κ with CI;
  - time-acceleration factor per cage with CI;
  - implied Ea table for ΔT ∈ {5, 10, 15} °C (§4.1).
- Keep `analysis/titan_condition_pricing.py` unchanged. Its `results.json` is the golden reference for the shortlist numbers.

**C3. Archetypes.** *(P0 · 4 h · needs A2, or the A1 fallback)*

File: `wear/archetypes.py`. Implement §4.6 and write `artifacts/archetypes.json`. Update `configs/lessees.yaml` so each lessee points to an archetype ID from the artifact, not to hand-typed means.

**Accept when:**

- ≥ 3 archetypes;
- the steady-training vs bursty ranking of GSU/h is stable across ≥ 95% of 2,000 parameter draws from the `wear_params.yaml` ranges (move this into `wear/sensitivity.py`);
- the stability number is written to the artifact.

**C4. Pricing rewrite.** *(P0 · 4 h)*

Files: `risk/hazard.py` (new: Weibull in GSU), `risk/residual.py`, `risk/pricing.py`, tests. Implement §4.1–4.2.

**Tests:**

- PV round-trip returns K to 1e-6;
- r > 0;
- effective cost ordered cool < flat < hot;
- the Titan-mode golden test matches $790 / $803 / $827 / $810 within $1.

**Output:** `artifacts/pricer.json`, holding the defaults plus a precomputed grid over archetype × term × `m̄` × power-cap level, so the dashboard never waits.

**C5. Monte Carlo rewrite.** *(P0 · 6 h)*

File: `risk/montecarlo.py` (rewrite per §4.3), tests.

- Market calibration script `risk/calibrate_market.py` hits the `m_T` dispersion target, and its result is printed into the artifact.
- **Outputs:** `artifacts/book.json` (per-lease marks, LTV, EL contribution, alerts; book KPIs) and `artifacts/loss_attribution.json`.

**Tests:**

- convergence (20k vs 100k within 2%);
- zero-volatility market + no failures + no defaults gives zero loss;
- turning reserves on never increases loss.

**C6. Value of data.** *(P0 · 4 h)*

File: `risk/value_of_data.py`. Implement §4.4 and write `artifacts/structuring.json`:

- both loss histograms;
- EL, VaR99, CVaR99, CE and advance rate in each world;
- ΔAdv;
- saving in bp, $/GPU/yr and per $1 bn programme;
- the fee in bp;
- the sensitivity grid;
- the spreads with their sources;
- the insurance premium with and without data (existing `risk/insurance.py`, one number each).

**C7. Market snapshot and hedge panel.** *(P1 · 2 h)*

- `data/market/snapshot_2026-12.csv`: a **manual** snapshot of public on-demand H100 list prices from Indian GPU clouds (e.g. E2E Networks, Yotta Shakti Cloud, plus any other Indian provider that publishes a price). Record the provider, URL, date accessed, INR/hr and the RBI reference rate used.
- Add global providers' public prices for context.
- US reference: Silicon Data H100 neo-cloud index $3.19 on 8 Dec 2026 (Appendix A).
- Output `artifacts/market.json`: India median, the US index, basis in % (a snapshot, not a time series).
- **Hedge:** show the method (`h* = ρσ_V/σ_F`) and "ready for listing; awaiting CFTC approval". Do **not** fabricate a hedge ratio from too few points.

**C8. Lessee power-cap lever.** *(P1 · 3 h)*

- Thermal model `T = T_in + R·P`, with R fitted from the A1 Summit data (median over nodes) and labelled as such.
- Power cap at 60–100% TDP → GSU/h and reserve per month.
- Throughput penalty from Zhao et al. (arXiv 2402.18593) where the paper gives a usable number, otherwise a labelled assumption.
- Output a grid into `pricer.json`. The screen shows: "cap at 80% → reserve −$X/month, throughput −Y%".

### Workstream D: pipeline (shared)

**D1. `make finale`.** *(P0 · 2 h)*

- A `Makefile` that runs, in order:
  1. data checks;
  2. `titan_aft`;
  3. `archetypes`;
  4. `pricer`;
  5. `calibrate_market`;
  6. `montecarlo`;
  7. `value_of_data`;
  8. tamper eval (reuse cached results unless `FORCE=1`);
  9. `params`;
  10. figures.
- Writes `artifacts/meta.json`; each artifact carries its own `meta`.
- Target < 10 min excluding the tamper eval.
- Also add `make demo` (build web if needed, start API on :8000, open the browser) and `make test`.

**D2. Parameter table.** *(P0 · 1 h)*

`tools/params_table.py` reads all `configs/*.yaml` and writes `docs/finale/parameters.md`: every parameter, its value, range, and source or **assumption**. This is shortlist commitment #4. It goes in the appendix slide and is linked from the README.

**D3. Claims ledger.** *(P0 · 1 h · the last step before tagging)*

`docs/finale/claims.md`: every number that appears on a slide or in the script, with the artifact path and JSON key it comes from, or its Appendix A source. Before tagging, the agent re-runs `make finale` and diffs this file against the artifacts.

### Workstream E: dashboard (shared, agent-built)

**Stack (decided):**

- React + Vite + TypeScript + Tailwind + Recharts in `web/`.
- FastAPI in `api/` serves the built `web/dist`, the artifacts (`GET /api/artifacts/{name}`), the pricer (`POST /api/price`, falling back to the precomputed grid), replay (B4) and the prop stream (B5).
- **Runs with Wi-Fi off.** No CDN fonts: bundle a local font.

**Design rules:**

- Projector at 1920×1080; KPI numbers ≥ 32 px; nothing smaller than 16 px.
- Colours match the shortlist figures: cool `#2b6cb0`, hot `#c53030`, flat/neutral grey.
- **Keyboard:** `1`–`4` switch screens, `i` injects the spoof, `r` resets, `f` toggles full screen.
- Every number has a hover tooltip showing its source (artifact key or citation).
- A small footer on every screen: "Synthetic book · real traces · run_id …".

**E1. Scaffold** *(P0 · 3 h)*: app shell, routing, artifact loader, design tokens, keyboard handler.

**E2. Screen 1, "Book"** *(P0 · 4 h)*

- KPI tiles: leases, pool cost, EL, VaR99, CVaR99, weighted LTV.
- Lease table, sortable: lessee, archetype, GSU/h, mark, LTV, alerts.
- "Where the tail comes from" bar (market / condition / default) from `loss_attribution.json`.
- A **market panel** with the CME/ICE status line and the India basis snapshot if C7 is done.

**E3. Screen 2, "Price a lease"** *(P0 · 4 h)*

- Pick two lessees (archetypes) side by side. Show each one's GSU/h distribution, rent split into base + reserve, and the flat rent as a dashed line.
- Headline: "Cool lessee saves $X over 36 months; hot lessee pays $Y more; lessor still earns 12%."
- Power-cap slider if C8 is done.

**E4. Screen 3, "What the data is worth"** *(P0 · 4 h)*

- Two loss distributions overlaid (world 0 grey, world 1 blue) with VaR markers.
- Two tranche stacks side by side (senior / mezz / equity), with ΔAdv highlighted.
- Big number: **saving in bp/yr and $/GPU/yr**, next to the fee (16 bp).
- Sensitivity table underneath.
- Spreads labelled with their source.

**E5. Screen 4, "Why you can believe it"** *(P0 · 5 h)*. Three tabs:

1. **Live replay:** two lines (reported vs witness), residual z, CUSUM against threshold, an alarm banner, and GSU hidden vs billed. `i` injects.
2. **Fleet results:** the detection table by attack (plain language), the ROC, delay histogram and false alarms per 1,000 node-days; the "$ evaded before alarm" chart; the contract-rules table with ✓ marks from `rules.json`.
3. **On stage** (only if B5 passed its acceptance test): live plug vs agent.

**E6. Identified-equipment register export** *(P1 · 1 h)*

A button on Book exports a CSV, our proposed format: lease ID, lessor, lessee, device ID (hash of serial), SKU, site, witness ID, lease dates, GSU to date, last verified timestamp, open alerts. Label it "proposed format". IFSCA prescribes none that we know of.

**Accept E when** a clean clone followed by `make finale && make demo` runs all four screens offline on the demo laptop, and the demo script (§8) runs end to end. Automate this as a Playwright smoke test (`web/e2e/demo.spec.ts`): visit all four screens, press `i` on the Trust screen and assert the alarm banner appears. It must pass twice in a row.

### Workstream F: story assets (the agent drafts; the team owns the final words)

**F1. Figures** *(P0)*: export PNG at 300 dpi to `docs/finale/fig/`:

- Titan KM curve (exists);
- rent by archetype vs flat;
- loss distributions with and without data;
- tail attribution;
- detection by attack;
- ROC;
- $ evaded;
- architecture diagram.

**F2. Deck content** *(P0)*: write `docs/finale/deck.md`, slide by slide per §9 (13 slides plus an appendix), with the final numbers from `claims.md` and the figure file for each slide. Save a 1920×1080 screenshot of each dashboard screen to `docs/finale/fig/` for backup slides. The team builds the slides from this file.

**F3. Backup recordings** *(P0)*: Playwright (`recordVideo`) captures each demo moment at 1920×1080 (≤ 90 s each) plus one end-to-end run, into `docs/finale/videos/`. They are silent fallbacks the presenter can talk over if the live demo hangs.

**F4. One-page leave-behind** *(P0)*: A4 PDF, 15 printed copies. Contents:

- the one-liner;
- the 3 headline numbers (Titan 13.8×; detection result; saving in bp);
- a "how it works" mini diagram;
- what we ask for;
- a QR code to the repo;
- names, emails and phone numbers.

**F5. README** *(P0)*

- A "Results" section at the top: headline numbers with artifact links, plus "Reproduce: `make finale`".
- The "What is real / published / synthetic / assumed" section, kept up to date.
- Remove stale claims (scraper, 14 days of data).

---

## 6. Prerequisites (the team sets these up before starting the agent)

The agent checks each one in Phase 0 and stops with a clear message if a required item is missing.

| # | Prerequisite | Required? | How the agent checks |
| --- | --- | --- | --- |
| 1 | A machine with 4+ CPU cores, 16 GB RAM and ≥ 50 GB free disk, on mains power with sleep disabled (downloads and the evaluation run for hours) | Yes | `nproc`, memory and `df -h .` |
| 2 | Network access to `huggingface.co` (and its file CDN), `mit-supercloud-dataset.s3.amazonaws.com`, `github.com`, `pypi.org` and `registry.npmjs.org`. In a cloud or sandboxed agent environment, add these to the allowed domains. | Yes | `curl -sI` to each host |
| 3 | Python 3.11 or 3.12, Node.js 20+ with npm, git and make | Yes | version commands |
| 4 | Repo cloned, a new branch `finale` checked out, this file saved as `docs/finale/PLAN.md` | Yes | `git branch --show-current`; file exists |
| 5 | A free Hugging Face account token, set with `huggingface-cli login` (or `hf auth login`) or as `HF_TOKEN` in `.env`. Needed if the dataset is gated, and for higher download rate limits. | Yes | `huggingface_hub.whoami()` |
| 6 | A `.env` file in the repo root, listed in `.gitignore`, holding `HF_TOKEN` and any optional values below | Yes | file exists; `.gitignore` contains `.env` |
| 7 | Agent permissions to run shell commands, install packages, run long background jobs and commit to `finale` (pushing is optional) | Yes | — |
| 8 | **Stage prop (B5):** a TP-Link Tapo P110 or P115 energy-monitoring plug, set up in the Tapo app on the network the demo laptop will use on stage (a phone hotspot), with `TAPO_USERNAME`, `TAPO_PASSWORD` and `TAPO_IP` in `.env` | Optional | variables present; the plug answers `get_current_power()` |
| 9 | **Real-GPU trace:** a shell on any machine with an NVIDIA GPU, as `GPU_HOST` in `.env`. NVML read access needs no root. | Optional | `ssh $GPU_HOST nvidia-smi` |

**No GPU is needed for anything in this plan.** All telemetry is public data replayed on a CPU, and every model (Monte Carlo, survival fits, the tamper evaluation, the dashboard) runs on a laptop. Item 9 only adds an optional line for Q&A ("our meter has also run on a real GPU"). The stage prop works without a GPU: the laptop's CPU stands in for the GPU server.

**AWS needs no account.** The MIT Supercloud bucket is read with `--no-sign-request`.

---

## 7. Execution order (one shot)

Phases follow dependencies, not dates. Start the downloads first and keep working while they run.

| Phase | Tasks | Runs while |
| --- | --- | --- |
| **0. Preflight** | Check every row of §6. Create `docs/finale/STATUS.md` and `docs/finale/DECISIONS.md`. Run `pytest -q` (21 tests should pass). Add a `Makefile` skeleton. | — |
| **1. Start data** | A1 (Summit) and A2 (Supercloud) as background jobs | Phase 2 continues meanwhile |
| **2. Fixes that need no real data** | C1 units/config → C2 Titan AFT → C4 pricing with the golden test → B1 detector fixes, tested on the synthetic fixture → B3 billing rules logic → C5 Monte Carlo rewrite on placeholder archetypes → E1 dashboard scaffold | Downloads |
| **3. Real-data results** | B1 full evaluation on held-out nodes (background); C3 archetypes (A2, or the Summit fallback); then B2 (needs C4's reserve rate), C5 rerun with real archetypes, C6 value of data, D2 parameter table | Tamper evaluation |
| **4. Pipeline and demo** | D1 `make finale` and `make demo`; B4 live replay; E2–E5 dashboard screens; the Playwright smoke test (E acceptance) | — |
| **5. P1 extras** | Only once every P0 acceptance test passes, in this order: B6, C7, C8, E6, B5 (only if the `TAPO_*` variables are set), the NVML trace (only if `GPU_HOST` is set) | — |
| **6. Story assets, then verify** | F1 figures, F2 deck content, F3 recordings, F4 one-pager, F5 README, D3 claims ledger, `docs/finale/demo_script.md` and `docs/finale/qa.md` with real numbers filled in; then the final verification in §12 and the tag `finale-v1` | — |

**Fallback triggers** (these replace calendar deadlines):

- **A1:** if the measured throughput projects more than ~4 h for 360 nodes × 72 h, or the download fails twice, take the A1 fallbacks in order.
- **A2:** if the bucket README can't be mapped to labelled jobs, or fewer than 300 jobs arrive after one retry strategy, use the Summit-jobs fallback.
- **B5:** if it fails its acceptance test after one fix attempt, skip it and leave it out of every document.
- **Any task** that overruns its budget by 50%: take its fallback, log it in `DECISIONS.md`, move on.

---

## 8. Demo and pitch script

The challenge page does not state the pitch length, so write for **10 min + 5 min Q&A** and keep two shorter cuts:

- **7 minutes:** merge slide 3 into slide 4, drop slide 7 (the demo shows the architecture), shorten slide 11 to one sentence. **Never cut slide 12**: GIFT relevance is a scoring criterion.
- **3 minutes:** hook, Titan, the Trust demo moment, ask.

X, Y, Z, W, N, A, F and E in the script are placeholders. In Phase 6 the agent writes `docs/finale/demo_script.md` with them filled from `docs/finale/claims.md`, never from memory. It writes `docs/finale/qa.md` from §10 the same way.

**Roles.** Presenter P (the stronger storyteller) holds the clicker and tells the story. Driver D runs the laptop and answers technical questions. Both must be able to do the whole pitch alone.

| Time | Who | On screen | Words (approximate; rehearse until natural) |
| --- | --- | --- | --- |
| 0:00–0:40 | P | Title | "This October, IFSCA made GPUs leasable at GIFT City: the same toolkit that built GIFT's aircraft-leasing cluster, now for the hardware behind AI. IFSCA's consultation paper cites an estimate of 650,000 GPUs and 23 billion dollars over five years. Every one of those leases hides one bet: what is this GPU worth when it comes back? Today nobody can answer that for a specific card. We built the tool that does." |
| 0:40–1:40 | P | Slides 3–4 | Lenders' residual estimates run from 10% to 60%. Even the best curve missed by 20–50% in five months. GPU debt is priced on the customer, not the chip, so Indian AI clouds pay sub-investment-grade spreads. IFSCA's paper says obsolescence drives value *for the class*: "We agree. That's the market leg: an index sets it, and futures will hedge it. But a lessor remarkets *this* card, and nobody prices how hard *this* card was run." |
| 1:40–2:30 | P | Slide 5 (Titan KM curve) | "30,000 identical GPUs, one machine. Cards where the air was hottest carried 13.8 times the failure risk, same batch, same slot. Within a 36-month lease term, 22% of hot cards were dead, versus 1% of cool ones. Same chip, same price, same flat rent. The careful lessee subsidises the careless one, and leaves." |
| 2:30–3:00 | P | Slide 6 | "Aircraft lessors solved this decades ago: maintenance reserves per flight hour, against a logbook everyone trusts. Chirayu is that logbook for GPUs." Name the GSU and the witness in one sentence each. |
| 3:00–3:45 | D | **Screen 1: Book** (key `1`) | "A lessor's book: 500 leases, three Indian AI-cloud lessees whose behaviour comes from real job traces. Marks, LTV, expected and tail loss. And this bar shows where the tail comes from: market, condition, default." |
| 3:45–4:45 | D | **Screen 2: Price** (key `2`) | Pick steady vs bursty. "Same GPU, same hours. The steady lessee pays $X less over the term, the bursty one $Y more, and the lessor earns its 12% either way. The flat rent in grey is what everyone pays today." |
| 4:45–5:45 | P/D | **Screen 3: Value** (key `3`) | "Now the lender. Without condition data, it must assume the bad mix. With it, the tail thins and the senior tranche grows by Z points. At 2026 GPU-loan spreads that is W bp a year, against our fee of 16." |
| 5:45–7:15 | D | **Screen 4: Trust** (key `4`) | Replay a real Summit node. "Blue is what the lessee's server reports. Orange is the power supply, which the lessee doesn't control." Press `i` and say "Now the lessee under-reports by 20%." When the alarm fires: "Caught in N minutes of machine time, and the mark on Book has switched to worst case." Switch to the Fleet tab: "Across 2xx real nodes: A% caught within an hour, F false alarms per thousand node-days. The most a cheater can hide before the alarm is $E per event. **The only way to beat the witness is to actually run the GPU cooler, which is exactly what the reserve is meant to buy.**" (Then the On-stage tab, if the prop is go.) |
| 7:15–8:15 | P | Slides 10–11 | Novelty map: monitoring (Aravolta, NVIDIA Fleet Intelligence), valuation and marks (AM Compute, Silicon Data residual curve, Barker), residual insurance. Nobody prices per-use wear during a lease against a meter the lessee can't edit. Business model: per GPU-month fee, under the saving. |
| 8:15–9:15 | P | Slide 12 | GIFT pathway: TechFin and Ancillary Services Regulations / IFSCA FinTech Sandbox; identified-asset evidence (Ind AS 116 test in IFSCA's paper); pilot design: 8–64 GPUs, the colo's metered PDU as witness; open GSU spec. |
| 9:15–10:00 | P | Slide 13 | "Aircraft lessors lend against an engine because its logbook is trusted. Chirayu gives every GPU leased out of GIFT a logbook a lender can trust. Our ask: one GIFT lessor or IFSC banking unit and one Indian GPU cloud for a pilot starting in January." Stop talking. |

**Demo safety**

- The demo laptop runs in airplane mode except during the prop moment, which uses the hotspot.
- The browser is pre-opened at full screen and all artifacts are preloaded.
- If anything hangs for more than 5 s, D says "let me show you the recording", plays the backup video for that moment, and moves on. Rehearse this switch at least twice.

---

## 9. Deck outline (13 slides + appendix)

1. **Chirayu: from GPU telemetry to lender trust.** Team, IITGN, the one-liner.
2. **The new asset at GIFT.** GN/2026/017; scope (GPUs, accelerators, dedicated connected equipment); IFSCA's estimate of 650–700k GPUs / USD 23 bn; a lease = rent + residual (one small equation).
3. **The unknown that sets the price.** 10–60% residual dispersion; forward curve vs outcome (H100 $2.57 implied vs $3.08; B200 $4.78 vs $7.21); "priced on the customer, not the chip" (SOFR+225 vs 800–900).
4. **Two kinds of residual risk.** Market leg (index; futures pending CFTC) vs unit leg (condition: unpriced). A short quote of IFSCA's footnote 12 and our one-line answer.
5. **Identical GPUs, different lives.** Titan KM curve; 13.8× [12.6, 15.0]; 1.3% vs 22.5% dead by month 36; rent $790 vs $827 vs flat $810.
6. **The aircraft answer.** Maintenance reserves per flight hour → wear reserves per GSU; GSU = accelerated-life clock (one line); the witness (one line).
7. **How it works.** Architecture: meter → witness → ledger → GSU → risk desk → lessor / lender / insurer.
8. **[LIVE] Book and pricing.** Backup screenshot under the slide.
9. **[LIVE] Value of data and trust.** Backup screenshot.
10. **Can a lessee cheat the meter?** Fleet result table; $ evaded; contract rules; the "only way to beat it is to run cooler" line.
11. **What's new, and who pays.** Competitor map (2×2: *during the lease vs at sale/default* × *trusted vs self-reported data*; Chirayu alone in the top-right) and the revenue lines.
12. **Why GIFT, and the path to use.** TechFin/Sandbox route; identified-asset evidence; pilot design; roadmap (open GSU spec → GSU-referencing lease clauses → encumbrance registry keyed to hardware identity).
13. **The ask.**

**Appendix:** parameter table; methodology (§4 condensed); limitations (V100/K20X data → relative effects only; synthetic book; illustrative tranching targets); full sources; team.

---

## 10. Q&A bank

Drill these on Sunday. Answers are short on purpose: answer, evidence, stop.

**IFSCA / GIFT jurors**

1. *"Our paper says obsolescence, not wear, drives value."* For the average card, yes. We price that leg with the market curve, and futures will hedge it once the CFTC approves them. Lessors remarket individual cards, and Titan shows a 13.8× hazard spread on identical cards. That spread is what a flat rent mis-prices.
2. *"Is Chirayu itself regulated?"* We are a technology and analytics provider to lessors, not a lender. The likely route is the TechFin and Ancillary Services Regulations, 2025, or the 2026 FinTech Sandbox Framework for a pilot; we'd confirm with IFSCA.
3. *"What does a GIFT lessor gain?"* Rent that follows risk, a reserve account, monthly marks lenders accept, and evidence that the identified asset is the one leased (the Ind AS 116 test in your paper).
4. *"No GPU lease has happened at GIFT yet."* Right, which is why the tooling has to exist before the first deal, as it did for aircraft.

**Bankers / finance**

5. *"How do you define loss?"* Residual shortfall against the residual assumed at pricing, net of the reserve balance. For defaults, the PV of remaining rent plus residual, minus repossession value. No netting across leases. (§4.3)
6. *"Your tranching targets are made up."* They are illustrative and labelled. Here's the sensitivity table across 0.25–2%. The spreads come from 2026 GPU-backed deals.
7. *"Why would a lessee accept a meter?"* USD.AI already requires an on-site monitoring node in its GPU loans. Careful lessees pay less under Chirayu than under a flat rent: $X over the term.
8. *"Reserves make the lease look expensive."* The flat rent already prices the average risk. Reserves move cost from careful lessees to careless ones; the lessor's yield is unchanged.
9. *"Futures don't trade yet."* Correct. The hedge is optional; pricing condition doesn't depend on it.
10. *"Book is synthetic."* Yes, and we say so. Behaviour comes from real traces, failures from a real fleet. That's why our ask is a pilot.

**Technologists**

11. *"Titan failures were an unusual failure mode."* Yes, Titan had an unexpected GPU failure wave in 2015–17. ORNL found its hazard depended on heat dissipation and scheduling. That's the lessor's lesson: latent defects exist, and operating conditions decide which cards die within a lease term. We control for batch.
12. *"Your table shows 3.3 vs 6.5 failures per 100 GPU-years. That's 2×, not 13.8×."* Crude rates per GPU-year mix cards of different ages. Hot-cage slots were refilled with fresh replacement cards that hadn't aged yet, which dilutes the rate. The hazard ratio compares cards at the same age, batch and slot. The number a lessor cares about is the 36-month failure share: 22.5% vs 1.3%.
13. *"V100 and K20X are old."* We transfer relative effects and detection physics (power in = heat out) only. H100 baselines come from published H100 studies (Meta, NCSA Delta, Llama 3).
14. *"Can the lessee fake the power supply too?"* The witness is the lessor's or the colo's meter, not the lessee's. Faking it means tampering with a third party's sealed hardware. The only undetectable strategy is running cooler, which is what we want.
15. *"Is Summit's PSU reading really independent?"* It is a different sensor on a different path (power-supply input vs on-chip GPU power). PSU power also includes CPUs, memory and fans, and Summit's node power sums differ from facility meters by ~11% (SC21), so we fit an offset and gain rather than demand equality. At the pilot, the witness is physically separate hardware.
16. *"Temperature can be under-reported without touching power."* That's why billing uses a temperature floor implied by witnessed power. Small offsets can't lower the bill below physics.
17. *"Why not NVIDIA Fleet Intelligence?"* It runs on the operator's host, and NVIDIA sells the asset whose useful life is being argued about. A wear judge must be neutral.
18. *"Reliability constants are guesses."* Each has a range and a source or an assumption flag (parameter table). The archetype ranking is stable in ≥ 95% of draws; that ranking is all the reserve needs.
19. *"Privacy: does the meter see workloads?"* No. Power, temperatures, error counters and clocks only. No job content.

**Academics / mechanism design**

20. *"Is truthful reporting incentive-compatible?"* With the detection rates we measured and the worst-case billing rule, the expected gain from cheating is negative for every attack in our grid (`rules.json`). Formalising this is our principal–agent paper.

**Anyone**

21. *"What's next in January?"* A pilot with one lessor and one GPU cloud: 8–64 GPUs, the colo PDU as witness, NVML meter live, GSU billing shadow-run against the existing lease for 3 months.
22. *"Why you two?"* ML infrastructure and quant background; co-authors of a paper on strategic behaviour in shared GPU allocation; the code is public and reproducible today.

---

## 11. Risk register

| Risk | Likelihood | Impact | Mitigation / fallback |
| --- | --- | --- | --- |
| Summit download too slow | Medium | High | Kaggle/Colab with `hf_transfer`; fewer days per node; ≥ 200 held-out nodes is the floor |
| Supercloud layout unclear or too big | Medium | Medium | Read the bucket README first; cap at 400 jobs; Summit-jobs fallback after one failed retry strategy |
| Detection on idle GPUs looks weak | High | Medium | Stratify by load and say the economic truth: under-reporting at idle hides almost no wear; the $-evaded metric shows it |
| Value-of-data number is small | Medium | Medium | Lead with lessor EL and lessee saving; show the sensitivity; never tune it |
| Implied Ea from Titan is outside the textbook band | Medium | Low | Report it; widen the band; it supports "measure, don't assume" |
| Dashboard not ready | Medium | High | Four screens only; precomputed artifacts; backup videos; screenshots in the deck |
| Prop flaky on stage | Medium | Medium | Acceptance test on the hotspot; backup recording; it's P1 |
| Juror knows IFSCA footnote 12 | High | High | We raise it ourselves in slide 4 |
| Over-claiming | Medium | Very high | §2.4 discipline; `claims.md` check before tagging |
| Pitch over time | High | High | Three rehearsed cuts; a timer visible to P |
| Laptop or projector failure | Low | Very high | Second laptop with the repo, the built web and the videos; deck PDF on USB; adapters |

---

## 12. Agent operating rules and final verification

1. **Branching.** Work on `finale`. Small commits with clear messages; tests green on every commit. Tag `finale-v1` when the final verification below passes. After that, only bug fixes, each with a test.
2. **No fabrication.** If an input is missing, stop and write the gap into `docs/finale/DECISIONS.md`. Never fill it with a plausible number. Any parameter without a source is `assumption: true` with a range.
3. **Reproducibility.** Seed everything. Every artifact has `meta`. `make finale` from a clean clone must reproduce every artifact.
4. **Budgets.** If a task overruns its budget by 50%, take its fallback, log the decision, and move on. Data tasks get exactly one retry strategy each before the fallback.
5. **Licences and terms.** Cite the datasets (CC BY 4.0 for ClusterWise; MIT Supercloud terms; ORNL Titan). Respect robots.txt and site terms; the market snapshot is manual for exactly this reason.
6. **Tests.** Keep existing tests passing (update them where §4 changes the behaviour, and say why in the PR). Add the tests named in each task.
7. **Don't stop to ask.** This is a one-shot run. Stop only if a *required* prerequisite in §6 is missing. For any judgement call (including wording that touches §2.4), take the more conservative option, log it in `DECISIONS.md` and continue.
8. **Status file.** Append a status line to `docs/finale/STATUS.md` after each task (format in Appendix C). Keep it current; the team reads it to follow progress.

**Final verification** (all must pass before tagging `finale-v1`):

1. From a fresh clone of `finale`: `make finale` then `make demo` works with the network off (except the prop, which needs the hotspot).
2. `pytest -q` and `ruff check .` are clean.
3. Every acceptance test in §5 passes, or its fallback is recorded in `DECISIONS.md`.
4. `docs/finale/claims.md` matches the current artifacts with no differences.
5. The Playwright smoke test passes twice in a row.
6. No banned claim from §2.4 appears in the README, `deck.md`, `demo_script.md`, `qa.md` or the one-pager (search for them).

**Final report** to the team, in `docs/finale/STATUS.md` and as the closing message:

- the headline numbers, each with its artifact path;
- every fallback taken, and why;
- what was not done;
- exact commands to run the demo.

---

## Appendix A: Facts verified on 14 Dec 2026 (use these, with these sources)

**The challenge**

- Theme "From Technology to Trust: Shaping the Future of Finance".
- Criteria: novelty, technical merit, relevance to the financial sector, feasibility, impact, translational/commercial potential.
- Finale on 22 Dec at IIT Gandhinagar: about 10–12 teams, "presentation, demonstration and interaction".
- Jury from academia, technology, financial services, industry and the GIFT City ecosystem.
- Prizes ₹3L / ₹2L / ₹1L; possible Vibrant Gujarat showcase in January.
- Source: https://iieciitgn.com/gfc/
- This is the challenge's first edition, so there are no past winners. The closest precedents are IFSCA's I-Sprint hackathons, whose winners solved concrete IFSC-entity problems and received sandbox entry (e.g. a unified KYC solution and IFSC retail banking products in BankTech; tokenisation of physical assets in MarketTech).

**IFSCA**

- Notification IFSCA/GN/2026/017 dated 22 Oct 2026; IFSCA press release 6 Nov 2026.
  - Covers GPUs, AI accelerators, TPUs/NPUs and rack-scale AI systems.
  - Connected data-centre equipment qualifies only if dedicated to the GPUs.
  - Sources: https://www.ifsca.gov.in/home/NewSection ; https://www.barandbench.com/law-firms/view-point/gpu-financing-in-india-the-gpu-just-became-leasable-now-comes-the-credit-call
- Consultation paper, 18 Aug 2026 (https://www.caalley.com/exp_drafts/ifsca_draft_0818.pdf):
  - para 8: leasing moves obsolescence and residual-value risk to a lessor better placed to price, manage and remarket it;
  - footnote 12: obsolescence, rather than physical wear, is the principal determinant of value in this class;
  - para 7: 650,000–700,000 GPUs over five years, a USD 23 bn opportunity (Avendus);
  - para 9: leasing requires control of an *identified* asset; GPUaaS is a service arrangement (Ind AS 116);
  - the paper does not mention monitoring, telemetry or maintenance reserves.
- No GPU lease out of GIFT had been reported as of early November: https://transclew.com/tech/gift-city-ai-chip-leasing-data-centres/
- TechFin and Ancillary Services Regulations, 2025 (amended 5 May 2026): https://ifsca.gov.in/Pages/Contents/Techfin_and_Ancillary_Service_providers
- IFSCA FinTech Sandbox Framework, circular of 16 Mar 2026: https://taxguru.in/?p=1031863

**Markets**

- CME / Silicon Data H100 and B200 rental-index futures:
  - planned for 5 Oct 2026, postponed after the CFTC extended its review;
  - launch date TBD;
  - ICE / Ornn set no listing date.
  - Sources: https://pearlixa.com/insights/compute-futures-cftc-review ; https://polycopy.app/compute-futures ; https://www.totemasset.com/compute-futures
- Silicon Data H100 neo-cloud index: $3.19/GPU-hr on 8 Dec 2026. https://www.silicondata.com/products/silicon-index?gpu=b200
- Silicon Data forward curves (https://www.silicondata.com/blog/gpu-rents-outrun-forward-curve-h100-b200):
  - H100: June curve implied ≈ $2.57 for late Nov; index ended at $3.08;
  - B200: $4.78 implied vs $7.21;
  - H100 residual estimate $24,180 (+51% year on year).
- GPU-backed debt (Wing VC, Sep 2026, https://www.wing.vc/content/how-the-gpu-became-collateral):
  - CoreWeave DDTL 4.0 at SOFR+225 (A3), DDTL 5.0 at SOFR+450, DDTL 5.5 at SOFR+550;
  - small neoclouds without investment-grade contracts quoted SOFR+800–900;
  - the DDTL 5.5 agreement has zero hits for appraisal, residual value, LTV or borrowing base;
  - the market prices offtaker credit, not GPU residual.

**Data**

- ClusterWise (Summit-derived), https://huggingface.co/datasets/MachaParfait/ClusterWise:
  - 37 columns (names in task A1), 5.31 bn rows, 221 GB;
  - folders `202001 202008 202102 202108 202201`;
  - hostname format `<col a–h><row>n<node>`;
  - CC BY 4.0.
- MIT Supercloud: `s3://mit-supercloud-dataset/datacenter-challenge/202201/` holds `gpu/`, `cpu/`, `labelled_jobids.csv`, `slurm-log.csv` and `README.md`; about 2 TB in total. https://dcc.mit.edu/data
- Titan: the `dead` column = off-the-bus or double-bit-error failure; `out` = removed.
  - Titan's GPU failure wave ran from late 2015, peaked in 2016 and ended in early 2017 (https://www.osti.gov/servlets/purl/1648993).
  - ORNL found that hazards depend on heat dissipation and scheduling (https://www.ornl.gov/research-highlight/gpu-lifetimes-titan-supercomputer-survival-analysis-and-reliability).
- Tapo Python client (`pip install tapo`) supports `get_current_power` on P110/P115: https://docs.rs/crate/tapo/0.7.7

**Carried over from the team's own documents** (sources listed there)

- $30k per H100-class GPU (USD.AI).
- 10–60% lender residual range (Unicus).
- 15–25% buyback haircut at 20k hours (Maxicom).
- Llama 3 interruption counts.
- Meta RSC failure rates.
- NCSA Delta H100 vs A100 MTBE ratio.
- Summit SC21 findings.
- USD.AI's mandatory monitoring node (Aravolta).
- Macquarie-led GPU-backed securitisation in 2024.
- GIFT aircraft-leasing figures (KPMG).
- IndiaAI's 38,000 GPUs.

## Appendix B: Artifact contracts

| File | Producer | Key fields |
| --- | --- | --- |
| `artifacts/meta.json` | D1 | run_id, git_sha, created_at, config_hash, seeds |
| `artifacts/archetypes.json` | C3 | archetypes[{id, name, n_jobs, gsu_h_quantiles, hist, features, source}], rank_stability |
| `artifacts/calibration/titan_aft.json` | C2 | kappa{est, lo, hi}, af_by_cage{…}, implied_ea[{dT, ea}] |
| `artifacts/pricer.json` | C4/C8 | defaults, per_archetype[{B, r, reserve_m, effective_m, flat, diff_term}], grid[…] |
| `artifacts/book.json` | C5 | kpis{n, pool_cost, el, var99, cvar99, wltv}, leases[{id, lessee, archetype, gsu_h, mark, ltv, el, alerts}] |
| `artifacts/loss_attribution.json` | C5 | standalone_tail{market, condition, default}, method |
| `artifacts/structuring.json` | C6 | world0{hist, el, var99, cvar99, ce, adv}, world1{…}, d_adv_pp, saving{bp_yr, usd_gpu_yr, per_1bn}, fee_bp, spreads{…, source}, sensitivity[…], insurance{w0, w1} |
| `artifacts/tamper/summary.json` | B1 | n_nodes_heldout, n_tuning, h, k, far_per_1000_node_days, by_attack[{kind, severity, det_10m, det_1h, det_window, median_delay_min, by_load{…}}] |
| `artifacts/tamper/roc.json` | B1 | points[{h, tpr, far}] |
| `artifacts/tamper/economics.json` | B2 | by_attack[{kind, severity, usd_evaded_median, usd_evaded_p95, pct_monthly_bill}] |
| `artifacts/tamper/rules.json` | B3 | rules[{attack, expected_gain, expected_penalty, pays: false}] |
| `artifacts/market.json` | C7 | india[{provider, url, date, inr_hr, usd_hr}], us_index{value, date, source}, basis_pct |
| `docs/finale/parameters.md` | D2 | table of every parameter |

## Appendix C: Log formats

**`DECISIONS.md` entry**

> `YYYY-MM-DD HH:MM · task · decision · reason · effect on what we say`

**`STATUS.md` entry** (after every task)

> `task · done · next · blocked (or "none")`
