"""Money metric for the tamper evaluation (PLAN §4.5 B2).

For each held-out attack event (artifacts/tamper/per_event.parquet):

    hidden GSU before the first alarm = GSU(true) - GSU(reported) over [start, alarm]
    (V100 GSU per GPU; the whole 6 h window if no alarm fires)

mapped to H100 GSU with the relative-stress bridge of §4.6 (GSU / median GSU/h of the
reference population, x 1.0 H100 GSU/h), then multiplied by the base-case reserve rate
r (USD per GSU, risk/pricing.py at 1.0 GSU/h, 36 months, m_bar 0.40) -> $ evaded per event.

Two reference populations for the median:
- Summit fleet (median clean GSU/h per GPU on the held-out nodes, mostly idle): larger
  H100 GSU per hidden V100 GSU, so larger $ evaded. Used for the headline (conservative
  for the claim "cheating doesn't pay").
- Supercloud jobs (median job GSU/h, artifacts/archetypes.json bridge): reported alongside.

Reported per attack: median, p95 and mean $ evaded per GPU-event, and as % of the
monthly reserve bill at 1.0 GSU/h. Writes artifacts/tamper/economics.json.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from risk.pricing import default_inputs, price_archetype
from tools.artifacts import ARTIFACTS, read_artifact, write_artifact


def base_reserve() -> dict:
    p = price_archetype(default_inputs(), 1.0)
    return {"r_usd_per_gsu": p["r"], "reserve_month_usd": p["reserve_m"], "gsu_month": p["gsu_month"],
            "basis": "1.0 H100 GSU/h, 36 months, m_bar 0.40 (risk/pricing.py)"}


def main() -> dict:
    ev = pd.read_parquet(ARTIFACTS / "tamper" / "per_event.parquet")
    summary = read_artifact("tamper/summary.json")
    bridge = read_artifact("archetypes.json")["bridge"]
    refs = {"summit_fleet": float(summary["median_clean_gsu_per_gpu_hour_v100"]),
            "supercloud_jobs": float(bridge["median_gsu_per_hour_v100"])}
    headline_ref = max(refs, key=lambda k: 1.0 / refs[k])          # the smaller median = larger $ evaded
    base = base_reserve()
    r, bill = base["r_usd_per_gsu"], base["reserve_month_usd"]

    rows = []
    for label, g in ev.groupby("label", sort=False):
        row = {"label": label, "kind": g["kind"].iloc[0], "severity": float(g["severity"].iloc[0]),
               "n_events": int(len(g)), "det_window": float(g["det_window"].mean()),
               "det_1h": float(g["det_1h"].mean())}
        ok = np.isfinite(g["hidden_gsu_v100_before_alarm"]) & np.isfinite(g["hidden_gsu_v100_window"])
        row["n_events_without_gsu"] = int((~ok).sum())   # an event whose window had no finite GSU (data gap)
        g = g[ok]
        for ref, med in refs.items():
            usd = np.maximum(g["hidden_gsu_v100_before_alarm"].to_numpy(), 0.0) / med * r
            usd_win = np.maximum(g["hidden_gsu_v100_window"].to_numpy(), 0.0) / med * r
            row[ref] = {"usd_median": float(np.median(usd)), "usd_p95": float(np.quantile(usd, 0.95)),
                        "usd_mean": float(usd.mean()), "usd_max": float(usd.max()),
                        "pct_monthly_reserve_median": 100 * float(np.median(usd)) / bill,
                        "pct_monthly_reserve_p95": 100 * float(np.quantile(usd, 0.95)) / bill,
                        "usd_window_if_undetected_mean": float(usd_win.mean()),
                        "hidden_h100_gsu_median": float(np.median(usd) / r) if r else None}
        h = row[headline_ref]
        row.update({"usd_evaded_median": h["usd_median"], "usd_evaded_p95": h["usd_p95"],
                    "pct_monthly_bill": h["pct_monthly_reserve_p95"], "pct_monthly_bill_median": h["pct_monthly_reserve_median"]})
        rows.append(row)

    edges = list(range(0, 361, 10))
    delays = {}
    for lab in ("underreport_load k=0.6", "underreport_load k=0.8", "underreport_load k=0.9"):
        d = ev.loc[ev["label"] == lab, "delay_min"].dropna().to_numpy(float)
        counts, _ = np.histogram(d, bins=edges)
        delays[lab] = {"counts": counts.astype(int).tolist(), "n_detected": int(len(d)),
                       "n_events": int((ev["label"] == lab).sum())}
    out = {
        "delay_histogram": {"edges_min": edges, "by_attack": delays},
        "base_reserve": base,
        "reference_medians_v100_gsu_per_gpu_hour": refs,
        "headline_reference": headline_ref,
        "unit": "USD per GPU per attack event (6 h window; a Summit node has 6 GPUs)",
        "by_attack": rows,
        "method": ("Hidden GSU before the first alarm (true - reported, V100 GSU per GPU) / reference median V100 "
                   "GSU/h x 1.0 H100 GSU/h x base reserve rate r. Negative hidden GSU counts as 0. Headline uses "
                   "the reference that gives the larger $ (conservative)."),
    }
    write_artifact("tamper/economics.json", out, seed=None,
                   inputs=["artifacts/tamper/per_event.parquet", "artifacts/tamper/summary.json",
                           "artifacts/archetypes.json", "configs/risk_params.yaml"])
    print(f"r = ${r:.4f}/GSU, monthly reserve bill at 1.0 GSU/h = ${bill:.2f}; headline reference {headline_ref}")
    for row in rows:
        h = row[headline_ref]
        print(f"{row['label']:24s} det {row['det_window']:.2f}  $ median {h['usd_median']:.4f}  p95 {h['usd_p95']:.4f}"
              f"  ({h['pct_monthly_reserve_p95']:.3f}% of monthly bill)")
    return out


if __name__ == "__main__":
    main()
