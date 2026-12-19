"""Paired sonar-only ablation. The tracking stream is used for scoring only."""

import csv
import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from fusion import metrics
from navigation import clouds, reference

from sonar_integrity.registration import register


def main(data, study, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "track",
                "stride",
                "mode",
                "pairs",
                "trajectory_m",
                "step_m",
                "yaw_deg",
                "stationary_m",
                "mirror_m",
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
                shuffled = [
                    np.random.default_rng(i).permutation(v) for i, v in enumerate(q)
                ]
                for stride in (5, 2, 10):
                    ids = block[::stride]
                    for mode in (
                        "geometry",
                        "legacy",
                        "projected",
                        "flat",
                        "shuffled",
                        "search",
                        "search_weighted",
                        "search_shuffle",
                        "dual",
                    ):
                        quality = (
                            shuffled if mode in ("shuffled", "search_shuffle") else q
                        )
                        e = np.array(
                            [
                                register(
                                    scans[i], scans[j], quality[i], quality[j], mode
                                )
                                for i, j in pairwise(ids)
                            ]
                        )
                        w.writerow(
                            [
                                label,
                                stride,
                                mode,
                                len(e),
                                *metrics(ref[ids], e),
                                metrics(ref[ids], e * [1, -1, -1])[0],
                            ]
                        )
                        f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
