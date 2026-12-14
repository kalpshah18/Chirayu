# Status (finale)

Format: `task · done · next · blocked (or "none")`

- Phase 0 preflight · 18 cores, 16 GB RAM, 48 GB free; all five hosts reachable; Python 3.13 / Node 24 / git / GNU Make (mingw32-make); branch `finale`; `pytest -q` 21 passed; ClusterWise public (no token needed) · A1 + A2 downloads in background, then Phase 2 · none
- C3 archetypes · 4 GMM archetypes (light / steady / steady_heavy / bursty) from 400 Supercloud jobs; steady-vs-bursty rank stable 99.85% of 2,000 draws · C5 · none
- C4/C5 pricer + Monte Carlo · pricer.json; market calibrated (m_T 0.10/0.39/0.81); book.json (EL 5.9%, VaR99 26.7%, CVaR99 29.5% of pool cost; one run 3.8 s; EL 20k vs 100k 0.6%) and loss_attribution.json (VaR99 stand-alone shares market 78% / default 16% / condition 5%); 36 tests pass · C6 value of data · none
- C6 value of data · structuring.json: world 0 CE 28.34% vs world 1 27.70%, dAdv 0.64 pp = 2.1 bp/yr (fee 16 bp), lessor EL 10.0% -> 5.9% of pool, insurance -44%; sensitivity grid; 40 tests pass · B2/B3 · none
- B2/B3 tamper economics + rules · economics.json (k=0.8: median $0.023, p95 $0.079 per GPU-event, 0.08% of monthly bill); rules.json all six rows hold (heat row = capped at 2-sigma floor, 8-11% of bill if sustained); thermal.json R = 0.092 C/W; 43 tests pass · D2 params table, data checks · none
- D2 params + data checks · docs/finale/parameters.md (98 parameters, 44 assumptions, 0 without source); data/check_supercloud.py ACCEPT (400 jobs, 26 labels); data/README.md with files, counts, licences, citations; tools/run_meta.py + shared CHIRAYU_RUN_ID in Makefile · B4 replay API, dashboard · none
- B4 + E1-E5 · replay window a17n02 (120 min, 66% load; k=0.8 alarms in 5.3-7.3 s real time 10/10, 0 honest alarms); FastAPI app (artifacts, live pricer with grid fallback, SSE replay, inject/reset, L0142 flag); React dashboard, 4 screens, keyboard, tooltips, footer, local font; E6 register export; Playwright smoke passes twice · P1 extras · none
- P1 extras: B6, C7, C8, B5 skip · thermal.json (catches 10 C lies 100% held-out, median 22 min; 5 C 50% within 6 h; 3 C 5%; held-out FAR 178 per 1,000 node-days, so a corroborating flag, not an alarm); market.json (India median $4.11/GPU-hr vs US index $3.19, basis +29%, list prices; hedge method only); powercap.json + pricer cap grid (R 0.094 C/W; cap 80%: heavy steady reserve -$31.16/month, throughput -5%); B5/NVML skipped and logged · F1-F5, D3 · none
- F1-F5 + D3 · figures 01-09 (300 dpi) and 7 full-screen captures in docs/finale/fig/; 5 backup recordings in docs/finale/videos/; claims.md (57 artifact claims + 9 Appendix A facts) with `make check`; deck.md (13 slides + appendix), demo_script.md (10/7/3 min), qa.md (24 answers); onepager.pdf (A4, QR to repo, team details as placeholders); README Results + real/published/synthetic/assumed; scrape stub removed · final verification (make finale, tests, e2e twice, claims check, fresh clone), tag finale-v1 · none
- §12 final verification · `make finale FORCE=1` under one run id (artifacts/meta.json: 18 artifacts, 0 reused, 0 config mismatches); claims.md unchanged by the rerun; fresh clone from GitHub runs `make finale` (3 min, cached steps say so; every value identical) and `make demo` with no npm step (health, SPA, artifacts and SSE replay checked); `ruff check .` clean; `pytest -q` 52 passed; Playwright smoke passed twice in a row; `python -m tools.claims --check` OK; banned-claims search clean · tag finale-v1 · none

