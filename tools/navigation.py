"""Evaluate sonar-only planar odometry against independent tracked body poses."""

import csv
import itertools
import json
import sys
from pathlib import Path

import numpy as np
from rosbags.highlevel import AnyReader
from scipy.spatial import cKDTree


def body_stream(seq, w):
    if (seq % 5 == 0) != (w != 1):
        raise ValueError("Unexpected VRPN multiplex layout")
    return seq % 5 == 0


def rot(yaw):
    c, s = np.cos(yaw), np.sin(yaw)
    return np.array([[c, -s], [s, c]])


def reference(path, ns):
    rows = []
    with AnyReader([path]) as reader:
        channels = [
            c
            for c in reader.connections
            if c.topic == "/vrpn_client_node/AUV_20230413/pose"
        ]
        if len(channels) != 1:
            raise ValueError("Missing unique tracked pose stream")
        for c, _, raw in reader.messages(connections=channels):
            m = reader.deserialize(raw, c.msgtype)
            p, q = m.pose.position, m.pose.orientation
            if not body_stream(m.header.seq, q.w):
                continue
            t = m.header.stamp
            yaw = np.arctan2(2 * (q.w * q.z + q.x * q.y), 1 - 2 * (q.y**2 + q.z**2))
            rows.append(
                ((t.sec * 10**9 + t.nanosec - int(ns[0])) * 1e-9, p.x, p.y, yaw)
            )
    t, x, y, yaw = np.array(rows).T
    if not np.all(np.diff(t) > 0):
        raise ValueError("Pose clock")
    valid = np.isfinite(x + y + yaw) & (abs(x) < 10) & (abs(y) < 10)
    print("invalid", sum(~valid), len(x))
    t, x, y, yaw = [v[valid] for v in (t, x, y, yaw)]
    times = (ns - ns[0]) * 1e-9
    i = np.searchsorted(t, times).clip(1, len(t) - 1)
    ok = (times >= t[0]) & (times <= t[-1]) & ((t[i] - t[i - 1]) <= 0.05)
    print(
        path.stem,
        len(rows),
        ok.sum(),
        len(ok),
        np.max(np.diff(t)),
        np.ptp(x),
        np.ptp(y),
    )
    print(
        "span",
        np.percentile(np.diff(t), [50, 95, 100]),
        "yaw",
        np.percentile(abs(np.diff(np.unwrap(yaw))), [50, 95, 100]),
    )
    return np.stack([np.interp(times, t, v) for v in (x, y, np.unwrap(yaw))], 1), ok


def icp(target, source):
    tree = cKDTree(target)
    r = np.eye(2)
    v = np.zeros(2)
    for _ in range(20):
        current = source @ r.T + v
        dist, idx = tree.query(current)
        keep = dist < 0.20
        if keep.sum() < 12:
            raise ValueError("Insufficient overlap")
        a, b = source[keep], target[idx[keep]]
        u, _, vt = np.linalg.svd((a - a.mean(0)).T @ (b - b.mean(0)))
        if np.linalg.det(u @ vt) < 0:
            u[:, -1] *= -1
        new = (u @ vt).T
        shift = b.mean(0) - new @ a.mean(0)
        delta = np.linalg.norm(shift - v) + np.linalg.norm(new - r)
        r, v = new, shift
        if delta < 1e-6:
            break
    return np.r_[v, np.arctan2(r[1, 0], r[0, 0])]


def clouds(d, step, method):
    angle = np.deg2rad(d["bearings_raw"].astype(float) * 0.01)
    rays = np.stack([np.cos(angle), np.sin(angle)], 1)
    ranks = (
        np.zeros_like(d["center_bin"])
        if method == "random"
        else (d[method] if method != "all" else None)
    )
    for i, j in enumerate(d["center_bin"]):
        idx = np.flatnonzero(j >= 0)
        if ranks is not None:
            tie = np.random.default_rng(i).random(len(idx))
            idx = idx[np.lexsort((tie, -ranks[i, idx]))[: int(0.75 * len(idx))]]
        yield rays[idx] * (step * j[idx, None])


def evaluate(ref, cloud, indices):
    ref = ref[indices]
    truth = np.diff(ref, axis=0)
    expected = np.array([rot(-p[2]) @ delta[:2] for p, delta in zip(ref, truth)])
    est = np.array([icp(cloud[i], cloud[j]) for i, j in itertools.pairwise(indices)])
    rms = lambda x: np.sqrt(np.mean(np.sum(x * x, axis=-1)))

    def chain(e):
        yaw = ref[0, 2] + np.r_[0, np.cumsum(e[:-1, 2])]
        track = np.cumsum([rot(a) @ v[:2] for a, v in zip(yaw, e)], axis=0)
        return rms(track - (ref[1:, :2] - ref[0, :2]))

    return [
        len(est),
        rms(expected),
        rms(est[:, :2] - expected),
        rms(
            np.linalg.norm(est[:, :2], axis=1, keepdims=True)
            - np.linalg.norm(expected, axis=1, keepdims=True)
        ),
        np.rad2deg(rms(est[:, 2:] - truth[:, 2:])),
        chain(est),
        chain(est * np.array([1, -1, -1])),
        chain(est * 0),
    ]


def main(data, study, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "track",
                "stride",
                "method",
                "pairs",
                "static_step_m",
                "step_m",
                "length_m",
                "yaw_deg",
                "trajectory_m",
                "mirrored_m",
                "static_m",
            ]
        )
        for label in ("line", "L-shape", "circle"):
            path = study / "near-40" / label
            step = json.loads((path / "summary.json").read_text())["resolution_m"]
            with np.load(path / "beams.npz") as d:
                ref, ok = reference(data / (label + ".bag"), d["header_ns"])
                ids = np.flatnonzero(ok)
                ids = max(np.split(ids, np.flatnonzero(np.diff(ids) > 1) + 1), key=len)
                print("block", ids[0], ids[-1])
                if np.any(np.diff(ids) != 1) or np.any(np.diff(d["ping_id"][ids]) != 1):
                    raise ValueError("Gap")
                for method in (
                    "all",
                    "random",
                    "break_cost",
                    "prefix_cost",
                    "crossing_cost",
                ):
                    cloud = list(clouds(d, step, method))
                    for stride in (5, 2, 10):
                        w.writerow(
                            [
                                label,
                                stride,
                                method,
                                *evaluate(ref, cloud, ids[::stride]),
                            ]
                        )
                        f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
