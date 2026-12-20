"""Local bottom grids. Never infer bathymetry from imaging intensity."""

import json
import struct

import numpy as np

from . import kongsberg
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


def load(path):
    if path is None:
        return demo(), None
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig") as f:
            if f.readline().strip() != "x_m,y_m,depth_m,ping":
                raise ValueError("Expected CSV header x_m,y_m,depth_m,ping")
            return np.loadtxt(
                f, delimiter=",", ndmin=2, comments=None, max_rows=2000001
            ), None
    reader = {".all": kongsberg.all_frames, ".kmall": kongsberg.kmall_frames}[
        path.suffix.lower()
    ]
    groups = []
    count = 0
    try:
        for i, (origin, pts) in enumerate(reader(path.read_bytes())):
            if len(pts):
                count += len(pts)
                if count > 2000000:
                    raise ValueError("Split this line into smaller files.")
                groups.append(np.c_[pts, np.full(len(pts), i)])
    except (IndexError, struct.error, OverflowError) as exc:
        raise ValueError("Malformed Kongsberg datagram") from exc
    if not count:
        raise ValueError("No usable georeferenced bottom detections")
    return np.vstack(groups), origin


def surface(points, cell, method):
    if (
        points.shape[1] != 4
        or not 3 <= len(points) <= 2000000
        or not np.isfinite(points).all()
    ):
        raise ValueError("Expected 3 to 2 million finite x, y, depth, ping rows.")
    x, y, z, p = points.T
    if (
        (z <= 0).any()
        or (p < 0).any()
        or (p != np.floor(p)).any()
        or (p > 2**53).any()
        or np.max(abs(points[:, :3])) > 1e9
    ):
        raise ValueError("Use positive depths and nonnegative integer ping IDs.")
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


def reconstruct(path, out, cell, method):
    pts, origin = load(path)
    layers, x, y, h = surface(pts, cell, method)
    a = layers[method]
    i, j = np.where(np.isfinite(a))
    out.mkdir()
    cols = [x + j * h, y - i * h] + [v[i, j] for v in layers.values()]
    np.savetxt(
        out / "surface.csv",
        np.column_stack(cols),
        delimiter=",",
        header="x_m,y_m," + ",".join(k + "_m" for k in layers),
        comments="",
        fmt="%.10g",
    )
    meta = {
        "source": path.suffix if path else "synthetic",
        "origin_lat_lon": origin,
        "method": method,
        "cell_m": h,
        "x0": x,
        "y0": y,
        "shape": a.shape,
        "points": len(pts),
        "occupied": len(i),
        "minimum": float(np.nanmin(a)),
        "maximum": float(np.nanmax(a)),
        "layers": list(layers),
        "depth": "metres positive down; no datum correction",
    }
    (out / "survey.json").write_text(json.dumps(meta, allow_nan=False, indent=2))
    np.savez_compressed(out / "grids.npz", **layers)
    return meta, {
        k: np.where(np.isfinite(v), np.round(v, 5), None).ravel().tolist()
        for k, v in layers.items()
    }
