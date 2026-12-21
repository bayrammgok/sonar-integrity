"""Regenerate the public Studio sample from the original NOAA ALL file."""

import hashlib
import json
import sys
import tempfile
from pathlib import Path

from sonar_integrity.survey import reconstruct

source = Path(sys.argv[1])
digest = hashlib.sha256(source.read_bytes()).hexdigest()
if digest != "7f9bee31d7ebb703a0d3d65564ad06ba4244378ee15d370f8eeb186013600ccd":
    raise ValueError("Expected the NOAA FA2806 sample")
with tempfile.TemporaryDirectory() as tmp:
    meta, layers = reconstruct(source, Path(tmp) / "survey", 2, "mean")
    payload = dict(meta, sha256=digest, depth_m=layers["mean"])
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
    names = ("mean_m", "depth_m", "residual_m", "quadratic_weight", "spread_m")
    for name, a in zip(names, [mean, *result], strict=True):
        data[name] = np.where(np.isfinite(a), a, None).ravel().tolist()
    target.with_name("adaptive.json").write_text(
        json.dumps(data, allow_nan=False, separators=(",", ":")), encoding="utf8"
    )


adaptive_sample()
