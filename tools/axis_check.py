"""Check bearing sign by scan agreement under gyro rotation, without tracking data."""

import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from fusion import clouds, gyro, integrate, rot
from scipy.spatial import cKDTree


def main(data, study):
    for name in ("line", "L-shape", "circle"):
        path = study / "near-40" / name
        with np.load(path / "beams.npz") as d:
            ns = d["header_ns"]
            ts = (ns - ns[0]) * 1e-9
            t, z = gyro(data / (name + ".bag"), ns[0])
            scans = list(
                clouds(
                    d,
                    json.loads((path / "summary.json").read_text())["resolution_m"],
                    "all",
                )
            )
            errors = []
            for i, j in pairwise(range(0, len(ns), 5)):
                a = integrate(t, z, ts[i], ts[j])
                if a is None or abs(a) < 0.03:
                    continue
                tree = cKDTree(scans[i])
                errors.append(
                    [
                        np.median(tree.query(scans[j] @ rot(sign * a).T)[0])
                        for sign in (-1, 1)
                    ]
                )
            if errors:
                print(
                    name,
                    len(errors),
                    np.median(errors, axis=0),
                    sum(x < y for x, y in errors),
                )
            else:
                print(name, "no turns")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
