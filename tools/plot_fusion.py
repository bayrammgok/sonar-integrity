"""Render a paired comparison from the published CSV."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1] / "docs"
with (root / "fusion.csv").open() as stream:
    scores = {
        (r["track"], r["mode"]): float(r["trajectory_m"]) * 100
        for r in csv.DictReader(stream)
        if r["stride"] == "5" and r["bearing_sign"] == "-1"
    }
fig, axes = plt.subplots(1, 3, figsize=(12, 4.7))
fig.subplots_adjust(left=0.13, right=0.97, bottom=0.22, top=0.66, wspace=0.25)
ink = "#153348"
fig.text(
    0.035, 0.9, "SONAR INTEGRITY    /    BAYRAM GÖK", color="#006f70", weight="bold"
)
fig.text(
    0.035,
    0.78,
    "How much does each sensor contribute?",
    fontsize=21,
    color=ink,
    weight="bold",
)
for i, (ax, name) in enumerate(zip(axes, ["line", "L-shape", "circle"])):
    ax.set_title(name, loc="left", color=ink, weight="bold")
    for y, (mode, color) in enumerate(
        zip(
            ["joint", "uniform", "point", "icp"], ["#007772", "#c06531", "#62768c", ink]
        )
    ):
        value = scores[name, mode]
        ax.barh(y, value, color=color, height=0.51)
        ax.text(value + 2, y, f"{value:.1f}", va="center", color=ink)
    ax.set(
        yticks=range(4),
        yticklabels=["Joint", "No margin", "Gyro + point", "Sonar ICP"]
        if not i
        else [""] * 4,
        xlim=(0, 160),
        xticks=[0, 50, 100, 150],
    )
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    ax.grid(axis="x", color="#dde6ea")
    ax.set_axisbelow(True)
fig.text(
    0.035,
    0.06,
    "Horizontal trajectory RMSE (cm)   /   Lower is better   /   Every fifth ping   /   Negative bearing sign   /   Tank replay",
    color=ink,
)
fig.savefig(root / "fusion.png", dpi=170)
