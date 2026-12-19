"""Dissect initialization sensitivity by changing the start ping on L-shape."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from fusion import metrics
from navigation import clouds, reference, rot

from sonar_integrity.registration import heading, register


def main(data, study, out):
    path = study / "near-40" / "L-shape"
    with np.load(path / "beams.npz") as d:
        ref, ok = reference(data / "L-shape.bag", d["header_ns"])
        if not ok.all():
            raise ValueError("Expected continuous tracking")
        scans = [
            p * [1, -1]
            for p in clouds(
                d,
                json.loads((path / "summary.json").read_text())["resolution_m"],
                "all",
            )
        ]
        q = [v[v > 0].astype(float) for v in d["break_cost"]]
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "phase",
                "method",
                "trajectory_m",
                "step_m",
                "yaw_deg",
                "worst_start",
                "worst_step_m",
                "initial_deg",
                "tracked_deg",
            ]
        )
        for phase in range(10):
            ids = np.arange(phase, len(ref), 10)
            for mode in ("search", "search_weighted", "dual"):
                e = np.array(
                    [
                        register(scans[i], scans[i + 10], q[i], q[i + 10], mode)
                        for i in ids[:-1]
                    ]
                )
                expected = np.array(
                    [rot(-ref[i, 2]) @ (ref[i + 10, :2] - ref[i, :2]) for i in ids[:-1]]
                )
                errors = np.linalg.norm(e[:, :2] - expected, axis=1)
                i = ids[errors.argmax()]
                h = heading(scans[i], scans[i + 10], q[i], q[i + 10], mode != "search")
                w.writerow(
                    [
                        phase,
                        mode,
                        *metrics(ref[ids], e)[:3],
                        i,
                        errors.max(),
                        np.rad2deg(h) if mode != "dual" else "",
                        np.rad2deg(ref[i + 10, 2] - ref[i, 2]),
                    ]
                )


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
