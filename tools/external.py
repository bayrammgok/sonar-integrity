"""External angular displacement checks. No external XY reference assumed."""

import csv
import io
import sys
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from PIL import Image

from sonar_integrity.core import scores
from sonar_integrity.registration import register


def frames(data, name):
    if name == "Haugan":
        bearings = np.loadtxt(data / "bearings.csv", delimiter=",", skiprows=1)
        cols = [
            "sonar",
            "sonar_mode",
            "sonar_range_resolution_m",
            "heading_deg",
            "sonar_ping_id",
        ]
        for row in pq.read_table(data / "sovis.parquet", columns=cols).to_pylist():
            image = np.array(Image.open(io.BytesIO(row["sonar"]["bytes"])))
            yield (
                image,
                bearings[:, row["sonar_mode"]],
                row["sonar_range_resolution_m"],
                0,
                row["heading_deg"],
            )
    else:
        folder = next((data / "aris100").rglob("aris_frame_meta.csv")).parent
        with (folder / "aris_frame_meta.csv").open() as f:
            for row in csv.DictReader(f):
                i = int(row["FrameIndex"])
                if i < 622 or i >= 682:
                    continue
                image = np.array(Image.open(folder / "aris_raw" / f"{i:04d}.pgm"))
                c = float(row["SoundSpeed"]) * 0.5e-6
                yield (
                    image,
                    np.linspace(-14, 14, 128),
                    c * float(row["SamplePeriod"]),
                    c * float(row["SampleStartDelay"]),
                    float(row["PanAbsPosition"]),
                )


def extract(frame, threshold):
    image, bearing, res, offset, _ = frame
    j, m, *_ = scores(image, res, threshold)
    hit = j >= 0
    a = np.deg2rad(bearing[hit])
    return (offset + res * j[hit, None]) * np.column_stack([np.cos(a), np.sin(a)]), m[
        hit
    ].astype(float)


def main(data, out):
    with out.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "site",
                "threshold",
                "stride",
                "sampling",
                "mode",
                "pairs",
                "valid",
                "rmse_deg",
                "stationary_deg",
            ]
        )
        for name in ("ARIS", "Haugan"):
            raw = list(frames(data, name))
            assert len(raw) == (60 if name == "ARIS" else 496)
            ref = np.rad2deg(np.unwrap(np.deg2rad([r[-1] for r in raw])))
            for threshold in sorted({40, int(np.percentile(raw[0][0], 95))}):
                scans, q = zip(*(extract(r, threshold) for r in raw))
                for mode in ("search", "search_weighted"):

                    def angle(i, j, scans=scans, q=q, mode=mode):
                        try:
                            return np.rad2deg(
                                register(scans[i], scans[j], q[i], q[j], mode)[2]
                            )
                        except ValueError as exc:
                            if str(exc) not in (
                                "Insufficient points",
                                "Insufficient overlap",
                                "Unobservable scan",
                            ):
                                raise
                            return np.nan

                    dense = np.array([angle(i, i + 1) for i in range(len(raw) - 1)])
                    for k in (5, 10):
                        truth = np.abs(ref[k:] - ref[:-k])
                        direct = np.array(
                            [angle(i, i + k) for i in range(len(raw) - k)]
                        )
                        full = np.convolve(dense, np.ones(k), mode="valid")
                        for label, est in (("skip", direct), ("compose", full)):
                            valid = np.isfinite(est)

                            def rms(x):
                                return np.sqrt(np.mean(x * x)) if len(x) else ""

                            w.writerow(
                                [
                                    name,
                                    threshold,
                                    k,
                                    label,
                                    mode,
                                    len(valid),
                                    valid.sum(),
                                    rms(abs(est[valid]) - truth[valid]),
                                    rms(truth[valid]),
                                ]
                            )
                            f.flush()


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
