"""Score each start offset, either skipping sonar frames or composing all edges."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from fusion import metrics
from navigation import clouds, reference

from sonar_integrity.registration import register
from sonar_integrity.trajectory import compose


def main(data, study, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "track",
                "stride",
                "phase",
                "weighted",
                "sampling",
                "pairs",
                "trajectory_m",
                "step_m",
                "yaw_deg",
                "stationary_m",
            ]
        )
        for label in ("line", "L-shape", "circle"):
            path = study / "near-40" / label
            with np.load(path / "beams.npz") as d:
                ref, ok = reference(data / (label + ".bag"), d["header_ns"])
                valid = np.flatnonzero(ok)
                block = max(
                    np.split(valid, np.flatnonzero(np.diff(valid) > 1) + 1), key=len
                )
                if np.any(np.diff(d["ping_id"][block]) != 1):
                    raise ValueError("Gap")
                step = json.loads((path / "summary.json").read_text())["resolution_m"]
                scans = [p * [1, -1] for p in clouds(d, step, "all")]
                q = [v[v > 0].astype(float) for v in d["break_cost"]]
                for mode in ("search", "search_weighted"):

                    def edge(i, j, scans=scans, q=q, mode=mode):
                        return register(scans[i], scans[j], q[i], q[j], mode)

                    dense = {i: edge(i, i + 1) for i in block[:-1]}
                    for stride in (2, 5, 10):
                        for phase in range(stride):
                            ids = block[phase::stride]
                            sparse = np.array([edge(i, i + stride) for i in ids[:-1]])
                            full = np.array(
                                [
                                    compose(
                                        np.array([dense[i + k] for k in range(stride)])
                                    )
                                    for i in ids[:-1]
                                ]
                            )
                            for method, e in (("skip", sparse), ("compose", full)):
                                w.writerow(
                                    [
                                        label,
                                        stride,
                                        phase,
                                        int(mode == "search_weighted"),
                                        method,
                                        len(e),
                                        *metrics(ref[ids], e),
                                    ]
                                )
                            f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
