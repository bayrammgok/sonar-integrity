"""Local bottom grids. Never infer bathymetry from imaging intensity."""

import json
import struct

import numpy as np

from . import checks, cleaning, export, gsf, kongsberg, s7k
from .terrain import compare_tile, from_origin, local


def demo():
    y, x = np.indices((96, 144))
    z = (
        42
        + 0.09 * x
        + 0.02 * y
        - 10
        * np.exp(-((y - 43 - 12 * np.sin(x / 26)) ** 2 / 120 + (x - 67) ** 2 / 1450))
        + 3 * np.sin(x / 17 + y / 21)
        + 0.12 * np.cos(5 * x + y)
    )
    return np.c_[x.ravel(), y.ravel(), z.ravel(), y.ravel()]


def fans(points):
    """Give plain XYZ rows a ping index and a position inside each ping."""
    if (
        points.ndim != 2
        or points.shape[1] != 4
        or not np.isfinite(points).all()
        or (points[:, 3] < 0).any()
        or (points[:, 3] != np.floor(points[:, 3])).any()
    ):
        raise ValueError("Use finite values and nonnegative integer ping IDs.")
    ids, ping, count = np.unique(points[:, 3], return_inverse=True, return_counts=True)
    order = np.argsort(ping, kind="stable")
    rank = np.empty(len(ping))
    rank[order] = np.arange(len(ping)) - np.repeat(np.cumsum(count) - count, count)
    return ping, rank / count[ping], np.zeros(len(ids), int)


def load_line(path):
    """Read detections, origin, and the beam, fan and track used for checks."""
    if path is None or path.suffix.lower() == ".csv":
        if path is None:
            points = demo()
        else:
            with path.open(encoding="utf-8-sig") as f:
                if f.readline().strip() != "x_m,y_m,depth_m,ping":
                    raise ValueError("Expected CSV header x_m,y_m,depth_m,ping")
                points = np.loadtxt(
                    f, delimiter=",", ndmin=2, comments=None, max_rows=2000001
                )
        return points, None, None
    reader = {
        ".all": kongsberg.all_pings,
        ".kmall": kongsberg.kmall_pings,
        ".gsf": gsf.pings,
        ".s7k": s7k.pings,
    }[path.suffix.lower()]
    groups, beams, meta = [], [], []
    count = 0
    try:
        for i, (origin, pts, beam, info) in enumerate(reader(path.read_bytes())):
            meta.append(info)
            if len(pts):
                count += len(pts)
                if count > 2000000:
                    raise ValueError("Split this line into smaller files.")
                groups.append(np.c_[pts, np.full(len(pts), i)])
                beams.append(beam)
    except (IndexError, struct.error, OverflowError) as exc:
        raise ValueError("Damaged survey file") from exc
    if not count:
        raise ValueError("No usable georeferenced bottom detections")
    track = [(t, east, north) for t, _, east, north in meta]
    line = np.concatenate(beams), np.array([m[1] for m in meta]), track
    return np.vstack(groups), origin, line


def load(path):
    return load_line(path)[:2]


def inspect_line(points, line):
    """Mark soundings and pings that deserve a second look."""
    if not line:
        ping, *line = fans(points)
        points = np.c_[points[:, :3], ping]
    hidden, summary = checks.review(points, *line)
    summary["shapes"] = cleaning.shapes(points, *line[:2], hidden)
    return hidden, summary


def compare_line(path, cleaned):
    """Find shapes among the soundings that a cleaned file no longer holds.

    Returns the groups, the removed soundings, the origin and the track.
    """
    points, origin, line = load_line(path)
    validate(points)
    removed = cleaning.missing(points, origin, cleaning.read_table(cleaned))
    track = line[2] if line else None
    if not line:
        ping, *line = fans(points)
        points = np.c_[points[:, :3], ping]
    return cleaning.shapes(points, *line[:2], removed), removed, origin, track


SPACINGS = [
    step * 10**power if power >= 0 else step / 10**-power
    for power in range(-2, 5)
    for step in (1, 1.5, 2, 3, 4, 5, 6, 8)
]
FILLED = 0.85  # part of the neighbouring cells that must hold data


