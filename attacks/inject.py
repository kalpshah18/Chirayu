"""Attack injection on real replayed Summit telemetry (PLAN §4.5).

Each attack rewrites what the lessee's meter *reports* over [start, end);
the witness channel (PSU input power) is never touched, because the lessee
does not control it. Works on any frame with ``gpu{i}_power`` and
``gpu{i}_core_temp`` columns (raw 10 s or 1-minute means); when a
``gpu_sum`` column is present (1-minute frames from
``ledger.divergence.resample_minutes``) it is recomputed.

Start times are chosen by the caller (eval/tamper_eval.py draws them at
random per node and attack, seeded, >= 2 h after calibration ends) and the
duration is 6 h.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

AttackKind = Literal[
    "underreport_load", "underreport_heat", "consistent_fake", "drop_data", "replay", "swap_identity"
]


@dataclass(frozen=True)
class AttackSpec:
    kind: AttackKind
    severity: float  # k (reported = k x true) for load/fake; degrees C for heat; unused otherwise

    @property
    def label(self) -> str:
        if self.kind in ("underreport_load", "consistent_fake"):
            return f"{self.kind} k={self.severity:g}"
        if self.kind == "underreport_heat":
            return f"{self.kind} -{self.severity:g}C"
        return self.kind


ATTACK_GRID: list[AttackSpec] = [
    *(AttackSpec("underreport_load", k) for k in (0.9, 0.8, 0.6)),
    *(AttackSpec("underreport_heat", d) for d in (3.0, 5.0, 10.0)),
    AttackSpec("consistent_fake", 0.8),
    AttackSpec("drop_data", 0.0),
    AttackSpec("replay", 0.0),
    AttackSpec("swap_identity", 0.0),
]


def gpu_cols(df: pd.DataFrame, suffix: str) -> list[str]:
    return sorted(c for c in df.columns if c.startswith("gpu") and c.endswith(suffix) and c[3:-len(suffix)].isdigit())


def inject(df: pd.DataFrame, spec: AttackSpec, start: int, end: int, rng: np.random.Generator | None = None,
           thermal_slope_c_per_w: dict[str, float] | None = None,
           donor: pd.DataFrame | None = None) -> tuple[pd.DataFrame, np.ndarray]:
    """Returns (attacked copy, mask of attacked rows).

    ``thermal_slope_c_per_w`` maps a power column to the steady-state dT/dP of that GPU
    (fitted on calibration data); ``consistent_fake`` lowers temperature by that slope
    times the hidden power, the attacker's best attempt at a self-consistent lie.
    ``donor`` is another device's frame for ``swap_identity`` (default: a shuffle of this one).
    """
    rng = rng or np.random.default_rng(0)
    out = df.copy()
    n = len(out)
    start, end = max(0, int(start)), min(n, int(end))
    mask = np.zeros(n, dtype=bool)
    mask[start:end] = True
    pcols, tcols = gpu_cols(out, "_power"), gpu_cols(out, "_core_temp")
    sl = slice(start, end)

    if spec.kind == "underreport_load":
        for c in pcols:
            out.iloc[sl, out.columns.get_loc(c)] = out[c].to_numpy()[sl] * spec.severity
    elif spec.kind == "underreport_heat":
        for c in tcols:
            out.iloc[sl, out.columns.get_loc(c)] = out[c].to_numpy()[sl] - spec.severity
    elif spec.kind == "consistent_fake":
        k = spec.severity
        for pc, tc in zip(pcols, tcols, strict=True):
            p = out[pc].to_numpy()[sl]
            slope = (thermal_slope_c_per_w or {}).get(pc, 15.8 / 62.0)
            out.iloc[sl, out.columns.get_loc(pc)] = p * k
            out.iloc[sl, out.columns.get_loc(tc)] = out[tc].to_numpy()[sl] - slope * p * (1 - k)
    elif spec.kind == "drop_data":
        for c in pcols + tcols:
            out.iloc[sl, out.columns.get_loc(c)] = np.nan
    elif spec.kind == "replay":
        length = end - start
        src = max(0, start - length)
        for c in pcols + tcols:
            vals = out[c].to_numpy()
            out.iloc[sl, out.columns.get_loc(c)] = vals[src:src + length][: length]
    elif spec.kind == "swap_identity":
        for c in pcols + tcols:
            if donor is not None and c in donor:
                vals = donor[c].to_numpy()[sl]
            else:
                vals = out[c].to_numpy()[rng.permutation(np.arange(start, end))]
            out.iloc[sl, out.columns.get_loc(c)] = vals
    else:
        raise ValueError(f"unknown attack kind: {spec.kind}")

    if "gpu_sum" in out.columns:
        out["gpu_sum"] = out[pcols].sum(axis=1, min_count=len(pcols))
    return out, mask
