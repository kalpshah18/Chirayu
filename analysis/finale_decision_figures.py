"""Render slide-ready charts directly from the final decision evidence."""
import json

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from tools.artifacts import ROOT

OUT = ROOT / "docs/finale/fig"
TEAL = "#007f73"
SLATE = "#354955"
RUST = "#a34e38"


def worked_quote(q):
    gsu = np.linspace(0, min(38000, q["deposit_total_usd"] / q["tariff_usd_per_gsu"]), 300)
    refund = np.maximum(q["deposit_total_usd"] - q["tariff_usd_per_gsu"] * gsu, 0)
    disc = (1 + q["monthly_discount_rate"]) ** -np.arange(1, q["term_months"] + 1)
    out = q["condition_monthly_cash_usd"] - q["flat_monthly_usd"]
    fig, ax = plt.subplots(figsize=(8.5, 4.8), layout="constrained")
    ax.plot(gsu, out * len(disc) - refund, label="Net nominal cost difference", color=SLATE, lw=2.5)
    ax.plot(gsu, out * disc.sum() - refund * disc[-1], label="PV cost difference (1% monthly)", color=TEAL, lw=2.5)
    for (name, crossing), color in zip(q["break_even_gsu"].items(), (SLATE, TEAL), strict=True):
        if crossing is not None:
            ax.scatter(crossing, 0, color=color, s=45, zorder=3)
            ax.annotate(f"{name.title()} break-even\n{crossing:,.0f} GSU", (crossing, 0),
                        xytext=(0, 32 if name == "nominal" else -46), textcoords="offset points",
                        ha="center", color=color, arrowprops={"arrowstyle": "-", "color": color})
    ax.axhline(0, color="#777", lw=1)
    ax.set(title="Condition escrow minus flat rent · one performing 36-month lease",
           xlabel="Modeled lifetime stress (GSU)", ylabel="Additional lessee cost (USD)")
    ax.grid(axis="y", alpha=.2)
    ax.legend(loc="upper left", frameon=False)
    fig.savefig(OUT / "lease-break-even.png", dpi=180)
    plt.close(fig)


def escrow_frontier(result):
    fig, ax = plt.subplots(figsize=(8.5, 4.8), layout="constrained")
    for name, color in (("fixed", SLATE), ("condition", TEAL)):
        grid = result["escrow_development_grid"][name]
        front = result["escrow_development_frontier"][name]
        winner = result["escrow_locked"][name]
        x = [r["lessee_pv_premium_usd"] for r in grid]
        y = [r["es99_pct"] for r in grid]
        ax.scatter(x, y, alpha=.20, s=17, color=color)
        ax.plot([r["lessee_pv_premium_usd"] for r in front], [r["es99_pct"] for r in front],
                color=color, label=name.title(), marker=".")
        ax.scatter(winner["lessee_pv_premium_usd"], winner["es99_pct"], marker="*", color=color, s=160, zorder=4)
    limit = result["configuration"]["escrow"]["lessee_pv_premium_limit_usd"]
    ax.axvline(limit, color=RUST, ls="--", label=f"${limit:,.0f} PV limit")
    ax.set(title="Development risk and cost frontier · stars locked for holdout",
           xlabel="Mean lessee PV premium vs flat rent (USD per GPU)",
           ylabel="Worst 1% mean shortfall (% of purchase cost)")
    ax.grid(axis="y", alpha=.2)
    ax.legend(frameon=False)
    fig.savefig(OUT / "escrow-frontier.png", dpi=180)
    plt.close(fig)


def information_plot(result):
    cases = ("reference", "weak_wear", "zero_wear", "alternative_wear", "imperfect_reporting")
    labels = ("Reference", "Weaker wear", "Zero wear", "Alternative wear", "Imperfect reporting")
    x = np.arange(len(cases))
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.65), layout="constrained")
    for case, label, i in zip(cases, labels, x, strict=True):
        row = result["holdout"][case]
        f = row["forecast"]
        difference_mae = f["models"]["gsu"]["mae_usd"] - f["models"]["operating_hours"]["mae_usd"]
        value = row["inspection"]["incremental"]["gsu_minus_operating_hours"]
        for ax, estimate, ci, color in (
            (axes[0], difference_mae, f["gsu_minus_hours_mae_95_usd"], TEAL),
            (axes[1], value["net_pv_usd_per_gpu"], value["net_pv_95_usd_per_gpu"], SLATE),
        ):
            ax.hlines(i, ci[0], ci[1], color=color, lw=2)
            ax.plot(estimate, i, "o", color=color)
    for ax, title, xlabel in (
        (axes[0], "Month-12 residual forecast", "Change in mean absolute error (USD/GPU)"),
        (axes[1], "Pre-return inspection decision", "Change in net present value (USD/GPU)"),
    ):
        ax.set(title=title, xlabel=xlabel, yticks=x, yticklabels=labels)
        ax.axvline(0, color="#777", linewidth=1)
        ax.invert_yaxis()
        ax.grid(axis="x", alpha=.2)
    fig.suptitle("Add modeled GPU stress to the operating-hours baseline · paired 95% simulation intervals")
    fig.savefig(OUT / "decision-evidence.png", dpi=180)
    plt.close(fig)


def main():
    results = json.loads((ROOT / "artifacts/finale_decisions.json").read_text(encoding="utf-8"))
    worked_quote(results["worked_quote"])
    escrow_frontier(results)
    information_plot(results)


if __name__ == "__main__":
    main()
