# Chirayu

**Underwriting and monitoring for GPU operating leases.** Chirayu uses operating history to model residual value and prioritise inspections at return. The dashboard shows the liquidity and downside trade-offs of refundable escrow as an optional contract design. Its recorded-telemetry prototype flags discrepancies for manual review at the node level.

Built for the GIFT FutureLab Grand Challenge 2026–27 finale (22 Dec 2026, IIT Gandhinagar).

## Results

The final decision study locks policies on 4,000 development paths and evaluates on 8,000 new paths covering 500 synthetic 36-month leases across three borrowers. The earlier 20,000-path matched study remains available as a baseline.

| | Result | Artifact |
| --- | --- | --- |
| Residual forecasts and inspection | Reference-case MAE **$4,478 → $3,820** against hours. Modeled inspection increment **+$15.63/GPU** in reference, **+$4.67** with alternative wear and **−$1.75** at zero condition effect. | [`artifacts/finale_decisions.json`](artifacts/finale_decisions.json) |
| Optimized escrow comparison | Fixed vs condition worst-1% average shortfall **31.11% → 31.36%**. At a matched $75 deposit, fixed still had lower worst-1% loss **31.23% vs 31.36%** and about **$35 less** lessee cost in present value. | [`artifacts/finale_decisions.json`](artifacts/finale_decisions.json) |
| Worked 36-month lease | **$822.17/month** flat vs **$1,039.40/month** with condition escrow, including a **$347.91** refundable deposit. The condition quote requires **26.4%** more monthly cash. Its discounted break-even is about **13,975 GSU** at 1% monthly. | [Lease break-even curve](docs/finale/fig/lease-break-even.png) |
| Telemetry review | Artificial 20% discrepancy on recorded Summit telemetry: **151/340** flagged within one hour, including **44/44** in the high-load subset. **24.5** false alerts per 1,000 clean node-days exceeded the target of **10**. | [`artifacts/finale_validation.json`](artifacts/finale_validation.json) |
| Historical Titan validation | The original 30,207-card K20X study found **13.8×** adjusted failure hazard in the hottest vs coolest cage. In the new 8,935-card installation-time holdout, the incremental one-year prediction benefit from cage was small and its uncertainty interval included zero. | [Final decision report](FINAL_DECISION_REPORT.md) |
| Earlier matched portfolio comparison | Flat vs condition escrow mean discounted shortfall **4.27% → 4.26%**, 99th percentile **24.89% → 25.06%**, worst-1% average **30.42% → 30.25%**. The forecast-only control has identical cash flows. | [`artifacts/finale_validation.json`](artifacts/finale_validation.json) |

See the [final decision report](FINAL_DECISION_REPORT.md) for CPU reproduction, the pinned historical data source, assumptions and uncertainty. The original matched study has a separate [validation report](FINALE_FIX_REPORT.md).

## What is real, published, synthetic and assumed

- **Real data.**
  - ClusterWise (OLCF Summit, CC BY 4.0): 400 nodes × 96 h of 10-second GPU power, temperature and PSU input
    power. Used for tamper tuning and evaluation, the thermal fit and the live replay.
  - MIT Supercloud labelled jobs: 400 V100 jobs at 1 s, which give the lessee archetypes.
  - ORNL Titan GPU lifetimes: 30,207 K20X cards, used for the failure model.
  - The repo includes selected reduced data and derived artifacts. Raw input sources are documented in [`data/README.md`](data/README.md).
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
  relative-stress bridge, the modeled inspection recovery, and the cost of manual review.
- **Field validation.** Modern fleet wear, actual resale proceeds, inspection recovery, borrower credit and review economics remain unvalidated. The proposed 90-day shadow pilot would compare asset marks and inspection priorities with a lessor's existing process.
- **Limits.** K20X and V100 results transfer as relative effects only. The false-alarm rate is above its
  target. The thermal-consistency check is a corroborating flag, not an alarm
  ([`artifacts/tamper/thermal.json`](artifacts/tamper/thermal.json)).

## Run it

Requires Python 3.11+ (tested on 3.13) and, for the dashboard, Node 20+.

```bash
pip install -e ".[dev]"
make demo          # build the dashboard if needed and serve it on http://127.0.0.1:8000
make test          # pytest -q
make e2e           # Playwright smoke test of the four screens
python -m tools.claims --check   # claims ledger matches artifacts; banned claims absent
```

To rebuild the final decision artifact and figures on CPU, follow the [reproduction commands](FINAL_DECISION_REPORT.md#reproduce-and-present). The checked-in artifacts and built dashboard also run offline.

Dashboard keys `1`–`4` open Book, Price a lease, Underwriting and Telemetry review. Use `i` to simulate a reporting discrepancy, `r` to reset the replay, and `f` for full screen.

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
analysis/   Titan holdout, condition forecasts, inspection policies and escrow comparison
api/        FastAPI app: artifacts, live pricer, SSE replay of a real Summit node
web/        React dashboard (four screens) and the Playwright smoke test
demo/       the replay window picked for the live demo
tools/      artifact helpers, parameter table, figures, claims ledger, run metadata, demo launcher
configs/    every parameter with value, range and source, or `assumption: true`
artifacts/  computed results, including the final decision and earlier portfolio studies
docs/finale plan, decisions, status, claims, deck content, script, Q&A, figures, recordings
```

## Finale documents

- [Finale PowerPoint](docs/finale/Chirayu-GIFT-FutureLab-Finale-58s.pptx) and [58-second product walkthrough](docs/finale/videos/Chirayu-GIFT-FutureLab-Demo.mp4).
- [`docs/finale/deck.md`](docs/finale/deck.md), [`docs/finale/demo_script.md`](docs/finale/demo_script.md) and
  [`docs/finale/qa.md`](docs/finale/qa.md): deck content, the script and the Q&A bank.
- [Condition sensitivity figure](docs/finale/fig/condition-sensitivity.png).
- [Inspection decision chart](docs/finale/fig/decision-evidence.png), [lease break-even curve](docs/finale/fig/lease-break-even.png), and [escrow frontier](docs/finale/fig/escrow-frontier.png).
- The current deck uses the [final decision results](artifacts/finale_decisions.json) and retains the [earlier matched portfolio results](artifacts/finale_validation.json) as context. The older one-pager, claims ledger and screenshots document earlier scenarios.
