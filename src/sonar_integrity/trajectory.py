"""Compose relative sonar motion without skipping intermediate scans."""

import numpy as np

from .motion import rotation


def compose(edges):
    """Chain consecutive source-to-previous transforms (x m, y m, yaw rad).

    Pass single-step transforms in time order. Split at missing measurements.
    Yaw stays unwrapped. Do not pass an empty interval as a stationary step.
    """
    a = np.asarray(edges, dtype=float)
    if a.ndim != 2 or a.shape[1] != 3 or len(a) == 0 or not np.isfinite(a).all():
        raise ValueError("Expected nonempty finite (N, 3) edges")
    yaw = np.r_[0.0, np.cumsum(a[:, 2])]
    return np.r_[
        np.sum([rotation(h) @ e[:2] for h, e in zip(yaw[:-1], a, strict=True)], axis=0),
        yaw[-1],
    ]
