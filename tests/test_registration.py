import numpy as np
import pytest

from sonar_integrity.motion import reweight, rotation
from sonar_integrity.registration import disagreement, heading, register


def test_mass():
    w = np.array([1.0, 2.0, 5.0])
    q = np.array([0.1, 0.8, 0.6])
    scaled = reweight(w, q, "scale")
    norm = reweight(w, q, "normalized")
    assert scaled.sum() == pytest.approx((w * q).sum())
    np.testing.assert_allclose(scaled / scaled.sum(), w / w.sum())
    assert norm.sum() == pytest.approx(w.sum())
    np.testing.assert_allclose(norm / norm.sum(), w * q / (w * q).sum())


def test_shift():
    angles = np.arange(-0.52, 0.521, 0.004)
    radial = 2 + 0.2 * np.sin(angles * 47) + 0.1 * np.cos(angles * 113)
    target = radial[:, None] * np.column_stack((np.cos(angles), np.sin(angles)))
    source = target @ rotation(0.08)
    q = np.ones(len(source)) * 20
    assert heading(target, source, q, q, True) == pytest.approx(0.08)
    for mode in ("search", "search_weighted", "dual"):
        np.testing.assert_allclose(
            register(target, source, q, q, mode), [0, 0, 0.08], atol=1e-7
        )
    assert disagreement(target, source, [0, 0, 0.08]) < 1e-10


def test_degenerate():
    with pytest.raises(ValueError):
        register(np.ones((15, 2)), np.ones((15, 2)), np.ones(15), np.ones(15))
