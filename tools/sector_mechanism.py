"""Audit what the deletion proxy misses under coherent intensity changes."""

import csv
import sys
from pathlib import Path

import numpy as np
from sector_stress import shift

from sonar_integrity.core import scores
from sonar_integrity.records import oculus


def outcomes(bins, variants, resolution):
    """Classify old picks for each sign, including shifts inside tolerance."""
    present = bins >= 0
    moved = variants != bins
    broken = present & ((variants < 0) | (abs(variants - bins) * resolution > 0.25))
    small = present & moved & ~broken
    new = ~present & (variants >= 0)
    return broken, small, new


def explain(bag, d, width=32, budget=8):
    count = 0
    for p in oculus(bag, "near"):
        if not d["ns"][5] <= p.ns <= d["ns"][-1]:
            continue
        if p.ns != d["ns"][count + 5]:
            raise ValueError("Wrong pairing")
        start = int(d["start"][count])
        band = p.image[:, start : start + width]
        bins, cost, *_ = scores(band, p.resolution)
        variants = np.array(
            [
                scores(shift(band, 0, width, delta), p.resolution)[0]
                for delta in (-budget, budget)
            ]
        )
        broken, small, new = outcomes(bins, variants, p.resolution)
        fragile = (cost > 0) & (cost <= budget)
        if (
            not np.array_equal(broken.any(axis=0), fragile)
            or fragile.sum() != d["dropped"][count]
        ):
            raise ValueError("Observed break set differs from exposure")
        count += 1
        yield [
            fragile.sum(),
            broken.sum(axis=1).max(),
            (small & ~fragile).any(axis=0).sum(),
            new.any(axis=0).sum(),
        ]
    if count != len(d["start"]):
        raise ValueError("Incomplete pairing")


def main(data, root):
    with (root / "mechanism.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "track",
                "pairs",
                "fragile_picks",
                "best_sign_breaks",
                "mixed_sign_pairs",
                "outside_mask_small_shifts",
                "new_picks",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            with np.load(root / f"{name}.npz") as d:
                a, b, c, e = np.array(list(explain(data / f"{name}.bag", d))).T
            row = [name, len(a), sum(a), sum(b), sum(a > b), sum(c), sum(e)]
            print(row)
            w.writerow(row)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
