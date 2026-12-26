"""Render the development scorecard from the aggregate CSVs."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "docs" / "sector"


def rows(name):
    with (ROOT / f"{name}.csv").open() as f:
        return list(csv.DictReader(f))


def main():
    tracks = ["line", "L-shape", "circle"]
    stress = {
        (d["track"], d["method"]): float(d["median_max_m_equiv"]) * 1e3
        for d in rows("stress")
    }
    for d in rows("response"):
        if d["control"] == "geometry":
            stress[d["dataset"], "signed"] = float(d["response_median"]) * 1e3
    forecast = {
        (d["track"], d["score"]): float(d["translation_rmse_m"]) * 1e3
        for d in rows("ranking")
        if d["lead_edges"] == "1"
    }
    graph = {
        (d["track"], d["weight"]): float(d["trajectory_rmse_m"]) * 1e3
        for d in rows("graph")
    }
    navy = "#102A43"
    teal = "#006D73"
    ochre = "#BE5915"
    grey = "#51677A"
    fig = plt.figure(figsize=(11, 6.1), facecolor="white")

    def label(x, y, t, size=11, color=navy, weight="normal", **kw):
        fig.text(x, y, t, fontsize=size, color=color, weight=weight, **kw)

    label(
        0.04,
        0.93,
        "SONAR INTEGRITY     /     TRACKED REPLAY                                         OCULUS     •     THREE TANK TRACKS",
        10,
        teal,
        "bold",
    )
    label(
        0.04, 0.84, "Sensitivity does not guarantee better navigation", 21, navy, "bold"
    )
    label(
        0.04,
        0.782,
        "Left: larger shifts indicate greater sensitivity. Right: only the deletion model was tested for navigation.",
        11,
        grey,
    )
    label(0.04, 0.686, "Sector stress response", 14, navy, "bold")
    label(0.04, 0.64, "Median pose change   /   mm equivalent", 10, grey)
    label(0.57, 0.686, "Deletion model   /   RMSE change", 14, navy, "bold")
    label(0.57, 0.64, "Compared with each control   /   mm", 10, grey)
    ax = fig.add_axes([0.125, 0.28, 0.36, 0.31])
    for i, (name, col, marker) in enumerate(
        [("geometry", ochre, "s"), ("loss", grey, "o"), ("signed", teal, "D")]
    ):
        ax.scatter(
            [stress[k, name] for k in tracks],
            np.arange(3)[::-1] + (1 - i) * 0.21,
            c=col,
            s=58,
            marker=marker,
            zorder=3,
        )
    ax.set_yticks([2, 1, 0], ["Line", "L-shape", "Circle"])
    ax.set_xticks(range(0, 9, 2))
    ax.set_xlim(0, 8.6)
    ax.set_ylim(-0.5, 2.5)
    ax.grid(axis="x", color="#E0E7ED")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=7, colors=navy, labelsize=11)
    ax.legend(
        ["Geometry", "Deletion", "Signed"],
        loc="upper center",
        bbox_to_anchor=(0.43, -0.19),
        ncol=3,
        frameon=False,
        handletextpad=0.2,
        columnspacing=0.8,
        fontsize=10,
    )
    for x, title in [(0.72, "Next step"), (0.885, "GTSAM")]:
        label(x, 0.573, title, 11, navy, "bold", ha="center")
    for x in [0.72, 0.885]:
        label(
            x,
            0.537,
            "vs. motion" if x < 0.8 else "vs. equal weights",
            9,
            grey,
            ha="center",
        )
    for i, k in enumerate(tracks):
        y = 0.47 - i * 0.091
        label(0.57, y, k.capitalize() if k != "L-shape" else k, 11)
        for x, v in [
            (0.72, forecast[k, "joint"] - forecast[k, "motion"]),
            (0.885, graph[k, "matrix"] - graph[k, "equal"]),
        ]:
            label(x, y, f"{v:+.3f}", 12, teal if v < 0 else ochre, "bold", ha="center")
    label(0.72, 0.207, "75% retained", 9, grey, ha="center")
    label(0.885, 0.207, "All poses", 9, grey, ha="center")
    label(
        0.04,
        0.095,
        "1,356 overlapping scan pairs   /   32-beam sectors   /   ±8 intensity counts   /   1 m yaw lever for the stress metric",
        10,
        navy,
    )
    label(
        0.04,
        0.052,
        "Simulated intensity changes on real recordings. Tracking selects usable intervals and scores errors. The signed method is exploratory.",
        9,
        grey,
    )
    fig.savefig(ROOT / "scorecard.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
