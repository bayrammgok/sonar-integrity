"""Compare survey lines where they cover the same seabed.

One line cannot show an error that is the same everywhere in it. Two passes
over one place should give the same depth. A steady difference means that at
least one pass is shifted. It does not tell which one, and tide is a cause too.
"""

from functools import lru_cache

import numpy as np

from .kongsberg import geographic
from .survey import inspect_line, load_line, validate

CELL = 0.025  # cell size as a part of the depth
WIDER = (1, 2, 4)  # larger cells for lines with few soundings
EACH = 3  # soundings that each pass needs in a cell
CELLS = 250  # common cells needed for a comparison
APART = 0.005  # steady difference that deserves a look, part of depth
DAY = 86400000  # milliseconds
LEAST = 1.0  # and in metres, because tide matters more in shallow water


@lru_cache(maxsize=4)
def unmarked(path):
    """Soundings without a mark, the origin of their positions and ping times."""
    points, origin, line = load_line(path)
    validate(points)
    hidden, _ = inspect_line(points, line)
    if hidden.all():
        raise ValueError("Every sounding is marked")
    times = np.sort([t[0] % DAY for t in line[2]]) if line else np.empty(0)
    return points[~hidden, :3], origin, times


def same_recording(times, others):
    """Two files whose pings share their times are versions of one line."""
    if not len(times) or not len(others):
        return False
    if len(times) > len(others):
        times, others = others, times
    i = np.searchsorted(others, times)
    after = np.abs(others[np.minimum(i, len(others) - 1)] - times)
    before = np.abs(others[np.maximum(i - 1, 0)] - times)
    return bool(np.mean(np.minimum(before, after) < 3) > 0.5)


def extent(points, origin):
    """Centre of the covered area, its radius in metres and usual depth."""
    low, high = points[:, :2].min(axis=0), points[:, :2].max(axis=0)
    centre, radius = (low + high) / 2, np.hypot(*(high - low)) / 2
    if origin:
        centre = geographic(*origin).transform(*centre, direction="INVERSE")
    return *map(float, centre), float(radius)


def candidates(areas, located):
    """Pairs of lines whose surrounding circles touch."""
    areas = np.array(areas, float).reshape(-1, 3)
    found = []
    for i, (x, y, radius) in enumerate(areas[:-1]):
        rest = areas[i + 1 :]
        east, north = rest[:, 0] - x, rest[:, 1] - y
        if located[i]:
            east, north = geographic(y, x).transform(rest[:, 0], rest[:, 1])
        near = np.hypot(east, north) <= radius + rest[:, 2]
        found += [
            (i, i + 1 + int(j))
            for j in np.flatnonzero(near)
            if located[i] == located[i + 1 + j]
        ]
    return found


def middles(x, y, depth, cell, columns):
    """Median depth of every cell that holds enough soundings."""
    key = np.floor(y / cell).astype(int) * columns + np.floor(x / cell).astype(int)
    order = np.lexsort((depth, key))
    key, depth = key[order], depth[order]
    place, start, count = np.unique(key, return_index=True, return_counts=True)
    low, high = depth[start + (count - 1) // 2], depth[start + count // 2]
    enough = count >= EACH
    return place[enough], ((low + high) / 2)[enough]


def compare(first, second):
    """Median depth difference of two passes, or None without enough overlap.

    first and second hold soundings and the origin of their positions.
    A positive difference means that the second pass is deeper.
    """
    (a, origin), (b, other) = first[:2], second[:2]
    x, y = b[:, 0], b[:, 1]
    if origin:
        x, y = geographic(*other).transform(x, y, direction="INVERSE")
        x, y = geographic(*origin).transform(x, y)
    left, low = a[:, 0].min(), a[:, 1].min()
    inside = (x >= left) & (x <= a[:, 0].max()) & (y >= low) & (y <= a[:, 1].max())
    east, north, deep = x[inside] - left, y[inside] - low, b[inside, 2]
    for wider in WIDER:
        cell = wider * CELL * float(np.median(a[:, 2]))
        columns = int((a[:, 0].max() - left) / cell) + 1
        place, one = middles(a[:, 0] - left, a[:, 1] - low, a[:, 2], cell, columns)
        here, two = middles(east, north, deep, cell, columns)
        both, i, j = np.intersect1d(place, here, return_indices=True)
        if len(both) >= CELLS:
            break
    else:
        return None
    one, two = one[i], two[j]
    part = float(np.median(two / one - 1))
    metres = float(np.median(two - one))
    depth = float(np.median(one))
    # The common cell in the middle, to have a place to look at.
    row, column = np.divmod(both, columns)
    away = np.hypot(row - np.median(row), column - np.median(column))
    k = int(np.argmin(away))
    return {
        "cells": len(both),
        "cell_m": cell,
        "depth": depth,
        "difference_m": metres,
        "difference_percent": 100 * part,
        "east": float(left + (column[k] + 0.5) * cell),
        "north": float(low + (row[k] + 0.5) * cell),
        "look": bool(abs(part) > APART and abs(metres) > LEAST),
    }


def survey(paths, failed=None):
    """Compare all lines that share seabed. Yields both paths and the result."""
    good, areas, located = [], [], []
    for path in paths:
        try:
            points, origin, _ = unmarked(path)
        except (OSError, ValueError) as exc:
            if failed:
                failed(path, exc)
            continue
        good.append(path)
        areas.append(extent(points, origin))
        located.append(bool(origin))
    for i, j in candidates(areas, located):
        first, second = unmarked(good[i]), unmarked(good[j])
        if same_recording(first[2], second[2]):
            continue
        result = compare(first, second)
        if not result:
            continue
        if located[i]:
            x, y = geographic(*first[1]).transform(
                result["east"], result["north"], direction="INVERSE"
            )
            result |= {"east": float(x), "north": float(y)}
        yield good[i], good[j], result
