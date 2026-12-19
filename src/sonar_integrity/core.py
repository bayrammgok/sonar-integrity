"""First-return sensitivity in integer intensity units."""

import numpy as np


def scores(image, resolution, threshold=40, tolerance=0.25):
    """Return center bin (-1 for no hit), exact break cost, crossing cost, prefix cost."""
    a = np.asarray(image)
    if a.dtype != np.uint8 or a.ndim != 2 or min(a.shape) < 1 or len(a) < 3:
        raise ValueError("Expected at least three uint8 range rows and one beam")
    if not isinstance(threshold, (int, np.integer)) or not 1 <= threshold <= 255:
        raise ValueError("Threshold must be an integer in [1,255]")
    if (
        not np.isfinite(resolution)
        or resolution <= 0
        or not np.isfinite(tolerance)
        or tolerance < 0
    ):
        raise ValueError("Invalid range geometry")
    threshold = int(threshold)
    x, y, z = a[:-2], a[1:-1], a[2:]
    s = np.maximum(np.minimum(x, y), np.minimum(np.maximum(x, y), z))
    hits = s >= threshold
    j = hits.argmax(axis=0)
    b = np.arange(len(j))
    valid = hits[j, b]
    k = (
        int(
            np.searchsorted(
                np.arange(len(s)) * float(resolution), tolerance, side="right"
            )
        )
        - 1
    )
    peaks = np.maximum.accumulate(s, axis=0).astype(np.int16)
    early = np.where(j > k, threshold - peaks[np.maximum(j - k - 1, 0), b], 256)
    late = peaks[np.minimum(j + k, len(s) - 1), b] - threshold + 1
    local = s[j, b].astype(np.int16) - threshold + 1
    return (
        np.where(valid, j + 1, -1),
        np.where(valid, np.minimum(early, late), 0),
        np.where(valid, local, 0),
        np.where(valid, late, 0),
    )


def risk(score, event, coverage):
    """Expected event frequency retaining highest scores with uniform tie breaking."""
    if not 0 < coverage <= 1 or not len(score):
        raise ValueError("Invalid coverage or empty population")
    target = len(score) * coverage
    cut = np.partition(score, len(score) - int(np.ceil(target)))[
        len(score) - int(np.ceil(target))
    ]
    above = score > cut
    return float(
        (event[above].sum() + (target - above.sum()) * event[score == cut].mean())
        / target
    )
