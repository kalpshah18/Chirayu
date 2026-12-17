"""C7 market snapshot (PLAN §5 C7): India vs US H100 rental basis, one date, no time series.

Reads data/market/snapshot_2026-12.csv (a manual snapshot of public list prices, each row with
its URL and access date) and the RBI/FBIL reference rate, compares the median Indian on-demand
list price with the Silicon Data H100 neo-cloud index (Appendix A), and writes artifacts/market.json.
The hedge panel shows the method only: no hedge ratio is estimated from one snapshot.
"""
from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from tools.artifacts import ROOT, write_artifact

SNAPSHOT = ROOT / "data" / "market" / "snapshot_2026-12.csv"
RBI = {"inr_per_usd": 92.1225, "date": "2026-12-14", "source": "RBI home page, FBIL reference rate as at 1:00 pm",
       "url": "https://www.rbi.org.in/home.aspx"}
US_INDEX = {"usd_per_gpu_hr": 3.19, "date": "2026-12-08", "name": "Silicon Data H100 neo-cloud index",
            "url": "https://www.silicondata.com/products/silicon-index?gpu=b200", "source": "PLAN Appendix A"}


def main() -> int:
    df = pd.read_csv(SNAPSHOT)
    india = df[(df["in_india_median"] == "yes")].copy()
    india["usd_per_gpu_hr"] = india["per_gpu_hr_local"] / RBI["inr_per_usd"]
    glob = df[(df["country"] != "IN") & (df["on_demand_per_gpu_hr"] == "yes")]
    med_inr = float(np.median(india["per_gpu_hr_local"]))
    med_usd = med_inr / RBI["inr_per_usd"]
    out = {
        "date": "2026-12-14",
        "india": {"median_inr_per_gpu_hr": med_inr, "median_usd_per_gpu_hr": med_usd, "n_providers": int(len(india)),
                  "providers": [{"provider": r.provider, "variant": r.variant, "inr_per_gpu_hr": float(r.per_gpu_hr_local),
                                 "usd_per_gpu_hr": float(r.usd_per_gpu_hr), "url": r.url, "includes_tax": r.includes_tax}
                                for r in india.itertuples()],
                  "rule": "public on-demand per-GPU-hour list prices from India-based providers; committed, term-unclear "
                          "and monthly-only prices recorded in the CSV but excluded"},
        "fx": RBI,
        "us_index": US_INDEX,
        "basis_pct": 100.0 * (med_usd / US_INDEX["usd_per_gpu_hr"] - 1.0),
        "global_list_median_usd_per_gpu_hr": float(np.median(glob["per_gpu_hr_local"])),
        "n_global_list_prices": int(len(glob)),
        "caveats": ["List prices (asking), not transacted rents; the index is a market rate, so list-vs-index overstates "
                    "the basis", "Indian prices exclude GST where the provider says so; others do not state tax",
                    "One date: a snapshot, not a time series"],
        "hedge": {"method": "minimum-variance hedge ratio h* = rho * sigma_V / sigma_F (V: Indian rent or residual, "
                            "F: index future)",
                  "status": "Compute futures from CME (Silicon Data index) and ICE (Ornn index) are announced and awaiting "
                            "CFTC approval; CME's launch date is TBD.",
                  "ratio": None,
                  "why_no_ratio": "rho and sigma need a time series of Indian rents against the index; one snapshot gives "
                                  "none, so no ratio is estimated"},
    }
    write_artifact("market.json", out, seed=None, inputs=["data/market/snapshot_2026-12.csv"])
    print(f"India median INR {med_inr:.2f}/GPU-hr = ${med_usd:.2f}; US index ${US_INDEX['usd_per_gpu_hr']}; "
          f"basis {out['basis_pct']:+.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
