"""Exploratory signed prediction compared with full nonlinear re-registration."""

import csv
import sys
from pathlib import Path

import numpy as np
from sector_stress import run
from sector_transfer import recordings, study


def main(data, root, definitions):
    with (root / "response.csv").open("w", newline="") as out:
        w = csv.writer(out)
        w.writerow(
            [
                "dataset",
                "control",
                "paired",
                "unpaired",
                "response_median",
                "control_median",
                "larger",
                "tied",
                "smaller",
            ]
        )

        def report(name, values, bad):
            a = np.array(values)
            if not len(a):
                print(name, "no pairs", bad, flush=True)
                return
            ours = a[:, -1]
            for label, b in zip(
                ("loss", "geometry", "count", "uniform", "radial"),
                a[:, :-1].T,
                strict=True,
            ):
                row = [
                    name,
                    label,
                    len(a),
                    bad,
                    np.median(ours),
                    np.median(b),
                    int(sum(ours > b)),
                    int(sum(ours == b)),
                    int(sum(ours < b)),
                ]
                w.writerow(row)
                print(*row, flush=True)
            out.flush()

        for name in ("line", "L-shape", "circle"):
            with np.load(root / f"{name}.npz") as d:
                vals = {}
                for i, key, _, _, minus, plus in run(
                    data / f"{name}.bag", dict(d), signed=True
                ):
                    vals.setdefault(i, {})[key] = np.maximum(minus, plus)
                z = np.array(
                    [
                        [
                            v[k]
                            for k in (
                                "loss",
                                "geometry",
                                "count",
                                "uniform",
                                "radial",
                                "response",
                            )
                        ]
                        for v in vals.values()
                    ]
                )
                ok = np.all(np.isfinite(z), axis=1)
                report(name, z[ok], int((~ok).sum()))
        for name, stream, inc in recordings(data, definitions):
            *vals, counts = study(stream, inc, signed=True)
            report(name, vals, counts["unpaired"])


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
