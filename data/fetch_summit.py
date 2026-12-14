"""Summit reduced extract from ClusterWise (finale plan, task A1).

Two stages, both idempotent:

1. ``download``: fetch whole daily Parquet files from the ClusterWise
   Hugging Face dataset (``MachaParfait/ClusterWise``) into ``data/raw/summit``.
   The dataset is public (not gated); ``HF_TOKEN`` from the environment or
   ``.env`` is used when present for higher rate limits.
2. ``reduce``: keep only the columns of task A1, standardise the GPU / CPU
   power names, keep nodes with >= ``--min-hours`` of contiguous coverage with
   >= 90 % non-null GPU and PSU power, stratify by cabinet column (hostname
   letter a-h) and row, and write one Parquet per node plus ``split.json``
   (tuning vs held-out nodes, seeded).

Socket -> GPU index mapping, from the dataset README: ``p0_gpuK`` is the
(K+1)-th V100 attached to the first Power9 CPU and ``gpuK_core_temp`` for
K = 0..2 is the same card; ``p1_gpuK`` is attached to the second CPU, whose
temperatures are ``gpu{K+3}_*``. So ``p0_gpuK_power -> gpuK_power`` and
``p1_gpuK_power -> gpu{K+3}_power``. This matches the plan; ``check_mapping``
asserts it against the README text.

The script runs anywhere with Hugging Face access (laptop, Kaggle, Colab);
copy ``data/reduced/summit/`` back if run remotely.

Usage:
    python -m data.fetch_summit download --days 20200809 20200810 20200811 20200812
    python -m data.fetch_summit reduce --min-hours 72 --nodes 400
    python -m data.fetch_summit all
"""
from __future__ import annotations

import argparse
import json
import os
import re
import time
from pathlib import Path

import numpy as np

REPO = "MachaParfait/ClusterWise"
RAW_DIR = Path("data/raw/summit")
OUT_DIR = Path("data/reduced/summit")
DEFAULT_DAYS = ["20200809", "20200810", "20200811", "20200812"]

RAW_COLUMNS = (
    ["timestamp", "hostname", "node_state"]
    + [f"p{s}_gpu{k}_power" for s in (0, 1) for k in range(3)]
    + ["p0_power", "p1_power"]
    + [f"gpu{i}_core_temp" for i in range(6)]
    + [f"gpu{i}_mem_temp" for i in range(6)]
    + ["ps0_input_power", "ps1_input_power", "label", "xid", "allocation_id"]
)
RENAME = {f"p0_gpu{k}_power": f"gpu{k}_power" for k in range(3)}
RENAME.update({f"p1_gpu{k}_power": f"gpu{k + 3}_power" for k in range(3)})
RENAME.update({"p0_power": "cpu0_power", "p1_power": "cpu1_power"})

GPU_POWER = [f"gpu{i}_power" for i in range(6)]
PSU_POWER = ["ps0_input_power", "ps1_input_power"]
HOST_RE = re.compile(r"^([a-h])(\d+)n(\d+)$")


def load_env() -> None:
    """Read KEY=VALUE lines from .env into os.environ (no override)."""
    env = Path(".env")
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if v.strip():
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def check_mapping() -> None:
    """Assert the socket -> GPU-index mapping against the dataset README."""
    from huggingface_hub import hf_hub_download

    text = Path(hf_hub_download(REPO, "README.md", repo_type="dataset")).read_text(encoding="utf-8")
    def desc(col: str) -> str:
        m = re.search(rf"\|\s*{col}\s*\|[^|]*\|([^|]*)\|", text)
        assert m, f"{col} not in README"
        return m.group(1)
    ordinals = ["1st", "2nd", "3rd"]
    for k in range(3):
        assert ordinals[k] in desc(f"p0_gpu{k}_power") and "first Power9" in desc(f"p0_gpu{k}_power")
        assert ordinals[k] in desc(f"gpu{k}_core_temp") and "first Power9" in desc(f"gpu{k}_core_temp")
        assert ordinals[k] in desc(f"p1_gpu{k}_power") and "second Power9" in desc(f"p1_gpu{k}_power")
        assert ordinals[k] in desc(f"gpu{k + 3}_core_temp") and "second Power9" in desc(f"gpu{k + 3}_core_temp")
    print("socket -> GPU index mapping matches the dataset README")


def download(days: list[str], raw_dir: Path = RAW_DIR) -> list[Path]:
    from huggingface_hub import hf_hub_download

    load_env()
    raw_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for d in days:
        month = d[:6]
        t0 = time.time()
        p = hf_hub_download(REPO, f"{month}/{d}.parquet", repo_type="dataset",
                            local_dir=str(raw_dir), token=os.environ.get("HF_TOKEN") or None)
        size = Path(p).stat().st_size
        dt = max(time.time() - t0, 1e-6)
        print(f"{d}: {size / 1e9:.2f} GB in {dt:.0f} s ({size / 1e6 / dt:.1f} MB/s)", flush=True)
        paths.append(Path(p))
    return paths


def _raw_files(raw_dir: Path, days: list[str]) -> list[Path]:
    files = [raw_dir / d[:6] / f"{d}.parquet" for d in days]
    missing = [f for f in files if not f.exists()]
    if missing:
        raise SystemExit(f"missing raw files {missing}; run the download stage first")
    return files


def _read_day(path: Path):
    import pyarrow.parquet as pq

    schema = pq.read_schema(path)
    cols = [c for c in RAW_COLUMNS if c in schema.names]
    t = pq.read_table(path, columns=cols)
    df = t.to_pandas()
    df = df.rename(columns=RENAME)
    for c in df.columns:
        if df[c].dtype == np.float64 and c not in ("label", "xid"):
            df[c] = df[c].astype(np.float32)
    return df