## Final report (14 Dec 2026, tag `finale-v1`)

**Headline numbers** (every one is in docs/finale/claims.md with its key path)

| Result | Value | Artifact |
| --- | --- | --- |
| Titan: hazard, hottest vs coolest cage (Cox, controlling for batch and slot) | 13.8× [12.6, 15.0] | artifacts/titan_condition.json |
| Titan: dead within 36 months, hottest vs coolest cage | 22.5% vs 1.3% (30,207 GPUs, 100,889 GPU-years) | artifacts/titan_condition.json |
| Price: light saves / bursty pays more vs flat over 36 months | $3,336 / $5,185; lessor yield 12% | artifacts/pricer.json |
| Power cap 80%, heavy steady | reserve −$31.16/month, throughput −5% | artifacts/pricer.json, artifacts/powercap.json |
| Book (synthetic, 500 leases, $15m, 20,000 paths) | EL 5.9%, VaR99 26.7% of pool cost; tail 78% market / 5% condition / 16% default | artifacts/book.json, artifacts/loss_attribution.json |
| Value of data | lessor EL 10.0% → 5.9% of pool; insurance $2,332 → $1,298 per GPU (−44%); senior +0.64 pp ≈ 2.1 bp/yr vs 16 bp fee | artifacts/structuring.json |
| Tamper, 340 held-out Summit nodes | 20% under-report: 44% within 1 h, 72% within 6 h, 100% within 1 h above 60% load; FAR 24.5 per 1,000 node-days (target 10) | artifacts/tamper/summary.json |
| Cheating economics | p95 $0.08 hidden per GPU per event (20% under-report) vs $34 re-billed month; 6/6 contract rules hold | artifacts/tamper/economics.json, artifacts/tamper/rules.json |
| Thermal check (corroborating flag) | 10 °C lie caught 100% within 6 h; FAR 178 per 1,000 node-days | artifacts/tamper/thermal.json |
| Market snapshot | India median H100 list $4.11/GPU-hr vs US index $3.19, +29% | artifacts/market.json |

**Fallbacks taken** (details in DECISIONS.md)

- B1: §4.5 detector as written cannot meet the FAR target on real Summit data; fleet gains + 200 W noise floor chosen on tuning nodes only. Held-out FAR 24.5 per 1,000 node-days is above the 10 target and is reported as measured.
- B6: thermal-consistency check has a held-out FAR of 178, so it is a corroborating flag, not an alarm; the billing temperature floor carries the heat rule.
- C6: the lender saving is small (2.1 bp/yr, below the fee) and is reported as computed; the story leads with lessor EL and insurance.
- C7: India basis uses public list prices against an index on one date; no hedge ratio estimated (method only).
- C8: R fitted on liquid-cooled Summit V100s (conservative for air-cooled cards); 70% and 90% throughput penalties are labelled assumptions.
- Data: Summit August 2020 used because spring 2020 temperatures are missing in the archive.
- Demo alarm delay quoted at 10 test injection points (6–7 machine-minutes); the presenter reads the live banner.

**Not done**

- B5 physical witness prop (no TAPO_* variables) and the NVML live trace (no GPU_HOST): skipped, logged, not mentioned in the story.
- NVIDIA attestation: designed and stubbed, not demonstrated. Compute futures are announced and awaiting CFTC approval, so no hedge is in place.
- Individual names and phone numbers on the one-pager: not supplied (team name and two emails are shown).

**Demo commands**

```
pip install -e ".[dev]"
mingw32-make finale    # or: make finale  (rebuilds every artifact; ~8 min with the reduced data, ~3 min on a clean clone)
mingw32-make demo      # or: python -m tools.demo  -> http://127.0.0.1:8000 ; keys 1-4, i, r, f
mingw32-make test      # pytest -q + ruff
mingw32-make e2e       # Playwright smoke test
mingw32-make check     # claims ledger + banned-claims scan
```
