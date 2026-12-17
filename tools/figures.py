"""F1 figures (PLAN §5 F1): PNG at 300 dpi into docs/finale/fig/, every number read from artifacts/.

Palette (validated with the dataviz validator, light surface): archetypes light #2b6cb0,
steady #b7791f, heavy steady #6b46c1, bursty #c53030; witness #dd6b20; reference lines
(flat rent, targets) in neutral gray #718096. The same colours as the dashboard.
"""
from __future__ import annotations

import shutil
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402

from tools.artifacts import ROOT, artifact_exists, read_artifact  # noqa: E402

FIG = ROOT / "docs" / "finale" / "fig"
COOL, MID, HEAVY, HOT, FLAT, WITNESS, INK, MUTED = ("#2b6cb0", "#b7791f", "#6b46c1", "#c53030", "#718096",
                                                   "#dd6b20", "#1a202c", "#4a5568")
ARCH = {"light": COOL, "steady": MID, "steady_heavy": HEAVY, "bursty": HOT}
PLAIN = {
    "underreport_load k=0.9": "power −10%", "underreport_load k=0.8": "power −20%",
    "underreport_load k=0.6": "power −40%", "underreport_heat -3C": "temperature −3 °C",
    "underreport_heat -5C": "temperature −5 °C", "underreport_heat -10C": "temperature −10 °C",
    "consistent_fake k=0.8": "fake power + temp (−20%)", "drop_data": "drop data 6 h", "replay": "replay old data",
    "swap_identity": "swap card identity",
}

plt.rcParams.update({
    "font.size": 11, "axes.edgecolor": "#a0aec0", "axes.labelcolor": INK, "xtick.color": MUTED,
    "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": "#e2e8f0", "grid.linewidth": 0.8, "axes.axisbelow": True, "legend.frameon": False,
    "axes.titleweight": "bold", "axes.titlesize": 13, "axes.titlelocation": "left",
})


def save(fig, name: str) -> None:
    fig.savefig(FIG / name, dpi=300, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print(f"wrote docs/finale/fig/{name}")


def titan_km() -> None:
    src = ROOT / "analysis" / "out" / "km_by_cage.png"
    if src.exists():
        shutil.copyfile(src, FIG / "01_titan_km.png")
        print("wrote docs/finale/fig/01_titan_km.png (from analysis/titan_condition_pricing.py)")


def rent_by_archetype() -> None:
    p = read_artifact("pricer.json")
    rows = p["per_archetype"]
    flat = p["defaults"]["flat"]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(rows))
    for i, r in enumerate(rows):
        c = ARCH.get(r["id"], FLAT)
        ax.bar(i, r["B"], width=0.6, color=c, alpha=0.45, edgecolor="white", linewidth=2)
        ax.bar(i, r["reserve_m"], bottom=r["B"], width=0.6, color=c, edgecolor="white", linewidth=2)
        ax.text(i, max(r["effective_m"], flat) + 22, f"${r['effective_m']:,.0f}", ha="center", color=INK, fontsize=11,
                fontweight="bold")
    ax.axhline(flat, color=FLAT, ls="--", lw=2)
    ax.text(-0.45, flat - 45, f"flat rent ${flat:,.0f}", color=MUTED, ha="left")
    ax.set_xticks(list(x), [r["name"].replace(" ", "\n", 1) for r in rows])
    ax.set_ylabel("USD per GPU-month")
    ax.set_ylim(0, max(max(r["effective_m"] for r in rows), flat) * 1.15)
    ax.set_title(f"Monthly cost by archetype, {p['defaults']['term_months']}-month lease\n"
                 "base rent (pale) + GSU reserve (solid)", linespacing=1.5)
    ax.grid(axis="x", visible=False)
    save(fig, "02_rent_by_archetype.png")