def _coverage(g, min_hours: float, cadence_s: float):
    """Longest contiguous run (gaps <= 5 x cadence) of rows with non-null GPU
    and PSU power, returned as (start, end, hours, non_null_frac)."""
    ts = g["timestamp"].to_numpy()
    ok = g[GPU_POWER + PSU_POWER].notna().all(axis=1).to_numpy()
    if len(ts) < 2:
        return None
    dt = np.diff(ts).astype("timedelta64[ms]").astype(np.float64) / 1000.0
    brk = np.concatenate([[0], np.nonzero(dt > 5 * cadence_s)[0] + 1, [len(ts)]])
    best = None
    for a, b in zip(brk[:-1], brk[1:]):
        if b - a < 2:
            continue
        hours = (ts[b - 1] - ts[a]).astype("timedelta64[s]").astype(np.float64) / 3600.0
        frac = ok[a:b].mean()
        if best is None or hours > best[2]:
            best = (a, b, hours, frac)
    return best


def reduce(days: list[str], out_dir: Path = OUT_DIR, raw_dir: Path = RAW_DIR,
           min_hours: float = 72.0, n_nodes: int = 400, n_tuning: int = 60,
           seed: int = 0) -> dict:
    import pandas as pd

    files = _raw_files(raw_dir, days)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp_dir = raw_dir / "_by_host"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    # Pass 1: split each day by host into small per-host-day files so memory stays bounded.
    hosts_seen: set[str] = set()
    for f in files:
        marker = tmp_dir / f"{f.stem}.done"
        if marker.exists():
            hosts_seen.update(json.loads(marker.read_text()))
            continue
        t0 = time.time()
        df = _read_day(f)
        df = df[df["hostname"].astype(str).str.match(HOST_RE)]
        day_hosts = []
        for host, g in df.groupby("hostname", sort=False, observed=True):
            g = g.sort_values("timestamp")
            g.to_parquet(tmp_dir / f"{host}__{f.stem}.parquet", index=False)
            day_hosts.append(str(host))
        marker.write_text(json.dumps(day_hosts))
        hosts_seen.update(day_hosts)
        print(f"split {f.name}: {len(df):,} rows, {len(day_hosts)} hosts, {time.time() - t0:.0f} s", flush=True)
        del df

    # Pass 2: per host, concatenate days and measure contiguous coverage.
    rows = []
    cadences = []
    for host in sorted(hosts_seen):
        parts = sorted(tmp_dir.glob(f"{host}__*.parquet"))
        g = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
        g = g.sort_values("timestamp").drop_duplicates("timestamp")
        if len(g) < 10:
            continue
        cad = float(np.median(np.diff(g["timestamp"].to_numpy()).astype("timedelta64[ms]").astype(np.float64)) / 1000)
        cadences.append(cad)
        cov = _coverage(g, min_hours, cad)
        if cov is None:
            continue
        a, b, hours, frac = cov
        m = HOST_RE.match(host)
        rows.append({"hostname": host, "col": m.group(1), "row": int(m.group(2)),
                     "hours": hours, "non_null": frac, "a": a, "b": b})
    cand = pd.DataFrame(rows)
    elig = cand[(cand["hours"] >= min_hours) & (cand["non_null"] >= 0.90)].copy()
    print(f"{len(cand)} hosts with data; {len(elig)} eligible (>= {min_hours} h contiguous, >= 90% non-null)")

    # Stratified selection: round-robin over (cabinet column, row) strata, seeded.
    rng = np.random.default_rng(seed)
    elig["stratum"] = elig["col"] + elig["row"].astype(str)
    strata = {k: list(rng.permutation(v["hostname"].to_numpy())) for k, v in elig.groupby("stratum")}
    keys = sorted(strata)
    chosen: list[str] = []
    while len(chosen) < n_nodes and any(strata[k] for k in keys):
        for k in rng.permutation(keys):
            if strata[k] and len(chosen) < n_nodes:
                chosen.append(str(strata[k].pop()))

    for host in chosen:
        r = elig.set_index("hostname").loc[host]
        parts = sorted(tmp_dir.glob(f"{host}__*.parquet"))
        g = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
        g = g.sort_values("timestamp").drop_duplicates("timestamp").reset_index(drop=True)
        g = g.iloc[int(r["a"]):int(r["b"])]
        g.to_parquet(out_dir / f"{host}.parquet", index=False)

    perm = list(rng.permutation(sorted(chosen)))
    split = {
        "seed": seed,
        "days": days,
        "source": f"hf://datasets/{REPO}",
        "min_hours": min_hours,
        "tuning": sorted(perm[:n_tuning]),
        "heldout": sorted(perm[n_tuning:]),
        "median_cadence_s": float(np.median(cadences)) if cadences else None,
    }
    (out_dir / "split.json").write_text(json.dumps(split, indent=1))
    print(f"wrote {len(chosen)} nodes: {len(split['tuning'])} tuning, {len(split['heldout'])} held-out")
    return split


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("stage", choices=["download", "reduce", "all", "check-mapping"])
    ap.add_argument("--days", nargs="+", default=DEFAULT_DAYS)
    ap.add_argument("--raw", type=Path, default=RAW_DIR)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    ap.add_argument("--min-hours", type=float, default=72.0)
    ap.add_argument("--nodes", type=int, default=400)
    ap.add_argument("--tuning", type=int, default=60)
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.stage in ("check-mapping", "all"):
        check_mapping()
    if a.stage in ("download", "all"):
        download(a.days, a.raw)
    if a.stage in ("reduce", "all"):
        reduce(a.days, a.out, a.raw, a.min_hours, a.nodes, a.tuning, a.seed)


if __name__ == "__main__":
    main()
