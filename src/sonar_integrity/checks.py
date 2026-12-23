"""Review cues for bottom detections: sudden depth changes and ping gaps.

A cue marks data to look at. It does not decide what is seabed. Real pinnacles,
wrecks and cliffs can be flagged, and errors that persist can be missed.
"""

import argparse
import csv
import sys
from pathlib import Path

import numpy as np

SECTORS = 16  # across-track blocks per ping
HALF = 10  # neighbouring pings on each side
SUPPORT = 5  # pings needed for a comparison
JUMP = 0.1  # smallest depth change of interest, as a fraction of depth
SCALE = 1.4826  # median absolute deviation to standard deviation
SHARE = 0.1  # part of a ping that must disagree before the ping is listed
UNSETTLED = 1 / 3  # part of the neighbours that must disagree with each other


def reference(blocks):
    """Running median, scatter and disagreeing share of each across-track sector."""
    ref = np.full(blocks.shape, np.nan)
    scatter, split = ref.copy(), ref.copy()
    for i in range(len(blocks)):
        window = blocks[max(0, i - HALF) : i + HALF + 1]
        for j in range(blocks.shape[1]):
            v = window[:, j]
            v = v[np.isfinite(v)]
            if len(v) >= SUPPORT:
                ref[i, j] = np.median(v)
                away = np.abs(v - ref[i, j])
                scatter[i, j] = SCALE * np.median(away)
                split[i, j] = np.mean(away > JUMP * ref[i, j])
    return ref, scatter, split


def depth_cues(depth, ping, beam, head):
    """Flag soundings, then list the pings and stretches that need a look.

    depth, ping, beam: one value per sounding. ping indexes head, which holds
    the transducer or fan of every ping in acquisition order.
    """
    n = len(head)
    sector = np.minimum((beam * SECTORS).astype(int), SECTORS - 1)
    blocks = np.full((n, SECTORS), np.nan)
    order = np.lexsort((depth, sector, ping))
    key = (ping * SECTORS + sector)[order]
    cuts = np.flatnonzero(np.diff(key)) + 1
    for part in np.split(order, cuts):
        blocks[ping[part[0]], sector[part[0]]] = np.median(depth[part])
    ref = np.full(blocks.shape, np.nan)
    scatter, split = ref.copy(), ref.copy()
    for value in np.unique(head):
        rows = np.flatnonzero((head == value) & np.isfinite(blocks).any(axis=1))
        ref[rows], scatter[rows], split[rows] = reference(blocks[rows])
    # Rough ground earns a wider limit, up to twice the usual one.
    limit = np.clip(6 * scatter, JUMP * ref, 2 * JUMP * ref)
    expected = ref[ping, sector]
    flagged = np.abs(depth - expected) > limit[ping, sector]
    count = np.bincount(ping, minlength=n)
    bad = np.bincount(ping, flagged, n)
    jump = (bad > 0) & (bad >= SHARE * count)
    known = np.isfinite(ref).sum(axis=1)
    # Without agreeing neighbours a block has no trustworthy reference depth.
    loose = split >= UNSETTLED
    unsettled = (known > 0) & (2 * loose.sum(axis=1) >= known)
    return flagged | loose[ping, sector], jump, unsettled, expected


def time_cues(time_ms, east, north):
    """Return the typical ping interval and every unusually long pause."""
    t = np.asarray(time_ms, float)
    steps = np.diff(t)
    positive = steps[steps > 0]
    if len(positive) < SUPPORT:
        return None, []
    typical = float(np.median(positive))
    return typical, [
        {
            "after": int(i),
            "seconds": float(steps[i] / 1000),
            "metres": float(np.hypot(east[i + 1] - east[i], north[i + 1] - north[i])),
        }
        for i in np.flatnonzero(steps > max(3 * typical, 1000))
    ]


def places(marked, reach=3):
    """Join marked pings at most reach apart into first and last pairs."""
    found = []
    for i in np.flatnonzero(marked):
        if found and i - found[-1][1] <= reach:
            found[-1][1] = int(i)
        else:
            found.append([int(i), int(i)])
    return found


