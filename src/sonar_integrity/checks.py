"""Review cues for bottom detections: strays, sudden depth changes and ping gaps.

A cue marks data to look at. It does not decide what is seabed. Real pinnacles,
wrecks and cliffs can be flagged, and errors that persist can be missed.
"""

import argparse
import csv
import sys
import time
from pathlib import Path

import numpy as np

SECTORS = 16  # across-track blocks per ping
HALF = 10  # neighbouring pings on each side
SUPPORT = 5  # pings needed for a comparison
JUMP = 0.1  # smallest depth change of interest, as a fraction of depth
SCALE = 1.4826  # median absolute deviation to standard deviation
SHARE = 0.1  # part of a ping that must disagree before the ping is listed
UNSETTLED = 1 / 3  # part of the neighbours that must disagree with each other
SLIGHT = 0.02  # change that counts where nearby pings disagree, part of depth
NEAR = 4  # pings and beams on each side that give a sounding its expected depth
WIDE = 12  # beams on each side that show the usual scatter
FLOOR = 0.001  # smallest scatter assumed, as a fraction of depth
CYCLE = 0.25  # part of the steps that must be long before they count as usual
SPARSE = 8  # most empty cells per sounding before a line counts as irregular
KINDS = {".all", ".kmall", ".gsf", ".s7k", ".csv"}
ALERT = 0.05  # marked part of a recording that deserves attention during a survey
SETTLE = 10  # seconds without a change before a new file counts as complete
STRAY = 8  # scatters away from the neighbours before a sounding is marked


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


