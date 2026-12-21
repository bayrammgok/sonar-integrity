"""Additional stress check with SOVIS and ARIS imagery. No XY truth assumed."""

import csv
import hashlib
import sys
from collections import Counter, deque
from pathlib import Path

import numpy as np
from sector_stress import response, shift

from sonar_integrity import records
from sonar_integrity.core import scores
from sonar_integrity.registration import register
from sonar_integrity.repair import dfki_table
from sonar_integrity.sector import sector_loss, support_rows


def scan(p, image):
    bins, cost, *_ = scores(image, p.resolution)
    ids = np.flatnonzero(bins >= 0)
    angle = np.deg2rad(p.bearings[ids])
    return (
        np.column_stack([np.cos(angle), np.sin(angle)])
        * (p.origin + bins[ids, None] * p.resolution),
        ids,
        cost,
    )


def study(stream, max_increment, *, signed=False):
    rng = np.random.default_rng(42)
    history = deque(maxlen=6)
    counts = Counter()
    for source in stream:
        history.append(source)
        if len(history) < 6:
            continue
        counts["windows"] += 1
        if any(
            not 1 <= b.number - a.number <= max_increment
            or b.ns <= a.ns
            or b.mode != a.mode
            or b.gain != a.gain
            or b.image.shape != a.image.shape
            or b.resolution != a.resolution
            or b.origin != a.origin
            for a, b in zip(history, list(history)[1:])
        ):
            counts["change"] += 1
            continue
        target = history[0]
        x, _, _ = scan(target, target.image)
        y, ids, cost = scan(source, source.image)

        def match(m, x=x):
            return register(x, m, np.ones(len(x)), np.ones(len(m)), "search")

        width = len(cost) // 16
        try:
            pose = match(y)
            a = support_rows(x, y, pose, ids, len(cost))
            fragile = (cost > 0) & (cost <= 8)
            loss = sector_loss(a, fragile, width)
        except ValueError:
            counts["invalid"] += 1
            continue
        if loss.rank < 3:
            counts["deficient"] += 1
            continue
        windows = np.convolve(
            fragile.astype(int), np.ones(width, dtype=int), mode="valid"
        )
        starts = [
            loss.start,
            sector_loss(a, cost > 0, width).start,
            int(windows.argmax()),
            int(rng.integers(len(windows))),
        ]
        try:
            if signed:
                angles = np.deg2rad(source.bearings)
                rays = np.column_stack([np.cos(angles), np.sin(angles)])
                bins = scores(source.image, source.resolution)[0]
                radial, prediction = response(x, pose, source, bins, rays, width, 8)
                starts.extend([radial, prediction.start])
            effects = {
                k: max(
                    np.linalg.norm(
                        match(scan(source, shift(source.image, k, width, delta))[0])
                        - pose
                    )
                    for delta in (-8, 8)
                )
                for k in sorted(set(starts))
            }
        except ValueError:
            counts["unpaired"] += 1
            continue
        counts["paired"] += 1
        yield [effects[k] for k in starts]
    yield counts


def recordings(data, definitions):
    table = records.read_table(data / "bearings.csv", "sovis")
    meta = next((data / "aris100").rglob("aris_frame_meta.csv"))
    aris = records.aris(
        meta, np.column_stack([np.arange(128), np.linspace(-14, 14, 128)]), 622, 681
    )
    centers = dfki_table(hashlib.sha256(meta.read_bytes()).hexdigest(), definitions)
    return [
        ("ARIS_uniform", aris, 1),
        ("ARIS_nominal", records.aris(meta, centers, 622, 681), 1),
        ("SOVIS_strict", records.sovis(data / "sovis.parquet", table), 1),
        ("SOVIS_recorded", records.sovis(data / "sovis.parquet", table), 2),
    ]


def main(data, root, definitions):
    with (root / "transfer.csv").open("w", newline="") as out:
        w = csv.writer(out)
        keys = ["windows", "change", "invalid", "deficient", "unpaired", "paired"]
        w.writerow(
            [
                "dataset",
                *keys,
                "loss_median",
                "geometry_median",
                "count_median",
                "uniform_median",
                "loss_larger_uniform",
            ]
        )
        for name, stream, inc in recordings(data, definitions):
            *vals, counts = study(stream, inc)
            z = np.array(vals)
            summary = (
                [*np.median(z, axis=0), sum(z[:, 0] > z[:, 3])] if len(z) else [""] * 5
            )
            row = [name, *[counts[k] for k in keys], *summary]
            print(row, flush=True)
            w.writerow(row)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
