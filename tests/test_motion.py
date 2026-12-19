import numpy as np
import pytest

from sonar_integrity.motion import integrate, project, rotation


def test_clock():
    t = np.array([0, 0.1, 0.2, 0.7])
    assert integrate(t, t, 0.05, 0.15) == pytest.approx(0.01)
    assert integrate(t, t, 0.1, 0.21) is None
    assert integrate(t, t, -0.01, 0.1) is None
    with pytest.raises(ValueError):
        integrate(t[::-1], t, 0, 0.2)


def test_unobservable_wall_motion():
    cloud = np.column_stack([np.linspace(-1, 1, 100), np.zeros(100)])
    q = np.ones(100)
    v, low, count = project(cloud, cloud - [0.07, 0.01], q, q, 0, np.array([0.04, 0]))
    assert count == 100 and low < 1e-10
    np.testing.assert_allclose(v, [0.04, 0.01], atol=0.001)


def test_rigid_corner():
    t = np.linspace(0.1, 1, 80)
    points = np.vstack([np.column_stack((t, t * 0)), np.column_stack((t * 0, t))])
    q = np.ones(len(points))
    moved = (points - [0.01, 0.015]) @ rotation(0.07)
    v, low, _ = project(points, moved, q, q, 0.07, np.zeros(2))
    assert low > 0.3
    np.testing.assert_allclose(v, [0.01, 0.015], atol=0.001)


def test_no_matches():
    a = np.zeros((20, 2))
    q = np.ones(20)
    v, h, n = project(a, a + 2, q, q, 0, np.array([0.01, 0]))
    assert n == 0 and h == 0
    np.testing.assert_array_equal(v, [0.01, 0])


def test_unreliable_false_returns():
    t = np.linspace(-2, 2, 100)
    a = np.column_stack((t, t * 0))
    b = a.copy()
    b[:50, 1] = 0.012
    q = np.ones(100)
    w = q.copy()
    w[:50] = 0.2

    def fit(mode):
        return abs(project(a, b, w, w, 0, np.zeros(2), mode)[0][1])

    assert fit("joint") < fit("uniform")