def review(points, beam, head, track=None):
    """Summarise a survey line. track holds (ms, east, north) of every ping.

    The ping column of points must index head. Returns the soundings worth
    hiding for a second look and a JSON-ready summary. Nothing is removed.
    """
    z, ping = points[:, 2], points[:, 3].astype(int)
    flagged, jump, unsettled, ref = depth_cues(z, ping, beam, head)
    typical, gaps = time_cues(*np.asarray(track, float).T) if track else (None, [])
    off = np.where(np.isfinite(ref), z - ref, 0)
    order = np.argsort(ping, kind="stable")
    start = np.searchsorted(ping[order], np.arange(len(head) + 1))
    items = []
    for first, last in places(jump | unsettled):
        rows = order[start[first] : start[last + 1]]
        k = rows[np.argmax(np.abs(off[rows]))]
        items.append(
            {
                "kind": "unsettled" if unsettled[first : last + 1].any() else "jump",
                "first": first,
                "last": last,
                "east": float(points[k, 0]),
                "north": float(points[k, 1]),
                "depth": float(z[k]),
                "expected": float(z[k] - off[k]),
            }
        )
    for g in gaps:
        items.append(
            {
                "kind": "gap",
                "first": g["after"],
                "last": g["after"] + 1,
                "seconds": g["seconds"],
                "metres": g["metres"],
            }
        )
    items.sort(key=lambda e: e["first"])
    hidden = flagged | unsettled[ping]
    count = np.bincount(ping, minlength=len(head))
    middle = [
        float(np.median(z[order[start[i] : start[i + 1]]])) if count[i] else None
        for i in range(len(head))
    ]
    return hidden, {
        "pings": len(head),
        "jump_pings": int(jump.sum()),
        "unsettled_pings": int(unsettled.sum()),
        "marked_pings": int((jump | unsettled).sum()),
        "marked_soundings": int(hidden.sum()),
        "typical_interval_ms": typical,
        "gaps": len(gaps),
        "places": items,
        "ping_depth_m": middle,
        "ping_state": (jump.astype(int) + 2 * unsettled).tolist(),
        "ping_time_ms": [float(t[0]) for t in track] if track else None,
        "track": [[float(t[1]), float(t[2])] for t in track] if track else None,
    }


FIELDS = [
    "file",
    "pings",
    "marked_pings",
    "jump_pings",
    "unsettled_pings",
    "marked_soundings_percent",
    "pauses",
    "longest_pause_s",
    "error",
]


def scan(path):
    """One table row for one survey line. Unreadable files keep their reason."""
    from .survey import inspect_line, load_line

    row = dict.fromkeys(FIELDS, "") | {"file": path.name}
    try:
        points, _, line = load_line(path)
        hidden, c = inspect_line(points, line)
    except (OSError, ValueError) as exc:
        return row | {"error": str(exc)}
    pauses = [p["seconds"] for p in c["places"] if p["kind"] == "gap"]
    return row | {
        **{k: c[k] for k in ("pings", "marked_pings", "jump_pings", "unsettled_pings")},
        "marked_soundings_percent": round(100 * float(hidden.mean()), 2),
        "pauses": len(pauses) if c["ping_time_ms"] else "",
        "longest_pause_s": max(pauses, default=""),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="List survey lines with unusual depths or pauses. Files are only read."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="files or folders")
    parser.add_argument("--csv", type=Path, help="also write the table to a new file")
    args = parser.parse_args(argv)
    kinds = {".all", ".kmall", ".csv"}
    files = []
    for path in args.paths:
        found = path.rglob("*") if path.is_dir() else [path]
        files += sorted(f for f in found if f.suffix.lower() in kinds)
    if not files:
        parser.error("no .all, .kmall or .csv files found")
    rows = []
    for path in files:
        row = scan(path)
        rows.append(row)
        if row["error"]:
            print(f"{row['file']}: not read. {row['error']}")
            continue
        text = (
            f"{row['file']}: {row['marked_pings']} of {row['pings']} pings to look at"
        )
        if row["pauses"] != "":
            text += f", {row['pauses']} pauses"
        print(text, flush=True)
    if args.csv:
        with args.csv.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    return int(any(r["error"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
