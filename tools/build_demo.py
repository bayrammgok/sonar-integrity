"""Regenerate the public examples from the original recordings.

Usage: python tools/build_demo.py FA2806.all 0000_20250816_212944_Skagerak.all
The second file comes from https://doi.org/10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4
(Inall et al. 2026, Open Government Licence v3.0).
"""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from sonar_integrity.survey import reconstruct


def cells(layers):
    return {
        "depth_m": layers["mean"],
        "unmarked_m": layers["unmarked"],
        "marked": [n or 0 for n in layers["marked"]],
    }


source = Path(sys.argv[1])
digest = hashlib.sha256(source.read_bytes()).hexdigest()
if digest != "7f9bee31d7ebb703a0d3d65564ad06ba4244378ee15d370f8eeb186013600ccd":
    raise ValueError("Expected the NOAA FA2806 sample")
with tempfile.TemporaryDirectory() as tmp:
    meta, layers = reconstruct(source, Path(tmp) / "survey", 2, "mean")
    payload = dict(meta, sha256=digest, **cells(layers))
    target = Path(__file__).resolve().parents[1] / "demo" / "survey.json"
    target.write_text(
        json.dumps(payload, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )


# Reproduce all diagnostic layers using the same local model as the browser.
def adaptive_sample():
    import numpy as np

    from sonar_integrity import survey, terrain

    points, origin = survey.load(source)
    grid, x, y, h = survey.surface(points, 5, "mean")
    mean = grid["mean"]
    result = terrain.local(
        *points.T, mean.shape, terrain.from_origin(x - h / 2, y + h / 2, h, h)
    )
    result[:, ~np.isfinite(mean)] = np.nan
    data = {
        "shape": mean.shape,
        "x0": x,
        "y0": y,
        "cell_m": h,
        "sha256": digest,
        "points": len(points),
        "origin_lat_lon": origin,
        "method": "local",
        "minimum": float(np.nanmin(result[0])),
        "maximum": float(np.nanmax(result[0])),
        "occupied": int(np.isfinite(result[0]).sum()),
    }
    with tempfile.TemporaryDirectory() as tmp:
        plain, layers = reconstruct(source, Path(tmp) / "survey", 5, "mean")
    data.update(cells(layers), checks=plain["checks"])
    names = ("mean_m", "depth_m", "residual_m", "quadratic_weight", "spread_m")
    for name, a in zip(names, [mean, *result], strict=True):
        data[name] = np.where(np.isfinite(a), a, None).ravel().tolist()
    target.with_name("adaptive.json").write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )


adaptive_sample()


def greenland_sample(path):
    raw = path.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        meta, layers = reconstruct(path, Path(tmp) / "survey", 3, "mean")
    grids = cells(layers)
    for key in ("depth_m", "unmarked_m"):
        grids[key] = [None if z is None else round(z, 2) for z in grids[key]]
    data = dict(
        meta,
        name="Greenland, raw",
        tag="GREENLAND 2025",
        credit="Inall et al. 2026, OGL v3.0",
        source_doi="10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4",
        sha256=hashlib.sha256(raw).hexdigest(),
        **grids,
    )
    target.with_name("greenland.json").write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )


if len(sys.argv) > 2:
    greenland_sample(Path(sys.argv[2]))
