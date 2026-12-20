"""Non-destructive repair views. Never infer a device profile from a filename."""

import ast
import csv

import numpy as np

TRACKS = {
    "60ca00ecad6c51249b5ef9ae8b220b0dc9ed6461b16d5474c5b2825c6a2040d3": "line",
    "f753bd9395ce071f468283c99c572b5c6112d8aa749de89867e0fc55fd6cc722": "L-shape",
    "66cf144e5778366a4a37683f5119f6e5ee4728304edca7b1ebb8493e80539d4e": "circle",
}
DFKI = "6002945ea1921ff0e476ea453f9b1dc5f519f01fe5236f62166f1fc8c71af82a"
DEFINITIONS = "7396a741fc740ad3f62b29414e20a13e397dbbb7cbc88ca8c7b0dc7445500e86"
POSE = "/vrpn_client_node/AUV_20230413/pose"


def dfki_table(metadata_hash, definitions):
    import hashlib

    source = definitions.read_bytes()
    if metadata_hash != DFKI or hashlib.sha256(source).hexdigest() != DEFINITIONS:
        raise ValueError("Unknown DFKI metadata or beam definition fingerprint")
    for node in ast.parse(source).body:
        if (
            isinstance(node, ast.Assign)
            and getattr(node.targets[0], "id", "") == "BeamWidthsAris3000_128"
        ):
            angles = np.array(ast.literal_eval(node.value))[:, 0]
            if len(angles) == 128 and np.all(np.diff(angles) > 0):
                return np.column_stack((np.arange(128), angles))
    raise ValueError("Expected 128 ordered ARIS centers")


def partition(rows):
    """Return an explicit break before each incompatible transition."""
    split = {
        "clock_order",
        "receipt_order",
        "time_gap",
        "geometry_change",
        "mode_change",
        "gain_change",
        "id_order",
    }
    segment = 0
    for i, r in enumerate(rows):
        reasons = sorted(split.intersection(r["flags"]))
        if i and reasons:
            segment += 1
        r["segment"] = segment
        r["break_before"] = "|".join(reasons)
    return segment + 1


def classify(seq, xyz, quat):
    """Only used after exact recording fingerprint match."""
    if (seq % 5 == 0) != (quat[3] != 1):
        raise ValueError("Unexpected pose interleave")
    if not np.isfinite(xyz).all() or np.max(np.abs(xyz[:2])) >= 10:
        return "out_of_bounds"
    if seq % 5:
        return "other_stream"
    if not np.isfinite(quat).all() or abs(np.linalg.norm(quat) - 1) > 0.01:
        return "invalid_rotation"
    return "candidate_body"


def tracked(path, out, rows):
    from collections import Counter

    from rosbags.highlevel import AnyReader

    counts = Counter()
    times = []
    body = []
    with AnyReader([path]) as bag, (out / "poses.csv").open("x", newline="") as f:
        conns = [c for c in bag.connections if c.topic == POSE]
        if len(conns) != 1:
            raise ValueError("Unexpected pose topic")
        w = csv.writer(f)
        w.writerow(["seq", "ns", "role", "x", "y", "z", "qx", "qy", "qz", "qw"])
        for c, _, raw in bag.messages(connections=conns):
            m = bag.deserialize(raw, c.msgtype)
            seq = m.header.seq
            stamp = m.header.stamp
            ns = stamp.sec * 10**9 + stamp.nanosec
            p, q = m.pose.position, m.pose.orientation
            xyz = (p.x, p.y, p.z)
            quat = (q.x, q.y, q.z, q.w)
            role = classify(seq, xyz, quat)
            w.writerow([seq, ns, role, *xyz, *quat])
            counts[role] += 1
            if role == "candidate_body":
                times.append(ns)
                body.append((ns, *xyz, *quat))
    t = np.asarray(times, dtype=np.int64)
    if len(t) < 2 or np.any(np.diff(t) <= 0):
        raise ValueError("Ambiguous body timestamps")
    with (out / "body.csv").open("x", newline="") as f:
        w = csv.writer(f)
        w.writerow(["segment", "ns", "x", "y", "z", "qx", "qy", "qz", "qw"])
        segment = 0
        for i, line in enumerate(body):
            if i and times[i] - times[i - 1] > 50000000:
                segment += 1
            w.writerow([segment, *line])
    return {
        "pose_roles": dict(counts),
        "body_segments": segment + 1,
        **bracket(t, rows),
    }


def bracket(t, rows):
    covered = 0
    for row in rows:
        when = row["time_ns"]
        i = int(np.searchsorted(t, when))
        if i < len(t) and t[i] == when:
            lo = hi = i
        elif 0 < i < len(t) and t[i] - t[i - 1] <= 50000000:
            lo, hi = i - 1, i
        else:
            lo = hi = None
        row["pose_before_ns"] = int(t[lo]) if lo is not None else None
        row["pose_after_ns"] = int(t[hi]) if hi is not None else None
        covered += int(lo is not None)
    return {
        "bracketed_pings": covered,
        "unbracketed_pings": len(rows) - covered,
    }


def prepare(data, path, out, table):
    rows = data["rows"]
    fingerprint = data["input_sha256"]
    report = {
        "policy": "derived-v1",
        "retained_pings": len(rows),
        "segments": partition(rows),
        "profile": "segmentation only",
    }
    if data["source"] == "oculus" and fingerprint in TRACKS:
        report.update(tracked(path, out, rows))
        report["profile"] = "Tank VRPN candidate / " + TRACKS[fingerprint]
    if data["source"] == "aris" and table is not None:
        np.savetxt(
            out / "bearings.csv",
            table,
            delimiter=",",
            header="beam,center_deg",
            comments="",
            fmt=["%d", "%.12g"],
        )
        report["profile"] = "ARIS supplied beam centers"
    data["repair"] = report
