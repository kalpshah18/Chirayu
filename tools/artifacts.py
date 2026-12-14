"""Config access and artifact writing shared by every finale step (PLAN §5 conventions).

Every artifact JSON carries a ``meta`` block: run_id, git_sha, created_at,
config_hash, seed, inputs. ``run_id`` is ``<git_sha[:7]>-<config_hash[:8]>``
unless ``CHIRAYU_RUN_ID`` is set, so all steps of one ``make finale`` share it.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]
CONFIG_DIR = ROOT / "configs"
ARTIFACTS = ROOT / "artifacts"


@cache
def load_config(name: str) -> dict:
    return yaml.safe_load((CONFIG_DIR / f"{name}.yaml").read_text(encoding="utf-8"))


def param(name: str, dotted: str) -> Any:
    """Value of a parameter leaf, e.g. param("risk_params", "lease.annual_yield")."""
    node: Any = load_config(name)
    for part in dotted.split("."):
        node = node[part]
    if isinstance(node, dict) and "value" in node:
        return node["value"]
    return node


def config_hash() -> str:
    h = hashlib.sha256()
    for p in sorted(CONFIG_DIR.glob("*.yaml")):
        h.update(p.name.encode())
        h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def git_sha() -> str:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True)
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run_id() -> str:
    return os.environ.get("CHIRAYU_RUN_ID") or f"{git_sha()[:7]}-{config_hash()[:8]}"


def meta(seed: int | None, inputs: list[str]) -> dict:
    return {
        "run_id": run_id(),
        "git_sha": git_sha(),
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "config_hash": config_hash(),
        "seed": seed,
        "inputs": [str(x).replace("\\", "/") for x in inputs],
    }


def _default(o: Any) -> Any:
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, Path):
        return o.as_posix()
    raise TypeError(f"not JSON serialisable: {type(o)}")


def write_artifact(rel_path: str, payload: dict, seed: int | None, inputs: list[str]) -> Path:
    path = ARTIFACTS / rel_path
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"meta": meta(seed, inputs), **payload}
    path.write_text(json.dumps(body, indent=1, default=_default, allow_nan=False), encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT).as_posix()}")
    return path


def read_artifact(rel_path: str) -> dict:
    return json.loads((ARTIFACTS / rel_path).read_text(encoding="utf-8"))


def artifact_exists(rel_path: str) -> bool:
    return (ARTIFACTS / rel_path).exists()