def grid_size(points, h):
    x, y = points[:, 0], points[:, 1]
    rows = np.floor((y.max() - y.min()) / h) + 1
    return rows, np.floor((x.max() - x.min()) / h) + 1


def fits(points, h, method):
    rows, cols = grid_size(points, h)
    limit = 16000 if method == "local" else 180000
    return max(rows, cols) <= 4096 and rows * cols <= limit


def fit_cell(points, cell, method):
    """Coarsen the requested spacing only as far as the grid limits require."""
    if not cell > 0 or fits(points, cell, method):
        return cell  # surface() reports invalid spacing
    for h in SPACINGS:
        if cell < h <= 10000 and fits(points, h, method):
            return h
    return cell


def filled(points, h):
    """Share of the four neighbours of an occupied cell that are occupied too."""
    rows, cols = map(int, grid_size(points, h))
    grid = np.zeros((rows + 2, cols + 2), int)
    i = np.floor((points[:, 1].max() - points[:, 1]) / h).astype(int) + 1
    j = np.floor((points[:, 0] - points[:, 0].min()) / h).astype(int) + 1
    grid[i, j] = 1
    near = grid[:-2, 1:-1] + grid[2:, 1:-1] + grid[1:-1, :-2] + grid[1:-1, 2:]
    return int((near * grid[1:-1, 1:-1]).sum()) / (4 * int(grid.sum()))


def auto_cell(points, method):
    """Smallest spacing, from 0.5 m, at which the soundings form a surface."""
    best, top = None, -1
    for h in SPACINGS:
        if not 0.5 <= h <= 10000 or not fits(points, h, method):
            continue
        share = filled(points, h)
        if share >= FILLED:
            return h
        if share > top:
            best, top = h, share
    return best or 10000


def validate(points):
    if (
        points.shape[1] != 4
        or not 0 < len(points) <= 2000000
        or not np.isfinite(points).all()
    ):
        raise ValueError("Expected 3 to 2 million finite x, y, depth, ping rows.")
    z, p = points[:, 2:].T
    if (
        (z <= 0).any()
        or (p < 0).any()
        or (p != np.floor(p)).any()
        or (p > 2**53).any()
        or np.max(abs(points[:, :3])) > 1e9
    ):
        raise ValueError("Use positive depths and nonnegative integer ping IDs.")


def surface(points, cell, method):
    validate(points)
    if len(points) < 3:
        raise ValueError("Expected 3 to 2 million finite x, y, depth, ping rows.")
    x, y, z, p = points.T
    if not 0.01 <= cell <= 10000:
        raise ValueError("Cell size must be 0.01 to 10000 m.")
    left, top = float(x.min()), float(y.max())
    if method == "balanced":
        if len(x) != 2304:
            raise ValueError("Balanced needs exactly 48 × 48 gridded soundings.")
        uv = np.c_[(top - y) / cell, (x - left) / cell]
        if np.max(abs(uv - np.rint(uv))) > 1e-5 or np.rint(uv).max() > 47:
            raise ValueError("Check input grid spacing.")
        a = np.full((48, 48), np.nan)
        a[tuple(np.rint(uv).astype(int).T)] = z
        grid = compare_tile(a, cell)
        if not np.isfinite(grid).all():
            raise ValueError("Incomplete model support.")
        return (
            dict(
                zip(
                    [
                        "plane",
                        "cube",
                        "trend",
                        "local",
                        "adaptive",
                        "stack",
                        "guard",
                        "gate",
                        "balanced",
                    ],
                    np.moveaxis(grid, 2, 0),
                    strict=True,
                )
            ),
            left,
            top,
            2 * cell,
        )
    if method not in ("mean", "local"):
        raise ValueError("Unknown model")
    i, j = (
        np.floor((top - y) / cell).astype(np.int64),
        np.floor((x - left) / cell).astype(np.int64),
    )
    shape = (int(i.max()) + 1, int(j.max()) + 1)
    if max(shape) > 4096 or shape[0] * shape[1] > 180000:
        raise ValueError("Choose a larger cell size or a shorter survey.")
    n = np.zeros(shape)
    total = np.zeros(shape)
    np.add.at(n, (i, j), 1)
    np.add.at(total, (i, j), z)
    mean = np.divide(total, n, out=np.full(shape, np.nan), where=n > 0)
    layers = {"mean": mean}
    if method == "local":
        if n.size > 16000 or len(z) > 250000 or n.max() > 1500:
            raise ValueError("Use Mean or crop the line for adaptive processing.")
        v = local(x, y, z, p, shape, from_origin(left, top, cell, cell))[0]
        v[n == 0] = np.nan
        if not np.isfinite(v).any():
            raise ValueError("Not enough independent ping groups. Try Mean.")
        layers["local"] = v
    return layers, left + cell / 2, top - cell / 2, cell


