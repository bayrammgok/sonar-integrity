"""Run several cleaning methods on the NOAA line pairs under the same conditions.

Usage: python tools/noaa_methods.py FOLDER [tune | test] [WORKERS]

tune   choose the settings on the 22 tuning lines, print them
test   run every method on the 105 test lines (default)

FOLDER holds the archive files, see noaa_exam.py. Missing files are downloaded,
2.6 GB for all lines. The counts of every line go to noaa_methods.json in FOLDER.
Print the tables from them with: python tools/noaa_report.py FOLDER/noaa_methods.json

A new method needs one function that returns one value per sounding, marked or
not. Add its result to `marks` in `measure`.
"""

import csv
import gzip
import itertools
import json
import sys
import tempfile
import warnings
from multiprocessing import Pool
from pathlib import Path

import checks_110
import cube_fast
import noaa_exam
import numpy as np

from sonar_integrity import checks
from sonar_integrity.survey import auto_cell, load_line

TUNING = 22  # the first lines of noaa_exam.csv; all others are test lines

# Chosen by `tune`. The limit was the share of accepted soundings that the full
# rule marks on the same lines.
CHOSEN = {
    "fixed, one pass": 0.023,
    "fixed, two passes": 0.024,
    "scatter, one pass": 7,
    "scatter, two passes": 7,
    "within ping": 0.012,
    "small cells": 13,
    "large cells": 7,
}
CUBE_SPREAD, CUBE_LIMIT, BOTH_LIMIT = 0.001, 0.0175, 0.02

SHARES = [0.005, 0.0075, 0.01, 0.015, 0.02, 0.03, 0.04, 0.05, 0.07]
TIMES = [4, 6, 8, 12, 16, 24, 32, 48, 64]
CURVES = {
    "fixed, one pass": SHARES,
    "fixed, two passes": SHARES,
    "scatter, one pass": TIMES,
    "scatter, two passes": TIMES[1:-1],
    "within ping": [*SHARES, 0.1],
    "small cells": TIMES,
    "large cells": TIMES,
}
FINER = {
    "fixed, one pass": [0.021, 0.022, 0.023, 0.024, 0.025, 0.027],
    "fixed, two passes": [0.021, 0.022, 0.023, 0.024, 0.025, 0.027],
    "scatter, one pass": [6.5, 7, 7.5],
    "scatter, two passes": [6.5, 7, 7.5],
    "within ping": [0.011, 0.012, 0.013, 0.014],
    "small cells": [13, 14, 15],
    "large cells": [6.5, 7, 7.5],
}
CELLS = {"small cells": 3, "large cells": 5}  # times the mean spacing
SPREADS = [0.001, 0.0025, 0.005]
LIMITS = [0.0075, 0.01, 0.0125, 0.015, 0.0175, 0.02, 0.0225]
LIMITS += [0.025, 0.03, 0.035, 0.04, 0.05, 0.07]

SIZES = [0, 0.01, 0.02, 0.03, 0.05, 0.1, 0.2, np.inf]
SLOPES = [0, 5, 10, 20, 91]
CROWDS = [0, 0.1, 0.25, 0.5, 1.01]


def rows():
    with noaa_exam.LINES.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def prepare(folder, number):
    """Pair one raw line with its edited version. Kept in FOLDER/prepared."""
    kept = folder / "prepared" / f"{number:03d}.npz"
    if not kept.exists():
        row = rows()[number]
        raw = noaa_exam.fetch(folder, row["raw"], row["raw_sha256"])
        reference = noaa_exam.fetch(folder, row["edited"], row["edited_sha256"])
        with tempfile.TemporaryDirectory() as tmp:
            survey = Path(tmp) / "line.all"
            survey.write_bytes(gzip.decompress(raw.read_bytes()))
            points, _, (beam, head, track) = load_line(survey)
        z, ping = points[:, 2], points[:, 3].astype(int)
        times, flags = noaa_exam.edited(gzip.decompress(reference.read_bytes()))
        clock = np.array([t[0] for t in track], float) % noaa_exam.DAY
        match = np.array([np.abs(times - t).argmin() for t in clock])
        known = (np.abs(times[match] - clock) < 3)[ping]
        column = np.rint(beam * flags.shape[1]).astype(int)
        flag = flags[match[ping], column]
        accepted = known & (flag % 2 == 0)
        grid = np.full((len(head), flags.shape[1]), np.nan)
        grid[ping[accepted], column[accepted]] = z[accepted]
        near = checks.around(grid, checks.NEAR)[ping, column]
        kept.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            kept,
            x=points[:, 0].astype("f4"),
            y=points[:, 1].astype("f4"),
            z=z,
            ping=ping,
            beam=beam,
            head=np.asarray(head),
            known=known,
            flag=flag,
            away=(np.abs(z - near) / near).astype("f4"),
            full=checks.review(points, beam, head, track)[0],
            stray=checks.strays(z, ping, beam, head)[0],
        )
    with np.load(kept) as data:
        line = {k: data[k] for k in data.files}
    line["x"], line["y"] = line["x"].astype(float), line["y"].astype(float)
    line["column"] = checks.columns(line["ping"], line["beam"])
    line["rejected"] = line["known"] & (line["flag"] % 2 == 1)
    line["accepted"] = line["known"] & ~line["rejected"]
    line["large"] = line["rejected"] & (line["away"] >= 0.02)
    return line


