import argparse
import csv
import json
from pathlib import Path

import numpy as np

from .core import risk, scores


def read(path, order):
    from rosbags.highlevel import AnyReader

    with AnyReader([path]) as reader:
        channels = [c for c in reader.connections if c.msgtype.endswith("/OculusPing")]
        if len(channels) != 1:
            raise ValueError("Expected one OculusPing connection")
        for c, t, data in reader.messages(connections=channels):
            p = reader.deserialize(data, c.msgtype)
            i = p.ping
            if (
                i.encoding not in ("8UC1", "mono8")
                or i.width != len(p.bearings)
                or i.step < i.width
            ):
                raise ValueError("Unsupported image or bearing layout")
            a = i.data.reshape(i.height, i.step)[:, : i.width]
            stamp = p.header.stamp
            yield (
                int(p.ping_id),
                stamp.sec * 10**9 + stamp.nanosec,
                t,
                p.range_resolution,
                np.asarray(p.bearings),
                a if order == "near" else a[::-1],
            )


def audit(frames, out, threshold, tolerance, order):
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    results = []
    for pid, stamp, t, res, b, a in frames:
        if not rows:
            bearings = b.copy()
            step = res
            shape = a.shape
        if not np.array_equal(b, bearings) or res != step or a.shape != shape:
            raise ValueError("Geometry changed. Split recording first.")
        results.append(scores(a, res, threshold, tolerance))
        rows.append((pid, stamp, t))
    if len(rows) < 2:
        raise ValueError("Need at least two pings")
    j, cost, local, peak = np.stack(results, axis=1)
    ids, ns, bag = np.asarray(rows, dtype=np.int64).T
    dt = np.diff(ns)
    good = (dt > 0) & (np.diff(ids) == 1) & (np.diff(bag) >= 0)
    if good.any():
        good &= dt <= 2 * np.median(dt[good])
    mask = good[:, None] & (j[:-1] >= 0)
    lost = j[1:] < 0
    jump = (~lost) & (np.abs(np.diff(j, axis=0)) * step > tolerance)
    event = (jump | lost)[mask]
    np.savez_compressed(
        out / "beams.npz",
        center_bin=j,
        break_cost=cost,
        prefix_cost=peak,
        crossing_cost=local,
        bearings_raw=bearings,
        ping_id=ids,
        header_ns=ns,
        bag_ns=bag,
        eligible=mask,
        jump=jump & mask,
        dropout=lost & mask,
    )
    with (out / "pings.csv").open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "ping_id",
                "header_ns",
                "bag_ns",
                "hits",
                "eligible_next",
                "jump",
                "dropout",
            ]
        )
        for n, row in enumerate(rows):
            w.writerow(
                [
                    *row,
                    int((j[n] >= 0).sum()),
                    *(
                        [
                            int(mask[n].sum()),
                            int((mask[n] & jump[n]).sum()),
                            int((mask[n] & lost[n]).sum()),
                        ]
                        if n < len(good)
                        else [""] * 3
                    ),
                ]
            )
    stats = {
        "pings": len(rows),
        "beams": len(b),
        "bins": shape[0],
        "resolution_m": step,
        "threshold": threshold,
        "tolerance_m": tolerance,
        "first_row": order,
        "excluded_pairs": int((~good).sum()),
        "hits": int((j >= 0).sum()),
        "eligible": len(event),
        "jumps": int(jump[mask].sum()),
        "dropouts": int(lost[mask].sum()),
        "risk": {},
    }
    if len(event):
        for k in (25, 50, 75, 90, 100):
            stats["risk"][str(k)] = {
                name: risk(s[:-1][mask], event, k / 100)
                for name, s in [
                    ("certificate", cost),
                    ("crossing", local),
                    ("prefix", peak),
                ]
            }
    (out / "summary.json").write_text(json.dumps(stats, indent=2) + "\n")
    return stats


def main():
    p = argparse.ArgumentParser(description="Audit Oculus ROS1 first returns")
    p.add_argument("bag", type=Path)
    p.add_argument("--order", choices=["near", "far"], required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--threshold", type=int, default=40)
    p.add_argument("--tolerance", type=float, default=0.25)
    a = p.parse_args()
    print(
        json.dumps(
            audit(read(a.bag, a.order), a.out, a.threshold, a.tolerance, a.order)
        )
    )


if __name__ == "__main__":
    main()
