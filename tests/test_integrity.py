import itertools

import numpy as np
import pytest

from sonar_integrity.__main__ import audit
from sonar_integrity.core import risk, scores


def test_exhaustive_nonuniform_edits():
    # At threshold 2, increasing any entry above 2 cannot affect the predicate.
    inputs = np.array(list(itertools.product(range(3), repeat=5)))

    def first(x):
        for i in range(1, 4):
            if sorted(x[i - 1 : i + 2])[1] >= 2:
                return i
        return -1

    truth = np.array(list(map(first, inputs)))
    for k in (0, 1, 2):
        hits, cost, *_ = scores(inputs.T.astype("uint8"), 1, 2, k)
        np.testing.assert_array_equal(hits, truth)
        for x, j, c in zip(inputs, hits, cost):
            if j < 0:
                assert c == 0
            else:
                bad = (truth < 0) | (abs(truth - j) > k)
                assert c == abs(inputs[bad] - x).max(axis=1).min()


@pytest.mark.parametrize("threshold", [1, 40, 255])
def test_attainability_and_minimality(threshold):
    a = np.random.default_rng(7).integers(0, 256, (80, 200))
    a[-2:] = 255

    def run(x):
        return scores(np.clip(x, 0, 255).astype("uint8"), 0.01, threshold, 0.05)

    j, c, *_ = run(a)

    def fails(delta):
        q = run(a + delta)[0]
        return (q < 0) | (abs(q - j) > 5)

    assert not (fails(c - 1) | fails(1 - c)).any()
    assert (fails(c) | fails(-c)).all()


def test_ties():
    assert risk(np.array([4, 4, 1]), np.array([1, 0, 1]), 1 / 3) == 0.5


def test_replay(tmp_path):
    image = np.full((4, 2), 40, dtype="uint8")
    rows = [
        (i, t, t, 0.01, np.arange(2), image if i != 2 else image * 0)
        for i, t in [(1, 1), (2, 2), (4, 3), (5, 3), (6, 4), (7, 50)]
    ]
    s = audit(rows, tmp_path, 40, 0.25, "near")
    assert (s["excluded_pairs"], s["eligible"], s["dropouts"]) == (3, 4, 2)
    with np.load(tmp_path / "beams.npz") as d:
        assert d["eligible"].shape == (5, 2)
    with pytest.raises(ValueError, match="Geometry"):
        audit(
            rows + [(8, 51, 51, 0.02, np.arange(2), image)], tmp_path, 40, 0.25, "near"
        )


@pytest.mark.parametrize("res", [0, -0.1, np.nan, np.inf])
def test_geometry(res):
    with pytest.raises(ValueError):
        scores(np.ones((4, 2), dtype="uint8"), res)