def groups(line):
    """Rejected by 5% or more, by 2 to 5%, all other rejected, accepted."""
    rejected, away = line["rejected"], line["away"]
    five, two = rejected & (away >= 0.05), line["large"]
    return [five, two & ~five, rejected & ~two, line["accepted"]]


def count(parts, mark):
    return [int((p & mark).sum()) for p in parts]


def swaths(line):
    """Yield the soundings of each kind of ping and their place in a grid."""
    kind = line["head"][line["ping"]]
    for value in np.unique(line["head"]):
        mine = np.flatnonzero(kind == value)
        if len(mine):
            row = np.unique(line["ping"][mine], return_inverse=True)[1]
            yield mine, (row, line["column"][mine])


def fill(values, cells):
    grid = np.full([c.max() + 1 for c in cells], np.nan)
    grid[cells] = values
    return grid


def second_pass(grid, good, scatter):
    """Repeat with the marked soundings left out of the medians."""
    off = np.abs(grid - checks.around(np.where(good, grid, np.nan), checks.NEAR))
    if not scatter:
        return off, None
    kept = np.where(good, off, np.nan)
    return off, checks.SCALE * checks.around(kept, checks.WIDE)


def local_rules(line, wanted):
    """The simpler rules that follow the order of pings and beams."""
    out = {}

    def put(name, setting, mine, values):
        key = f"{name}|{setting:g}"
        out.setdefault(key, np.zeros(len(line["z"]), bool))[mine] = values

    for mine, cells in swaths(line):
        z = fill(line["z"][mine], cells)
        there = np.isfinite(z)
        off = np.abs(z - checks.around(z, checks.NEAR))
        spread = checks.SCALE * checks.around(off, checks.WIDE)
        for p in wanted.get("fixed, one pass", []):
            put("fixed, one pass", p, mine, (off / z >= p)[cells])
        for p in wanted.get("fixed, two passes", []):
            again, _ = second_pass(z, there & (off / z < p), False)
            put("fixed, two passes", p, mine, ~(again < p * z)[cells])
        for k in wanted.get("scatter, one pass", []):
            put("scatter, one pass", k, mine, (off > k * spread)[cells])
        for k in wanted.get("scatter, two passes", []):
            again, wide = second_pass(z, there & (off <= k * spread), True)
            put("scatter, two passes", k, mine, ~(again <= k * wide)[cells])
        if "within ping" in wanted:
            side = np.pad(z, ((0, 0), (4, 4)), constant_values=np.nan)
            side = np.lib.stride_tricks.sliding_window_view(side, 9, axis=1)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")  # windows without a sounding
                far = np.abs(z - np.nanmedian(side, axis=2)) / z
            for p in wanted["within ping"]:
                put("within ping", p, mine, (far >= p)[cells])
    return out


