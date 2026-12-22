"""Plot matched navigation changes and the separate full-clip ablation."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "docs" / "signed"


def load(name):
    with (ROOT / name / "summary.csv").open() as f:
        return {
            r["clip"]: r for r in csv.DictReader(f) if r["metric"] == "distance_rmse_m"
        }


def main():
    before, after, full = map(
        load, ["final-matched-picks", "final-matched-hybrid", "final-hybrid"]
    )
    assert before.keys() == after.keys() == full.keys()
    labels = [
        "Aracati 10",
        "Aracati 90",
        "Sunboat AM 10",
        "Sunboat AM 90 *",
        "Sunboat PM 10 *",
        "Sunboat PM 90",
    ]
    blue = "#066B70"
    ink = "#152D46"
    rust = "#AB4618"
    grey = "#586F82"
    fig = plt.figure(figsize=(11, 6), facecolor="white")

    def label(x, y, t, size=11, c=ink, weight="normal", ha="left"):
        fig.text(x, y, t, fontsize=size, color=c, weight=weight, ha=ha)

    label(
        0.04,
        0.925,
        "SONAR INTEGRITY     /     FIELD REPLAY                                     06     FINAL EXCERPTS",
        10,
        blue,
        "bold",
    )
    label(
        0.04, 0.835, "Where did the navigation improvement come from?", 19, ink, "bold"
    )
    label(
        0.04,
        0.774,
        "Pairwise distance RMSE. Lower is better. The two comparisons isolate different effects.",
        11,
        grey,
    )
    label(0.04, 0.68, "Matched intervals    /    m", 13, ink, "bold")
    label(0.655, 0.68, "Signed contribution    /    mm", 13, ink, "bold")
    label(0.04, 0.628, "Original vs. hybrid with both weights", 10, grey)
    label(0.655, 0.628, "Full hybrid minus cycle only, entire clip", 10, grey)
    ax = fig.add_axes([0.21, 0.25, 0.35, 0.33])
    bx = fig.add_axes([0.68, 0.25, 0.26, 0.33])
    for i, k in enumerate(before):
        y = 5 - i
        assert before[k]["n"] == after[k]["n"] and full[k]["full"] == "True"
        a, b = float(before[k]["equal"]), float(after[k]["combined"])
        ax.plot([a, b], [y, y], color="#A9BAC6", lw=2, zorder=1)
        ax.scatter(a, y, color=grey, marker="s", s=36, zorder=2)
        ax.scatter(b, y, color=blue, s=46, zorder=2)
        v = 1000 * (float(full[k]["combined"]) - float(full[k]["cycle"]))
        c = blue if v < 0 else rust
        bx.plot([0, v], [y, y], lw=3, color=c)
        bx.scatter(v, y, s=25, color=c)
        bx.text(
            v + (0.55 if v > 0 else -0.55),
            y,
            f"{v:+.3f}",
            fontsize=10,
            color=c,
            ha="left" if v > 0 else "right",
            va="center",
        )
    for p in (ax, bx):
        p.set_ylim(-0.5, 5.5)
        p.spines[:].set_visible(False)
        p.tick_params(length=0, pad=7, colors=ink, labelsize=10)
        p.grid(axis="x", color="#E1E9EB")
        p.set_axisbelow(True)
    ax.set_yticks(np.arange(6)[::-1], labels)
    ax.set_xlim(-0.15, 7)
    ax.set_xticks(range(8))
    bx.set_yticks([])
    bx.set_xlim(-16, 11)
    bx.set_xticks([-10, -5, 0, 5])
    bx.axvline(0, color=ink, lw=0.8)
    label(0.21, 0.14, "■  Original", 10, grey, "bold")
    label(0.36, 0.14, "●  Hybrid", 10, blue, "bold")
    label(0.67, 0.14, "Lower error", 10, blue, "bold")
    label(0.85, 0.14, "Higher error", 10, rust, "bold")
    label(
        0.04,
        0.075,
        "* Left panel resets both paths at the original tracking gap. Right panel uses all 154 poses without resets.",
        9,
        ink,
    )
    label(
        0.04,
        0.035,
        "Aracati uses surface DGPS. Sunboat uses fused dead reckoning. Clip labels indicate percent offsets within the parent recording.",
        9,
        grey,
    )
    fig.savefig(ROOT / "navigation.png", dpi=180)
    plt.close(fig)


if __name__ == "__main__":
    main()
