"""Directional pose weights, sensor boundaries and trajectory scoring controls."""

import numpy as np
import pytest
from signed_common import restrict

from sonar_integrity.motion import rotation
from sonar_integrity.signed import cycle_loss, exposure, fan, information


def test_information_matches_rank_one_inverse():
    v = np.array([0.12, -0.05, 0.07])
    info = information(v, 0.07)
    np.testing.assert_allclose(
        info,
        0.1 * np.eye(3) + 0.9 * np.linalg.inv(np.eye(3) + np.outer(v, v) / 0.07**2),
    )
    np.testing.assert_allclose(information(np.zeros(3), 0.07), np.eye(3))
    np.testing.assert_allclose(info, information(-v, 0.07))
    np.testing.assert_allclose(info, information(v * 1e250, 0.07 * 1e250))


@pytest.mark.parametrize(
    "delta,scale",
    [([0, 0], 1), ([np.inf, 0, 1], 1), ([0, 1, 2], 0), ([0, 0, 0], np.nan)],
)
def test_bad_direction(delta, scale):
    with pytest.raises(ValueError):
        exposure(delta, scale)


def test_closed_cycle_wrap_and_local_disagreement():
    chain = np.array([[1, 0, np.pi / 2], [1, 0, 0]])
    pose = np.array([[1.0, 1.0, -1.5 * np.pi]])
    operator = np.array([np.diag([1.0, 0, 0])])
    np.testing.assert_allclose(cycle_loss(chain, pose, operator, 0.1), 0, atol=1e-20)
    pose[0, 0] += 1
    np.testing.assert_allclose(cycle_loss(chain, pose, operator, 0.1), 0, atol=1e-20)
    pose[0, 1] += 1
    np.testing.assert_allclose(
        cycle_loss(chain, pose, operator, 0.1)[0], np.diag([1 / 1.03, 0, 0])
    )


def test_fan_intervention_saturates():
    a = np.full((10, 4), [0, 39, 45, 255], dtype=np.uint8)
    before = a.copy()
    rays = np.array([[1.0, 0.0]] * 4)
    x, b = fan(a, 0.5, 0.1, rays)
    np.testing.assert_array_equal(a, before)
    np.testing.assert_array_equal(b >= 0, [[0, 0, 1, 1], [0, 0, 0, 1], [0, 1, 1, 1]])
    np.testing.assert_allclose(x, [[0.6, 0], [0.6, 0]])


def test_common_interval_respects_long_edges():
    d = {
        "ns": np.arange(9),
        "single": np.arange(8),
        "pose": np.arange(6),
        "signed": np.arange(6),
        "resolution": 1.0,
    }
    part = restrict(d, 2, 7)
    assert part["ns"].tolist() == [2, 3, 4, 5, 6]
    assert part["single"].tolist() == [2, 3, 4, 5]
    assert part["signed"].tolist() == [2, 3]
    with pytest.raises(ValueError):
        restrict(d, 2, 5)


def test_image_motion_robust_to_outliers():
    pytest.importorskip("cv2")
    from signed_flow import rigid

    x = np.random.default_rng(42).normal(size=(120, 2)) * 100
    y = x @ rotation(0.06).T + [5, -3]
    y[:10] += 500
    np.testing.assert_allclose(rigid(x, y), [5, -3, 0.06], atol=0.001)
    with pytest.raises(ValueError):
        rigid(x[:4], y[:4])
