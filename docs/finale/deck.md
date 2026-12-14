# Deck content (13 slides + appendix)

Draft by the agent from [`claims.md`](claims.md) (ids in brackets) and Appendix A; the team builds the slides
and owns the words. Figures are in `docs/finale/fig/` (300 dpi); full-screen dashboard captures for backup
slides are `docs/finale/fig/screen_{book,price,value,trust,trust_alarm,fleet}.png`.

---

### 1. Chirayu: from GPU telemetry to lender trust

- Team Lal Minar Stock Exchange, IIT Gandhinagar · harsh.dhru@iitgn.ac.in · kalp.shah@iitgn.ac.in
- One-liner: **A logbook a lender can trust for every leased GPU: rent and reserves that follow how hard
  each card is run, measured against a meter the lessee can't edit.**

### 2. The new asset at GIFT

- IFSCA/GN/2026/017 (22 Oct 2026) [A1]: GPUs, AI accelerators, TPUs/NPUs and rack-scale AI systems; connected
  data-centre equipment only if dedicated to the GPUs.
- IFSCA's consultation paper cites 650,000–700,000 GPUs over five years, a USD 23 bn opportunity [A2].
- A lease is rent plus a residual: `cost = Σ rent / (1+y)^m + E[value at T] / (1+y)^T`.

### 3. The unknown that sets the price

- Lenders' residual estimates: 10–60% [A3].
- Forward curve vs outcome: H100 ≈ $2.57 implied vs $3.08; B200 $4.78 vs $7.21 [A4, A5].
- Priced on the customer, not the chip: SOFR+225 with investment-grade offtake vs SOFR+800–900 for small
  neoclouds [A6].

### 4. Two kinds of residual risk

- **Market leg:** the index sets the level; compute futures from CME (Silicon Data index) and ICE (Ornn index)
  are announced and awaiting CFTC approval; CME's launch date is TBD [A7].
- **Unit leg:** the condition of *this* card. Unpriced today.
- IFSCA footnote 12 (short quote, under 15 words) and our one-line answer: "For the average card, yes. A
  lessor remarkets this card."

### 5. Identical GPUs, different lives — figure `01_titan_km.png`

- 30,207 identical K20X GPUs in one machine [T1], over 100,889 GPU-years [T2].
- **13.8× the failure hazard (Cox model, controlling for batch and slot)** [T3], 95% CI [12.6, 15.0] [T4].
- **22.5% vs 1.3% dead within 36 months** [T5, T6].
- Fair rent $790 (cool) vs $827 (hot) vs flat $810 [T7–T9] (Titan illustration).
- Footnote: relative effects only; H100 absolute rates come from published H100 studies.

### 6. The aircraft answer

- Maintenance reserves per flight hour → wear reserves per **GSU**.
- GSU = accelerated-life clock: one hour at reference temperature and power = 1 GSU; heat × power + thermal
  cycles run it faster.
- Witness: a power meter (PSU / PDU) the lessee doesn't control.

### 7. How it works — figure `08_architecture.png`

Meter → witness → ledger → GSU → risk desk → lessor / lender / insurer.

### 8. [LIVE] Book and pricing — backup `screen_book.png`, `screen_price.png`, figures `04_tail_attribution.png`, `02_rent_by_archetype.png`

- 500 leases [B1], $15m pool [B2], expected loss 5.9%, VaR99 26.7% of pool cost [B3, B4].
- Tail: 78% market, 5% condition, 16% default [B6–B8].
- Light lessee saves $3,336 over 36 months; bursty pays $5,185 more; lessor earns 12% either way [P1–P3].

### 9. [LIVE] Value of data and trust — backup `screen_value.png`, `screen_trust_alarm.png`, figure `03_loss_distributions.png`

- Lessor expected loss 10.0% → 5.9% of pool cost [V1, V2].
- Residual insurance $2,332 → $1,298 per GPU, −44% [V8, V9].
- Senior lender: +0.64 pp advance, ≈ 2.1 bp/yr [V4, V5] (below the 16 bp fee [V7]; the fee is paid from the
  lessor's loss).

### 10. Can a lessee cheat the meter? — figures `05_detection_by_attack.png`, `07_usd_evaded.png`, `06_roc.png`

- 340 held-out real Summit nodes [D1].
- 20% under-report: 44% caught within 1 h, 72% within 6 h; 100% within 1 h above 60% load [D4–D6].
- False alarms 24.5 per 1,000 node-days (target 10) [D2, D3].
- At most $0.08 hidden per GPU per event (p95, 20% under-report) [D9] against a $34 re-billed month [D11].
- Contract rules: all 6 hold [D12]: every attack is detected, unprofitable, or capped at the 2-sigma
  temperature floor.
- **"The only way to beat the witness is to actually run the GPU cooler, which is exactly what the reserve is
  meant to buy."**

### 11. What's new, and who pays

- 2×2 map: *during the lease vs at sale/default* × *trusted vs self-reported data*.
  - Monitoring: Aravolta, NVIDIA Fleet Intelligence (self-reported, during).
  - Valuation and marks: AM Compute, Silicon Data residual curve, Barker (at sale).
  - Residual insurance (at sale/default).
  - Chirayu alone in *during the lease × trusted*.
- "We found no product that prices per-use GPU wear during a lease and verifies it against an independent power
  source."
- Revenue: per GPU-month fee ($4, 16 bp/yr on a $30k card [V7]).

### 12. Why GIFT, and the path to use

- Route: TechFin and Ancillary Services Regulations, 2025, or the IFSCA FinTech Sandbox (16 Mar 2026).
- Identified-asset evidence: the ledger ties lease to hardware identity (the Ind AS 116 test, para 9 of IFSCA's
  paper).
- Pilot: 8–64 GPUs, the colocation PDU as witness, NVML meter, GSU billing shadow-run for 3 months.
- Roadmap: open GSU spec → GSU-referencing lease clauses → encumbrance registry keyed to hardware identity.
- Market snapshot: India median H100 list price $4.11/GPU-hr vs US index $3.19, +29% (list vs index, one
  date) [M1–M3].

### 13. The ask

"One GIFT lessor or IFSC banking unit and one Indian GPU cloud for a pilot starting in January."

---

## Appendix

- **Parameters:** `docs/finale/parameters.md` (104 parameters, 46 assumptions, each with a source or flag [X2]).
- **Methodology (§4 condensed):** GSU clock (Arrhenius × power + rainflow cycles); Weibull in GSU, κ = 4.05 from
  Titan [T11]; residual = market curve × condition factor; reserve rate r = −∂E[V_T]/∂g discounted; Monte Carlo
  with regime-switching market, lease-level wear, Bernoulli failure and copula defaults; value of data as
  credit enhancement at a senior target π (illustrative).
- **Tamper detection:** divergence CUSUM against the PSU witness, tuned on 60 nodes, evaluated on 340 held-out
  nodes; billing rules (worst case at p95 after an alarm; temperature floor; drop billed at p95).
- **Limitations:** V100/K20X data → relative effects only; synthetic book; illustrative tranching targets;
  false-alarm rate above target; thermal-consistency check is a corroborating flag only (178 false alarms per
  1,000 node-days [D15]); India basis is list prices vs an index on one date.
- **Sources:** Appendix A of the plan; `data/README.md` (ClusterWise CC BY 4.0, MIT Supercloud, ORNL Titan).
- **Team:** Lal Minar Stock Exchange (harsh.dhru@iitgn.ac.in, kalp.shah@iitgn.ac.in).
