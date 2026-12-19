"""Render the two study figures from the published aggregate CSVs."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

root = Path(__file__).resolve().parents[1] / "docs"
ink = "#112d3e"
teal = "#006f70"
rust = "#b24a24"
gray = "#546677"
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "text.color": ink,
        "axes.labelcolor": gray,
        "xtick.color": gray,
        "ytick.color": ink,
        "svg.fonttype": "none",
        "svg.hashsalt": "sonar",
    }
)
tracks = ["line", "L-shape", "circle"]


def canvas(title, sub):
    fig, axes = plt.subplots(1, 3, figsize=(12, 5))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.65, bottom=0.24, wspace=0.28)
    fig.text(
        0.05, 0.91, "SONAR INTEGRITY     /     BAYRAM GÖK", weight="bold", color=teal
    )
    fig.text(0.05, 0.8, title, weight="bold", fontsize=20)
    fig.text(0.05, 0.73, sub, fontsize=12, color=gray)
    for ax in axes:
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
    return fig, axes


def export(fig, name, foot):
    fig.text(0.05, 0.055, foot, color=gray, fontsize=11)
    for ext in ("png", "svg"):
        fig.savefig(
            root / (name + "." + ext),
            dpi=180,
            metadata={"Date": None} if ext == "svg" else {},
        )


def main():
    with (root / "navigation.csv").open() as f:
        nav = {
            (r["track"], r["method"]): float(r["trajectory_m"])
            for r in csv.DictReader(f)
            if r["stride"] == "5"
        }
    fig, axes = canvas(
        "Filtering improved one trajectory and degraded two",
        "Horizontal position RMSE in metres   /   Every fifth ping   /   Shorter bars indicate less error",
    )
    for ax, (method, label, color) in zip(
        axes,
        [
            ("all", "All detections", ink),
            ("random", "Random 75%", gray),
            ("break_cost", "Exact margin 75%", teal),
        ],
    ):
        ax.set_title(label, loc="left", weight="bold", color=color)
        ax.set(
            xlim=(0, 1.78),
            xticks=[0, 0.5, 1, 1.5],
            yticks=[2, 1, 0],
            yticklabels=tracks,
        )
        ax.grid(axis="x", color="#dce6ea")
        for y, t in zip([2, 1, 0], tracks):
            v = nav[t, method]
            ax.barh(y, v, height=0.38, color=color)
            ax.text(v + 0.035, y, f"{v:.3f}", va="center", weight="bold")
    export(
        fig,
        "navigation",
        "Tank replay   /   Assumed sensor axes and zero offset   /   Circle uses the longest continuous tracked segment.",
    )
    with (root / "results.csv").open() as f:
        data = [
            r
            for r in csv.DictReader(f)
            if r["first_row"] == "near" and r["threshold"] == "40"
        ]
    fig, axes = canvas(
        "More stable first returns at matched coverage",
        "Next-ping change above 25 cm or loss   /   Horizontal axis shows the fraction retained",
    )
    for ax, t in zip(axes, tracks):
        rows = [r for r in data if r["sequence"] == t]
        ax.set_title(t, loc="left", weight="bold")
        ax.set(ylim=(0, 15), yticks=[0, 5, 10, 15], xticks=[25, 50, 75, 100])
        ax.grid(axis="y", color="#dce6ea")
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_formatter(PercentFormatter(100, 0))
        for key, color, marker in [
            ("crossing", gray, "s"),
            ("prefix", rust, "^"),
            ("certificate", teal, "o"),
        ]:
            ax.plot(
                [float(r["retained_pct"]) for r in rows],
                [100 * float(r[key]) for r in rows],
                marker=marker,
                color=color,
                lw=2.4,
            )
    fig.legend(
        axes[0].lines,
        ["Crossing", "Prefix peak", "Exact margin"],
        loc="lower center",
        bbox_to_anchor=(0.5, 0.09),
        ncol=3,
        frameon=False,
    )
    export(
        fig,
        "risk",
        "Three tank recordings   /   Near-first assumption   /   Threshold 40   /   Stability alone does not establish accuracy.",
    )


if __name__ == "__main__":
    main()
