"""Live replay of a real Summit node for the Trust screen (PLAN §5 B4).

The window picked by demo/pick_replay_window.py (demo/replay_window.json and
demo/replay_minutes.parquet) is replayed one 1-minute row per tick, looped. Each tick
runs the tuned divergence detector (the node's own calibration: alpha, beta, gamma,
sigma from the window file; two-sided CUSUM with k and h from artifacts/tamper) on the
*reported* GPU power against the witness PSU power, and accrues GSU (true, reported,
billed). An attack injected with ``inject`` changes the reported channels from the next
tick. On an alarm the replay flags lease L0142 (book.json), whose mark the Book screen
switches to worst case; billing after the alarm runs at the archetype's p95 GSU rate.

GSU: the time-at-temperature/power term per GPU-minute on the V100 trace, mapped to H100
GSU per GPU with the B2 bridge (artifacts/tamper/economics.json), times the base reserve
rate r for dollars.
"""
from __future__ import annotations

import asyncio
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from tools.artifacts import ROOT, param, read_artifact
from wear.gsu import GsuParams, time_at_temp_power_term

DEMO = ROOT / "demo"
KINDS = ("underreport_load", "underreport_heat", "consistent_fake", "drop_data", "replay")


@dataclass
class Attack:
    kind: str
    severity: float


@dataclass
class ReplayState:
    i: int = 0
    s_hi: float = 0.0
    s_lo: float = 0.0
    attack: Attack | None = None
    attack_since: int | None = None
    alarm_latched: bool = False
    alarm_at: int | None = None
    gsu_true: float = 0.0
    gsu_reported: float = 0.0
    gsu_billed: float = 0.0
    flagged: dict = field(default_factory=dict)