def cell_score(line, times):
    """Distance from the median of a square cell, in units of its scatter."""
    x, y, z = line["x"], line["y"], line["z"]

    def key(size):
        return np.floor(x / size).astype(np.int64) * 10**7 + np.floor(y / size).astype(
            np.int64
        )

    space = np.sqrt(np.ptp(x) * np.ptp(y) / len(z))
    for _ in range(3):  # count only the area that holds soundings
        space = np.sqrt(len(np.unique(key(3 * space))) * 9 * space**2 / len(z))
    cell = np.unique(key(times * space), return_inverse=True)[1]

    def median(values):
        order = np.lexsort((values, cell))
        first = np.flatnonzero(np.r_[True, np.diff(cell[order]) > 0])
        n = np.diff(np.r_[first, len(order)])
        v = values[order]
        return ((v[first + (n - 1) // 2] + v[first + n // 2]) / 2)[cell], n[cell]

    middle, n = median(z)
    off = np.abs(z - middle)
    scatter = checks.SCALE * median(off)[0]
    return np.where(n >= 5, off / np.maximum(scatter, 1e-9 * z), 0)


def residual(line, spread):
    """Distance of every sounding from the CUBE surface, relative to depth."""
    x, y, z, known = (line[k] for k in ("x", "y", "z", "known"))
    size = float(auto_cell(np.c_[x, y, z][known], "mean"))
    box = float(x.min()), float(y.max())
    box += int(np.ptp(x) // size) + 1, int(np.ptp(y) // size) + 1

    def surface(use):
        return cube_fast.surface(x[use], y[use], z[use], size, spread, box)

    depth = surface(np.ones(len(z), bool))
    off = np.abs(z - cube_fast.at(depth, x, y, size, box)) / z
    return off, depth, surface


def compare_maps(line, two_pass, depth, surface):
    """Nodes that differ from the surface of the accepted soundings."""
    known, ok = line["known"], line["accepted"]

    def differ(new, reference):
        both = np.isfinite(new) & np.isfinite(reference)
        far = np.abs(new[both] - reference[both]) / reference[both] > 0.02
        lost = np.isfinite(reference) & ~np.isfinite(new)
        return [int(both.sum()), int(far.sum()), int(lost.sum())]

    x, y = line["x"][known], line["y"][known]
    size = float(auto_cell(np.c_[x, y, line["z"][known]], "mean"))
    ix = np.floor((x - x.min()) / size).astype(np.int64)
    iy = np.floor((y - y.min()) / size).astype(np.int64)
    cell = np.unique(ix * (iy.max() + 1) + iy, return_inverse=True)[1]

    def mean(use):
        use = use[known]
        n = np.bincount(cell[use], minlength=cell.max() + 1)
        total = np.bincount(cell[use], line["z"][known][use], cell.max() + 1)
        with np.errstate(invalid="ignore"):
            return total / n

    clean = [known, known & ~line["full"], known & ~line["stray"], known & ~two_pass]
    plain = [differ(mean(use), mean(ok)) for use in clean]
    reference = surface(ok)
    raw = depth if known.all() else surface(known)
    checked = surface(known & ~line["stray"])
    return plain, [differ(raw, reference), differ(checked, reference)]


def explain(line, shown):
    """Counts by size, flag, slope and crowding for a few methods."""
    away, ok, large = line["away"], line["accepted"], line["large"]
    slope = np.full(len(away), np.nan)
    crowd, wide = slope.copy(), slope.copy()
    for mine, cells in swaths(line):

        def grid(name, cells=cells, mine=mine):
            return fill(line[name][mine].astype(float), cells)

        z = grid("z")
        kept = np.where(grid("accepted") == 1, z, np.nan)
        middle = checks.around(kept, checks.WIDE)
        wide[mine] = (np.abs(z - middle) / middle)[cells]
        there = np.maximum(window_sum(np.isfinite(z)), 1)
        crowd[mine] = (window_sum(grid("large")) / there)[cells]
        near, x, y = checks.around(kept, checks.NEAR), grid("x"), grid("y")
        slope[mine] = np.fmax(*(steepness(near, x, y, a) for a in (0, 1)))[cells]

    def tally(part):
        return [int(part.sum()), *count(shown, part)]

    def bins(part, value, edges):
        pairs = itertools.pairwise(edges)
        return [tally(part & (value >= a) & (value < b)) for a, b in pairs]

    rejected = line["rejected"]
    stray, cube = shown[1], shown[3]
    return {
        "size": bins(rejected, away, SIZES),
        "flag": {
            int(f): tally(large & (line["flag"] == f))
            for f in np.unique(line["flag"][rejected])
        },
        "slope": bins(ok, slope, SLOPES),
        "crowd": bins(large, crowd, CROWDS),
        "wide window": [tally(rejected & (wide >= s)) for s in (0.05, 0.02)],
        "overlap": count(
            [stray & cube, ~stray & cube, stray & ~cube, ~stray & ~cube], large
        ),
    }


def window_sum(grid):
    """Sum over the 9 x 9 window of every grid cell."""
    padded = np.pad(np.nan_to_num(np.asarray(grid, float)), 4)
    total = np.pad(padded.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return total[9:, 9:] - total[:-9, 9:] - total[9:, :-9] + total[:-9, :-9]


def steepness(depth, x, y, axis):
    """Slope in degrees between grid cells that are eight steps apart."""
    depth, x, y = (np.moveaxis(g, axis, 0) for g in (depth, x, y))
    out = np.full(depth.shape, np.nan)
    if len(depth) > 8:
        rise = np.abs(depth[8:] - depth[:-8])
        run = np.hypot(x[8:] - x[:-8], y[8:] - y[:-8])
        out[4:-4] = np.degrees(np.arctan(rise / np.maximum(run, 1e-6)))
    return np.moveaxis(out, 0, axis)


def tune_line(job):
    folder, number = job
    line = prepare(folder, number)
    parts = groups(line)
    wanted = {k: CURVES[k] + FINER[k] for k in CURVES}
    out = {k: count(parts, m) for k, m in local_rules(line, wanted).items()}
    for name, times in CELLS.items():
        score = cell_score(line, times)
        for k in wanted[name]:
            out[f"{name}|{k:g}"] = count(parts, score > k)
    for spread in SPREADS:
        off = residual(line, spread)[0]
        for t in LIMITS:
            out[f"CUBE {spread:g}|{t:g}"] = count(parts, off >= t)
            if spread == CUBE_SPREAD:
                both = line["stray"] | (off >= t)
                out[f"stray or CUBE|{t:g}"] = count(parts, both)
    out["full|0"] = count(parts, line["full"])
    return count(parts, np.True_), out


def measure(job):
    """All counts of one test line."""
    folder, number = job
    line = prepare(folder, number)
    parts = groups(line)
    wanted = {k: [*CURVES[k], CHOSEN[k]] for k in CURVES}
    rules = local_rules(line, wanted)
    for name, times in CELLS.items():
        score = cell_score(line, times)
        rules |= {f"{name}|{k:g}": score > k for k in wanted[name]}
    off, depth, surface = residual(line, CUBE_SPREAD)
    marks = {"full": line["full"], "stray": line["stray"]}
    marks |= {k: rules[f"{k}|{v:g}"] for k, v in CHOSEN.items()}
    marks["CUBE"] = off >= CUBE_LIMIT
    marks["stray or CUBE"] = line["stray"] | (off >= BOTH_LIMIT)
    points = np.c_[line["x"], line["y"], line["z"], line["ping"]]
    marks["block 1.1.0"] = checks_110.review(points, line["beam"], line["head"])[0]
    two_pass = marks["scatter, two passes"]
    plain, cube = compare_maps(line, two_pass, depth, surface)
    curves = {k: [count(parts, rules[f"{k}|{s:g}"]) for s in CURVES[k]] for k in CURVES}
    curves["CUBE"] = [count(parts, off >= t) for t in LIMITS]
    curves["stray or CUBE"] = [count(parts, line["stray"] | (off >= t)) for t in LIMITS]
    return {
        "line": number,
        "cruise": "/".join(rows()[number]["raw"].split("/")[:2]),
        "depth": round(float(np.median(line["z"][line["accepted"]])), 1),
        "soundings": count(parts, np.True_),
        "without size": int((line["rejected"] & ~np.isfinite(line["away"])).sum()),
        "marked": {k: count(parts, m) for k, m in marks.items()},
        "curves": curves,
        "mean map": plain,
        "CUBE map": cube,
        **explain(line, [line["full"], line["stray"], two_pass, marks["CUBE"]]),
    }


def choose(results):
    """Print the best setting of each method within the limit of the full rule."""
    total = np.sum([r[0] for r in results], 0)
    sums = {k: np.sum([r[1][k] for r in results], 0) for k in results[0][1]}
    limit = sums["full|0"][3]
    print(f"limit {100 * limit / total[3]:.3f}% of the accepted soundings")
    best = {}
    for key, found in sums.items():
        name, setting = key.split("|")
        name = "CUBE" if name.startswith("CUBE") else name
        if found[3] <= limit:
            new = found[0] + found[1], float(setting), key
            best[name] = max(best.get(name, new), new)
    for found, _, key in best.values():
        print(f"{key}: {100 * found / (total[0] + total[1]):.1f}% of 2% or more")


def main():
    folder = Path(sys.argv[1])
    choice = sys.argv[2] if len(sys.argv) > 2 else "test"
    workers = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    if choice not in ("tune", "test"):
        raise SystemExit(__doc__)
    folder.mkdir(parents=True, exist_ok=True)
    count_all = len(rows())
    numbers = range(TUNING) if choice == "tune" else range(TUNING, count_all)
    work = tune_line if choice == "tune" else measure
    results = []
    with Pool(workers) as pool:
        for result in pool.imap(work, [(folder, n) for n in numbers]):
            results.append(result)
            print(len(results), "of", len(numbers), file=sys.stderr, flush=True)
    if choice == "tune":
        choose(results)
        return
    lines = ",\n".join(json.dumps(r, separators=(",", ":")) for r in results)
    target = folder / "noaa_methods.json"
    target.write_text(f"[\n{lines}\n]\n", encoding="utf-8", newline="\n")
    print(target)


if __name__ == "__main__":
    main()
