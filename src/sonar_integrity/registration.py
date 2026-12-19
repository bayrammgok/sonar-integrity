"""Planar sonar registration without inertial data or a motion prior."""

import numpy as np
from scipy.spatial import cKDTree

from .motion import rotation


def confidence(a, b, incidence, mode):
    """a and b are integer break budgets. Incidence is squared radial projection."""
    if mode == "geometry":
        return np.ones_like(incidence)
    if mode == "legacy":
        return np.sqrt((0.2 + 0.8 * a / (10.0 + a)) * (0.2 + 0.8 * b / (10.0 + b)))
    if mode not in ("projected", "shuffled", "flat"):
        raise ValueError("Unknown weighting")
    # Fraction of disturbance budgets 1..16 at which a violation becomes possible.
    exposure = (np.maximum(17.0 - a, 0) + np.maximum(17.0 - b, 0)) / 32
    return 1 / (1 + 4 * exposure * (1 if mode == "flat" else incidence))


def register(target, source, qa, qb, mode="projected"):
    """Estimate source-to-target x, y, yaw. No tracker or IMU inputs."""
    if min(len(source), len(target)) < 12:
        raise ValueError("Insufficient points")
    if len(qa) != len(target) or len(qb) != len(source):
        raise ValueError("Score size")
    if mode == "dual":
        plain = register(target, source, qa, qb, "search")
        weighted = register(target, source, qa, qb, "search_weighted")
        if np.linalg.norm(weighted - plain) < 1e-3:
            return plain
        return min((plain, weighted), key=lambda p: disagreement(target, source, p))
    tree = cKDTree(target)
    _, idx = tree.query(target, k=9)
    window = target[idx]
    window -= window.mean(axis=1, keepdims=True)
    eigen, basis = np.linalg.eigh(window.transpose(0, 2, 1) @ window)
    normals = basis[:, :, 0]
    linearity = (eigen[:, 1] - eigen[:, 0]) / (eigen[:, 1] + 1e-12)
    rays = target / np.maximum(np.linalg.norm(target, axis=1, keepdims=True), 1e-12)
    incoming = source / np.maximum(np.linalg.norm(source, axis=1, keepdims=True), 1e-12)
    pose = np.zeros(3)
    if mode.startswith("search"):
        pose[2] = heading(target, source, qa, qb, mode != "search")
        mode = "geometry"
    for _ in range(15):
        r = rotation(pose[2])
        turned = source @ r.T
        dist, i = tree.query(turned + pose[:2])
        keep = dist < 0.18
        if keep.sum() < 12:
            raise ValueError("Insufficient overlap")
        j = i[keep]
        n = normals[j]
        p = turned[keep]
        residual = np.sum(n * (target[j] - p - pose[:2]), axis=1)
        jac = np.column_stack([n, p[:, 0] * n[:, 1] - p[:, 1] * n[:, 0]])
        w = linearity[j] ** 2 / (1 + (residual / 0.025) ** 2)
        incidence = (
            np.sum(n * rays[j], axis=1) ** 2
            + np.sum(n * (incoming[keep] @ r.T), axis=1) ** 2
        ) / 2
        w *= confidence(qa[j], qb[keep], incidence, mode)
        if not w.sum() > 0:
            raise ValueError("Unobservable scan")
        w /= w.sum()
        # Minimum norm update in supported modes only.
        h = (jac.T * w) @ jac
        update = np.linalg.pinv(h, rcond=1e-5, hermitian=True) @ (
            jac.T @ (w * residual)
        )
        pose += update
        if np.linalg.norm(update) < 1e-6:
            break
    return pose


def heading(target, source, qa, qb, weighted):
    """Rank rotations on a common angular grid with a bounded range mismatch."""
    grid = np.arange(-0.52, 0.521, 0.004)

    def signature(points, c):
        a = np.arctan2(points[:, 1], points[:, 0])
        order = np.argsort(a)
        angle = a[order]
        nearest = np.searchsorted(angle, grid).clip(1, len(a) - 1)
        nearest -= grid - angle[nearest - 1] < angle[nearest] - grid
        ids = order[nearest]
        return np.linalg.norm(points[ids], axis=1), np.where(
            abs(a[ids] - grid) < 0.006, c[ids], 0
        )

    x, u = signature(target, qa)
    y, v = signature(source, qb)

    def windows(z):
        return np.lib.stride_tricks.sliding_window_view(np.pad(z, 80), len(grid))

    r = windows(x) - y
    q = windows(u)
    w = ((q > 0) & (v > 0)).astype(float)
    if weighted:
        w *= np.sqrt((q / (10 + q)) * (v / (10 + v)))
    # Unmatched bearings receive no votes. Fixed denominator penalizes tiny overlap.
    votes = (w / (1 + (r / 0.08) ** 2)).sum(1)
    return (int(np.argmax(votes)) - 80) * 0.004 if votes.max() > 0 else 0.0


def disagreement(target, source, pose):
    """Symmetric bounded nearest-surface loss on all returns."""
    moved = source @ rotation(pose[2]).T + pose[:2]

    def loss(a, b):
        d = cKDTree(a).query(b)[0]
        return np.mean(1 - 1 / (1 + (d / 0.05) ** 2))

    return (loss(target, moved) + loss(moved, target)) / 2