class ReplayEngine:
    def __init__(self, window_path: Path = DEMO / "replay_window.json",
                 minutes_path: Path = DEMO / "replay_minutes.parquet"):
        self.window = json.loads(window_path.read_text(encoding="utf-8"))
        self.m = pd.read_parquet(minutes_path)
        f = self.window["fit"]
        self.alpha, self.beta, self.gamma, self.sigma = f["alpha"], f["beta"], f["gamma"], f["sigma"]
        det = self.window["detector"]
        self.k, self.h = float(det["k"]), float(det["h"])
        econ = read_artifact("tamper/economics.json")
        self.ref_median = econ["reference_medians_v100_gsu_per_gpu_hour"][econ["headline_reference"]]
        self.r = econ["base_reserve"]["r_usd_per_gsu"]
        book = read_artifact("book.json")
        self.lease_id = book["replay_lease_id"]
        lease = next(x for x in book["leases"] if x["id"] == self.lease_id)
        arch = {a["id"]: a for a in read_artifact("archetypes.json")["archetypes"]}
        self.p95_gsu_h = arch[lease["archetype"]]["gsu_h_quantiles"]["p95"]
        self.lease = lease
        self.thermal_r = (read_artifact("calibration/thermal.json")["r_c_per_w_median"]
                          if (ROOT / "artifacts/calibration/thermal.json").exists() else 0.09)
        self.params = GsuParams.from_yaml(tdp_w=param("wear_params", "tdp_w.V100"))
        self.state = ReplayState()

    # ---- controls ------------------------------------------------------------------------------
    def inject(self, kind: str, severity: float) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown attack {kind}; one of {KINDS}")
        self.state.attack = Attack(kind, float(severity))
        self.state.attack_since = self.state.i
        return {"ok": True, "attack": {"kind": kind, "severity": severity}, "from_tick": self.state.i}

    def reset(self) -> dict:
        s = self.state
        s.attack, s.attack_since, s.alarm_latched, s.alarm_at = None, None, False, None
        s.s_hi = s.s_lo = 0.0
        s.flagged = {}
        return {"ok": True}

    # ---- one tick ------------------------------------------------------------------------------
    def _reported(self, row: pd.Series) -> tuple[np.ndarray, np.ndarray]:
        p = np.array([row[f"gpu{g}_power"] for g in range(6)], dtype=float)
        t = np.array([row[f"gpu{g}_core_temp"] for g in range(6)], dtype=float)
        a = self.state.attack
        if a is None:
            return p, t
        if a.kind == "underreport_load":
            return p * a.severity, t
        if a.kind == "underreport_heat":
            return p, t - a.severity
        if a.kind == "consistent_fake":
            return p * a.severity, t - self.thermal_r * (1 - a.severity) * p
        if a.kind == "drop_data":
            return np.full(6, np.nan), np.full(6, np.nan)
        if a.kind == "replay":
            old = self.m.iloc[(self.state.i - 30) % len(self.m)]
            return (np.array([old[f"gpu{g}_power"] for g in range(6)], dtype=float),
                    np.array([old[f"gpu{g}_core_temp"] for g in range(6)], dtype=float))
        return p, t

    def _gsu_h100(self, temps: np.ndarray, powers: np.ndarray) -> float:
        """H100-equivalent GSU per GPU for one minute."""
        v100 = sum(time_at_temp_power_term(np.array([temps[g]]), np.array([powers[g]]), np.array([1 / 60]),
                                           self.params) for g in range(6) if np.isfinite(temps[g]))
        return v100 / 6.0 / self.ref_median

    def tick(self) -> dict:
        s = self.state
        row = self.m.iloc[s.i % len(self.m)]
        p_true = np.array([row[f"gpu{g}_power"] for g in range(6)], dtype=float)
        t_true = np.array([row[f"gpu{g}_core_temp"] for g in range(6)], dtype=float)
        p_rep, t_rep = self._reported(row)
        reported_sum = float(np.sum(p_rep)) if np.isfinite(p_rep).all() else None
        psu, cpu = float(row["psu"]), float(row["cpu_sum"])
        alarm = False
        if reported_sum is None:                                         # gap: witness present, meter silent
            pred, z = None, None
            alarm = True
        else:
            pred = self.alpha + self.beta * reported_sum + self.gamma * cpu
            z = (psu - pred) / self.sigma
            s.s_hi = max(0.0, s.s_hi + z - self.k)
            s.s_lo = max(0.0, s.s_lo - z - self.k)
            if s.s_hi > self.h or s.s_lo > self.h:
                alarm = True
                s.s_hi = s.s_lo = 0.0
        stat = max(s.s_hi, s.s_lo)
        if alarm and not s.alarm_latched:
            s.alarm_latched, s.alarm_at = True, s.i
            s.flagged[self.lease_id] = {"since_tick": s.i, "reason": "tamper alarm: power divergence"
                                        if reported_sum is not None else "tamper alarm: data gap"}
        g_true = self._gsu_h100(t_true, p_true)
        g_rep = self._gsu_h100(t_rep, p_rep) if reported_sum is not None else 0.0
        s.gsu_true += g_true
        s.gsu_reported += g_rep
        s.gsu_billed += max(g_rep, self.p95_gsu_h / 60.0) if s.alarm_latched else g_rep
        out = {
            "tick": s.i, "t": str(row["timestamp"]) if "timestamp" in row else None,
            "true_gpu_w": float(np.sum(p_true)), "reported_gpu_w": reported_sum,
            "witness_psu_w": psu, "predicted_psu_w": pred, "z": z, "cusum": stat, "h": self.h,
            "alarm": alarm, "alarm_latched": s.alarm_latched,
            "alarm_delay_ticks": (s.alarm_at - s.attack_since + 1) if (s.alarm_at is not None and s.attack_since is not None
                                                                     and s.alarm_at >= s.attack_since) else None,
            "attack": None if s.attack is None else {"kind": s.attack.kind, "severity": s.attack.severity},
            "gsu_true": s.gsu_true, "gsu_reported": s.gsu_reported, "gsu_billed": s.gsu_billed,
            "gsu_hidden": max(0.0, s.gsu_true - s.gsu_reported) if not s.alarm_latched
            else max(0.0, s.gsu_true - s.gsu_billed),
            "usd_hidden": self.r * max(0.0, s.gsu_true - (s.gsu_billed if s.alarm_latched else s.gsu_reported)),
            "lease_flag": self.lease_id if self.lease_id in s.flagged else None,
        }
        s.i += 1
        return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in out.items()}

    def info(self) -> dict:
        w = self.window
        return {"node": w["host"], "start_time": w.get("start_time"), "length_min": w["length_min"],
                "load_frac_mean": w["load_frac_mean"], "k": self.k, "h": self.h, "sigma_w": self.sigma,
                "lease_id": self.lease_id, "lease": {k: self.lease[k] for k in ("lessee", "archetype", "mark",
                                                                                 "mark_worst_case", "ltv", "ltv_worst_case")},
                "p95_gsu_h": self.p95_gsu_h, "r_usd_per_gsu": self.r, "test_delays_min": w["delays_min"],
                "source": w["source"]}

    def status(self) -> dict:
        s = self.state
        return {"tick": s.i, "alarm_latched": s.alarm_latched, "flagged": s.flagged,
                "attack": None if s.attack is None else {"kind": s.attack.kind, "severity": s.attack.severity}}


class ReplayHub:
    """One shared replay clock; every SSE client receives the same ticks."""

    def __init__(self, engine: ReplayEngine):
        self.engine = engine
        self.subscribers: set[asyncio.Queue] = set()
        self.speed = 60.0
        self.task: asyncio.Task | None = None

    async def _run(self) -> None:
        while self.subscribers:
            msg = self.engine.tick()
            for q in list(self.subscribers):
                if q.full():
                    q.get_nowait()
                q.put_nowait(msg)
            await asyncio.sleep(60.0 / self.speed)
        self.task = None

    def subscribe(self, speed: float) -> asyncio.Queue:
        self.speed = max(1.0, float(speed))
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        self.subscribers.add(q)
        if self.task is None:
            self.task = asyncio.get_event_loop().create_task(self._run())
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.subscribers.discard(q)
