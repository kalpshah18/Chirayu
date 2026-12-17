"""Render the slide-ready condition sensitivity figure from the canonical result."""
import json

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

from tools.artifacts import ROOT


def main():
    result = json.loads((ROOT / "artifacts/finale_validation.json").read_text(encoding="utf-8"))
    strengths = result["configuration"]["condition_strengths"]
    wear = result["condition_sensitivity"]["by_wear"]
    cells = {(r["resale_multiplier"], r["failure_multiplier"]): r for r in wear}
    figure, axes = plt.subplots(1, 2, figsize=(11, 5.2), layout="constrained")
    for ax, key, title in zip(axes, ("mean_pct", "p99_pct"),
                              ("Mean shortfall", "99th-percentile shortfall"), strict=True):
        matrix = np.array([[cells[c, f]["full_minus_flat_pp"][key] for f in strengths] for c in strengths])
        lim = np.max(np.abs(matrix)) * 1.4
        heat = ax.imshow(matrix, cmap="RdBu_r", vmin=-lim, vmax=lim)
        for i, c in enumerate(strengths):
            for j, f in enumerate(strengths):
                marker = "  Z" if c == f == 0 else "  C" if c == f == 1 else ""
                if marker:
                    ax.add_patch(Rectangle((j - .47, i - .47), .94, .94, fill=False, linewidth=2))
                ax.text(j, i, f"{matrix[i, j]:+.3f}{marker}", ha="center", va="center", fontsize=9)
        ax.set(xticks=range(len(strengths)), xticklabels=strengths,
               yticks=range(len(strengths)), yticklabels=strengths,
               xlabel="Failure effect multiplier", ylabel="Resale discount multiplier", title=title)
        figure.colorbar(heat, ax=ax, shrink=.72, label="Percentage points")
    figure.suptitle("Condition escrow minus flat rent · 8,000 paired paths per cell\n"
                   "Z = zero modeled condition effect · C = current assumptions", fontsize=15)
    figure.savefig(ROOT / "docs/finale/fig/condition-sensitivity.png", dpi=190, facecolor="white")


if __name__ == "__main__":
    main()
