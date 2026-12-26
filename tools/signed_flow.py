"""Experimental fan-image trajectory using tracked points and signed constraints."""

import csv
import io
import itertools
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from signed_field import clips, observations

from sonar_integrity.motion import rotation
from sonar_integrity.registration import register
from sonar_integrity.signed import signed_constraint


def rigid(source, target, *, rescue=True):
    try:
        return _fit_rigid(source, target, np.ones(len(source)))
    except ValueError:
        if not rescue or len(source) < 12:
            raise
        # A few long tracks may move the least-squares seed outside the robust basin.
        diff = target - source
        residual = np.linalg.norm(diff - np.median(diff, axis=0), axis=1)
        scale = max(2.0, float(np.median(residual)))
        return _fit_rigid(source, target, 1 / (1 + (residual / scale) ** 2))


def _fit_rigid(source, target, w):
    """Fit a proper SE(2) transform in pixels with robust reprojection weights."""

    for _ in range(8):
        if (w > 0.1).sum() < 12:
            raise ValueError("Insufficient supported tracks")
        x, y = [np.average(p, axis=0, weights=w) for p in (source, target)]
        h = ((source - x) * w[:, None]).T @ (target - y)
        angle = np.arctan2(h[0, 1] - h[1, 0], h[0, 0] + h[1, 1])
        r = rotation(angle)
        d = y - r @ x
        residual = np.linalg.norm(source @ r.T + d - target, axis=1)
        w = 1 / (1 + (residual / 2) ** 2)
    if (residual < 3).sum() < 12:
        raise ValueError("Unsupported rigid fit")
    return np.r_[d, angle]


def image(raw):
    a = np.asarray(Image.open(io.BytesIO(raw)))
    if a.ndim == 3:
        a = a.max(2)
    return cv2.GaussianBlur(a, (5, 5), 1.2)


def tracks(a):
    h, w = a.shape
    x = h - 1 - np.arange(h)[:, None]
    y = (w - 1) / 2 - np.arange(w)[None, :]
    radius = np.hypot(x, y)
    mask = ((radius > 0.12 * h) & (radius < 0.96 * h) & (abs(y) < 1.9 * x)).astype(
        np.uint8
    )
    return cv2.goodFeaturesToTrack(a, 320, 0.008, 12, mask=mask, blockSize=9)


def fit(a, b, p, res, *, rescue=False):
    if p is None or len(p) < 12:
        raise ValueError("Too few features")
    kw = {"winSize": (31, 31), "maxLevel": 3}
    q, s, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None, **kw)
    back, t, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None, **kw)
    ok = ((s * t).ravel() > 0) & (np.linalg.norm((back - p)[:, 0], axis=1) < 1.5)
    origin = np.array([a.shape[0] - 1, (a.shape[1] - 1) / 2])
    source, target = [origin - v[ok, 0, ::-1] for v in (p, q)]
    pose = rigid(source, target, rescue=rescue)
    pose[:2] *= res
    return pose


def generate(raw, maximum, stride, hybrid=False):
    points, rays, res = observations(raw, maximum, 96)
    frames = [image(p) for p in raw]
    features = [tracks(a) for a in frames]

    fallback = set()

    def match(i, j):
        try:
            return fit(frames[j], frames[i], features[j], res, rescue=hybrid)
        except ValueError:
            if not hybrid:
                raise
            x, y = points[i][0], points[j][0]
            pose = register(x, y, np.ones(len(x)), np.ones(len(y)), "search")
            fallback.add((i, j))
            return pose

    edges = []
    cuts = [0]
    for i in range(len(raw) - 1):
        try:
            edges.append(match(i, i + 1))
        except ValueError:
            cuts.append(i + 1)
            edges.append(None)
    cuts.append(len(raw))
    for start, stop in itertools.pairwise(cuts):
        n = stop - start - stride
        if n < 1:
            continue
        pose = np.zeros((n, 3))
        signed = np.zeros((n, 3, 3))
        rank = np.zeros(n, int)
        valid = np.zeros(n, bool)
        for k in range(n):
            i = start + k
            j = i + stride
            try:
                pose[k] = match(i, j)
                rank[k] = 3
                signed[k], _ = signed_constraint(
                    points[i][0], pose[k], points[j][1], rays, 0, res
                )
                valid[k] = True
            except ValueError:
                continue
        yield (
            start,
            stop,
            {
                "single": np.array(edges[start : stop - 1]),
                "pose": pose,
                "rank": rank,
                "signed": signed,
                "resolution": res,
                "supported": valid,
                "fallback_count": sum(start <= i < j < stop for i, j in fallback),
            },
        )


def main(root, out, reserve):
    cv2.setNumThreads(1)
    out.mkdir(exist_ok=False, parents=True)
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
                "signed_supported",
                "fallback_count",
            ]
        )
        for name, maximum, stride, (raw, ns, truth) in clips(root, reserve):
            if len(ns) != 154 or not np.all((np.diff(ns) > 0) & (np.diff(ns) <= 10**9)):
                raise ValueError("Time discontinuity")
            totals = np.zeros(6, int)
            for i, j, d in generate(raw, maximum, stride, hybrid=reserve == "final"):
                totals += [
                    1,
                    j - i,
                    len(d["pose"]),
                    sum(d["rank"] == 3),
                    sum(d["supported"]),
                    d.pop("fallback_count"),
                ]
                np.savez(out / f"{name}_{i:03}.npz", **d, ns=ns[i:j], truth=truth[i:j])
            print(name, *totals, flush=True)
            writer.writerow([name, len(ns), *totals])
            f.flush()


if __name__ == "__main__":
    if sys.argv[3] not in ("pilot", "reserve", "final"):
        raise ValueError("Unknown split")
    main(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        "final" if sys.argv[3] == "final" else sys.argv[3] == "reserve",
    )
