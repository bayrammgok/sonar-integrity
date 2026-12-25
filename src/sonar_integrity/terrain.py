"""Experimental local terrain estimator and complete-tile comparison."""

from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from ._cube import CubeGrid, CubeParameters


def from_origin(x, y, w, h):
    return SimpleNamespace(a=w, e=-h, c=x, f=y)


def local(x, y, z, groups, shape, aff):
    cell = aff.a
    xy = np.c_[(x - aff.c) / cell, (aff.f - y) / cell]
    tree = cKDTree(xy)
    centers = np.indices(shape)[::-1].reshape(2, -1).T + 0.5
    out = np.full((len(centers), 4), np.nan)
    for k, ids in enumerate(tree.query_ball_point(centers, 3.5)):
        if len(ids) < 12:
            continue
        ids = np.array(ids)
        a, b = (xy[ids] - centers[k]).T
        d = z[ids]
        r2 = a * a + b * b
        mid = np.median(d)
        v = d - mid
        X = np.column_stack([a * 0 + 1, a, b, a * a, a * b, b * b])
        fold = (groups[ids] // 2) % 2
        if min(fold.sum(), len(fold) - fold.sum()) < 4:
            continue
        # Row order: model, training split, observation.
        widths = np.array([1.65, 0.75, 1.25, 0.65])
        basis = np.exp(-0.5 * r2[None, :] / widths[:, None] ** 2)
        masks = np.array([fold == 0, fold == 1, fold >= 0])
        weights = (basis[:, None, :] * masks).reshape(12, -1)
        ridge = np.tile([1e-9, 0.001, 0.001, 0.08, 0.08, 0.08], (12, 1))
        ridge[:6, 3:] = 1e7
        eye = np.eye(6)[None, :, :]

        def fit(w, X=X, eye=eye, ridge=ridge, v=v):
            xt = X.T[None, :, :] * w[:, None, :]
            norm = w.sum(1)
            return np.linalg.solve(
                xt @ X + eye * ridge[:, None, :] * norm[:, None, None],
                (xt @ v)[..., None],
            )[..., 0]

        fit0 = fit(weights)
        pred = fit0 @ X.T
        # Robust scales computed inside each split.
        scales = np.array(
            [
                np.median(abs(v[m] - row[m]))
                for m, row in zip(np.tile(masks, (4, 1)), pred)
            ]
        )
        scales = np.maximum(0.002, 1.4826 * scales)
        robust = np.minimum(1, 1.5 * scales[:, None] / (abs(v - pred) + 1e-10))
        coeff = fit(weights * robust).reshape(4, 3, 6)
        # Mean bilinear interpolation bias of ax^2+by^2 on a unit cell.
        estimate = coeff[:, 2, 0] - coeff[:, 2, [3, 5]].sum(axis=1) / 6
        held = np.where(fold[None, :] == 1, coeff[:, 0] @ X.T, coeff[:, 1] @ X.T)
        err = held - v
        focus = np.exp(-r2 / 1.6)
        sigma = max(0.002, 1.4826 * np.median(abs(err[2] - np.median(err[2]))))
        loss = np.average(np.minimum(err**2, (3 * sigma) ** 2), axis=1, weights=focus)
        disagreement = (coeff[:, 0, 0] - coeff[:, 1, 0]) ** 2
        risk = loss + 0.10 * disagreement + sigma**2 * np.array([0, 0.02, 0.04, 0.07])
        w = 1 / (risk + 0.05 * sigma**2 + 1e-10) ** 3
        w /= w.sum()
        out[k] = [mid + w @ estimate, sigma, w[2:].sum(), np.ptp(estimate)]
    return out.T.reshape(4, *shape)


def blend(z, trend, noise, spread):
    # Bound CUBE influence when local model disagreement is below the
    # blocked residual scale or its adjustment is an isolated excursion.
    s = np.maximum(noise, 0.002)
    weight = (0.35 + 0.5 * spread**2 / (spread**2 + s**2)) / (
        1 + ((trend - z) / (2 * s)) ** 2
    )
    return np.where(np.isfinite(weight), z + weight * (trend - z), z)


def plane(x, y, d, shape, aff):
    # Local linear regression at grid centres, within two cell widths.
    gx, gy = np.meshgrid(
        aff.c + (np.arange(shape[1]) + 0.5) * 4, aff.f - (np.arange(shape[0]) + 0.5) * 4
    )
    pts = np.c_[x, y]
    tree = cKDTree(pts)
    out = np.full((gx.size, 3), np.nan)
    for k, (pt, ids) in enumerate(
        zip(
            np.c_[gx.ravel(), gy.ravel()],
            tree.query_ball_point(np.c_[gx.ravel(), gy.ravel()], 8),
        )
    ):
        if len(ids) < 8:
            continue
        a = np.c_[np.ones(len(ids)), pts[ids] - pt]
        if np.linalg.cond(a) > 30:
            continue
        weight = np.exp(-np.sum(a[:, 1:] ** 2, axis=1) / 32)
        w = weight
        for _ in range(3):
            fit = np.linalg.lstsq(
                a * w[:, None] ** 0.5, d[ids] * np.sqrt(w), rcond=None
            )[0]
            residual = d[ids] - a @ fit
            scale = max(0.05, 1.4826 * np.median(abs(residual - np.median(residual))))
            w = weight / np.maximum(1, abs(residual) / (1.5 * scale))
        out[k] = fit
    grid = out[:, 0].reshape(shape)
    valid = np.isfinite(grid)
    if not valid.any():
        raise ValueError("Insufficient support")
    # Nearest valid local plane evaluated at each sounding; no reference values.
    idx = cKDTree(np.c_[gx[valid], gy[valid]]).query(pts)[1]
    fits = out[valid.ravel()][idx]
    pred = (
        fits[:, 0]
        + fits[:, 1] * (x - gx[valid][idx])
        + fits[:, 2] * (y - gy[valid][idx])
    )
    return grid, pred, np.hypot(out[:, 1], out[:, 2]).reshape(shape)


def cube(x, y, z, hv, vv, shape, aff):
    cp = CubeParameters()
    cp.initialize(
        iho_order="order1a", grid_resolution_x=aff.a, grid_resolution_y=-aff.e
    )
    cg = CubeGrid(aff.c, aff.f, shape[1], shape[0], aff.a, -aff.e, cp, use_queue=True)
    cg.insert_points(z, hv, vv, x, y)
    cg.flush_node_queues()
    return cg.get_grid_values(
        ("depth", "uncertainty", "ratio", "n_hypotheses"), method="local"
    )


def guard(grid, w):
    plane, _, _, local, _ = np.moveaxis(grid, -1, 0)
    delta = (grid * w).sum(-1) - local
    valid = np.isfinite(delta + plane)

    # Local energy ratio in grid cells. Identical masks cancel normalization.
    def energy(x):
        return gaussian_filter(np.where(valid, x, 0.0) ** 2, 1.25)

    base = energy(local - plane)
    risk = energy(delta)
    strength = np.divide(
        base, base + 4 * risk, out=np.zeros_like(base), where=(base + 4 * risk) > 0
    )
    return local + strength * delta


def gate(grid, w, folds):
    # Require a positive correction on both sets of omitted rows.
    alpha = np.ones(grid.shape[:2])
    for ij, p, d in folds:
        i, j = np.rint(ij).astype(int).T

        def smooth(v, i=i, j=j, alpha=alpha):
            a = np.zeros_like(alpha)
            np.add.at(a, (i, j), v)
            return gaussian_filter(a, 2.0)

        # Ridge penalty proportional to local plane loss; no support -> plane.
        gain = -smooth(p * d)
        cost = smooth(d * d + 0.25 * p * p)
        a = np.divide(gain, cost, out=np.zeros_like(cost), where=cost > 0)
        alpha = np.minimum(alpha, np.clip(a, 0, 1))
    if len(folds) < 2:
        alpha[:] = 0
    p = grid[:, :, 0]
    return p + alpha * (guard(grid, w) - p), alpha


def preserve_mean(plane, candidate):
    # Equal-area complete rectangular grid only. No external target mask.
    delta = candidate - plane
    if not np.isfinite(delta).all():
        raise ValueError("Mean preservation requires complete grids")
    weights = np.ones_like(delta)
    weights[[0, -1], :] *= 0.5
    weights[:, [0, -1]] *= 0.5
    return candidate - np.average(delta, weights=weights)


def surfaces(rows, shape, aff):
    x, y, d, p = rows.T
    f = 4 / aff.a
    z, pred, _ = plane(x * f, y * f, d, shape, from_origin(aff.c * f, aff.f * f, 4, 4))

    def surface(v):
        h, _, _, n = cube(
            x, y, v, np.full_like(v, 0.25**2), np.full_like(v, 0.1**2), shape, aff
        )
        return np.where(n > 0, h, np.nan)

    direct = surface(d)
    anchor = np.median(d)
    trend = surface(d - pred + anchor) + z - anchor
    reg, noise, _, spread = local(x, y, d, p, shape, aff)
    reg = np.where(np.isfinite(reg), reg, z)
    return np.stack([z, direct, trend, reg, blend(reg, trend, noise, spread)], axis=-1)


def sample(grid, ij):
    return np.stack(
        [
            map_coordinates(v, ij.T, order=1, cval=np.nan)
            for v in np.moveaxis(grid, -1, 0)
        ],
        axis=1,
    )


def calibrate(ij, e, groups, shape):
    # Equal total weight per ping pair inside each pixel.
    i, j = np.rint(ij).astype(int).T
    _, idx, n = np.unique(
        np.c_[i, j, groups], axis=0, return_inverse=True, return_counts=True
    )

    def smooth(x):
        a = np.zeros(shape)
        np.add.at(a, (i, j), x / n[idx])
        return gaussian_filter(a, 1.25, mode="constant")

    mass = smooth(np.ones(len(e)))
    means = np.stack([smooth(v) for v in e.T], -1) / (mass[..., None] + 5)
    gram = np.stack([smooth(u * v) for u in e.T for v in e.T], -1).reshape(*shape, 5, 5)
    # Regularize the simplex least squares objective against noisy rankings.
    loss = gram - (mass[..., None, None] + 5) * means[..., None] * means[..., None, :]
    scale = np.trace(gram, axis1=-2, axis2=-1) / 5
    loss += np.eye(5) * (0.06 * scale + 1e-7)[..., None, None]
    w = np.full((*shape, 5), 0.2)
    for _ in range(60):
        a = (
            w
            - np.einsum("...ij,...j->...i", loss, w)
            / np.trace(loss, axis1=-2, axis2=-1)[..., None]
        )
        t = (np.cumsum(np.sort(a, axis=-1)[..., ::-1], axis=-1) - 1) / np.arange(1, 6)
        w = np.maximum(a - t.max(-1, keepdims=True), 0)
    if not np.allclose(w.sum(-1), 1):
        raise ArithmeticError("The weights do not add up to 1.")
    return w, means, mass


def compare_tile(a, step):
    """Return nine research surfaces for a complete 48 by 48 depth tile."""
    if (
        a.shape != (48, 48)
        or not np.isfinite(a).all()
        or not np.isfinite(step)
        or step <= 0
    ):
        raise ValueError("Expected a complete 48 x 48 tile and positive spacing")
    i, j = np.indices(a.shape)
    aff = from_origin(-step, step, 2 * step, 2 * step)
    shape = (24, 24)
    train = np.c_[j.ravel() * step, -i.ravel() * step, a.ravel(), i.ravel()]
    train = train[np.isfinite(train[:, 2])]

    def coords(p):
        return np.c_[(-p[:, 1] / step) / 2, (p[:, 0] / step) / 2]

    records = []
    held = []
    for pair in (0, 3):
        val = train[:, 3] % 10 == 2 * pair + 1
        g = surfaces(train[~val], shape, aff)
        ij = coords(train[val])
        r = np.c_[ij, sample(g, ij) - train[val, 2, None], train[val, 3] // 2]
        ok = np.isfinite(r).all(1)
        records.append(r[ok])
        held.append((g, ij[ok], train[val, 2][ok]))
    cross = np.vstack(records)
    if not len(cross):
        raise ValueError("No calibration support")

    w, _, _ = calibrate(cross[:, :2], cross[:, 2:-1], cross[:, -1], shape)
    g = surfaces(train, shape, aff)
    folds = []
    for k, (sg, ij, z) in enumerate(held):
        # Use fixed uniform weights on omitted grids to avoid fitting the
        # calibration target. This estimates a proxy direction only.
        proxy = guard(sg, np.full_like(sg, 0.2))
        pv = sample(sg, ij)[:, 0]
        folds.append((ij, pv - z, sample(proxy[..., None], ij)[:, 0] - pv))
    gated, _ = gate(g, w, folds)
    grid = np.dstack(
        [g, (g * w).sum(2), guard(g, w), gated, preserve_mean(g[:, :, 0], gated)]
    )

    return grid
