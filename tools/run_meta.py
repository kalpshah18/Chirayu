"""Writes artifacts/meta.json at the end of ``make finale`` (PLAN §5 D1).

Lists every JSON artifact with its own meta (run_id, created_at, config_hash, seed),
flags artifacts reused from an earlier run (cached tamper evaluation, archetypes on a
clone without the raw extracts) and fails if any JSON artifact lacks a meta block.
"""
from __future__ import annotations

import json
import sys

from tools.artifacts import ARTIFACTS, config_hash, git_sha, run_id, write_artifact


def collect() -> tuple[list[dict], list[str]]:
    rows, missing = [], []
    rid = run_id()
    for path in sorted(ARTIFACTS.rglob("*.json")):
        rel = path.relative_to(ARTIFACTS).as_posix()
        if rel == "meta.json":
            continue
        try:
            body = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            missing.append(rel)
            continue
        m = body.get("meta") if isinstance(body, dict) else None
        if not m:
            missing.append(rel)
            continue
        rows.append({"artifact": rel, "run_id": m.get("run_id"), "created_at": m.get("created_at"),
                     "config_hash": m.get("config_hash"), "seed": m.get("seed"),
                     "this_run": m.get("run_id") == rid, "inputs": m.get("inputs", [])})
    return rows, missing


def main() -> int:
    rows, missing = collect()
    cfg = config_hash()
    out = {"run_id": run_id(), "git_sha": git_sha(), "config_hash": cfg, "n_artifacts": len(rows),
           "artifacts": rows,
           "reused_from_earlier_runs": [r["artifact"] for r in rows if not r["this_run"]],
           "config_hash_mismatch": [r["artifact"] for r in rows if r["config_hash"] != cfg],
           "missing_meta": missing}
    write_artifact("meta.json", out, seed=None, inputs=["artifacts/**/*.json"])
    print(f"{len(rows)} artifacts; {len(out['reused_from_earlier_runs'])} reused from earlier runs; "
          f"{len(out['config_hash_mismatch'])} with an older config hash")
    if missing:
        print("artifacts without a meta block:", ", ".join(missing))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