def middle_of(grid, wide, rows):
    """Median of the finite values around every cell of the chosen rows."""
    size = (2 * NEAR + 1) * (2 * wide + 1)
    padded = np.pad(grid, ((NEAR, NEAR), (wide, wide)), constant_values=np.nan)
    view = np.lib.stride_tricks.sliding_window_view(
        padded[rows.start : rows.stop + 2 * NEAR], (2 * NEAR + 1, 2 * wide + 1)
    )
    values = np.sort(view.reshape(-1, size), axis=1)  # NaN goes last
    count = np.isfinite(values).sum(axis=1)
    at = np.arange(len(values))
    low = values[at, np.maximum(count - 1, 0) // 2]
    high = values[at, np.minimum(count // 2, size - 1)]
    return np.where(count > 0, (low + high) / 2, np.nan).reshape(-1, grid.shape[1])


def around(grid, wide):
    """Median around every cell, a few rows at a time to limit memory."""
    step = max(1, 16000 // grid.shape[1])
    starts = range(0, len(grid), step)
    return np.vstack(
        [middle_of(grid, wide, slice(i, min(i + step, len(grid)))) for i in starts]
    )


def columns(ping, beam):
    """Beam number of every sounding, from its position 0-1 inside the ping."""
    order = np.lexsort((beam, ping))
    step = np.diff(beam[order])[np.diff(ping[order]) == 0]
    step = step[step > 1e-6]
    if not len(step):
        return np.zeros(len(beam), int)
    return np.rint(beam / step.min()).astype(int)


def strays(depth, ping, beam, head):
    """Mark single soundings that stand out from the soundings around them.

    Each sounding is compared with the median of the nearest pings and beams.
    The limit follows the usual scatter there. A second pass leaves out what
    the first pass marked. Returns the marks and which soundings were compared.
    """
    found = np.zeros(len(depth), bool)
    compared = found.copy()
    column = columns(ping, beam)
    for value in np.unique(head):
        mine = np.flatnonzero(head[ping] == value)
        if not len(mine):
            continue
        _, row = np.unique(ping[mine], return_inverse=True)
        cell = row, column[mine]
        shape = row.max() + 1, column[mine].max() + 1
        if shape[0] * shape[1] > 1e6 + SPARSE * len(mine):
            continue  # ping IDs without regular beams give no neighbours
        grid = np.full(shape, np.nan)
        grid[cell] = depth[mine]
        good = np.isfinite(grid)
        for _ in range(2):
            off = grid - around(np.where(good, grid, np.nan), NEAR)
            scatter = SCALE * around(np.where(good, np.abs(off), np.nan), WIDE)
            # Written so that a sounding without good neighbours stays marked.
            good = np.abs(off) < STRAY * np.fmax(scatter, FLOOR * grid)
        found[mine] = ~good[cell]
        compared[mine] = True
    return found, compared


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
    away = np.abs(depth - expected)
    flagged = away > limit[ping, sector]
    # Without agreeing neighbours a block has no trustworthy reference depth.
    loose = split >= UNSETTLED
    unsure = loose[ping, sector]
    single, compared = strays(depth, ping, beam, head)
    # The stray rule judges single soundings better. Where it ran, a block is
    # only marked when it moved as a whole, and a steady sounding is kept.
    moved = np.abs(blocks - ref) > JUMP * ref
    flagged &= moved[ping, sector] | ~compared
    unsure &= (away > SLIGHT * expected) | ~compared
    count = np.bincount(ping, minlength=n)
    bad = np.bincount(ping, flagged | single, n)
    jump = (bad > 0) & (bad >= SHARE * count)
    known = np.isfinite(ref).sum(axis=1)
    unsettled = (known > 0) & (2 * loose.sum(axis=1) >= known)
    return flagged | unsure | single, jump, unsettled, expected, single


def time_cues(time_ms, east, north):
    """Return the typical ping interval and every unusually long pause."""
    t = np.asarray(time_ms, float)
    steps = np.diff(t)
    positive = steps[steps > 0]
    if len(positive) < SUPPORT:
        return None, []
    typical = float(np.median(positive))
    # Dual-swath sonars send two pings together and then wait. The wait is usual.
    waits = positive[positive > 3 * typical]
    if len(waits) >= CYCLE * len(positive):
        typical = float(np.median(waits))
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
    flagged, jump, unsettled, ref, single = depth_cues(z, ping, beam, head)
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
        "stray_soundings": int(single.sum()),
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
    "stray_soundings",
    "pauses",
    "longest_pause_s",
    "worst_from",
    "worst_to",
    "error",
]


def scan(path, clean=None):
    """One table row for one survey line. Unreadable files keep their reason.

    With a clean folder, also write the soundings with and without a mark.
    """
    from .export import clock, write
    from .survey import inspect_line, load_line, validate

    row = dict.fromkeys(FIELDS, "") | {"file": path.name}
    try:
        points, origin, line = load_line(path)
        validate(points)
        hidden, c = inspect_line(points, line)
    except (OSError, ValueError) as exc:
        return row | {"error": f"not read. {exc}"}
    error = ""
    if clean:
        try:
            write(clean, path.name + ".", points, hidden, origin, line)
        except OSError as exc:
            error = f"not saved. {exc}"
    pauses = [p["seconds"] for p in c["places"] if p["kind"] == "gap"]
    stretches = [p for p in c["places"] if p["kind"] != "gap"]
    worst = max(stretches, key=lambda p: p["last"] - p["first"], default=None)
    times = c["ping_time_ms"]
    return row | {
        **{k: c[k] for k in ("pings", "marked_pings", "jump_pings", "unsettled_pings")},
        "marked_soundings_percent": round(100 * float(hidden.mean()), 2),
        "stray_soundings": c["stray_soundings"],
        "pauses": len(pauses) if c["ping_time_ms"] else "",
        "longest_pause_s": max(pauses, default=""),
        "worst_from": clock(times[worst["first"]]) if worst and times else "",
        "worst_to": clock(times[worst["last"]]) if worst and times else "",
        "error": error,
    }


def describe(row):
    """One line of text for one scanned file."""
    if row["error"]:
        return f"{row['file']}: {row['error']}"
    text = f"{row['file']}: {row['marked_pings']} of {row['pings']} pings to look at"
    if row["pauses"] != "":
        text += f", {row['pauses']} pauses"
    if row["worst_from"]:
        text += f", longest stretch {row['worst_from'][:8]} to {row['worst_to'][:8]}"
    return text


def urgency(row):
    """LOOK for a large marked part, note for a few marks, else ok."""
    if row["error"] or row["marked_pings"] >= ALERT * row["pings"]:
        return "LOOK"
    return "note" if row["marked_pings"] or row["pauses"] else "ok  "


def recordings(paths, clean=None):
    """Survey files below the given paths, without earlier results."""
    files = []
    for path in paths:
        found = path.rglob("*") if path.is_dir() else [path]
        files += sorted(f for f in found if f.suffix.lower() in KINDS)
    if clean:
        done = clean.resolve()
        files = [f for f in files if done not in f.resolve().parents]
    return files


def finished(paths, clean=None, settle=SETTLE):
    """Yield every recording once it has stopped growing, for as long as asked.

    A file counts as finished when its size and date stay the same for settle
    seconds. A file that changes later is yielded again. Yields None after
    each round, so that the caller can stop.
    """
    seen, done = {}, {}
    while True:
        for path in recordings(paths, clean):
            try:
                info = path.stat()
            except OSError:
                continue  # moved or deleted since it was listed
            state = info.st_size, info.st_mtime_ns
            now = time.monotonic()
            if seen.get(path, (None, 0))[0] != state:
                seen[path] = state, now
            if done.get(path) != state and now - seen[path][1] >= settle:
                done[path] = state
                yield path
        yield None


def watch(paths, clean=None):
    print("Watching for new recordings. Press Ctrl+C to stop.", flush=True)
    try:
        for path in finished(paths, clean):
            if path is None:
                time.sleep(1)
                continue
            row = scan(path, clean)
            print(time.strftime("%H:%M:%S"), urgency(row), end=" ")
            print(describe(row), flush=True)
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


def compare(path, cleaned):
    """Print the removed groups that deserve a second look."""
    from .export import clock
    from .kongsberg import geographic
    from .survey import compare_line

    try:
        found, removed, origin, track = compare_line(path, cleaned)
    except (OSError, ValueError) as exc:
        print(f"{path.name}: not compared. {exc}")
        return 1
    print(
        f"{path.name}: {removed.sum()} of {len(removed)} soundings are not in "
        f"{cleaned.name}. Removed groups with a shape: {len(found)}"
    )
    for g in found:
        x, y = g["east"], g["north"]
        if origin:
            x, y = geographic(*origin).transform(x, y, direction="INVERSE")
        when = f" at {clock(track[g['first']][0])[:8]}" if track else ""
        away = g["kept_depth"] - g["depth"]
        side = "above" if away > 0 else "below"
        print(
            f"  pings {g['first']} to {g['last']}{when}: {g['soundings']} soundings "
            f"near {x:.6f} {y:.6f}, {abs(away):.1f} m {side} the kept ones "
            f"at {g['kept_depth']:.1f} m"
        )
    if found:
        print("Look at these places again. They can be real seabed or errors.")
    return 0


PASSES = [
    "first",
    "second",
    "look",
    "difference_m",
    "difference_percent",
    "depth",
    "cells",
    "east",
    "north",
]


def overlaps(files, table=None):
    """Print how well lines agree where they cover the same seabed."""
    from .overlap import survey

    failed = []

    def skip(path, reason):
        failed.append(path)
        print(f"{path.name}: not read. {reason}", flush=True)

    rows = []
    for first, second, r in survey(files, skip):
        rows.append({"first": first.name, "second": second.name} | r)
        side = "deeper" if r["difference_m"] > 0 else "shallower"
        print(
            f"{'LOOK' if r['look'] else 'ok  '} {second.name} is "
            f"{abs(r['difference_m']):.1f} m ({abs(r['difference_percent']):.2f}%) "
            f"{side} than {first.name} at {r['depth']:.0f} m, "
            f"{r['cells']} common cells near {r['east']:.6f} {r['north']:.6f}",
            flush=True,
        )
    if not rows:
        print("No two lines share enough seabed for a comparison.")
    elif any(r["look"] for r in rows):
        print("LOOK: at least one of the two passes is shifted. Check tide first.")
    if table:
        with table.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, PASSES, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
    return int(bool(failed))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            # A file name can hold letters that the output encoding lacks.
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(
        description="List survey lines with unusual depths or pauses. "
        "The recordings are only read."
    )
    parser.add_argument("paths", nargs="+", type=Path, help="files or folders")
    parser.add_argument("--csv", type=Path, help="also write the table to a new file")
    parser.add_argument(
        "--clean",
        type=Path,
        metavar="FOLDER",
        help="write each line without its marked soundings, and those apart",
    )
    parser.add_argument(
        "--watch",
        action="store_true",
        help="keep running and check every new recording as soon as it is complete",
    )
    parser.add_argument(
        "--cleaned",
        type=Path,
        metavar="FILE",
        help="compare one recording with its cleaned soundings (x y depth) and "
        "list removed groups that may be real seabed",
    )
    parser.add_argument(
        "--overlap",
        action="store_true",
        help="compare lines with each other where they cover the same seabed",
    )
    args = parser.parse_args(argv)
    if args.overlap and (args.clean or args.watch or args.cleaned):
        parser.error("--overlap works alone or with --csv")
    if args.cleaned:
        if args.csv or args.clean or args.watch:
            parser.error("--cleaned works alone")
        if len(args.paths) != 1 or not args.paths[0].is_file():
            parser.error("--cleaned needs exactly one recording")
        return compare(args.paths[0], args.cleaned)
    if args.csv and args.csv.exists():
        parser.error(f"{args.csv} already exists")
    if args.watch and args.csv:
        parser.error("--csv needs a finished folder. Leave out --watch")
    if args.watch:
        if args.clean:
            args.clean.mkdir(parents=True, exist_ok=True)
        return watch(args.paths, args.clean)
    files = recordings(args.paths, args.clean)
    if not files:
        parser.error("no .all, .kmall, .gsf, .s7k or .csv files found")
    if args.overlap:
        return overlaps(files, args.csv)
    if args.clean:
        args.clean.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in files:
        row = scan(path, args.clean)
        rows.append(row)
        print(describe(row), flush=True)
    if args.csv:
        with args.csv.open("x", newline="", encoding="utf8") as f:
            writer = csv.DictWriter(f, FIELDS)
            writer.writeheader()
            writer.writerows(rows)
    return int(any(r["error"] for r in rows))


if __name__ == "__main__":
    sys.exit(main())
