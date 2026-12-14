# Data

Three real public datasets. The large extracts are not committed (`data/raw/`,
`data/reduced/` are git-ignored); the scripts below rebuild them, and every
downstream result is committed under `artifacts/` with a `meta` block naming its inputs.
A synthetic generator (`synth.py`) exists only for schema-correct unit-test fixtures,
never as a substitute for the real evaluations.

## 1. OLCF Summit power and thermal telemetry (ClusterWise mirror)

| | |
| --- | --- |
| Source | `hf://datasets/MachaParfait/ClusterWise`, folder `202008` (public, not gated; no token needed) |
| Files used | `202008/20200809.parquet`, `20200810.parquet`, `20200811.parquet`, `20200812.parquet` (6.7 GB raw) |
| Script | `python -m data.fetch_summit all` (download → stream row groups → per-host files → stratified selection) |
| Reduced extract | `data/reduced/summit/<hostname>.parquet`, 400 nodes, 96 h each, 10 s cadence, 13,823,997 rows, 481 MB |
| Split | `data/reduced/summit/split.json`: 60 tuning + 340 held-out nodes, seeded, stratified by cabinet |
| Columns | `timestamp, hostname, node_state`, `gpu0..5_power` (renamed from `p0_gpuK_power` → `gpuK`, `p1_gpuK_power` → `gpu{K+3}`), `cpu0/cpu1_power` (from `p0/p1_power`), `gpu0..5_core_temp`, `gpu0..5_mem_temp`, `ps0/ps1_input_power`, `label, xid, allocation_id` |
| Check | `python -m data.check_summit` → `artifacts/data/summit_check.json`: 400 nodes, median 96.0 h, 10 s cadence, 0% rows with `node_state` not normal, 2020-08-09 00:00 to 2020-08-12 23:59:50 |
| Licence | CC BY 4.0 |
| Caveats | Spring / early-summer 2020 temperatures are missing in Summit's archive, so August 2020 was used; 2020-08-17 is an almost-empty file. The test fixture `tests/fixtures/summit/` holds 36 h of two nodes (`a03n04`, `a04n12`). |

Citations: Shin, W. et al., "Revealing Power, Energy and Thermal Dynamics of a 200PF Pre-Exascale
Supercomputer", SC21; dataset "Long Term Per-Component Power and Thermal Measurements of the
OLCF Summit System", DOI 10.13139/OLCF/1861393. ClusterWise mirror, DOI 10.57967/hf/9384.

## 2. MIT Supercloud labelled GPU jobs

| | |
| --- | --- |
| Source | `s3://mit-supercloud-dataset/datacenter-challenge/202201/` (AWS Open Data, `--no-sign-request`) |
| Files used | `README.md`, `labelled_jobids.csv`, `labelled_job_stats.csv`, `tres-mapping.txt`, and the `gpu/` time series of 400 labelled jobs (8.3 GB raw) |
| Script | `python -m data.fetch_supercloud` (listing cached in `data/raw/supercloud/gpu_listing.csv`) |
| Reduced extract | `data/reduced/supercloud/<jobid>.parquet` + `index.csv` (job, label, duration, GPU count, file): 400 jobs, 26 labels (14-16 jobs each), 1 s per (node, GPU), 17,318,749 rows, 4,811 GPU-hours, 194 MB |
| Card | V100 PCIe 32 GB, 250 W TDP (DECISIONS.md, A2/C3) |
| Check | `python -m data.check_supercloud` → `artifacts/data/supercloud_check.json` (ACCEPT: ≥ 300 jobs, ≥ 3 labels, every job has temperature and power) |
| Licence | **CC BY-NC-ND 4.0** (bucket README). Only aggregates are committed: `artifacts/archetypes.json` and `artifacts/archetype_jobs_summary.csv` (per-job summary features); never the traces. |

Citation: Samsi, S. et al., "The MIT Supercloud Dataset", IEEE HPEC 2021, arXiv 2108.02037.

## 3. ORNL Titan GPU lifetimes

| | |
| --- | --- |
| Source | ORNL Titan GPU failure/lifetime summary (`data/public/titan/gc_summary_loc.csv`, committed, 30,207 cards) |
| Script | `python -m data.fetch_titan` |
| Used by | `analysis/titan_condition_pricing.py` (shortlist golden reference) and `analysis/titan_aft.py` (Weibull AFT → `artifacts/calibration/titan_aft.json`) |
| Licence | public (ORNL) |

Citation: Ostrouchov, G. et al., "GPU Lifetimes on Titan Supercomputer: Survival Analysis and
Reliability", SC20, DOI 10.13139/ORNLNCCS/1657202.

## Rebuild

```
python -m data.fetch_summit all        # ~7 GB download, keeps 481 MB reduced
python -m data.fetch_supercloud        # ~8 GB download, keeps 194 MB reduced
python -m data.check_summit
python -m data.check_supercloud
```

`make finale` runs the checks with `--soft`: on a clone without the extracts it uses the
committed artifacts (tamper evaluation results, archetypes) instead.

## Synthetic fixture (`synth.py`)

One node-month Parquet file with the reduced Summit schema and a near-linear
power-to-temperature coupling, for tests that need a schema-correct input only.

```
python data/synth.py data/reduced/synth_sample_node.parquet
```
