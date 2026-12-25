"""Find places where cleaning may have removed real seabed.

Wrong soundings usually scatter. A group of removed soundings that agree with
each other and differ from what was kept has a shape, so it deserves a second
look. It can still be wrong. No group does not mean that nothing real was lost.
"""

import struct

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from . import gsf
from .checks import NEAR, SPARSE, columns
from .kongsberg import geographic

BOND = 0.01  # largest step between neighbours of one group, part of depth
GROUP = 25  # fewest soundings in a group
STAND = 0.02  # smallest height above or below the kept soundings, part of depth
AROUND = 8  # kept soundings needed for a comparison
SAME = 0.9  # part of a cleaned file that must be found in the recording


def shapes(points, beam, head, removed):
    """List removed groups that agree with each other but not with the rest."""
    depth, ping = points[:, 2], points[:, 3].astype(int)
    column = columns(ping, beam)
    found = []
    for value in np.unique(head):
        mine = np.flatnonzero(head[ping] == value)
        if not len(mine):
            continue
        pings, row = np.unique(ping[mine], return_inverse=True)
        cell = row, column[mine]
        shape = row.max() + 1, column[mine].max() + 1
        if shape[0] * shape[1] > 1e6 + SPARSE * len(mine):
            continue  # ping IDs without regular beams give no neighbours
        grid = np.full(shape, np.nan)
        grid[cell] = depth[mine]
        index = np.full(shape, -1)
        index[cell] = mine
        out = np.zeros(shape, bool)
        out[cell] = removed[mine]
        kept = np.isfinite(grid) & ~out
        for r, c in groups(grid, out):
            if len(r) < GROUP or np.ptp(r) < 2 or np.ptp(c) < 2:
                continue
            left, right = c.min(), c.max() + 1
            rows = slice(max(r.min() - NEAR, 0), r.max() + 1 + NEAR)
            start = max(left - NEAR, 0)
            box = rows, slice(start, right + NEAR)
            rest = grid[box][kept[box]]
            sides = (
                kept[rows, start:left].any() and kept[rows, right : right + NEAR].any()
            )
            if len(rest) < AROUND or not sides:
                continue
            middle, near = float(np.median(grid[r, c])), float(np.median(rest))
            if abs(middle - near) < STAND * near:
                continue
            members = points[index[r, c]]
            found.append(
                {
                    "first": int(pings[r.min()]),
                    "last": int(pings[r.max()]),
                    "soundings": len(r),
                    "east": float(np.median(members[:, 0])),
                    "north": float(np.median(members[:, 1])),
                    "depth": middle,
                    "kept_depth": near,
                }
            )
    return sorted(found, key=lambda g: (g["first"], g["last"], g["east"]))


def groups(grid, out):
    """Rows and columns of removed cells joined by small steps in depth."""
    number = np.arange(grid.size).reshape(grid.shape)
    here, there = [], []
    everything, later, earlier = slice(None), slice(1, None), slice(-1)
    for a, b in (
        ((everything, later), (everything, earlier)),
        ((later, everything), (earlier, everything)),
        ((later, later), (earlier, earlier)),
        ((later, earlier), (earlier, later)),
    ):
        step = np.abs(grid[a] - grid[b])
        joined = out[a] & out[b] & (step < BOND * np.minimum(grid[a], grid[b]))
        here.append(number[a][joined])
        there.append(number[b][joined])
    here, there = np.concatenate(here), np.concatenate(there)
    links = coo_matrix((np.ones(len(here), bool), (here, there)), [grid.size] * 2)
    label = connected_components(links, directed=False)[1]
    cells = np.flatnonzero(out)
    order = np.argsort(label[cells], kind="stable")
    cells = cells[order]
    cuts = np.flatnonzero(np.diff(label[cells])) + 1
    return [np.divmod(part, grid.shape[1]) for part in np.split(cells, cuts)]


def read_table(path):
    """Position and depth from a GSF file or the first columns of a text file."""
    if path.suffix.lower() == ".gsf":
        origin, parts = None, []
        try:
            for origin, points, *_ in gsf.pings(path.read_bytes()):
                parts.append(points)
        except (struct.error, OverflowError) as exc:
            raise ValueError(f"{path.name} is damaged") from exc
        if not sum(map(len, parts)):
            raise ValueError(f"{path.name} holds no usable soundings")
        x, y, depth = np.vstack(parts).T
        back = geographic(*origin).transform(x, y, direction="INVERSE")
        return np.c_[(*back, depth)]
    rows = []
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name} is not a text or GSF file") from exc
    for number, text in enumerate(lines, 1):
        cells = text.replace(",", " ").replace(";", " ").split()
        try:
            row = [float(v) for v in cells[:3]]
        except ValueError:
            if number == 1:
                continue  # column names
            raise ValueError(f"Line {number} of {path.name} is not a number")
        if len(row) == 3:
            rows.append(row)
        elif cells:
            raise ValueError(f"Line {number} of {path.name} needs x, y and depth")
    table = np.array(rows).reshape(-1, 3)
    if not len(table) or not np.isfinite(table).all():
        raise ValueError(f"{path.name} holds no usable soundings")
    if (table[:, 2] < 0).all():
        table[:, 2] *= -1  # elevations
    return table


def missing(points, origin, table):
    """Which soundings of the recording are absent from the cleaned table."""
    place = table[:, :2]
    if origin:
        if np.abs(place[:, 0]).max() > 360 or np.abs(place[:, 1]).max() > 90:
            raise ValueError("The cleaned file needs longitude, latitude and depth")
        place = np.c_[geographic(*origin).transform(place[:, 0], place[:, 1])]
    if not np.isfinite(place).all():
        raise ValueError("The cleaned file holds positions outside the survey area")
    reach = 0.2 + 0.002 * np.median(points[:, 2])
    away, at = cKDTree(points[:, :2]).query(place, distance_upper_bound=reach)
    hit = np.isfinite(away)
    kept = np.unique(at[hit])
    if len(kept) < SAME * len(table):
        raise ValueError(
            f"Only {len(kept)} of {len(table)} cleaned soundings are in this "
            "recording. Export single soundings of the same line, without gridding"
        )
    # Tide or another datum may shift all depths, but not one by one.
    shift = table[hit, 2] - points[at[hit], 2]
    apart = np.abs(shift - np.median(shift)) / points[at[hit], 2]
    if np.mean(apart < BOND) < SAME:
        raise ValueError("The depths of the cleaned file do not fit this recording")
    removed = np.ones(len(points), bool)
    removed[kept] = False
    return removed
