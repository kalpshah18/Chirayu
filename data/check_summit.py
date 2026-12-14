"""Checks the reduced Summit extract (PLAN §5 A1 step 6).

Prints node count, median hours per node, sampling cadence, null rate per
column, share of rows whose node_state is not normal, and the date range.
Writes the same numbers to ``artifacts/data/summit_check.json``.

``--soft`` (used by ``make finale``): if the extract is absent (a clean clone
without the 7 GB download), print that and exit 0; downstream steps then use
their cached artifacts.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from tools.artifacts import write_artifact

DIR = Path("data/reduced/summit")
NORMAL_STATES = {"Powered On"}


def check(directory: Path = DIR) -> dict:
    split = json.loads((directory / "split.json").read_text())
    files = sorted(directory.glob("*.parquet"))
    hours, cadence, nulls, abnormal, rows = [], [], [], 0, 0
    tmin, tmax = None, None
    for f in files:
        df = pd.read_parquet(f)
        ts = df["timestamp"]
        hours.append((ts.iloc[-1] - ts.iloc[0]).total_seconds() / 3600)
        cadence.append(float(np.median(np.diff(ts.to_numpy()).astype("timedelta64[ms]").astype(float)) / 1000))
        nulls.append(df.isna().mean())
        abnormal += int((~df["node_state"].isin(NORMAL_STATES)).sum())
        rows += len(df)
        tmin = ts.iloc[0] if tmin is None else min(tmin, ts.iloc[0])
        tmax = ts.iloc[-1] if tmax is None else max(tmax, ts.iloc[-1])
    null_rate = pd.concat(nulls, axis=1).mean(axis=1).sort_index()
    out = {
        "n_nodes": len(files),
        "n_tuning": len(split["tuning"]),
        "n_heldout": len(split["heldout"]),
        "median_hours_per_node": float(np.median(hours)),
        "min_hours_per_node": float(np.min(hours)),
        "median_cadence_s": float(np.median(cadence)),
        "rows": rows,
        "pct_rows_node_state_not_normal": 100.0 * abnormal / rows,
        "date_range": [str(tmin), str(tmax)],
        "days": split["days"],
        "null_rate_by_column": {k: float(v) for k, v in null_rate.items()},
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=DIR)
    ap.add_argument("--soft", action="store_true")
    a = ap.parse_args()
    if not (a.dir / "split.json").exists():
        msg = f"no reduced Summit extract in {a.dir}; run `python -m data.fetch_summit all`"
        if a.soft:
            print(msg + " (soft check: cached tamper artifacts will be used)")
            return 0
        print(msg)
        return 1
    out = check(a.dir)
    for k, v in out.items():
        if k != "null_rate_by_column":
            print(f"{k}: {v}")
    print("null rate per column:")
    for k, v in out["null_rate_by_column"].items():
        print(f"  {k:<18} {v:.4f}")
    write_artifact("data/summit_check.json", out, seed=None, inputs=[str(a.dir / "split.json")])
    ok = out["n_nodes"] >= 360 and out["median_hours_per_node"] >= 72 and out["n_heldout"] >= 200
    print("ACCEPT" if ok else "BELOW TARGET (see DECISIONS.md)")
    return 0 if ok or a.soft else 1


if __name__ == "__main__":
    sys.exit(main())
