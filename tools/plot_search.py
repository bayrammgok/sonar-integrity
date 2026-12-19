"""Inspect matched cases and phase sensitivity."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

root = Path(__file__).resolve().parents[1] / "docs"
fig, ax = plt.subplots(1, 2, figsize=(12, 5))
fig.subplots_adjust(left=0.12, right=0.97, top=0.73, bottom=0.17, wspace=0.39)
ink = "#16344b"
fig.text(
    0.04, 0.92, "SONAR INTEGRITY    /    BAYRAM GÖK", color="#00706b", weight="bold"
)
fig.text(
    0.04, 0.82, "Two large gains, one sensitive turn", color=ink, size=20, weight="bold"
)
for axis, name, title in zip(
    ax,
    ["sonar-only", "phase"],
    ["Three tracks × three ping strides", "L-shape  /  stride 10, varying start"],
):
    with (root / (name + ".csv")).open() as f:
        rows = list(csv.DictReader(f))

    def values(m, rows=rows):
        return np.array(
            [
                float(r["trajectory_m"]) * 100
                for r in rows
                if r.get("mode", r.get("method")) == m
            ]
        )

    labels = [
        r.get("phase") if name == "phase" else r["track"] + "  /  " + r["stride"]
        for r in rows
        if r.get("mode", r.get("method")) == "search"
    ]
    delta = values("search_weighted") - values("search")
    axis.set_title(title, loc="left", color=ink, pad=10)
    axis.axvline(0, color=ink, lw=0.8)
    axis.barh(
        range(len(delta)),
        delta,
        color=np.where(delta < 0, "#00706b", "#bc512d"),
        height=0.5,
    )
    axis.set(
        yticks=range(len(delta)),
        yticklabels=labels,
        xlim=(-22, 30),
        xlabel="Change in position RMSE (cm)",
    )
    axis.invert_yaxis()
    axis.spines[:].set_visible(False)
    axis.tick_params(length=0, pad=5)
fig.text(
    0.04,
    0.025,
    "Sonar only   /   Weighted minus unweighted angle search   /   Negative values favor weighting. The panels share one run.",
    color=ink,
)
fig.savefig(root / "search.png", dpi=160)