def split(points, hidden, h, layers):
    """Average the unmarked soundings and count the marked ones in each cell."""
    shape = layers["mean"].shape
    i = np.floor((points[:, 1].max() - points[:, 1]) / h).astype(np.int64)
    j = np.floor((points[:, 0] - points[:, 0].min()) / h).astype(np.int64)
    count, total, marked = np.zeros(shape), np.zeros(shape), np.zeros(shape)
    keep = ~hidden
    np.add.at(count, (i[keep], j[keep]), 1)
    np.add.at(total, (i[keep], j[keep]), points[keep, 2])
    np.add.at(marked, (i[hidden], j[hidden]), 1)
    marked[np.isnan(layers["mean"])] = np.nan
    mean = np.divide(total, count, out=np.full(shape, np.nan), where=count > 0)
    return mean, marked


def reconstruct(path, out, cell, method):
    """Grid one line. Without a cell size, choose one that fits the soundings."""
    pts, origin, line = load_line(path)
    notes = []
    auto = cell is None
    if auto and method == "balanced":
        raise ValueError("Balanced needs the spacing of the input grid.")
    if auto:
        cell = auto_cell(pts, method)
    asked = cell
    if method != "balanced":
        cell = fit_cell(pts, cell, method)
    try:
        layers, x, y, h = surface(pts, cell, method)
    except ValueError as exc:
        if method != "local" or not str(exc).startswith("Use Mean"):
            raise
        # Too dense for the slow fit at any useful spacing. Show the plain grid.
        method = "mean"
        if auto:
            asked = auto_cell(pts, method)
        cell = fit_cell(pts, asked, method)
        layers, x, y, h = surface(pts, cell, method)
        notes.append("This line is too dense for Adaptive local. Showing Cell mean.")
    if auto:
        notes.append(f"Cell size {cell:g} m, chosen from the sounding spacing.")
    elif cell != asked:
        notes.append(f"The area is too large for {asked:g} m cells. Using {cell:g} m.")
    review = None
    if method != "balanced":
        hidden, review = inspect_line(pts, line)
        layers["unmarked"], layers["marked"] = split(pts, hidden, h, layers)
    a = layers[method]
    i, j = np.where(np.isfinite(a))
    out.mkdir()
    extra = {"unmarked", "marked"}
    table = {k: v for k, v in layers.items() if k not in extra}
    cols = [x + j * h, y - i * h] + [v[i, j] for v in table.values()]
    np.savetxt(
        out / "surface.csv",
        np.column_stack(cols),
        delimiter=",",
        header="x_m,y_m," + ",".join(k + "_m" for k in table),
        comments="",
        fmt="%.10g",
    )
    meta = {
        "source": path.suffix if path else "synthetic",
        "origin_lat_lon": origin,
        "method": method,
        "cell_m": h,
        "requested_cell_m": asked,
        "notes": notes,
        "x0": x,
        "y0": y,
        "shape": a.shape,
        "points": len(pts),
        "occupied": len(i),
        "minimum": float(np.nanmin(a)),
        "maximum": float(np.nanmax(a)),
        "layers": [k for k in layers if k != "marked"],
        "depth": "metres positive down; no datum correction",
    }
    (out / "survey.json").write_text(json.dumps(meta, allow_nan=False, indent=2))
    np.savez_compressed(out / "grids.npz", **layers)
    if review:
        (out / "checks.json").write_text(json.dumps(review, allow_nan=False, indent=1))
        export.write(out, "", pts, hidden, origin, line)
        meta["checks"] = review
    return meta, {
        k: np.where(np.isfinite(v), np.round(v, 5), None).ravel().tolist()
        for k, v in layers.items()
    }
