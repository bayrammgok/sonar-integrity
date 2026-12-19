"""Gyro-conditioned planar scan registration. Units: metres and radians."""

import numpy as np
from scipy.spatial import cKDTree


def rotation(a):
    return np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])


def integrate(times, rates, start, end, max_gap=0.35):
    """Integrate interpolated samples only when the interval is bracketed."""
    if not start < end or len(times) < 2:
        return None
    if np.any(np.diff(times) <= 0) or not np.isfinite(times).all():
        raise ValueError("Expected increasing finite gyro times")
    if start < times[0] or end > times[-1]:
        return None
    active = (times[:-1] < end) & (times[1:] > start)
    if np.any(np.diff(times)[active] > max_gap):
        return None
    t = np.r_[start, times[(times > start) & (times < end)], end]
    z = np.interp(t, times, rates)
    if not np.isfinite(z).all():
        return None
    return float(np.diff(t) @ ((z[1:] + z[:-1]) / 2))


def project(target, source, quality_a, quality_b, yaw, prior, mode="joint"):
    """Return translation, smallest normal information eigenvalue and match count."""
    if mode not in (
        "joint",
        "uniform",
        "point",
        "cold",
        "isotropic",
        "scale",
        "normalized",
    ):
        raise ValueError("Unknown mode")
    if min(len(target), len(source)) < 12:
        return prior.copy(), 0.0, 0
    tree = cKDTree(target)
    _, neighbours = tree.query(target, k=9)
    local = target[neighbours]
    local -= local.mean(1, keepdims=True)
    vals, vec = np.linalg.eigh(local.transpose(0, 2, 1) @ local)
    normals = vec[:, :, 0]
    linearity = (vals[:, 1] - vals[:, 0]) / (vals[:, 1] + 1e-12)
    moved = source @ rotation(yaw).T
    v = prior.copy()
    for _ in range(10):
        dist, i = tree.query(moved + v)
        mask = dist < 0.18
        if mask.sum() < 12:
            return prior.copy(), 0.0, 0
        ii = i[mask]
        n = normals[ii]
        b = target[ii] - moved[mask]
        err = np.sum(n * (b - v), axis=1)
        weights = linearity[ii] ** 2 / (1 + (err / 0.025) ** 2)
        if mode not in ("uniform", "point"):
            weights = reweight(weights, np.sqrt(quality_a[ii] * quality_b[mask]), mode)
        h = (n.T * weights) @ n / len(source)
        g = (n.T * weights) @ np.sum(n * b, axis=1) / len(source)
        low = np.linalg.eigvalsh(h)[0]
        if mode == "point":
            new = b.mean(0)
        elif mode == "isotropic":
            new = (weights @ b / len(source) + 0.015 * prior) / (
                weights.sum() / len(source) + 0.015
            )
        else:
            new = np.linalg.solve(h + 0.015 * np.eye(2), g + 0.015 * prior)
        if np.linalg.norm(new - v) < 1e-6:
            v = new
            break
        v = new
    return v, low, len(b)


def reweight(weights, quality, mode):
    """Separate the effect of total information from its redistribution."""
    weighted = weights * quality
    if mode == "scale":
        return weights * (weighted.sum() / weights.sum()) if weights.sum() else weights
    if mode == "normalized":
        return (
            weighted * (weights.sum() / weighted.sum()) if weighted.sum() else weights
        )
    return weighted
