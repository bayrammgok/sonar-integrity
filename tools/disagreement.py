"""Audit per-pair disagreement without ever dropping steps from a trajectory."""

import csv
import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from navigation import clouds, reference, rot

from sonar_integrity.registration import register


def main(data, study, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "track",
                "stride",
                "start",
                "end",
                "warning",
                "separation_m",
                "separation_deg",
                "plain_error_m",
                "weighted_error_m",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            path = study / "near-40" / name
            with np.load(path / "beams.npz") as d:
                ref, ok = reference(data / (name + ".bag"), d["header_ns"])
                valid = np.flatnonzero(ok)
                ids = max(
                    np.split(valid, np.flatnonzero(np.diff(valid) > 1) + 1), key=len
                )
                scans = [
                    p * [1, -1]
                    for p in clouds(
                        d,
                        json.loads((path / "summary.json").read_text())["resolution_m"],
                        "all",
                    )
                ]
                q = [v[v > 0].astype(float) for v in d["break_cost"]]
                for stride in (5, 2, 10):
                    for i, j in pairwise(ids[::stride]):
                        a, b = [
                            register(scans[i], scans[j], q[i], q[j], mode)
                            for mode in ("search", "search_weighted")
                        ]
                        length = np.linalg.norm(a[:2] - b[:2])
                        degrees = abs(np.rad2deg(a[2] - b[2]))
                        warn = length > 0.10 or degrees > 5
                        truth = rot(-ref[i, 2]) @ (ref[j, :2] - ref[i, :2])
                        w.writerow(
                            [
                                name,
                                stride,
                                i,
                                j,
                                int(warn),
                                length,
                                degrees,
                                *[np.linalg.norm(v[:2] - truth) for v in (a, b)],
                            ]
                        )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
