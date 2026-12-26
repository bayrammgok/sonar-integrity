"""Reproduce the tracked control with cached, unchanged geometry estimates."""

import sys
from pathlib import Path

import numpy as np

from sonar_integrity.records import oculus
from sonar_integrity.signed import fan, signed_constraint


def main(data, study, out):
    out.mkdir(exist_ok=True, parents=True)
    for name in ("line", "L-shape", "circle"):
        with np.load(study / f"{name}.npz") as f:
            d = dict(f)
        points = []
        matrices = []
        for p in oculus(data / f"{name}.bag", "near"):
            if not d["ns"][0] <= p.ns <= d["ns"][-1]:
                continue
            i = len(points)
            if p.ns != d["ns"][i]:
                raise ValueError("Clock mismatch")
            a = -np.deg2rad(p.bearings)
            rays = np.column_stack([np.cos(a), np.sin(a)])
            pts, bins = fan(p.image, p.origin, p.resolution, rays)
            points.append(pts)
            if i >= 5:
                loss, _ = signed_constraint(
                    points[i - 5], d["pose"][i - 5], bins, rays, p.origin, p.resolution
                )
                matrices.append(loss)
        if len(points) != len(d["ns"]):
            raise ValueError("Missing frames")
        np.savez(
            out / f"{name}.npz",
            **{k: d[k] for k in ("truth", "rank", "single", "pose", "ns")},
            signed=matrices,
            resolution=p.resolution,
        )
        print(name, len(points), flush=True)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
