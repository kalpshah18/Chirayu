"""D3 claims ledger (PLAN §5 D3): every number on a slide or in the script, with its source.

    python -m tools.claims            # write docs/finale/claims.md from artifacts/
    python -m tools.claims --check    # re-derive, diff against the committed file, search for banned claims

Each claim is (id, what, value, source). Values are read from artifacts/ by key path and
formatted here; Appendix A facts are listed with their URL. The deck, script, Q&A,
one-pager and README quote these strings, so a changed artifact shows up as a diff.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
from typing import Any, Callable

from tools.artifacts import ROOT, read_artifact

OUT = ROOT / "docs" / "finale" / "claims.md"
DOCS = ["README.md", "docs/finale/deck.md", "docs/finale/demo_script.md", "docs/finale/qa.md",
        "docs/finale/onepager.html"]
BANNED = [
    (r"first GPU lease at GIFT", "banned: first GPU lease at GIFT"),
    (r"first in the world|world'?s first", "banned: first in the world"),
    (r"prevents? fraud", "banned: prevents fraud (say: raises the cost of cheating)"),
    (r"attestation (is )?implemented", "banned: NVIDIA attestation implemented"),
    (r"hedge in place", "banned: futures hedge in place"),
    (r"futures (now )?trade\b|futures are trading|futures trading (on|at)", "banned: futures trade"),
    (r"13\.8\s*(×|x)\s*the failure rate", "banned: 13.8x the failure rate (say hazard)"),
    (r"letter of intent|\bLOI\b", "check: letters of intent must exist in writing"),
]


def get(path: str, keys: str) -> Any:
    node: Any = read_artifact(path)
    for k in keys.split("."):
        node = node[int(k)] if isinstance(node, list) else node[k]
    return node


def by_label(path: str, label: str, key: str, ref: str | None = None) -> Any:
    rows = get(path, "by_attack")
    row = next(r for r in rows if r["label"] == label)
    return row[ref][key] if ref else row[key]


usd0 = lambda x: f"${x:,.0f}"  # noqa: E731
usd2 = lambda x: f"${x:,.2f}"  # noqa: E731
pct0 = lambda x: f"{100 * x:.0f}%"  # noqa: E731
pct1 = lambda x: f"{100 * x:.1f}%"  # noqa: E731
p1 = lambda x: f"{x:.1f}%"  # noqa: E731
f1 = lambda x: f"{x:.1f}"  # noqa: E731
f2 = lambda x: f"{x:.2f}"  # noqa: E731
i0 = lambda x: f"{x:,.0f}"  # noqa: E731

Claim = tuple[str, str, Callable[[], Any], Callable[[Any], str], str]

CLAIMS: list[Claim] = [
    # --- Titan (slide 5)
    ("T1", "Titan GPUs in the analysis", lambda: get("titan_condition.json", "dataset.n_gpus"), i0,
     "artifacts/titan_condition.json dataset.n_gpus"),
    ("T2", "Titan GPU-years", lambda: get("titan_condition.json", "dataset.gpu_years"), i0,
     "artifacts/titan_condition.json dataset.gpu_years"),
    ("T3", "Hazard ratio, hottest vs coolest cage (Cox, controlling for batch and node slot)",
     lambda: get("titan_condition.json", "cox_hazard_ratios_vs_bottom_cage.cage_2.hr"), lambda x: f"{x:.1f}×",
     "artifacts/titan_condition.json cox_hazard_ratios_vs_bottom_cage.cage_2.hr"),
    ("T4", "95% CI of T3", lambda: (get("titan_condition.json", "cox_hazard_ratios_vs_bottom_cage.cage_2.lo"),
                                    get("titan_condition.json", "cox_hazard_ratios_vs_bottom_cage.cage_2.hi")),
     lambda x: f"[{x[0]:.1f}, {x[1]:.1f}]", "artifacts/titan_condition.json cox_hazard_ratios_vs_bottom_cage.cage_2.{lo,hi}"),
    ("T5", "Dead within 36 months, hottest cage", lambda: get("titan_condition.json", "pricing.2.p_fail_36m"), pct1,
     "artifacts/titan_condition.json pricing.2.p_fail_36m"),
    ("T6", "Dead within 36 months, coolest cage", lambda: get("titan_condition.json", "pricing.0.p_fail_36m"), pct1,
     "artifacts/titan_condition.json pricing.0.p_fail_36m"),
    ("T7", "Fair monthly rent, coolest cage (Titan illustration)", lambda: get("titan_condition.json", "pricing.0.rent"),
     usd0, "artifacts/titan_condition.json pricing.0.rent"),
    ("T8", "Fair monthly rent, hottest cage (Titan illustration)", lambda: get("titan_condition.json", "pricing.2.rent"),
     usd0, "artifacts/titan_condition.json pricing.2.rent"),
    ("T9", "Flat monthly rent (Titan illustration)", lambda: get("titan_condition.json", "pricing.flat.rent"), usd0,
     "artifacts/titan_condition.json pricing.flat.rent"),
    ("T10", "Crude failures per 100 GPU-years, coolest / hottest cage (Q&A 12)",
     lambda: (get("titan_condition.json", "survival_by_cage.0.fail_per_100_gpu_years"),
              get("titan_condition.json", "survival_by_cage.2.fail_per_100_gpu_years")),
     lambda x: f"{x[0]:.1f} vs {x[1]:.1f}", "artifacts/titan_condition.json survival_by_cage.{0,2}.fail_per_100_gpu_years"),
    ("T11", "Weibull shape κ (Titan AFT)", lambda: get("calibration/titan_aft.json", "kappa.est"), f2,
     "artifacts/calibration/titan_aft.json kappa.est"),
    # --- Book (screen 1)
    ("B1", "Leases in the synthetic book", lambda: get("book.json", "kpis.n"), i0, "artifacts/book.json kpis.n"),
    ("B2", "Pool cost", lambda: get("book.json", "kpis.pool_cost"), lambda x: f"${x / 1e6:.0f}m",
     "artifacts/book.json kpis.pool_cost"),
    ("B3", "Expected loss, % of pool cost", lambda: get("book.json", "kpis.el_pct"), p1, "artifacts/book.json kpis.el_pct"),
    ("B4", "VaR99, % of pool cost", lambda: get("book.json", "kpis.var99_pct"), p1, "artifacts/book.json kpis.var99_pct"),
    ("B5", "Monte Carlo paths", lambda: get("book.json", "kpis.n_paths"), i0, "artifacts/book.json kpis.n_paths"),
    ("B6", "Tail share: market", lambda: get("loss_attribution.json", "standalone_share.market"), pct0,
     "artifacts/loss_attribution.json standalone_share.market"),
    ("B7", "Tail share: condition", lambda: get("loss_attribution.json", "standalone_share.condition"), pct0,
     "artifacts/loss_attribution.json standalone_share.condition"),
    ("B8", "Tail share: default", lambda: get("loss_attribution.json", "standalone_share.default"), pct0,
     "artifacts/loss_attribution.json standalone_share.default"),
    # --- Price (screen 2)
    ("P1", "Cool archetype saves vs flat over 36 months", lambda: get("pricer.json", "headline.cool_saves_term"), usd0,
     "artifacts/pricer.json headline.cool_saves_term (light)"),
    ("P2", "Hot archetype pays more than flat over 36 months", lambda: get("pricer.json", "headline.hot_pays_more_term"),
     usd0, "artifacts/pricer.json headline.hot_pays_more_term (bursty)"),
    ("P3", "Lessor yield", lambda: get("pricer.json", "headline.lessor_yield"), pct0,
     "artifacts/pricer.json headline.lessor_yield (configs: assumption)"),
    ("P4", "Flat rent, book mix, per GPU-month", lambda: get("pricer.json", "defaults.flat"), usd2,
     "artifacts/pricer.json defaults.flat"),
    ("P5", "Reserve rate, steady archetype, per GSU", lambda: next(p["r"] for p in get("pricer.json", "per_archetype")
                                                                  if p["id"] == "steady"),
     lambda x: f"${x:.3f}", "artifacts/pricer.json per_archetype[steady].r"),
    ("P6", "Power cap 80%: heavy steady reserve change per month",
     lambda: get("pricer.json", "power_cap.text_by_cap")["0.8"]["steady_heavy"], str,
     "artifacts/pricer.json power_cap.text_by_cap['0.8'].steady_heavy"),
    # --- Value (screen 3)
    ("V1", "Lessor expected loss, no condition data (% of pool cost)", lambda: get("structuring.json",
                                                                                   "world0.el_pct_pool"), p1,
     "artifacts/structuring.json world0.el_pct_pool"),
    ("V2", "Lessor expected loss, with Chirayu (% of pool cost)", lambda: get("structuring.json", "world1.el_pct_pool"),
     p1, "artifacts/structuring.json world1.el_pct_pool"),
    ("V3", "VaR99 no data → with Chirayu (% of pool cost)", lambda: (get("structuring.json", "world0.var99_pct_pool"),
                                                                   get("structuring.json", "world1.var99_pct_pool")),
     lambda x: f"{x[0]:.1f}% → {x[1]:.1f}%", "artifacts/structuring.json world{0,1}.var99_pct_pool"),
    ("V4", "Senior advance gain (ΔAdv, percentage points)", lambda: get("structuring.json", "lender_view.d_adv_pp"),
     lambda x: f"{x:.2f} pp", "artifacts/structuring.json lender_view.d_adv_pp"),
    ("V5", "Lender saving, bp per year", lambda: get("structuring.json", "saving.bp_per_year"), lambda x: f"{x:.1f} bp",
     "artifacts/structuring.json saving.bp_per_year"),
    ("V6", "Lender saving per $1bn programme per year", lambda: get("structuring.json", "saving.programme_usd_per_year"),
     usd0, "artifacts/structuring.json saving.programme_usd_per_year"),
    ("V7", "Chirayu fee, bp per year", lambda: get("structuring.json", "fee.bp_per_year"), lambda x: f"{x:.0f} bp",
     "artifacts/structuring.json fee.bp_per_year ($4/GPU-month: assumption)"),
    ("V8", "Residual-insurance premium per GPU, no data → with data",
     lambda: (get("structuring.json", "insurance.per_gpu_without_data"),
              get("structuring.json", "insurance.per_gpu_with_data")), lambda x: f"${x[0]:,.0f} → ${x[1]:,.0f}",
     "artifacts/structuring.json insurance.per_gpu_{without,with}_data"),
    ("V9", "Residual-insurance premium reduction", lambda: get("structuring.json", "insurance.reduction_pct"),
     lambda x: f"{x:.0f}%", "artifacts/structuring.json insurance.reduction_pct"),
    # --- Trust (screen 4)
    ("D1", "Held-out real Summit nodes", lambda: get("tamper/summary.json", "n_nodes_heldout"), i0,
     "artifacts/tamper/summary.json n_nodes_heldout"),
    ("D2", "False alarms per 1,000 clean node-days (held-out)", lambda: get("tamper/summary.json",
                                                                          "far_per_1000_node_days"), f1,
     "artifacts/tamper/summary.json far_per_1000_node_days"),
    ("D3", "False-alarm target per 1,000 node-days", lambda: get("tamper/summary.json", "far_target_per_1000_node_days"),
     lambda x: f"{x:.0f}", "artifacts/tamper/summary.json far_target_per_1000_node_days"),
    ("D4", "20% under-report caught within 1 h", lambda: by_label("tamper/summary.json", "underreport_load k=0.8",
                                                                 "det_1h"), pct0,
     "artifacts/tamper/summary.json by_attack[underreport_load k=0.8].det_1h"),
    ("D5", "20% under-report caught within 6 h", lambda: by_label("tamper/summary.json", "underreport_load k=0.8",
                                                                 "det_window"), pct0,
     "artifacts/tamper/summary.json by_attack[underreport_load k=0.8].det_window"),
    ("D6", "20% under-report caught within 1 h at > 60% load", lambda: get("tamper/summary.json",
                                                                          "by_attack.1.by_load.>60%.det_1h"), pct0,
     "artifacts/tamper/summary.json by_attack[underreport_load k=0.8].by_load['>60%'].det_1h"),
    ("D7", "40% under-report caught within 1 h", lambda: by_label("tamper/summary.json", "underreport_load k=0.6",
                                                                 "det_1h"), pct0,
     "artifacts/tamper/summary.json by_attack[underreport_load k=0.6].det_1h"),
    ("D8", "Replay of old data caught within 6 h", lambda: by_label("tamper/summary.json", "replay", "det_window"), pct0,
     "artifacts/tamper/summary.json by_attack[replay].det_window"),
    ("D9", "$ hidden before the alarm, 20% under-report, p95 per GPU per 6 h event",
     lambda: by_label("tamper/economics.json", "underreport_load k=0.8", "usd_evaded_p95"), usd2,
     "artifacts/tamper/economics.json by_attack[underreport_load k=0.8].usd_evaded_p95"),
    ("D10", "$ hidden, worst attack in the grid (temperature −10 °C), p95 per event",
     lambda: by_label("tamper/economics.json", "underreport_heat -10C", "usd_evaded_p95"), usd2,
     "artifacts/tamper/economics.json by_attack[underreport_heat -10C].usd_evaded_p95"),
    ("D11", "Penalty if caught: the month re-billed at p95", lambda: get("tamper/rules.json", "penalty.penalty_month_usd"),
     usd0, "artifacts/tamper/rules.json penalty.penalty_month_usd"),
    ("D12", "Contract rules that hold (of 6)", lambda: sum(r["holds"] for r in get("tamper/rules.json", "rules")), str,
     "artifacts/tamper/rules.json rules[].holds"),
    ("D13", "Replay window: machine-minutes to alarm, 20% under-report, 10 test injection points (live demo: read the banner)",
     lambda: (min(read_replay()["delays_min"]), max(read_replay()["delays_min"])), lambda x: f"{x[0]}–{x[1]}",
     "demo/replay_window.json delays_min"),
    ("D14", "Thermal check: 10 °C temperature lie caught within 6 h (held-out)",
     lambda: by_label("tamper/thermal.json", "underreport_heat -10C", "det_window"), pct0,
     "artifacts/tamper/thermal.json by_attack[underreport_heat -10C].det_window"),
    ("D15", "Thermal check: false alarms per 1,000 node-days (held-out)",
     lambda: get("tamper/thermal.json", "far_per_1000_node_days"), lambda x: f"{x:.0f}",
     "artifacts/tamper/thermal.json far_per_1000_node_days"),
    # --- Market (C7)
    ("M1", "India median H100 on-demand list price, USD/GPU-hr", lambda: get("market.json",
                                                                             "india.median_usd_per_gpu_hr"), usd2,
     "artifacts/market.json india.median_usd_per_gpu_hr"),
    ("M2", "US index (Silicon Data H100 neo-cloud, 8 Dec 2026)", lambda: get("market.json", "us_index.usd_per_gpu_hr"),
     usd2, "artifacts/market.json us_index.usd_per_gpu_hr (Appendix A)"),
    ("M3", "India vs US basis (list vs index, one date)", lambda: get("market.json", "basis_pct"),
     lambda x: f"{x:+.0f}%", "artifacts/market.json basis_pct"),
    # --- Data
    ("X1", "Labelled MIT Supercloud jobs behind the archetypes", lambda: get("archetypes.json", "data.n_jobs"), i0,
     "artifacts/archetypes.json data.n_jobs"),
    ("X2", "Parameters in the table / of which assumptions", lambda: params_counts(), lambda x: f"{x[0]} / {x[1]}",
     "docs/finale/parameters.md"),
]

APPENDIX_A = [
    ("A1", "IFSCA notification making GPUs leasable", "IFSCA/GN/2026/017, 22 Oct 2026",
     "https://www.ifsca.gov.in/home/NewSection"),
    ("A2", "GPU opportunity cited in IFSCA's consultation paper (para 7, Avendus)",
     "650,000–700,000 GPUs over five years, USD 23 bn", "https://www.caalley.com/exp_drafts/ifsca_draft_0818.pdf"),
    ("A3", "Lender residual estimates", "10–60%", "Unicus (team documents)"),
    ("A4", "Silicon Data H100 forward curve vs outcome", "≈ $2.57 implied for late Nov vs $3.08 actual",
     "https://www.silicondata.com/blog/gpu-rents-outrun-forward-curve-h100-b200"),
    ("A5", "Silicon Data B200 forward curve vs outcome", "$4.78 implied vs $7.21",
     "https://www.silicondata.com/blog/gpu-rents-outrun-forward-curve-h100-b200"),
    ("A6", "GPU-backed debt spreads", "SOFR+225 (investment-grade offtake) vs SOFR+800–900 (small neoclouds)",
     "https://www.wing.vc/content/how-the-gpu-became-collateral"),
    ("A7", "Compute futures status", "CME (Silicon Data index) and ICE (Ornn index) announced, awaiting CFTC approval; "
     "CME launch date TBD", "https://pearlixa.com/insights/compute-futures-cftc-review"),
    ("A8", "H100-class GPU cost", "$30,000", "USD.AI (team documents)"),
    ("A9", "Finale", "22 Dec 2026, IIT Gandhinagar", "https://iieciitgn.com/gfc/"),
]


def read_replay() -> dict:
    import json
    return json.loads((ROOT / "demo" / "replay_window.json").read_text(encoding="utf-8"))


def params_counts() -> tuple[int, int]:
    text = (ROOT / "docs" / "finale" / "parameters.md").read_text(encoding="utf-8")
    m = re.search(r"(\d+) parameters, (\d+) of them assumptions", text)
    if not m:
        raise SystemExit("claims: cannot read the parameter counts from docs/finale/parameters.md")
    return int(m.group(1)), int(m.group(2))


def render() -> str:
    lines = ["# Claims ledger (D3)", "",
             "Generated by `python -m tools.claims` from `artifacts/`; `python -m tools.claims --check` re-derives "
             "it and fails on any difference. Every number on a slide, in the script, the Q&A, the one-pager or the "
             "README comes from this table or from Appendix A of the plan.", "",
             "| id | claim | value | source |", "| --- | --- | --- | --- |"]
    for cid, what, fn, fmt, src in CLAIMS:
        lines.append(f"| {cid} | {what} | {fmt(fn())} | `{src}` |")
    lines += ["", "## Appendix A facts (verified 14 Dec 2026)", "", "| id | fact | value | source |",
              "| --- | --- | --- | --- |"]
    for cid, what, val, src in APPENDIX_A:
        lines.append(f"| {cid} | {what} | {val} | {src} |")
    lines += ["", "## Wording rules (PLAN §2.4)", "",
              "- Futures: announced and awaiting CFTC approval; never \"they trade\".",
              "- Titan: \"13.8× the failure hazard (Cox model, controlling for batch and slot)\" or \"22.5% vs 1.3% dead "
              "within 36 months\"; never \"13.8× the failure rate\".",
              "- Fraud: \"raises the cost of cheating and makes cheating unprofitable\" (heat lies: capped at the "
              "2-sigma floor); never \"prevents fraud\".",
              "- Book: synthetic; behaviour from real job traces, failures from a real 30,207-GPU fleet.",
              "- K20X / V100 results transfer as relative effects only.", ""]
    return "\n".join(lines)


def check() -> int:
    fresh = render()
    old = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
    bad = 0
    if fresh != old:
        bad += 1
        sys.stdout.writelines(difflib.unified_diff(old.splitlines(True), fresh.splitlines(True), "claims.md (committed)",
                                                   "claims.md (from artifacts)"))
    for rel in DOCS:
        p = ROOT / rel
        if not p.exists():
            print(f"missing: {rel}")
            bad += 1
            continue
        text = p.read_text(encoding="utf-8")
        for pat, why in BANNED:
            for m in re.finditer(pat, text, flags=re.IGNORECASE):
                ctx = text[max(0, m.start() - 60):m.end() + 60].replace("\n", " ")
                if re.search(r"\b(never|not|don't|do not|banned)\b", ctx, flags=re.IGNORECASE):
                    continue  # the rule itself, quoted
                print(f"{rel}: {why}: ...{ctx}...")
                bad += 1
    print("claims check: OK" if not bad else f"claims check: {bad} problem(s)")
    return 1 if bad else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        return check()
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
