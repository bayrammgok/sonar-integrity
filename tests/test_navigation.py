import numpy as np
import pytest
from navigation import body_stream, evaluate, icp, rot


def test_pose_selection():
    assert body_stream(375, 0.04)
    assert not body_stream(376, 1)
    with pytest.raises(ValueError):
        body_stream(377, 0.1)


def test_known_turn_and_translation():
    a = np.random.default_rng(4).normal(size=(150, 2))
    poses = np.array([[0, 0, 0], [0.02, 0.01, 0.01], [0.04, 0.02, 0.02]])
    scans = [(a - p[:2]) @ rot(p[2]) for p in poses]
    np.testing.assert_allclose(icp(*scans[:2]), poses[1], atol=1e-10)
    out = evaluate(poses, scans, np.arange(3))
    np.testing.assert_allclose(out[2:6], 0, atol=1e-10)
    assert out[-1] > 0


def test_no_overlap():
    with pytest.raises(ValueError, match="overlap"):
        icp(np.zeros((50, 2)), np.ones((50, 2)))
