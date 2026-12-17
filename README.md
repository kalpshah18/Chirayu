# Chirayu

**Underwriting and monitoring for GPU operating leases.** Chirayu models how operating history could inform
residual value, rent and refundable wear escrow. Its recorded-telemetry prototype flags discrepancies for
manual review at the node level.

Built for the GIFT FutureLab Grand Challenge 2026–27 finale (22 Dec 2026, IIT Gandhinagar).

## Results

The matched results use 20,000 evaluation paths on 500 synthetic 36-month leases across three borrowers.

| | Result | Artifact |
| --- | --- | --- |
| Identical GPUs, different lives | 30,207 Titan K20X GPUs: **13.8× the failure hazard** in the hottest vs coolest cage (Cox model, controlling for batch and slot; 95% CI [12.6, 15.0]); **22.5% vs 1.3% dead within 36 months** | [`artifacts/titan_condition.json`](artifacts/titan_condition.json) |
| Matched flat rent vs condition escrow | Mean discounted shortfall **4.27% → 4.26%**, 99th percentile **24.89% → 25.06%**, mean worst 1% **30.42% → 30.25%** of purchase cost. The forecast-only control has identical cash flows. | [`artifacts/finale_validation.json`](artifacts/finale_validation.json) |
| Telemetry review | Artificial 20% discrepancy on recorded Summit telemetry: **151/340** flagged within one hour, including **44/44** in the high-load subset. **24.5** false alerts per 1,000 clean node-days exceeded the target of **10**. | [`artifacts/finale_validation.json`](artifacts/finale_validation.json) |
| Market snapshot | India median H100 on-demand list price $4.11/GPU-hr vs US index $3.19: +29% (list vs index, one date) | [`artifacts/market.json`](artifacts/market.json) |

Reproduce the matched study with `python -m analysis.finale_validation`. Requirements, assumptions, CPU commands and legacy metric reconciliation are in the [finale validation report](FINALE_FIX_REPORT.md).

## What is real, published, synthetic and assumed

- **Real data.**
  - ClusterWise (OLCF Summit, CC BY 4.0): 400 nodes × 96 h of 10-second GPU power, temperature and PSU input
    power. Used for tamper tuning and evaluation, the thermal fit and the live replay.
  - MIT Supercloud labelled jobs: 400 V100 jobs at 1 s, which give the lessee archetypes.
  - ORNL Titan GPU lifetimes: 30,207 K20X cards, used for the failure model.
  - Only aggregates are committed; see [`data/README.md`](data/README.md).
- **Published, cited.** The sources are in Appendix A of [`docs/finale/PLAN.md`](docs/finale/PLAN.md) and in
  the `source` field of each config entry. They include:
  - IFSCA's notification and consultation paper;
  - the Silicon Data index and forward curves;
  - GPU-backed debt spreads;
  - power-capping throughput (Zhao et al. 2024);
  - an India GPU-cloud list-price snapshot (`data/market/snapshot_2026-12.csv`, 14 Dec 2026).
- **Synthetic.** The 500-lease book uses workload profiles from recorded jobs. Failure and default events are simulated. The Titan cohort informs the hazard shape.
- **Assumed.** 46 of the 104 parameters are labelled assumptions, each with a range
  ([`docs/finale/parameters.md`](docs/finale/parameters.md)). Examples: the lessor yield, the V100 → H100
  relative-stress bridge, the tranching targets (illustrative) and the $4 per GPU-month fee.
- **Not demonstrated.** NVIDIA attestation is designed and stubbed, not demonstrated. Compute futures (CME /
  Silicon Data, ICE / Ornn) are announced and awaiting CFTC approval, so the hedge panel shows the method only.
  The physical witness prop was not built for this run.
- **Limits.** K20X and V100 results transfer as relative effects only. The false-alarm rate is above its
  target. The thermal-consistency check is a corroborating flag, not an alarm
  ([`artifacts/tamper/thermal.json`](artifacts/tamper/thermal.json)).

## Run it

Requires Python 3.11+ (tested on 3.13) and, for the dashboard, Node 20+.

```bash
pip install -e ".[dev]"
make finale        # rebuild every artifact (seeded; one run id in artifacts/meta.json)
make demo          # build web/ if needed, serve dashboard + API on http://127.0.0.1:8000
make test          # pytest -q
make e2e           # Playwright smoke test of the four screens
python -m tools.claims --check   # claims ledger matches artifacts; banned claims absent
```

Dashboard keys `1`–`4` open Book, Price a lease, Compare contracts and Telemetry review. Use `i` to simulate a reporting discrepancy, `r` to reset the replay, and `f` for full screen.

## Layout

```
agent/      telemetry backends (replay + NVML), signed hash chain, sampler
witness/    independent power-witness channel (Summit PSU data; physical design in witness/HARDWARE.md)
attacks/    spoof / replay / drop / swap injectors used to evaluate detection
ledger/     verification, divergence CUSUM, thermal consistency, Merkle roots
wear/       GSU model, rainflow cycles, archetypes, billing rules, power cap
risk/       residual, pricing, pricer grid, Monte Carlo book, value of data, insurance
market/     India / US market snapshot
eval/       tamper detection, economics and thermal evaluation on held-out Summit nodes
analysis/   Titan survival analysis (AFT, Cox, Kaplan–Meier) and condition pricing
api/        FastAPI app: artifacts, live pricer, SSE replay of a real Summit node
web/        React dashboard (four screens) and the Playwright smoke test
demo/       the replay window picked for the live demo
tools/      artifact helpers, parameter table, figures, claims ledger, run metadata, demo launcher
configs/    every parameter with value, range and source, or `assumption: true`
artifacts/  every computed result, each with a meta block (run id, git sha, config hash, seed)
docs/finale plan, decisions, status, claims, deck content, script, Q&A, figures, recordings
```

## Finale documents

- [Finale PowerPoint](docs/finale/Chirayu-GIFT-FutureLab-Finale.pptx) and [58-second product walkthrough](docs/finale/videos/Chirayu-GIFT-FutureLab-Demo.mp4).
- [`docs/finale/deck.md`](docs/finale/deck.md), [`docs/finale/demo_script.md`](docs/finale/demo_script.md) and
  [`docs/finale/qa.md`](docs/finale/qa.md): deck content, the script and the Q&A bank.
- [Condition sensitivity figure](docs/finale/fig/condition-sensitivity.png).
- The earlier claims ledger, status report, decision log, one-pager and screenshots are archived analyses of earlier scenarios. The current deck uses the [matched results](artifacts/finale_validation.json).
