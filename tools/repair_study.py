"""Independent checks for the derived views, including the existing manual baseline."""

import csv
import json
import sys
from pathlib import Path

import numpy as np
from external import extract, frames
from fusion import gyro
from navigation import reference

from sonar_integrity.motion import integrate
from sonar_integrity.registration import register


def rms(x):
    return float(np.sqrt(np.mean(np.square(x))))


def poses(data, view, name):
    path = data / (name + ".bag")
    with (view / "poses.csv").open() as f:
        rows = list(csv.DictReader(f))
    with (view / "pings.csv").open() as f:
        pings = list(csv.DictReader(f))
    ns = np.array([int(r["time_ns"]) for r in pings], dtype=np.int64)
    t = (ns - ns[0]) * 1e-9
    manual, ok = reference(path, ns)
    assert np.array_equal(ok, [bool(r["pose_before_ns"]) for r in pings])
    streams = []
    with (view / "body.csv").open() as f:
        body = list(csv.DictReader(f))
    for values in (
        [r for r in rows if r["role"] in {"candidate_body", "other_stream"}],
        body,
    ):
        ts = np.array([int(r["ns"]) - int(ns[0]) for r in values]) * 1e-9
        x, y, z, w = np.array(
            [[float(r[k]) for k in ("qx", "qy", "qz", "qw")] for r in values]
        ).T
        yaw = np.unwrap(np.arctan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))
        streams.append(np.interp(t, ts, yaw))
    np.testing.assert_allclose(streams[-1][ok], manual[ok, 2], atol=1e-10, rtol=0)
    streams.append(manual[:, 2])
    times, rates = gyro(path, ns[0])
    for stride in (1, 5, 10):
        errors = []
        for i in range(0, len(ns) - stride, stride):
            j = i + stride
            if not np.all(ok[i : j + 1]):
                continue
            g = integrate(times, rates, t[i], t[j])
            if g is None:
                continue
            delta = np.array([v[j] - v[i] - g for v in streams])
            errors.append(np.rad2deg(np.arctan2(np.sin(delta), np.cos(delta))))
        yield [name, stride, len(errors), *[rms(x) for x in np.array(errors).T]]


def beam(data, view):
    raw = list(frames(data, "ARIS"))
    b = np.loadtxt(view / "bearings.csv", skiprows=1, delimiter=",")[:, 1]
    assert len(raw) == 60
    theta = np.rad2deg(np.unwrap(np.deg2rad([x[-1] for x in raw])))
    for threshold in (26, 40):
        for method in ("search", "search_weighted"):
            for lag in (5, 10):
                for policy in ("direct", "compose"):
                    results = []
                    for table in (raw[0][1], b):
                        pts, q = zip(
                            *(extract((x[0], table, *x[2:]), threshold) for x in raw)
                        )
                        k = lag if policy == "direct" else 1
                        a = np.array(
                            [
                                register(pts[i], pts[i + k], q[i], q[i + k], method)[2]
                                for i in range(len(raw) - k)
                            ]
                        )
                        if k == 1:
                            a = np.convolve(a, np.ones(lag), mode="valid")
                        results.append(
                            rms(abs(np.rad2deg(a)) - abs(theta[lag:] - theta[:-lag]))
                        )
                    yield [threshold, method, lag, policy, len(a), *results]


def main(data, views, out):
    out.mkdir(parents=True, exist_ok=True)
    with (out / "pose-check.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            ["track", "stride", "pairs", "mixed_deg", "derived_deg", "manual_deg"]
        )
        for name in ("line", "L-shape", "circle"):
            w.writerows(poses(data, views / name, name))
    with (out / "angle-check.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "threshold",
                "method",
                "lag",
                "policy",
                "pairs",
                "uniform_deg",
                "nominal_deg",
            ]
        )
        w.writerows(beam(data, views / "aris"))
    for name in ("line", "L-shape", "circle", "sovis", "aris"):
        report = json.loads((views / name / "audit.json").read_text())
        print(name, report["repair"])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
