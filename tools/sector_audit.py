"""Report beam-sector sensitivity for one pair in a trusted local recording."""

import argparse
import json
from itertools import islice, pairwise
from pathlib import Path

import numpy as np
from sector_stress import response, shift

from sonar_integrity import arrays, records
from sonar_integrity.core import scores
from sonar_integrity.registration import register
from sonar_integrity.sector import critical_budget, sector_loss, support_rows


def audit_pair(pings, sign, width, budget, fraction, max_gap_ms):
    if len(pings) < 2 or sign not in (-1, 1):
        raise ValueError("Provide two or more pings and a bearing convention")
    if not np.isfinite(max_gap_ms) or max_gap_ms <= 0:
        raise ValueError("Expected a positive gap limit in milliseconds")
    if not isinstance(budget, int) or not 0 <= budget <= 255:
        raise ValueError("Expected an integer budget from 0 to 255")
    first, last = pings[0], pings[-1]
    if first.bearings is None:
        raise ValueError("Supply beam centers in degrees")
    angles = np.asarray(first.bearings, dtype=float)
    if (
        angles.shape != (first.image.shape[1],)
        or not np.isfinite(angles).all()
        or not (np.all(np.diff(angles) > 0) or np.all(np.diff(angles) < 0))
        or np.max(np.abs(angles)) > 180
        or not np.isfinite(first.origin)
        or first.origin < 0
    ):
        raise ValueError("Invalid origin or unordered beam centers")
    for a, b in pairwise(pings):
        if not 0 < b.ns - a.ns <= max_gap_ms * 1e6 or b.number != a.number + 1:
            raise ValueError("Clock or ping discontinuity")
        if (
            b.gain != a.gain
            or b.mode != a.mode
            or b.origin != a.origin
            or b.resolution != a.resolution
            or b.image.shape != a.image.shape
            or not np.array_equal(a.bearings, b.bearings)
        ):
            raise ValueError("Sensor configuration changed")
    theta = sign * np.deg2rad(angles)
    rays = np.column_stack([np.cos(theta), np.sin(theta)])

    def picks(p):
        bins, cost, *_ = scores(p.image, p.resolution)
        hit = bins >= 0
        points = rays[hit] * (p.origin + bins[hit, None] * p.resolution)
        return points, cost, np.flatnonzero(hit), bins

    x, u, ix, _ = picks(first)
    y, v, iy, bins = picks(last)
    pose = register(x, y, u[ix], v[iy], "search")
    rows = support_rows(x, y, pose, iy, len(v))
    loss = sector_loss(rows, (v > 0) & (v <= budget), width)
    critical = critical_budget(rows, v, width, fraction)
    signed = {"status": "zero budget" if not budget else "rank deficient"}
    if budget and loss.rank == 3:
        try:
            _, candidate = response(x, pose, last, bins, rays, width, budget)
            k = candidate.start
            signed = {
                "status": "local prediction",
                "sector_half_open": [k, candidate.stop],
                "offset_counts": candidate.offset,
                "unsupported_signed_windows": candidate.unsupported,
                "predicted_step_change_m_equiv": float(
                    np.linalg.norm(candidate.local_delta)
                ),
                "predicted_local_delta_xy_m_yaw_rad": candidate.local_delta.tolist(),
            }
            observed = {}
            for delta in (-budget, budget):
                image = shift(last.image, k, width, delta)
                changed = scores(image, last.resolution)[0]
                hit = changed >= 0
                pts = rays[hit] * (last.origin + last.resolution * changed[hit, None])
                try:
                    fit = register(x, pts, np.ones(len(x)), np.ones(len(pts)), "search")
                    observed[str(delta)] = float(np.linalg.norm(fit - pose))
                except ValueError:
                    observed[str(delta)] = None
            signed["full_refit_change_m_equiv"] = observed
        except ValueError as exc:
            signed = {"status": str(exc)}

    return {
        "ping_ids": [first.number, last.number],
        "elapsed_ms": (last.ns - first.ns) / 1e6,
        "bearing_sign": sign,
        "threshold": 40,
        "tolerance_m": 0.25,
        "pose_xy_m_yaw_rad": pose.tolist(),
        "rank": loss.rank,
        "fragile_budget": budget,
        "loss_fraction": loss.fraction,
        "sector_half_open": [loss.start, loss.stop] if loss.fraction > 0 else None,
        "direction_local": loss.direction.tolist() if loss.fraction > 0 else None,
        "requested_loss": fraction,
        "minimum_budget": critical[0] if critical else None,
        "critical_sector_half_open": [critical[1].start, critical[1].stop]
        if critical
        else None,
        "coherent_stress": signed,
        "scope": "Source-side simulated interventions. No calibrated failure probability.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--order", choices=["near", "far"], required=True)
    parser.add_argument("--sign", type=int, choices=[-1, 1], required=True)
    parser.add_argument("--max-gap-ms", type=float, required=True)
    parser.add_argument(
        "--first", type=int, default=0, help="Zero-based recording index"
    )
    parser.add_argument("--stride", type=int, default=5)
    parser.add_argument("--width", type=int, default=32)
    parser.add_argument("--budget", type=int, default=8)
    parser.add_argument("--fraction", type=float, default=0.25)
    args = parser.parse_args()
    if args.first < 0 or not 1 <= args.stride <= 32:
        parser.error("Use a nonnegative start and a stride from 1 to 32")
    reader = (
        records.oculus if args.recording.suffix.lower() == ".bag" else arrays.recording
    )
    try:
        stream = reader(args.recording, args.order)
        try:
            window = list(islice(stream, args.first, args.first + args.stride + 1))
        finally:
            stream.close()
        if len(window) != args.stride + 1:
            parser.error("Incomplete window")
        print(
            json.dumps(
                audit_pair(
                    window,
                    args.sign,
                    args.width,
                    args.budget,
                    args.fraction,
                    args.max_gap_ms,
                ),
                indent=2,
                allow_nan=False,
            )
        )
    except (ValueError, TypeError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
