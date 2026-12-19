"""Offline acquisition and detector checks. No automatic repair or pose claims."""

import numpy as np

from .core import scores


def validate(p):
    a = p.image
    if a.ndim != 2 or a.dtype != np.uint8 or a.shape[0] < 3 or a.shape[1] < 1:
        raise ValueError(f"Ping {p.number}: expected range rows by beam columns, uint8")
    if (
        not np.isfinite(p.origin)
        or p.origin < 0
        or not np.isfinite(p.resolution)
        or p.resolution <= 0
    ):
        raise ValueError(f"Ping {p.number}: invalid range geometry")
    b = p.bearings
    if b is not None and (
        b.shape != (a.shape[1],)
        or not np.isfinite(b).all()
        or np.any(abs(b) > 180)
        or not (np.all(np.diff(b) > 0) or np.all(np.diff(b) < 0))
    ):
        raise ValueError(
            f"Ping {p.number}: inconsistent, unordered or invalid bearings"
        )
    if p.gain is not None and not np.isfinite(p.gain):
        raise ValueError(f"Ping {p.number}: invalid gain")


def inspect(pings, threshold=40, compare=None, tolerance=0.25):
    rows = []
    hist = np.zeros((2, 2, 256), dtype=np.int64)
    previous = None
    for index, p in enumerate(pings):
        validate(p)
        b = p.bearings
        if index == 0:
            levels = [
                threshold,
                compare
                if compare is not None
                else max(1, int(np.percentile(p.image, 95))),
            ]
        a = p.image
        flags = []
        row = {
            "index": index,
            "ping": p.number,
            "time_ns": p.ns,
            "receipt_ns": p.receipt,
            "bins": a.shape[0],
            "beams": a.shape[1],
            "resolution_m": p.resolution,
            "origin_m": p.origin,
            "gain": p.gain,
            "mode": p.mode,
            "dt_ms": None,
            "clock_delta_ms": None,
            "zero_pixels": int((a == 0).sum()),
            "max_pixels": int((a == 255).sum()),
            "outside_grid": None,
            "angle_deviation_deg": None,
        }
        if p.receipt is not None:
            row["clock_delta_ms"] = (p.receipt - p.ns) / 1e6
        if previous is not None:
            dt = (p.ns - previous.ns) / 1e6
            row["dt_ms"] = dt
            if dt <= 0:
                flags.append("clock_order")
            if (
                p.receipt is not None
                and previous.receipt is not None
                and p.receipt < previous.receipt
            ):
                flags.append("receipt_order")
            if p.number <= previous.number:
                flags.append("id_order")
            if p.number > previous.number + 1:
                flags.append("id_gap")
            if p.gain != previous.gain:
                flags.append("gain_change")
            if p.mode != previous.mode:
                flags.append("mode_change")
            if np.array_equal(a, previous.image):
                flags.append("repeat_image")
            if (
                a.shape != previous.image.shape
                or not np.array_equal(b, previous.bearings)
                or p.origin != previous.origin
                or p.resolution != previous.resolution
            ):
                flags.append("geometry_change")
        if b is not None:
            row["outside_grid"] = int((np.abs(np.deg2rad(b)) > 0.526).sum())
            row["angle_deviation_deg"] = float(
                abs(b - np.linspace(b[0], b[-1], len(b))).max()
            )
        if row["max_pixels"] >= 0.01 * a.size:
            flags.append("high_rail")
        if np.min(a) == np.max(a):
            flags.append("constant")
        for side, (key, t) in enumerate(zip(("base", "alt"), levels, strict=True)):
            j, c, *_ = scores(a, p.resolution, t, tolerance)
            hit = j >= 0
            for boundary in (0, 1):
                hist[side, boundary] += np.bincount(
                    c[hit & ((j == 1) == boundary)], minlength=256
                )
            row[key + "_beams"] = "".join(
                np.where(j < 0, ".", np.where(j == 1, "F", "H"))
            )
            row[key + "_hits"] = int(hit.sum())
            row[key + "_first"] = int((j == 1).sum())
            row[key + "_median_m"] = (
                float(p.origin + p.resolution * np.median(j[hit]))
                if hit.any()
                else None
            )
        if not row["base_hits"]:
            flags.append("no_hits")
        elif row["base_first"] >= 0.5 * row["base_hits"]:
            flags.append("boundary")
        row["flags"] = flags
        rows.append(row)
        previous = p
    if not rows:
        raise ValueError("No pings in selection")
    steps = [r["dt_ms"] for r in rows if (r["dt_ms"] or 0) > 0]
    typical = float(np.median(steps)) if steps else None
    if typical:
        for r in rows:
            if (r["dt_ms"] or 0) > 2 * typical:
                r["flags"].append("time_gap")
    beams = sum(r["beams"] for r in rows)
    summary = []
    for t, h in zip(levels, hist, strict=True):
        n = int(h.sum())
        # Include ties at the linearly interpolated 75th percentile.
        cut = (
            int(np.searchsorted(h.sum(0).cumsum(), int(np.ceil(0.75 * (n - 1))) + 1))
            if n
            else None
        )
        summary.append(
            {
                "threshold": t,
                "hits": n,
                "first": int(h[1].sum()),
                "cut": cut,
                "selected": int(h[:, cut:].sum()),
                "selected_first": int(h[1, cut:].sum()),
            }
        )
    return {
        "pings": len(rows),
        "beams": beams,
        "median_dt_ms": typical,
        "tolerance_m": tolerance,
        "levels": summary,
        "rows": rows,
    }