def loss_distributions() -> None:
    s = read_artifact("structuring.json")
    h = s["histograms"]
    mids = [(a + b) / 2 for a, b in zip(h["edges"][:-1], h["edges"][1:], strict=True)]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.fill_between(mids, h["world0_prob"], color=FLAT, alpha=0.3, step="mid", lw=0)
    ax.step(mids, h["world0_prob"], color=FLAT, where="mid", lw=2, label="No condition data (flat rent)")
    ax.fill_between(mids, h["world1_prob"], color=COOL, alpha=0.3, step="mid", lw=0)
    ax.step(mids, h["world1_prob"], color=COOL, where="mid", lw=2, label="With Chirayu (rent + GSU reserve)")
    for w, c in (("world0", FLAT), ("world1", COOL)):
        v = s[w]["var99_pct_pool"]
        ax.axvline(v, color=c, ls="--", lw=1.5)
    ax.text(min(s["world0"]["var99_pct_pool"], s["world1"]["var99_pct_pool"]) - 0.4, ax.get_ylim()[1] * 0.45,
            f"VaR99 (dashed)\n{s['world0']['var99_pct_pool']:.1f}% → {s['world1']['var99_pct_pool']:.1f}%",
            color=MUTED, ha="right")
    ax.set_xlabel("pool loss at lease end, % of pool cost")
    ax.set_ylabel("share of paths")
    ax.set_title(f"Expected loss {s['world0']['el_pct_pool']:.1f}% → {s['world1']['el_pct_pool']:.1f}% of pool cost "
                 f"({s['setup']['n_paths']:,} paths)")
    ax.legend(loc="upper center", bbox_to_anchor=(0.6, 1.0))
    save(fig, "03_loss_distributions.png")


def tail_attribution() -> None:
    la = read_artifact("loss_attribution.json")
    sh = la["standalone_share"]
    parts = [("Market", sh["market"], FLAT, "futures (once CFTC-approved)"),
             ("Condition", sh["condition"], COOL, "Chirayu prices and meters"),
             ("Default", sh["default"], HOT, "credit enhancement")]
    fig, ax = plt.subplots(figsize=(8, 2.6))
    left = 0.0
    for name, v, c, who in parts:
        ax.barh(0, v, left=left, color=c, edgecolor="white", linewidth=2, height=0.5,
                label=f"{name} {100 * v:.0f}%: {who}")
        left += v
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, 0.42), ncol=1, fontsize=10, handlelength=1.2)
    ax.set_xlim(0, 1)
    ax.set_ylim(-0.9, 0.5)
    ax.axis("off")
    ax.set_title("Where the tail comes from: share of stand-alone VaR99, 500-lease book")
    save(fig, "04_tail_attribution.png")


