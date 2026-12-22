"""Evaluate cached factors. The optimizers have no access to the reference."""

import csv
import sys
from pathlib import Path

import numpy as np
from scipy.spatial.distance import pdist
from sector_graph import solve

from sonar_integrity.motion import rotation
from sonar_integrity.signed import combined_loss, cycle_loss


def policies(signed, single, pose, resolution, extended=False):
    def gated(m):
        return cycle_loss(single, pose, m, resolution)

    shuffled = np.random.default_rng(2026).permutation(signed)
    isotropic = np.trace(signed, axis1=1, axis2=2)[:, None, None] * np.eye(3) / 3
    result = {
        "equal": np.zeros_like(signed),
        "isotropic": isotropic,
        "shuffled": shuffled,
        "signed": signed,
        "cycle": gated(np.broadcast_to(np.eye(3), signed.shape)),
        "cycle_shuffled": gated(shuffled),
        "cycle_signed": gated(signed),
    }

    if extended:
        result["combined"] = combined_loss(result["cycle"], signed)
        result["combined_shuffled"] = combined_loss(result["cycle"], shuffled)
    return result


def errors(xy, truth):
    if (
        xy.shape != (len(truth), 2)
        or not np.isfinite(xy).all()
        or not np.isfinite(truth).all()
    ):
        raise ValueError("Invalid path")
    ref = (truth[:, :2] - truth[0, :2]) @ rotation(truth[0, 2])
    return np.sqrt(np.mean((pdist(xy) - pdist(ref)) ** 2)), np.sqrt(
        np.mean(((xy - ref) ** 2).sum(1))
    )


def main(root, extended=False):
    paths = sorted(root.glob("*.npz"))
    if not paths:
        raise ValueError("No experiments")
    with (root / "navigation.csv").open("w", newline="") as out:
        writer = csv.writer(out)
        writer.writerow(
            [
                "clip",
                "policy",
                "poses",
                "long_candidates",
                "usable",
                "duration_s",
                "distance_rmse_m",
                "initial_frame_rmse_m",
            ]
        )
        for path in paths:
            with np.load(path) as data:
                d = dict(data)
            for label, matrices in policies(
                d["signed"], d["single"], d["pose"], float(d["resolution"]), extended
            ).items():
                xy = solve(d["single"], d["pose"], d["rank"], matrices)
                row = [
                    path.stem,
                    label,
                    len(xy),
                    len(matrices),
                    int(sum(d["rank"] == 3)),
                    (d["ns"][-1] - d["ns"][0]) * 1e-9,
                    *errors(xy, d["truth"]),
                ]
                writer.writerow(row)
                print(path.stem, label, *np.round(row[-2:], 6), flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:] == ["--extended"])
