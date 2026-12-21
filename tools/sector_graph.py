"""Optional GTSAM Pose2 experiment, consuming local replay outputs only."""

import csv
import sys
from pathlib import Path

import gtsam as gt
import numpy as np

from sonar_integrity.sector import relative_information


def solve(single, pose, rank, matrices):
    stride = len(single) + 1 - len(pose)
    if stride <= 1 or len(pose) != len(rank) or len(matrices) != len(pose):
        raise ValueError("Invalid factor layout")
    graph = gt.NonlinearFactorGraph()
    initial = gt.Values()
    p = gt.Pose2()
    initial.insert(0, p)
    graph.add(gt.PriorFactorPose2(0, p, gt.noiseModel.Isotropic.Sigma(3, 1e-4)))
    unit = gt.noiseModel.Isotropic.Sigma(3, 1.0)
    for i, edge in enumerate(single):
        measurement = gt.Pose2(*edge)
        p = p.compose(measurement)
        initial.insert(i + 1, p)
        graph.add(gt.BetweenFactorPose2(i, i + 1, measurement, unit))
    for i, edge in enumerate(pose):
        if rank[i] != 3:
            continue
        model = gt.noiseModel.Gaussian.Information(
            relative_information(matrices[i], rank[i])
        )
        graph.add(gt.BetweenFactorPose2(i, i + stride, gt.Pose2(*edge), model))
    out = gt.LevenbergMarquardtOptimizer(graph, initial).optimize()
    if (
        not np.isfinite(graph.error(out))
        or graph.error(out) > graph.error(initial) + 1e-8
    ):
        raise ValueError("Optimization did not reduce the objective")
    return np.array([out.atPose2(i).translation() for i in range(len(single) + 1)])


def main(root):
    with (root / "graph.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["track", "weight", "nodes", "long_edges", "trajectory_rmse_m"])
        for name in ("line", "L-shape", "circle"):
            with np.load(root / f"{name}.npz") as d:
                for key in ("equal", "geom_matrix", "placebo_matrix", "matrix"):
                    matrices = np.zeros_like(d["matrix"]) if key == "equal" else d[key]
                    pred = solve(d["single"], d["pose"], d["rank"], matrices)
                    truth = d["truth"]
                    frame = gt.Pose2(*truth[0])
                    xy = np.array([frame.transformTo(p[:2]) for p in truth])
                    value = np.sqrt(np.mean(np.sum((xy - pred) ** 2, axis=1)))
                    writer.writerow([name, key, len(xy), sum(d["rank"] == 3), value])
                    print(name, key, value, flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
