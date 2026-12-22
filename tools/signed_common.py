"""Restrict each pair of graphs to identical connected time intervals."""

import csv
import sys
from pathlib import Path

import numpy as np


def restrict(d, start, stop):
    stride = len(d["ns"]) - len(d["pose"])
    if not 0 <= start < stop <= len(d["ns"]) or stop - start <= stride:
        raise ValueError("Too short or invalid window")
    return {
        k: (
            v
            if k == "resolution"
            else v[start:stop]
            if k in ("ns", "truth")
            else v[start : stop - 1]
            if k == "single"
            else v[start : stop - stride]
        )
        for k, v in d.items()
    }


def load(root, name):
    out = []
    for p in sorted(root.glob(name + "_*.npz")):
        with np.load(p) as data:
            out.append((int(p.stem.split("_")[-1]), dict(data)))
    return out


def main(left, right, out):
    folders = [out / "picks", out / "flow"]
    for folder in folders:
        folder.mkdir(parents=True, exist_ok=False)
    totals = [[], []]
    with (left / "coverage.csv").open() as f:
        for c in csv.DictReader(f):
            name = c["clip"]
            count = np.zeros((2, 4), int)
            for i, a in load(left, name):
                for j, b in load(right, name):
                    start = max(i, j)
                    stop = min(i + len(a["ns"]), j + len(b["ns"]))
                    stride = len(a["ns"]) - len(a["pose"])
                    if stop - start <= stride:
                        continue
                    pair = [
                        restrict(d, start - s, stop - s) for s, d in ((i, a), (j, b))
                    ]
                    for k in ("ns", "truth"):
                        np.testing.assert_array_equal(pair[0][k], pair[1][k])
                    for r, d in enumerate(pair):
                        np.savez(folders[r] / f"{name}_{start:03}.npz", **d)
                        count[r] += [
                            1,
                            stop - start,
                            len(d["pose"]),
                            sum(d["rank"] == 3),
                        ]
            for r in range(2):
                totals[r].append([name, c["input"], *count[r]])
    for folder, rows in zip(folders, totals, strict=True):
        with (folder / "coverage.csv").open("w", newline="") as stream:
            w = csv.writer(stream)
            w.writerow(
                [
                    "clip",
                    "input",
                    "segments",
                    "covered",
                    "long_possible_in_segments",
                    "usable",
                ]
            )
            w.writerows(rows)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
