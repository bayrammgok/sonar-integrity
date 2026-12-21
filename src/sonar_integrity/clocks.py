"""Offline clock evidence. Matching events must be provided, never inferred by proximity."""

import argparse
import csv
import json
from itertools import combinations
from pathlib import Path

import numpy as np


def relative(stamps):
    if not len(stamps) or any(not isinstance(t, (int, np.integer)) for t in stamps):
        raise ValueError("Expected nonempty integer nanoseconds")
    return np.array([int(t) - int(stamps[0]) for t in stamps]) * 1e-9


def cadence(stamps):
    dt = np.diff(relative(stamps))
    typical = float(np.median(dt[dt > 0])) if np.any(dt > 0) else None
    return {
        "count": len(stamps),
        "duplicates": len(stamps) - len(set(stamps)),
        "reversals": int(sum(dt < 0)),
        "median_ms": None if typical is None else typical * 1000,
        "long_intervals": None if typical is None else int(sum(dt > 2 * typical)),
    }


def compare(source, target, *, anchor_budget_ms=None):
    """Map source to target. Only independent common-event anchors allow a proposal."""
    if len(source) != len(target):
        raise ValueError("Expected equal length pairs")
    if anchor_budget_ms is not None and (
        not np.isfinite(anchor_budget_ms) or anchor_budget_ms <= 0
    ):
        raise ValueError("Require a positive finite timing budget")
    x, y = relative(source), relative(target)
    report = {"source": cadence(source), "target": cadence(target), "proposal": None}
    if len(x) < 32 or np.any(np.diff(x) <= 0) or np.any(np.diff(y) <= 0):
        return dict(report, reason="insufficient or unordered pairs")
    cut = 3 * len(x) // 4
    blocks = np.array_split(np.arange(cut), 8)
    centers = [(np.median(x[b]), np.median(y[b] - x[b])) for b in blocks]
    slopes = [(b[1] - a[1]) / (b[0] - a[0]) for a, b in combinations(centers, 2)]
    slope = float(np.median(slopes))
    offset = float(np.median(y[:cut] - x[:cut] * (1 + slope)))
    residual = (y - x * (1 + slope) - offset) * 1000
    worst = float(np.max(abs(residual)))
    report.update(
        apparent_ppm=slope * 1e6,
        block_slope_span_ppm=[min(slopes) * 1e6, max(slopes) * 1e6],
        held_out=len(x) - cut,
        held_out_p95_ms=float(np.percentile(abs(residual[cut:]), 95)),
        max_residual_ms=worst,
    )
    if anchor_budget_ms is None:
        return dict(report, reason="no independent common-event anchors")
    if worst > anchor_budget_ms or slope <= -1:
        return dict(report, reason="outside timing budget")
    report["proposal"] = {
        "source_origin_ns": int(source[0]),
        "target_origin_ns": int(target[0]) + round(offset * 1e9),
        "rate": 1 + slope,
        "through_ns": int(source[-1]),
    }
    return report


def map_ns(proposal, stamp):
    """Project a source stamp only inside the validated anchor span."""
    if not proposal or not isinstance(stamp, (int, np.integer)):
        raise ValueError("Expected an accepted clock map and integer nanoseconds")
    if not proposal["source_origin_ns"] <= int(stamp) <= proposal["through_ns"]:
        raise ValueError("Refusing clock extrapolation")
    delta = int(stamp) - proposal["source_origin_ns"]
    return proposal["target_origin_ns"] + round(delta * proposal["rate"])


def read_bag(path):
    from rosbags.highlevel import AnyReader

    streams = {}
    delays = []
    invalid = 0
    with AnyReader([path]) as reader:
        topics = [
            c
            for c in reader.connections
            if c.msgtype.endswith(("/OculusPing", "/Imu", "/DVL_cxf"))
            or c.topic == "/dvl/json_data"
        ]
        # An empty rosbags filter would iterate every connection.
        if not topics:
            raise ValueError("No supported sensor streams")
        for c, receipt, raw in reader.messages(connections=topics):
            msg = reader.deserialize(raw, c.msgtype)
            if c.topic == "/dvl/json_data":
                d = json.loads(msg.data)
                if d.get("type") != "velocity":
                    continue
                if not str(d.get("format", "")).startswith("json_v3"):
                    raise ValueError("Expected Water Linked json_v3")
                tx, valid = d["time_of_transmission"], d["time_of_validity"]
                if type(tx) is not int or type(valid) is not int:
                    raise ValueError("Expected integer DVL microseconds")
                invalid += int(d.get("velocity_valid") is not True)
                delays.append((tx - valid) / 1000)
                for label, value in (("validity", valid), ("transmission", tx)):
                    streams.setdefault(c.topic + "/" + label, []).append(
                        (value * 1000, receipt)
                    )
            else:
                t = msg.header.stamp
                streams.setdefault(c.topic, []).append(
                    (t.sec * 10**9 + t.nanosec, receipt)
                )
    if not streams:
        raise ValueError("No supported sensor streams")
    report = {name: compare(*zip(*rows, strict=True)) for name, rows in streams.items()}
    if delays:
        report["dvl_internal"] = {
            "invalid_velocity": invalid,
            "negative": int(sum(np.array(delays) < 0)),
            "tx_minus_validity_ms_p05_p50_p95": np.percentile(
                delays, [5, 50, 95]
            ).tolist(),
        }
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=["ros1", "anchors"])
    parser.add_argument("input", type=Path)
    parser.add_argument("--budget-ms", type=float)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args(argv)
    try:
        if a.kind == "ros1":
            if a.budget_ms is not None:
                parser.error("Receipt clocks are not calibration anchors")
            report = read_bag(a.input)
        else:
            with a.input.open(encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            report = compare(
                [int(r["source_ns"]) for r in rows],
                [int(r["target_ns"]) for r in rows],
                anchor_budget_ms=a.budget_ms,
            )
        text = json.dumps(report, indent=2, allow_nan=False)
        with a.out.open("x", encoding="utf8") as output:
            output.write(text + "\n")
    except (ValueError, KeyError, OSError, TypeError) as exc:
        parser.error(str(exc))
