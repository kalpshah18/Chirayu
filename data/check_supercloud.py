"""Checks the reduced MIT Supercloud extract (PLAN §5 A2 acceptance).

Prints job count, labels, jobs per label, GPU-hours, duration quantiles and whether every
job has temperature and power columns. Writes ``artifacts/data/supercloud_check.json``.
Accept when >= 300 jobs, >= 3 labels, each with temperature and power columns.

``--soft`` (used by ``make finale``): if the extract is absent, print that and exit 0;
downstream steps then use the committed archetype artifact.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from tools.artifacts import write_artifact

DIR = Path("data/reduced/supercloud")
NEEDED = {"temperature_gpu", "power_draw_W"}


def check(directory: Path = DIR) -> dict:
    idx = pd.read_csv(directory / "index.csv")
    have, rows, gpu_hours = [], 0, 0.0
    for f in idx["file"]:
        path = directory / f
        if not path.exists():
            have.append(False)
            continue
        md = pq.ParquetFile(path)
        cols = set(md.schema_arrow.names)
        have.append(NEEDED <= cols)
        n = md.metadata.num_rows
        rows += n
        gpu_hours += n / 3600.0                                         # 1 s rows per (node, GPU)
    idx["ok"] = have
    per_label = idx.groupby("label").size().sort_values(ascending=False)
    return {
        "n_jobs": int(len(idx)), "n_jobs_with_temp_and_power": int(idx["ok"].sum()),
        "n_labels": int(idx["label"].nunique()), "jobs_per_label": {k: int(v) for k, v in per_label.items()},
        "rows": int(rows), "gpu_hours": float(gpu_hours), "cadence_s": 1.0,
        "duration_h_quantiles": {q: float(np.quantile(idx["duration_s"] / 3600, float(q)))
                                 for q in ("0.05", "0.5", "0.95")},
        "n_gpus_distribution": {int(k): int(v) for k, v in idx["n_gpus"].value_counts().sort_index().items()},
        "card": "V100 PCIe 32 GB, 250 W TDP",
        "licence": "CC BY-NC-ND 4.0 (aggregates only are committed)",
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=DIR)
    ap.add_argument("--soft", action="store_true")
    a = ap.parse_args()
    if not (a.dir / "index.csv").exists():
        msg = f"no reduced Supercloud extract in {a.dir}; run `python -m data.fetch_supercloud`"
        if a.soft:
            print(msg + " (soft check: the committed artifacts/archetypes.json will be used)")
            return 0
        print(msg)
        return 1
    out = check(a.dir)
    for k, v in out.items():
        print(f"{k}: {v}")
    write_artifact("data/supercloud_check.json", out, seed=None, inputs=[str(a.dir / "index.csv")])
    ok = out["n_jobs_with_temp_and_power"] >= 300 and out["n_labels"] >= 3
    print("ACCEPT" if ok else "BELOW TARGET (see DECISIONS.md)")
    return 0 if ok or a.soft else 1


if __name__ == "__main__":
    sys.exit(main())
