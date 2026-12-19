"""Regenerate the aggregate table and figure. Keep detailed arrays outside Git."""

import csv
import sys
from pathlib import Path

import matplotlib.pyplot as plt

from sonar_integrity.__main__ import audit, read


def replay(data, out):
    out.mkdir(exist_ok=True, parents=True)
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.6), sharey=True)
    with (out / "results.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "sequence",
                "first_row",
                "threshold",
                "pings",
                "hits",
                "excluded_pairs",
                "eligible",
                "jumps",
                "dropouts",
                "retained_pct",
                "certificate",
                "crossing",
                "prefix",
            ]
        )
        for ax, label in zip(axes, ["line", "L-shape", "circle"]):
            for order, th in [("near", 40), ("far", 40), ("near", 20), ("near", 60)]:
                s = audit(
                    read(data / (label + ".bag"), order),
                    out / f"{order}-{th}" / label,
                    th,
                    0.25,
                    order,
                )
                for k, v in s["risk"].items():
                    w.writerow(
                        [
                            label,
                            order,
                            th,
                            *[
                                s[key]
                                for key in [
                                    "pings",
                                    "hits",
                                    "excluded_pairs",
                                    "eligible",
                                    "jumps",
                                    "dropouts",
                                ]
                            ],
                            k,
                            *v.values(),
                        ]
                    )
                if order == "near" and th == 40:
                    for key, title, color, m in [
                        ("crossing", "Crossing", "#666674", "x"),
                        ("prefix", "Prefix peak", "#bc5200", "^"),
                        ("certificate", "Exact margin", "#007291", "o"),
                    ]:
                        ax.plot(
                            [int(k) for k in s["risk"]],
                            [100 * v[key] for v in s["risk"].values()],
                            marker=m,
                            color=color,
                            label=title,
                        )
                    ax.set_title(f"{label}   /   {s['pings']} pings", loc="left")
                    ax.grid(axis="y", alpha=0.25)
                    ax.set_xticks([25, 50, 75, 100])
                    ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Next-ping jump or loss (%)")
    axes[0].set_ylim(bottom=0)
    axes[1].set_xlabel("Detections retained (%)")
    fig.legend(
        *axes[0].get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False
    )
    fig.tight_layout(rect=[0, 0, 1, 0.87])
    fig.savefig(out / "risk.png", dpi=180)


if __name__ == "__main__":
    replay(Path(sys.argv[1]), Path(sys.argv[2]))
