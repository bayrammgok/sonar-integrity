"""Linux-only optional checks with the actual GTSAM bindings."""

import gtsam as gt
import numpy as np
from sector_graph import solve

from sonar_integrity.sector import relative_information


def main():
    axis = np.array([1.0, -2.0, 2.0]) / 3
    loss = np.outer(axis, axis)
    info = relative_information(loss, 3)
    z = gt.Pose2(0.3, -0.25, 0.84)
    model = gt.noiseModel.Gaussian.Information(info)
    factor = gt.BetweenFactorPose2(0, 1, z, model)
    for delta in [axis, np.array([2.0, 1.0, 0.0]), np.array([0.5, 0.4, -0.2])]:
        v = delta * 1e-4
        state = gt.Values()
        a = gt.Pose2(2.0, 1.0, -0.7)
        state.insert(0, a)
        state.insert(1, a.compose(z.retract(v)))
        np.testing.assert_allclose(
            factor.error(state), 0.5 * (v @ info @ v), rtol=1e-8, atol=1e-18
        )
    single = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    skip = np.array([[3.0, 0.0, 0.0]])
    for rank, matrix, weight in [
        (3, np.zeros((3, 3)), 1.0),
        (3, np.diag([1.0, 0.0, 0.0]), 0.1),
        (2, np.eye(3), 0.0),
    ]:
        xy = solve(single, skip, [rank], [matrix])
        np.testing.assert_allclose(
            xy[:, 0], np.arange(3) * (1 + weight / (1 + 2 * weight)), atol=1e-6
        )
        np.testing.assert_allclose(xy[:, 1], 0, atol=1e-9)
    print(
        "GTSAM local frame, anisotropic energy, analytic redundant chain and rank abstention passed."
    )


if __name__ == "__main__":
    main()
