"""Offline paired gyro and sonar experiment."""

import csv
import json
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np
from navigation import clouds, icp, reference, rot
from rosbags.highlevel import AnyReader

from sonar_integrity.motion import integrate, project


def gyro(path, origin):
    rows = []
    with AnyReader([path]) as r:
        for c, _, b in r.messages(
            connections=[c for c in r.connections if c.topic == "/mavros/imu/data"]
        ):
            m = r.deserialize(b, c.msgtype)
            t = m.header.stamp
            rows.append(
                ((t.sec * 10**9 + t.nanosec - int(origin)) * 1e-9, m.angular_velocity.z)
            )
    return np.array(rows).T


def estimate(scans, q, ts, ids, angles, mode):
    vel = np.zeros(2)
    steps = []
    for (i, j), angle in zip(pairwise(ids), angles, strict=True):
        dt = ts[j] - ts[i]
        if angle is None or mode == "icp":
            step = icp(scans[i], scans[j])
            vel = np.zeros(2)
        else:
            pred = (
                vel * dt * np.exp(-dt / 1.5)
                if mode not in ("point", "cold")
                else np.zeros(2)
            )
            v, _, _ = project(scans[i], scans[j], q[i], q[j], angle, pred, mode)
            step = np.r_[v, angle]
            vel = rot(-angle) @ v / dt
        steps.append(step)
    return np.array(steps)


def metrics(ref, steps):
    heading = ref[0, 2] + np.r_[0, np.cumsum(steps[:-1, 2])]
    xy = np.cumsum([rot(a) @ s[:2] for a, s in zip(heading, steps)], 0)
    target = ref[1:, :2] - ref[0, :2]
    rms = lambda x: np.sqrt(np.mean(np.sum(x * x, axis=1)))
    delta = np.diff(ref, axis=0)
    expected = np.array([rot(-a) @ d[:2] for a, d in zip(ref[:, 2], delta)])
    return (
        rms(xy - target),
        rms(steps[:, :2] - expected),
        np.rad2deg(rms(steps[:, 2:] - delta[:, 2:])),
        rms(target),
    )


def main(data, study, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "track",
                "stride",
                "bearing_sign",
                "mode",
                "pairs",
                "fallback",
                "trajectory_m",
                "step_m",
                "yaw_deg",
                "stationary_m",
            ]
        )
        for label in ("line", "L-shape", "circle"):
            path = study / "near-40" / label
            bag = data / (label + ".bag")
            with np.load(path / "beams.npz") as d:
                ns = d["header_ns"]
                ref, ok = reference(bag, ns)
                ts = (ns - ns[0]) * 1e-9
                t, z = gyro(bag, ns[0])
                valid = np.flatnonzero(ok)
                block = max(
                    np.split(valid, np.flatnonzero(np.diff(valid) > 1) + 1), key=len
                )
                if np.any(np.diff(d["ping_id"][block]) != 1) or np.any(
                    np.diff(ts) <= 0
                ):
                    raise ValueError("Gap")
                xy = list(
                    clouds(
                        d,
                        json.loads((path / "summary.json").read_text())["resolution_m"],
                        "all",
                    )
                )
                q = [0.2 + 0.8 * v[v > 0] / (10.0 + v[v > 0]) for v in d["break_cost"]]
                for sign in (-1, 1):
                    scans = [a * [1, sign] for a in xy]
                    for stride in (5, 2, 10):
                        ids = block[::stride]
                        angles = [
                            integrate(t, z, ts[i], ts[j]) for i, j in pairwise(ids)
                        ]
                        for mode in (
                            "icp",
                            "point",
                            "isotropic",
                            "uniform",
                            "cold",
                            "joint",
                            "normalized",
                            "scale",
                        ):
                            e = estimate(scans, q, ts, ids, angles, mode)
                            w.writerow(
                                [
                                    label,
                                    stride,
                                    sign,
                                    mode,
                                    len(e),
                                    angles.count(None) if mode != "icp" else 0,
                                    *metrics(ref[ids], e),
                                ]
                            )
                            f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
