"""Build reference-free scan matches, then attach independently read scores."""

import csv
import itertools
import sys
from pathlib import Path

import numpy as np
from signed_inputs import aracati, polar, sunboat, verify

from sonar_integrity.registration import register
from sonar_integrity.signed import fan, signed_constraint


def observations(images, maximum, threshold):
    points = []
    for png in images:
        a, rays, res = polar(png, maximum)
        x, bins = fan(a, 0, res, rays, threshold)
        points.append((x, bins))
    return points, rays, res


def factors(points, rays, res, stride):
    def fit(i, k):
        x, y = points[i][0], points[i + k][0]
        return register(x, y, np.ones(len(x)), np.ones(len(y)), "search")

    adjacent = []
    failures = []
    for i in range(len(points) - 1):
        try:
            adjacent.append(fit(i, 1))
        except ValueError:
            failures.append(i)
            adjacent.append(None)
    # Never infer a trajectory across a failed adjacent match.
    boundaries = [0, *[i + 1 for i in failures], len(points)]
    for start, stop in itertools.pairwise(boundaries):
        if stop - start < stride + 1:
            continue
        n = stop - start - stride
        pose = np.zeros((n, 3))
        signed = np.zeros((n, 3, 3))
        rank = np.zeros(n, dtype=int)
        for j in range(n):
            i = j + start
            try:
                pose[j] = fit(i, stride)
                signed[j], _ = signed_constraint(
                    points[i][0], pose[j], points[i + stride][1], rays, 0, res
                )
                rank[j] = 3
            except ValueError:
                continue
        yield (
            start,
            stop,
            {
                "single": np.array(adjacent[start : stop - 1]),
                "pose": pose,
                "signed": signed,
                "rank": rank,
                "resolution": res,
            },
        )


def clips(root, reserve=False):
    files = verify(
        root,
        "final.sha256"
        if reserve == "final"
        else "reserve.sha256"
        if reserve
        else "inputs.sha256",
    )
    labels = [10, 90] if reserve == "final" else [35, 65] if reserve else [20, 50, 80]
    for i in labels:
        yield f"aracati-{i}", 50, 3, aracati(root / f"ara{i if reserve else i // 10}")
    for session in ["am", "pm"]:
        for i, clip in zip(labels, sunboat(root, files, session), strict=True):
            yield f"sunboat-{session}-{i}", 20, 2, clip


def main(root, out, reserve=False):
    out.mkdir(parents=True, exist_ok=False)
    with (out / "coverage.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "clip",
                "input",
                "segments",
                "covered",
                "long_possible_in_segments",
                "usable",
                "resolution_m",
            ]
        )
        for name, maximum, stride, (images, ns, truth) in clips(root, reserve):
            if len(ns) != 154 or not np.all((np.diff(ns) > 0) & (np.diff(ns) <= 10**9)):
                raise ValueError("Unexpected length or time gap")
            points, rays, res = observations(images, maximum, 96)
            covered = segments = possible = usable = 0
            for i, j, d in factors(points, rays, res, stride):
                segments += 1
                covered += j - i
                possible += len(d["pose"])
                usable += int(sum(d["rank"] == 3))
                np.savez(out / f"{name}_{i:03}.npz", **d, ns=ns[i:j], truth=truth[i:j])
            row = [name, len(ns), segments, covered, possible, usable, res]
            print(*row, flush=True)
            writer.writerow(row)
            f.flush()


if __name__ == "__main__":
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        "final" if sys.argv[3:] == ["final"] else sys.argv[3:] == ["reserve"],
    )
