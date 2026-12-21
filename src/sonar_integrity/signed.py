"""Directional attenuation for sonar-only Pose2 constraints.

This is a relative sensitivity policy, not a sensor noise calibration.
"""

import numpy as np

from .core import scores
from .sector import coherent_response, relative_information


def exposure(delta, resolution):
    """Bounded rank-one attenuation in local x/y and 1 m lever-arm yaw."""
    v = np.asarray(delta, dtype=float)
    if v.shape != (3,) or not np.isfinite(v).all():
        raise ValueError("Expected finite local x, y, yaw")
    if not np.isfinite(resolution) or resolution <= 0:
        raise ValueError("Invalid range resolution")
    scale = max(abs(v).max(), resolution)
    v = v / scale
    return np.outer(v, v) / (v @ v + (resolution / scale) ** 2)


def information(delta, resolution):
    """Relative information suitable for a unit-isotropic Pose2 baseline."""
    return relative_information(exposure(delta, resolution), 3)


def fan(image, origin, resolution, rays, threshold=40):
    """Separate nominal picks and the two coherent stress interventions."""
    if image.dtype != np.uint8 or image.ndim != 2 or rays.shape != (image.shape[1], 2):
        raise ValueError("Expected uint8 range by beam and one planar ray per beam")
    if not np.isfinite(origin) or origin < 0:
        raise ValueError("Invalid origin")

    def detect(offset):
        x = (
            image
            if not offset
            else np.clip(image.astype(np.int16) + offset, 0, 255).astype(np.uint8)
        )
        return scores(x, resolution, threshold)[0]

    bins = np.stack([detect(offset) for offset in (0, -8, 8)])
    hits = bins[0] >= 0
    return rays[hits] * (origin + bins[0, hits, None] * resolution), bins


def signed_constraint(target, pose, bins, rays, origin, resolution):
    """Return a loss operator and the witness before adding a long edge."""
    witness = coherent_response(
        target, pose, bins, rays, origin, resolution, len(rays) // 16, 8
    )
    return exposure(witness.local_delta, resolution), witness


def cycle_loss(single, poses, operators, resolution):
    """Require a closure discrepancy in the sensitive direction before attenuation.

    Independent of the scoring reference. Local short edges share sonar frames
    with the long edge, so this is a consistency check, not an independent fix.
    """
    from .motion import rotation

    n = len(poses)
    stride = len(single) + 1 - n
    if (
        stride < 2
        or np.shape(poses) != (n, 3)
        or np.shape(single) != (len(single), 3)
        or np.shape(operators) != (n, 3, 3)
        or not np.isfinite(resolution)
        or resolution <= 0
        or not all(np.isfinite(v).all() for v in (single, poses, operators))
    ):
        raise ValueError("Invalid cycle inputs")
    out = np.zeros((n, 3, 3))
    for i, (p, d) in enumerate(zip(poses, operators, strict=True)):
        local = np.zeros(3)
        for step in single[i : i + stride]:
            local[:2] += rotation(local[2]) @ step[:2]
            local[2] += step[2]
        diff = local - p
        diff[:2] = rotation(-p[2]) @ diff[:2]
        diff[2] = np.arctan2(np.sin(diff[2]), np.cos(diff[2]))
        projected = d @ diff
        out[i] = exposure(projected, resolution * np.sqrt(stride + 1))
    return out
