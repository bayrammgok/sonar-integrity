"""Worker bridge. Only packaged Python runs; input files are data."""

import base64
import json
import zipfile
from pathlib import Path

import numpy as np


def adapt(spacing, nr, nc):
    from kernels.terrain import from_origin, local

    cloud = np.fromfile("points.bin", dtype="<f8").reshape(-1, 4)
    x, y, z, groups = cloud.T
    aff = from_origin(x.min(), y.max(), spacing, spacing)
    result = local(x, y, z, groups, (nr, nc), aff)
    mask = np.zeros((nr, nc), bool)
    mask[((aff.f - y) / spacing).astype(int), ((x - aff.c) / spacing).astype(int)] = (
        True
    )
    result[:, ~mask] = np.nan
    if not np.isfinite(result[0]).any():
        raise ValueError("No independent ping support. Try a wider grid or Cell mean.")
    return json.dumps(
        [np.where(np.isfinite(a), a, None).ravel().tolist() for a in result],
        allow_nan=False,
    )


def analyze(kind, order, threshold, compare, fingerprint):
    from kernels import arrays, inspection, records, repair

    if kind == "demo":
        stream = records.demo()
    elif kind == "parquet":
        stream = records.sovis(Path("input.parquet"), None)
    else:
        if kind == "npz":
            with zipfile.ZipFile("input.npz") as archive:
                if sum(f.file_size for f in archive.infolist()) > 256 * 1024**2:
                    raise ValueError("Split this archive below 256 MiB unpacked.")
        stream = arrays.recording("input." + kind, order)

    previews = []

    def bounded():
        beams = 0
        for i, ping in enumerate(stream):
            beams += ping.image.shape[1]
            if i >= 20000 or beams > 3000000 or ping.image.size > 4000000:
                raise ValueError(
                    "Split the recording into shorter lines or smaller frames."
                )
            if i < 2000:
                image = ping.image
                step = max(1, (image.shape[0] + 127) // 128)
                stride = max(1, (image.shape[1] + 127) // 128)
                view = image[::step, ::stride]
                previews.append(
                    [*view.shape, base64.b64encode(view.tobytes()).decode()]
                )
            yield ping

    report = inspection.inspect(bounded(), threshold, compare)
    report["previews"] = previews
    rows = report["rows"]
    report["segments"] = repair.partition(rows)
    report["source"] = kind
    report["order"] = order if kind not in ("demo", "parquet") else "native"
    report["input_sha256"] = fingerprint
    # Preserve nanosecond timestamps and 64-bit identifiers through JavaScript.
    for row in rows:
        for key in ("time_ns", "receipt_ns", "ping"):
            if row[key] is not None:
                row[key] = str(row[key])
    return json.dumps(report, allow_nan=False)
