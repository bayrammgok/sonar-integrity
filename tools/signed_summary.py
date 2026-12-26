"""Pool within-segment squared errors with explicit denominators."""

import csv
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist


def summarize(root):
    with (root / "navigation.csv").open() as f:
        rows = list(csv.DictReader(f))
    groups = {}
    for row in rows:
        groups.setdefault(row["clip"], {})[row["policy"]] = row
    with (root / "coverage.csv").open() as f:
        clips = list(csv.DictReader(f))
    with (root / "summary.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        policies = list(next(iter(groups.values())))
        writer.writerow(["clip", "metric", "full", "n", "stationary", *policies])
        for c in clips:
            name = c["clip"]
            keys = [k for k in groups if k.startswith(name + "_")]
            full = c["segments"] == "1" and c["input"] == c["covered"]
            if not keys or len(keys) != int(c["segments"]):
                raise ValueError(name)
            counts = []
            ref = []
            for k in keys:
                if set(groups[k]) != set(policies):
                    raise ValueError(k)
                with np.load(root / f"{k}.npz") as d:
                    truth = d["truth"][:, :2]
                n = len(truth)
                counts.append([n * (n - 1) // 2, n])
                ref.append(
                    [
                        np.mean(pdist(truth) ** 2),
                        np.mean(np.sum((truth - truth[0]) ** 2, axis=1)),
                    ]
                )
            if sum(v[1] for v in counts) != int(c["covered"]):
                raise ValueError(name)
            for i, metric in enumerate(["distance_rmse_m", "initial_frame_rmse_m"]):
                w = np.array(counts)[:, i]
                values = np.array(
                    [[float(groups[k][p][metric]) for p in policies] for k in keys]
                )
                rmse = np.sqrt(np.average(values**2, axis=0, weights=w))
                zero = np.sqrt(np.average(np.array(ref)[:, i], weights=w))
                writer.writerow([name, metric, full, sum(w), zero, *rmse])
                print(name, i, full, *np.round([zero, *rmse], 4))


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
