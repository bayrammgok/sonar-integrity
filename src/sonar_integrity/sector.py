"""Directional support at risk in a fixed sonar registration linearization.

Coordinates are local x/y in metres and yaw in radians. A scan is an ordered,
non-wrapping fan. Missing beams retain their original channel positions.
"""

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from .motion import rotation


@dataclass(frozen=True)
class SectorLoss:
    start: int
    stop: int
    fraction: float
    direction: np.ndarray
    whitened_loss: np.ndarray
    rank: int
    conditioning: float


def sector_loss(rows, fragile, width):
    """Maximize deleted / total squared response on the supported subspace.

    Each row is a preweighted scalar residual Jacobian. direction is a unit
    perturbation in the input coordinates. Rank is reported independently:
    a small deletion loss does not rule out an existing null direction.
    """
    a = np.asarray(rows, dtype=float)
    mask = np.asarray(fragile)
    if a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(a).all():
        raise ValueError("Expected finite (beams, 3) rows")
    if mask.shape != (len(a),) or mask.dtype != bool:
        raise ValueError("Expected one boolean per beam")
    if (
        isinstance(width, bool)
        or not isinstance(width, (int, np.integer))
        or not 1 <= width <= len(a)
    ):
        raise ValueError("Invalid sector width")
    # Normalize before computing the spectrum to avoid dependence on gain.
    scale = np.max(np.abs(a))
    if not scale:
        raise ValueError("No supported motion")
    a = a / scale
    eigen, axes = np.linalg.eigh(a.T @ a)
    keep = eigen > eigen[-1] * 1e-5
    basis = axes[:, keep]
    inv = (basis / np.sqrt(eigen[keep])) @ basis.T
    z = (a * mask[:, None]) @ inv
    prefix = np.zeros((len(a) + 1, 3, 3))
    np.cumsum(z[:, :, None] * z[:, None, :], axis=0, out=prefix[1:])
    deleted = prefix[width:] - prefix[:-width]
    peak = np.linalg.eigvalsh(deleted)[:, -1]
    k = int(peak.argmax())
    d = deleted[k]
    # Restrict the witness to the support even if the mask is empty.
    _, v = np.linalg.eigh(basis.T @ d @ basis)
    witness = inv @ (basis @ v[:, -1])
    return SectorLoss(
        k,
        k + int(width),
        float(np.clip(peak[k], 0, 1)),
        witness / np.linalg.norm(witness),
        d,
        int(keep.sum()),
        float(max(0, eigen[0]) / eigen[-1]),
    )


def critical_budget(rows, costs, width, fraction):
    """Smallest per-pixel edit budget exposing a fraction of directional support.

    costs contains first-return break costs (zero for absent beams). Within
    the sector each pixel can change independently. A broken pick loses its
    row, with all other rows frozen. Return None if no sector reaches the
    target. A witness is (budget, SectorLoss). This is not a pose error bound.
    """
    a = np.asarray(rows, dtype=float)
    costs = np.asarray(costs)
    if (
        costs.ndim != 1
        or costs.dtype.kind not in "iu"
        or a.shape != (len(costs), 3)
        or np.any(costs < 0)
        or np.any(costs > 255)
        or np.any(a[costs == 0])
    ):
        raise ValueError("Invalid costs or nonzero rows for absent beams")
    if not 0 < fraction <= 1:
        raise ValueError("Expected a fraction in (0, 1]")
    # The deletion matrices grow in PSD order with the budget. Search only
    # observed costs and include numerical equality at the boundary.
    levels = np.unique(costs[costs > 0])
    if not len(levels):
        raise ValueError("No supported motion")
    lo, hi = 0, len(levels)
    best = None
    while lo < hi:
        mid = (lo + hi) // 2
        result = sector_loss(a, (costs > 0) & (costs <= levels[mid]), width)
        if result.fraction >= fraction * (1 - 1e-12):
            hi = mid
            best = int(levels[mid]), result
        else:
            lo = mid + 1
    return best


def support_rows(target, source, pose, channels, beams):
    """Re-linearize the geometry matcher in the second Pose2's local frame.

    Use a 1 m yaw lever. Rows are indexed by original source beam number.
    No bearing compaction, new associations or normal updates during deletion.
    """
    return _system(target, source, pose, channels, beams)[0]


