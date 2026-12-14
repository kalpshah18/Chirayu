# Status (finale)

Format: `task · done · next · blocked (or "none")`

- Phase 0 preflight · 18 cores, 16 GB RAM, 48 GB free; all five hosts reachable; Python 3.13 / Node 24 / git / GNU Make (mingw32-make); branch `finale`; `pytest -q` 21 passed; ClusterWise public (no token needed) · A1 + A2 downloads in background, then Phase 2 · none
- C3 archetypes · 4 GMM archetypes (light / steady / steady_heavy / bursty) from 400 Supercloud jobs; steady-vs-bursty rank stable 99.85% of 2,000 draws · C5 · none
- C4/C5 pricer + Monte Carlo · pricer.json; market calibrated (m_T 0.10/0.39/0.81); book.json (EL 5.9%, VaR99 26.7%, CVaR99 29.5% of pool cost; one run 3.8 s; EL 20k vs 100k 0.6%) and loss_attribution.json (VaR99 stand-alone shares market 78% / default 16% / condition 5%); 36 tests pass · C6 value of data · none
- C6 value of data · structuring.json: world 0 CE 28.34% vs world 1 27.70%, dAdv 0.64 pp = 2.1 bp/yr (fee 16 bp), lessor EL 10.0% -> 5.9% of pool, insurance -44%; sensitivity grid; 40 tests pass · B2/B3 · none
- B2/B3 tamper economics + rules · economics.json (k=0.8: median $0.023, p95 $0.079 per GPU-event, 0.08% of monthly bill); rules.json all six rows hold (heat row = capped at 2-sigma floor, 8-11% of bill if sustained); thermal.json R = 0.092 C/W; 43 tests pass · D2 params table, data checks · none
- D2 params + data checks · docs/finale/parameters.md (98 parameters, 44 assumptions, 0 without source); data/check_supercloud.py ACCEPT (400 jobs, 26 labels); data/README.md with files, counts, licences, citations; tools/run_meta.py + shared CHIRAYU_RUN_ID in Makefile · B4 replay API, dashboard · none
- B4 + E1-E5 · replay window a17n02 (120 min, 66% load; k=0.8 alarms in 5.3-7.3 s real time 10/10, 0 honest alarms); FastAPI app (artifacts, live pricer with grid fallback, SSE replay, inject/reset, L0142 flag); React dashboard, 4 screens, keyboard, tooltips, footer, local font; E6 register export; Playwright smoke passes twice · P1 extras · none
