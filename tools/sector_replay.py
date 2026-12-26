"""Prepare tracked development replays. Store per-edge data outside Git."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from navigation import clouds, reference

from sonar_integrity.motion import rotation
from sonar_integrity.registration import disagreement, register
from sonar_integrity.sector import sector_loss, support_rows

TRACKS = ("line", "L-shape", "circle")
STRIDE = 5


def compare(target, source, prev, costs, rng, width=32, budget=8):
    channels = np.flatnonzero(costs > 0)
    actual = costs[channels]
    equal = np.ones(len(target))
    pose = register(target, source, prev, actual, "search")
    a = support_rows(target, source, pose, channels, len(costs))
    mask = (costs > 0) & (costs <= budget)
    shuffled = mask.copy()
    shuffled[channels] = rng.permutation(mask[channels])
    loss, placebo, geom = [
        sector_loss(a, m, width) for m in (mask, shuffled, costs > 0)
    ]
    chosen = (channels >= loss.start) & (channels < loss.stop) & mask[channels]
    random = np.zeros(len(source), bool)
    random[
        rng.choice(np.flatnonzero(mask[channels]), size=chosen.sum(), replace=False)
    ] = True

    def change(drop):
        try:
            p = register(target, source[~drop], equal, actual[~drop], "search")
        except ValueError:
            return np.nan
        return np.linalg.norm(p - pose)

    return {
        "pose": pose,
        "rank": loss.rank,
        "loss": loss.fraction,
        "fragile": mask[channels].mean(),
        "geometry": geom.fraction,
        "shuffled": placebo.fraction,
        "conditioning": loss.conditioning,
        "residual": disagreement(target, source, pose),
        "travel": np.linalg.norm(pose),
        "selected": change(chosen),
        "random": change(random),
        "dropped": chosen.sum(),
        "start": loss.start,
        "direction": loss.direction,
        "matrix": loss.whitened_loss,
        "placebo_matrix": placebo.whitened_loss,
        "geom_matrix": geom.whitened_loss,
    }


def replay(label, data, study, out):
    path = study / "near-40" / label
    settings = json.loads((path / "summary.json").read_text())
    if (settings["threshold"], settings["tolerance_m"], settings["first_row"]) != (
        40,
        0.25,
        "near",
    ):
        raise ValueError("Unexpected detector settings")
    with np.load(path / "beams.npz") as d:
        ticks = d["header_ns"]
        ref, ok = reference(data / (label + ".bag"), ticks)
        valid = np.flatnonzero(ok)
        block = max(np.split(valid, np.flatnonzero(np.diff(valid) > 1) + 1), key=len)
        if (
            len(block) <= 2 * STRIDE
            or np.any(np.diff(d["ping_id"][block].astype(np.int64)) != 1)
            or np.any(np.diff(ticks[block].astype(np.int64)) <= 0)
        ):
            raise ValueError("Insufficient contiguous data")
        c = d["break_cost"][block]
        if not np.array_equal(c > 0, d["center_bin"][block] >= 0):
            raise ValueError("Lost channel correspondence")
        scans = [p * [1, -1] for p in clouds(d, settings["resolution_m"], "all")][
            block[0] : block[-1] + 1
        ]
    rng = np.random.default_rng(17)
    edges = [
        compare(scans[i], scans[i + STRIDE], c[i][c[i] > 0], c[i + STRIDE], rng)
        for i in range(len(block) - STRIDE)
    ]
    arrays = {key: np.asarray([e[key] for e in edges]) for key in edges[0]}
    single = [
        register(x, y, np.ones(len(x)), np.ones(len(y)), "search")
        for x, y in itertools.pairwise(scans)
    ]
    truth = ref[block]
    delta = truth[STRIDE:] - truth[:-STRIDE]
    xy = np.array(
        [rotation(-p[2]) @ v[:2] for p, v in zip(truth[:-STRIDE], delta, strict=True)]
    )
    error = arrays["pose"] - np.column_stack((xy, delta[:, 2]))
    error[:, 2] = np.arctan2(np.sin(error[:, 2]), np.cos(error[:, 2]))
    np.savez(
        out / f"{label}.npz",
        **arrays,
        truth=truth,
        error=error,
        single=single,
        ns=ticks[block],
    )
    print(label, len(edges), "edges, deficient", sum(arrays["rank"] < 3), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("data", "study", "out"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=True, parents=True)
    for label in TRACKS:
        replay(label, args.data, args.study, args.out)