def detection_by_attack() -> None:
    s = read_artifact("tamper/summary.json")
    rows = s["by_attack"][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    y = range(len(rows))
    ax.barh([i + 0.2 for i in y], [100 * r["det_1h"] for r in rows], height=0.38, color=COOL, label="caught within 1 h")
    ax.barh([i - 0.2 for i in y], [100 * r["det_window"] for r in rows], height=0.38, color=COOL, alpha=0.45,
            label="caught within 6 h")
    ax.set_yticks(list(y), [PLAIN.get(r["label"], r["label"]) for r in rows])
    ax.set_xlim(0, 100)
    ax.set_xlabel("% of attacks caught (held-out nodes)")
    ax.grid(axis="y", visible=False)
    ax.set_title(f"Detection on {s['n_nodes_heldout']} held-out real Summit nodes "
                 f"({s['far_per_1000_node_days']:.1f} false alarms / 1,000 node-days)")
    ax.legend(loc="lower right")
    fig.text(0.01, -0.02, "Temperature lies are invisible to the power witness; the bill uses at least the temperature "
             "the witnessed power implies (−2σ), which caps their value.", color=MUTED, fontsize=9)
    save(fig, "05_detection_by_attack.png")


def roc() -> None:
    r = read_artifact("tamper/roc.json")
    s = read_artifact("tamper/summary.json")
    # one point per CUSUM threshold h, ordered by h; FAR = 0 cannot sit on a log axis and is left out
    pts = sorted((p for p in r["points"] if p["far"] > 0), key=lambda p: -p["h"])
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.plot([p["far"] for p in pts], [100 * p["tpr"] for p in pts], color=COOL, lw=2, marker="o", ms=5)
    ax.axvline(s["far_target_per_1000_node_days"], color=FLAT, ls="--", lw=1.5)
    ax.text(s["far_target_per_1000_node_days"] * 1.1, 5, "target", color=MUTED)
    ax.set_xscale("log")
    ax.set_xlabel("false alarms per 1,000 node-days (held-out)")
    ax.set_ylabel(f"% caught ({r.get('window', 'window')})")
    ax.set_ylim(0, 100)
    ax.set_title(f"ROC: {PLAIN.get(r.get('attack', ''), r.get('attack', ''))}, threshold h varied")
    save(fig, "06_roc.png")


def usd_evaded() -> None:
    e = read_artifact("tamper/economics.json")
    rules = read_artifact("tamper/rules.json")
    rows = [r for r in e["by_attack"] if r.get("usd_evaded_p95") is not None][::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    y = range(len(rows))
    ax.barh([i + 0.2 for i in y], [r["usd_evaded_median"] for r in rows], height=0.38, color=COOL, label="median")
    ax.barh([i - 0.2 for i in y], [r["usd_evaded_p95"] for r in rows], height=0.38, color=FLAT, label="p95")
    ax.set_yticks(list(y), [PLAIN.get(r["label"], r["label"]) for r in rows])
    ax.set_xlabel("USD hidden before the alarm, per GPU per 6 h attack")
    ax.grid(axis="y", visible=False)
    pen = rules["penalty"]["penalty_month_usd"]
    ax.set_title(f"Cents hidden vs a ${pen:,.0f} re-billed month if caught")
    ax.legend(loc="lower right")
    save(fig, "07_usd_evaded.png")


def architecture() -> None:
    fig, ax = plt.subplots(figsize=(11, 3.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 3.6)
    ax.axis("off")
    boxes = [
        (0.2, 1.9, "Meter", "GPU power, temperature\n(lessee's server, signed)", COOL),
        (0.2, 0.3, "Witness", "PSU / PDU power\n(not lessee-controlled)", WITNESS),
        (2.6, 1.1, "Ledger", "hash chain, Merkle root,\ndivergence CUSUM", MUTED),
        (5.0, 1.1, "GSU", "accelerated-life clock:\nheat × power + cycles", MUTED),
        (7.4, 1.1, "Risk desk", "price, reserve, marks,\nMonte Carlo, tranches", MUTED),
    ]
    for x, y, t, sub, c in boxes:
        ax.add_patch(FancyBboxPatch((x, y), 2.0, 1.25, boxstyle="round,pad=0.02,rounding_size=0.12",
                                    fc="white", ec=c, lw=2))
        ax.text(x + 1.0, y + 0.88, t, ha="center", fontsize=12, fontweight="bold", color=INK)
        ax.text(x + 1.0, y + 0.22, sub, ha="center", fontsize=8, color=MUTED)
    for i, (who, yy) in enumerate((("Lessor", 2.6), ("Lender", 1.55), ("Insurer", 0.5))):
        ax.add_patch(FancyBboxPatch((9.8, yy), 1.0, 0.6, boxstyle="round,pad=0.02,rounding_size=0.1", fc="#edf2f7",
                                    ec="#a0aec0", lw=1))
        ax.text(10.3, yy + 0.22, who, ha="center", fontsize=10.5, color=INK)
        ax.add_patch(FancyArrowPatch((9.4, 1.72), (9.8, yy + 0.3), arrowstyle="-|>", mutation_scale=12, color="#a0aec0"))
    for (a, b) in (((2.2, 2.5), (2.6, 1.95)), ((2.2, 0.9), (2.6, 1.45)), ((4.6, 1.72), (5.0, 1.72)),
                   ((7.0, 1.72), (7.4, 1.72))):
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=14, color=INK, lw=1.4))
    save(fig, "08_architecture.png")


def powercap() -> None:
    if not artifact_exists("powercap.json"):
        return
    pc = read_artifact("powercap.json")
    caps = sorted(pc["levels"], key=float)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for a, c in ARCH.items():
        xs = [100 * float(k) for k in caps] + [100]
        ys = [pc["levels"][k]["gsu_h"][a] for k in caps] + [pc["uncapped_gsu_h"][a]]
        ax.plot(xs, ys, color=c, lw=2, marker="o", ms=6, label=a.replace("_", " "))
    ax.set_xlabel("power cap, % of TDP")
    ax.set_ylabel("H100 GSU per hour")
    ax.set_title("Power cap → wear (Supercloud jobs re-run under a cap)")
    ax.legend(loc="upper left")
    save(fig, "09_powercap.png")


def main() -> int:
    FIG.mkdir(parents=True, exist_ok=True)
    titan_km()
    rent_by_archetype()
    loss_distributions()
    tail_attribution()
    detection_by_attack()
    roc()
    usd_evaded()
    architecture()
    powercap()
    return 0


if __name__ == "__main__":
    sys.exit(main())