def _system(target, source, pose, channels, beams, *, partial=False):
    target, source, pose = [np.asarray(v, dtype=float) for v in (target, source, pose)]
    ids = np.asarray(channels)
    if not isinstance(beams, (int, np.integer)) or not 1 <= beams <= 65536:
        raise ValueError("Invalid beam count")
    if pose.shape != (3,) or not np.isfinite(pose).all():
        raise ValueError("Invalid relative pose")
    for minimum, p in ((12, target), (0 if partial else 12, source)):
        if (
            p.ndim != 2
            or p.shape[1] != 2
            or len(p) < minimum
            or not np.isfinite(p).all()
        ):
            raise ValueError("Expected at least 12 finite planar points")
    if (
        ids.shape != (len(source),)
        or ids.dtype.kind not in "iu"
        or np.any(ids < 0)
        or np.any(ids >= beams)
        or len(np.unique(ids)) != len(ids)
    ):
        raise ValueError("Invalid source channels")
    tree = cKDTree(target)
    rot = rotation(pose[2])
    moved = source @ rot.T + pose[:2]
    dist, idx = tree.query(moved)
    good = dist < 0.18
    if not partial and good.sum() < 12:
        raise ValueError("Insufficient overlap")
    key = idx[good]
    neighbors = target[tree.query(target[key], k=9)[1]]
    neighbors -= neighbors.mean(axis=1, keepdims=True)
    values, vectors = np.linalg.eigh(neighbors.transpose(0, 2, 1) @ neighbors)
    n = vectors[:, :, 0]
    quality = (values[:, 1] - values[:, 0]) / (values[:, 1] + 1e-12)
    residual = ((target[key] - moved[good]) * n).sum(axis=1)
    local = n @ rot
    points = source[good]
    j = np.column_stack(
        (local, points[:, 0] * local[:, 1] - points[:, 1] * local[:, 0])
    )
    rows = np.zeros((beams, 3))
    weight = quality / np.hypot(1, residual / 0.025)
    rows[ids[good]] = j * weight[:, None]
    rhs = np.zeros(beams)
    rhs[ids[good]] = residual * weight
    matched = np.zeros(beams, dtype=int)
    matched[ids[good]] = 1
    return rows, rhs, matched


def relative_information(whitened_loss, rank, floor=0.1):
    """Experimental dimensionless weight for a unit-isotropic Pose2 factor."""
    if rank != 3:
        raise ValueError("Rank-deficient edge requires other information")
    if not 1e-8 <= floor <= 1:
        raise ValueError("Invalid weight floor")
    d = np.asarray(whitened_loss, dtype=float)
    if (
        d.shape != (3, 3)
        or not np.isfinite(d).all()
        or not np.allclose(d, d.T, atol=1e-10, rtol=0)
    ):
        raise ValueError("Expected a finite symmetric 3x3 matrix")
    values, axes = np.linalg.eigh(d)
    if values[0] < -1e-9 or values[-1] > 1 + 1e-9:
        raise ValueError("Loss must lie between zero and identity")
    return (axes * (1 - (1 - floor) * values.clip(0, 1))) @ axes.T


@dataclass(frozen=True)
class SectorResponse:
    start: int
    stop: int
    offset: int
    local_delta: np.ndarray
    unsupported: int


def _moments(system):
    a, b, matched = system
    return np.column_stack(
        ((a[:, :, None] * a[:, None, :]).reshape(len(a), 9), a * b[:, None], matched)
    )


def _updates(totals):
    # All systems use identical metre and radian coordinates.
    h = totals[:, :9].reshape(-1, 3, 3)
    eig = np.linalg.eigvalsh(h)
    ok = (totals[:, 12] >= 12) & (eig[:, 0] > eig[:, 2] * 1e-5)
    delta = np.full((len(h), 3), np.nan)
    delta[ok] = np.linalg.solve(h[ok], totals[ok, 9:12, None])[:, :, 0]
    return delta, ok


def _window_deltas(base, alternative, width):
    """Enumerate exact single-step differences, including changed associations."""
    total = base.sum(axis=0, keepdims=True)
    ref, ok = _updates(total)
    if not ok[0]:
        raise ValueError("Unsupported nominal system")
    prefix = np.vstack((np.zeros((1, 13)), np.cumsum(alternative - base, axis=0)))
    updates, ok = _updates(total + (prefix[width:] - prefix[:-width]))
    return updates - ref, ok


def coherent_response(target, pose, bins, rays, origin, resolution, width, budget):
    """Largest change in one local ICP step under two signed image offsets.

    bins contains nominal, darker and brighter first returns in this order.
    A bin of -1 is absent. Each channel is redetected independently. Reject
    unsupported windows explicitly, even if they would make large jumps.
    """
    bins, rays = np.asarray(bins), np.asarray(rays, dtype=float)
    if (
        bins.ndim != 2
        or bins.shape[0] != 3
        or bins.dtype.kind != "i"
        or (bins < -1).any()
        or rays.shape != (bins.shape[1], 2)
        or not np.allclose(np.linalg.norm(rays, axis=1), 1, rtol=1e-8, atol=1e-9)
        or not np.isfinite([origin, resolution]).all()
        or resolution <= 0
        or origin < 0
    ):
        raise ValueError("Invalid signed returns or beam geometry")
    beams = bins.shape[1]
    if (
        type(width) is not int
        or not 1 <= width <= beams
        or type(budget) is not int
        or not 1 <= budget <= 255
    ):
        raise ValueError("Invalid width or positive intensity budget")

    def system(b):
        ids = np.flatnonzero(b >= 0)
        points = rays[ids] * (origin + resolution * b[ids, None])
        return _moments(_system(target, points, pose, ids, beams, partial=True))

    base = system(bins[0])
    candidates = []
    unsupported = 0
    for offset, b in zip((-budget, budget), bins[1:], strict=True):
        delta, valid = _window_deltas(base, system(b), width)
        unsupported += int((~valid).sum())
        if valid.any():
            norm = np.linalg.norm(delta, axis=1)
            k = int(np.argmax(np.where(valid, norm, -np.inf)))
            candidates.append((norm[k], k, offset, delta[k]))
    if not candidates:
        raise ValueError("All signed windows unsupported")
    _, k, offset, v = max(candidates, key=lambda x: x[0])
    return SectorResponse(k, k + width, offset, v, unsupported)
