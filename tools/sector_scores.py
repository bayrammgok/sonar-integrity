"""Paired risk/coverage and sector-removal controls on local replay outputs."""

import csv
import sys
from pathlib import Path

import numpy as np

from sonar_integrity.core import risk


def scores(d, lead):
    """Match the current diagnostic to this edge or the next edge of its phase."""
    stride = len(d["truth"]) - len(d["pose"])
    if lead not in (0, 1) or stride < 1:
        raise ValueError("Invalid lead or stride")
    offset = lead * stride
    idx = np.flatnonzero(d["rank"][: len(d["pose"]) - offset] == 3)
    err = d["error"][idx + offset]
    xy2 = np.sum(err[:, :2] ** 2, axis=1)
    yaw2 = np.rad2deg(err[:, 2]) ** 2
    travel = d["travel"]
    alarms = {
        "residual": d["residual"],
        "condition": -d["conditioning"],
        "fragile": d["fragile"],
        "geometry": d["geometry"],
        "shuffled": d["shuffled"],
        "loss": d["loss"],
        "motion": travel,
        "motion_geometry": travel * np.sqrt(d["geometry"]),
        "motion_shuffled": travel * np.sqrt(d["shuffled"]),
        "joint": travel * np.sqrt(d["loss"]),
    }
    yield "all", len(idx), 1, np.sqrt(xy2.mean()), np.sqrt(yaw2.mean())
    for name, alarm in alarms.items():
        yield (
            name,
            len(idx),
            0.75,
            *(np.sqrt(risk(-alarm[idx], value, 0.75)) for value in (xy2, yaw2)),
        )


def main(root):
    with (
        (root / "ranking.csv").open("w", newline="") as f,
        (root / "removal.csv").open("w", newline="") as g,
    ):
        w, r = csv.writer(f), csv.writer(g)
        w.writerow(
            [
                "track",
                "lead_edges",
                "score",
                "pairs",
                "retention",
                "translation_rmse_m",
                "yaw_rmse_deg",
            ]
        )
        r.writerow(
            [
                "track",
                "edges",
                "rank_deficient",
                "median_dropped",
                "selected_fail",
                "random_fail",
                "paired",
                "selected_median_m_equiv",
                "random_median_m_equiv",
                "selected_larger",
                "ties",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            with np.load(root / f"{name}.npz") as d:
                for lead in (0, 1):
                    for row in scores(d, lead):
                        w.writerow([name, lead, *row])
                a, b = d["selected"], d["random"]
                ok = np.isfinite(a) & np.isfinite(b)
                r.writerow(
                    [
                        name,
                        len(a),
                        sum(d["rank"] < 3),
                        np.median(d["dropped"]),
                        sum(~np.isfinite(a)),
                        sum(~np.isfinite(b)),
                        sum(ok),
                        np.median(a[ok]),
                        np.median(b[ok]),
                        sum(a[ok] > b[ok]),
                        sum(a[ok] == b[ok]),
                    ]
                )


if __name__ == "__main__":
    main(Path(sys.argv[1]))
