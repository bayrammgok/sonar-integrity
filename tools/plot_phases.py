"""Show all starts for the widest sampling interval."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "docs"
with (root / "all-phases.csv").open() as f:
    rows = list(csv.DictReader(f))
fig, axes = plt.subplots(1, 3, figsize=(12, 4.6), sharey=True)
fig.subplots_adjust(left=0.08, right=0.97, top=0.71, bottom=0.24)
fig.text(
    0.04, 0.91, "SONAR INTEGRITY    /    BAYRAM GÖK", color="#00706b", weight="bold"
)
fig.text(
    0.04,
    0.8,
    "Less variation across starts, higher error on the straight track",
    size=17,
    weight="bold",
    color="#18334a",
)
for ax, label in zip(axes, ("line", "L-shape", "circle")):
    for method, color in (("skip", "#ad4d20"), ("compose", "#00706b")):
        v = [
            100 * float(r["trajectory_m"])
            for r in rows
            if r["track"] == label
            and r["weighted"] == "1"
            and r["stride"] == "10"
            and r["sampling"] == method
        ]
        ax.plot(range(10), v, "o-", ms=4, color=color, lw=2)
    ax.set_title(label, loc="left", weight="bold")
    ax.set(xticks=range(10), ylim=(0, 62), xlabel="Starting offset (pings)")
    ax.spines[:].set_visible(False)
    ax.grid(axis="y", color="#dae0e5")
    ax.tick_params(length=0)
axes[0].set_ylabel("Position RMSE (cm)")
fig.legend(
    axes[0].lines,
    ["Skip intermediate pings", "Compose all adjacent steps"],
    loc="lower center",
    ncol=2,
    frameon=False,
)
fig.savefig(root / "phases.png", dpi=160)
