"""Paired raw-intensity response on recorded imagery. No changes to input bags."""

import csv
import sys
from collections import deque
from pathlib import Path

import numpy as np

from sonar_integrity.core import scores
from sonar_integrity.records import oculus
from sonar_integrity.registration import register
from sonar_integrity.sector import coherent_response, sector_loss, support_rows


def shift(image, start, width, delta):
    """Saturating additive offset on a contiguous part of the fan."""
    out = image.copy()
    band = out[:, start : start + width]
    band[:] = np.clip(band.astype(np.int16) + delta, 0, 255)
    return out


def response(target, pose, p, bins, rays, width, budget):
    variants = [
        scores(shift(p.image, 0, len(bins), delta), p.resolution)[0]
        for delta in (-budget, budget)
    ]

    # Same signed images, selecting by total absolute range change alone.
    # Limit jumps and charge missing/new picks the matcher gate.
    def radial(v):
        delta = np.where(
            (v < 0) != (bins < 0), 0.18, np.minimum(0.18, abs(v - bins) * p.resolution)
        )
        return np.convolve(delta, np.ones(width), mode="valid")

    k = int(np.maximum(*map(radial, variants)).argmax())
    return k, coherent_response(
        target, pose, [bins, *variants], rays, p.origin, p.resolution, width, budget
    )


def cloud(ping):
    a = np.deg2rad(-ping.bearings)
    rays = np.column_stack((np.cos(a), np.sin(a)))
    bins, cost, *_ = scores(ping.image, ping.resolution)
    return rays, bins, cost


def run(bag, d, width=32, budget=8, *, signed=False):
    rng = np.random.default_rng(42)
    history = deque(maxlen=6)
    count = 0
    for p in oculus(bag, "near"):
        if p.ns < d["ns"][0] or p.ns > d["ns"][-1]:
            continue
        rays, bins, cost = cloud(p)
        pts = rays[bins >= 0] * (p.resolution * bins[bins >= 0, None])
        history.append(pts)
        if len(history) < 6:
            continue
        i = count
        count += 1
        if p.ns != d["ns"][i + 5]:
            raise ValueError("Wrong pairing")
        pose = d["pose"][i]
        target = history[0]
        rows = support_rows(target, pts, pose, np.flatnonzero(bins >= 0), len(cost))
        mask = (cost > 0) & (cost <= budget)
        pick = sector_loss(rows, mask, width)
        if pick.start != d["start"][i]:
            raise ValueError("Replay mismatch")
        windows = np.convolve(mask.astype(int), np.ones(width, dtype=int), mode="valid")
        starts = {
            "loss": pick.start,
            "geometry": sector_loss(rows, cost > 0, width).start,
            "count": int(windows.argmax()),
            "uniform": int(rng.integers(len(windows))),
        }
        if signed:
            starts["radial"], prediction = response(
                target, pose, p, bins, rays, width, budget
            )
            starts["response"] = prediction.start
        changes = {}
        for name, k in starts.items():
            effects = []
            for delta in (-budget, budget):
                if (k, delta) not in changes:
                    new = shift(p.image, k, width, delta)
                    bs = scores(new[:, k : k + width], p.resolution)[0]
                    j = bins.copy()
                    j[k : k + width] = bs
                    x = rays[j >= 0] * (p.resolution * j[j >= 0, None])
                    try:
                        perturbed = register(
                            target, x, np.ones(len(target)), np.ones(len(x)), "search"
                        )
                        changes[k, delta] = np.linalg.norm(perturbed - pose)
                    except ValueError:
                        changes[k, delta] = np.nan
                effects.append(changes[k, delta])
            yield i, name, k, windows[k], *effects
    if count != len(d["pose"]):
        raise ValueError("Incomplete replay")


def main(data, root):
    with (root / "stress.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "track",
                "method",
                "pairs",
                "failed",
                "valid_common",
                "median_max_m_equiv",
                "p90_max_m_equiv",
                "loss_larger",
                "ties",
            ]
        )
        for name in ("line", "L-shape", "circle"):
            with np.load(root / f"{name}.npz") as d:
                result = {}
                for i, key, k, n, minus, plus in run(data / f"{name}.bag", dict(d)):
                    result.setdefault(key, []).append(np.maximum(minus, plus))
            valid = np.all(np.isfinite(list(result.values())), axis=0)
            a = np.array(result["loss"])[valid]
            for key, vals in result.items():
                b = np.array(vals)[valid]
                row = [
                    name,
                    key,
                    len(vals),
                    sum(~np.isfinite(vals)),
                    len(b),
                    *np.quantile(b, [0.5, 0.9]),
                    sum(a > b),
                    sum(a == b),
                ]
                w.writerow(row)
                print(*row, flush=True)
            out.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
