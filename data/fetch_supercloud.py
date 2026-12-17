"""MIT Supercloud labelled GPU jobs (finale plan, task A2).

Layout, read from the bucket README (``datacenter-challenge/202201/README.md``):
``gpu/<NNNN>/<jobid>-r<run>-n<node>.csv`` holds ``nvidia-smi`` samples at
100 ms for every GPU of one node of one job (``gpu_index`` column), and
``labelled_jobids.csv`` maps 3,425 Slurm job ids to the DNN model trained.
The bucket is public: everything is read unsigned (``--no-sign-request``).

Steps:
1. Fetch README, LICENSE, ``labelled_jobids.csv``, ``labelled_job_stats.csv``
   and ``tres-mapping.txt`` into ``data/raw/supercloud``.
2. List ``gpu/`` (cached in ``gpu_listing.csv``) and match file names to the
   labelled job ids.
3. Pick ~400 jobs, stratified by label (seeded), total download <= 15 GB.
4. Resample each job to 1 s per (node, GPU): mean for power and utilisation,
   max for temperatures. Write ``data/reduced/supercloud/<jobid>.parquet`` and
   ``index.csv`` (job id, label, duration, GPU count, file).

Usage:
    python -m data.fetch_supercloud --jobs 400 --max-gb 15
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import time
from pathlib import Path

import numpy as np
import pandas as pd

BUCKET = "mit-supercloud-dataset"
PREFIX = "datacenter-challenge/202201/"
RAW = Path("data/raw/supercloud")
OUT = Path("data/reduced/supercloud")
META_FILES = ["README.md", "LICENSE", "labelled_jobids.csv", "labelled_job_stats.csv", "tres-mapping.txt"]

MEAN_COLS = ["power_draw_W", "utilization_gpu_pct", "utilization_memory_pct", "memory_used_MiB",
             "clocks_current_sm_MHz", "power_limit_W"]
MAX_COLS = ["temperature_gpu", "temperature_memory"]


def _s3():
    import boto3
    from botocore import UNSIGNED
    from botocore.config import Config

    return boto3.client("s3", config=Config(signature_version=UNSIGNED, max_pool_connections=32))


def fetch_meta(raw: Path = RAW) -> None:
    s3 = _s3()
    raw.mkdir(parents=True, exist_ok=True)
    for f in META_FILES:
        dst = raw / f
        if not dst.exists():
            s3.download_file(BUCKET, PREFIX + f, str(dst))
    print("metadata files in", raw)


def gpu_listing(raw: Path = RAW) -> pd.DataFrame:
    cache = raw / "gpu_listing.csv"
    if cache.exists():
        return pd.read_csv(cache, dtype={"job": str})
    s3 = _s3()
    rows = []
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix=PREFIX + "gpu/"):
        for o in page.get("Contents", []):
            name = o["Key"].rsplit("/", 1)[-1]
            if name.endswith(".csv"):
                rows.append((o["Key"], int(o["Size"]), name.split("-")[0]))
    df = pd.DataFrame(rows, columns=["key", "size", "job"])
    df.to_csv(cache, index=False)
    return df


def select_jobs(listing: pd.DataFrame, labels: pd.DataFrame, n_jobs: int, max_gb: float,
                seed: int) -> pd.DataFrame:
    files = listing.merge(labels, left_on="job", right_on="id_job")
    per_job = files.groupby(["job", "model"], as_index=False).agg(size=("size", "sum"), n_files=("key", "size"))
    rng = np.random.default_rng(seed)
    models = sorted(per_job["model"].unique())
    quota = int(np.ceil(n_jobs / len(models)))
    budget = max_gb * 1e9
    picks = []
    for m in models:
        cand = per_job[per_job["model"] == m].sample(frac=1.0, random_state=int(rng.integers(1 << 31)))
        # Jobs larger than a per-job ceiling would eat the budget; skip them (logged in index).
        cand = cand[cand["size"] <= budget / n_jobs * 4]
        picks.append(cand.head(quota))
    sel = pd.concat(picks).sample(frac=1.0, random_state=seed)
    sel = sel[sel["size"].cumsum() <= budget].head(n_jobs)
    return sel


def _resample_job(job: str, keys: list[str], s3, tmp: Path) -> pd.DataFrame | None:
    frames = []
    for key in keys:
        node = key.rsplit("-n", 1)[-1].removesuffix(".csv")
        local = tmp / key.rsplit("/", 1)[-1]
        if not local.exists():
            s3.download_file(BUCKET, key, str(local))
        df = pd.read_csv(local)
        local.unlink()
        if "timestamp" not in df.columns or df.empty:
            continue
        df["ts"] = pd.to_datetime(df["timestamp"], unit="s").dt.floor("1s")
        cols_mean = [c for c in MEAN_COLS if c in df.columns]
        cols_max = [c for c in MAX_COLS if c in df.columns]
        for c in cols_mean + cols_max:
            df[c] = pd.to_numeric(df[c], errors="coerce")
        g = df.groupby(["gpu_index", "ts"])
        r = pd.concat([g[cols_mean].mean(), g[cols_max].max()], axis=1).reset_index()
        r.insert(0, "node", node)
        frames.append(r)
    if not frames:
        return None
    out = pd.concat(frames, ignore_index=True).rename(columns={"ts": "timestamp"})
    for c in out.columns:
        if out[c].dtype == np.float64:
            out[c] = out[c].astype(np.float32)
    return out


def fetch(n_jobs: int = 400, max_gb: float = 15.0, seed: int = 0, workers: int = 8,
          raw: Path = RAW, out: Path = OUT) -> pd.DataFrame:
    fetch_meta(raw)
    labels = pd.read_csv(raw / "labelled_jobids.csv", dtype={"id_job": str})
    listing = gpu_listing(raw)
    sel = select_jobs(listing, labels, n_jobs, max_gb, seed)
    print(f"selected {len(sel)} jobs over {sel['model'].nunique()} labels, {sel['size'].sum() / 1e9:.2f} GB", flush=True)
    keys_by_job = listing[listing["job"].isin(sel["job"])].groupby("job")["key"].apply(list).to_dict()
    out.mkdir(parents=True, exist_ok=True)
    tmp = raw / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    s3 = _s3()
    label_of = dict(zip(sel["job"], sel["model"], strict=True))

    def work(job: str) -> dict | None:
        dst = out / f"{job}.parquet"
        if dst.exists():
            r = pd.read_parquet(dst)
        else:
            r = _resample_job(job, keys_by_job[job], s3, tmp)
            if r is None:
                return None
            r.to_parquet(dst, index=False)
        dur = (r["timestamp"].max() - r["timestamp"].min()).total_seconds()
        return {"job": job, "label": label_of[job], "duration_s": dur,
                "n_gpus": int(r.groupby(["node", "gpu_index"]).ngroups), "file": dst.name}

    rows = []
    t0 = time.time()
    with cf.ThreadPoolExecutor(workers) as ex:
        futs = {ex.submit(work, j): j for j in sel["job"]}
        for i, fu in enumerate(cf.as_completed(futs), 1):
            try:
                res = fu.result()
            except Exception as e:  # noqa: BLE001 - one bad file must not stop the fetch; it is logged
                print(f"job {futs[fu]} failed: {e}", flush=True)
                continue
            if res:
                rows.append(res)
            if i % 25 == 0:
                print(f"{i}/{len(futs)} jobs, {time.time() - t0:.0f} s", flush=True)
    index = pd.DataFrame(rows).sort_values(["label", "job"])
    index.to_csv(out / "index.csv", index=False)
    print(f"wrote {len(index)} jobs, {index['label'].nunique()} labels to {out}")
    return index


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jobs", type=int, default=400)
    ap.add_argument("--max-gb", type=float, default=15.0)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    fetch(a.jobs, a.max_gb, a.seed, a.workers)


if __name__ == "__main__":
    main()
