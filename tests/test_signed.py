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


def test_combined_preserves_bounds_and_orthogonal_information():
    from sonar_integrity.signed import combined_loss

    a = np.array([np.diag([0.6, 0.0, 1.0])])
    b = np.array([np.diag([0.5, 0.7, 1.0])])
    np.testing.assert_allclose(combined_loss(a, b)[0], np.diag([0.8, 0.7, 1]))
    rng = np.random.default_rng(42)
    losses = np.array([exposure(v, 0.001) for v in rng.normal(size=(64, 3))])
    c = combined_loss(losses, losses[::-1])
    assert np.linalg.eigvalsh(c - losses).min() >= -1e-12
    assert np.linalg.eigvalsh(c).max() <= 1 + 1e-12
    with pytest.raises(ValueError):
        combined_loss(a, 2 * b)


def test_field_sensor_frame_and_resolution():
    import io

    from PIL import Image
    from signed_inputs import polar

    f = io.BytesIO()
    image = np.full((497, 902, 3), [7, 25, 100], np.uint8)
    Image.fromarray(image).save(f, format="PNG")
    im, rays, res = polar(f.getvalue(), 20)
    assert res * 496 == 20
    assert im[0].max() == 0 and im[100].min() == 100
    assert rays[0, 1] > 0 > rays[-1, 1]
    np.testing.assert_allclose(np.linalg.norm(rays, axis=1), 1)


def test_no_fabricated_rigid_track():
    pytest.importorskip("cv2")
    from signed_flow import fit

    blank = np.zeros((80, 80), dtype=np.uint8)
    with pytest.raises(ValueError):
        fit(blank, blank, None, 1.0, rescue=True)


def test_stationary_reference_and_equal_operator():
    pytest.importorskip("gtsam")
    from sector_graph import solve
    from signed_graph import errors, policies

    chain = np.array([[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]])
    skip = np.array([[2.0, 0.0, 0.0]])
    truth = np.array(
        [[5.0, 1.0, np.pi / 2], [5.0, 2.0, np.pi / 2], [5.0, 3.0, np.pi / 2]]
    )
    for m in policies(np.zeros((1, 3, 3)), chain, skip, 0.01, True).values():
        pred = solve(chain, skip, [3], m)
        np.testing.assert_allclose(errors(pred, truth), 0, atol=1e-12)


def test_field_report_reproduces_segment_denominators():
    import csv
    from pathlib import Path

    def rows(path):
        with path.open() as f:
            return list(csv.DictReader(f))

    root = Path(__file__).resolve().parents[1] / "docs/signed"
    assert len(list(root.glob("*/summary.csv"))) == 10
    for table in root.glob("*/summary.csv"):
        segments = rows(table.parent / "navigation.csv")
        coverage = {r["clip"]: r for r in rows(table.parent / "coverage.csv")}
        for row in rows(table):
            c = coverage[row["clip"]]
            assert int(c["covered"]) <= int(c["input"])
            for label in list(row)[5:]:
                matches = [
                    s
                    for s in segments
                    if s["clip"].startswith(row["clip"] + "_") and s["policy"] == label
                ]
                assert len(matches) == int(c["segments"])
                n = np.array([int(s["poses"]) for s in matches])
                assert sum(n) == int(c["covered"])
                weights = n * (n - 1) // 2 if row["metric"] == "distance_rmse_m" else n
                assert sum(weights) == int(row["n"])
                err = np.array([float(s[row["metric"]]) for s in matches])
                assert float(row[label]) == pytest.approx(
                    np.sqrt(np.average(err**2, weights=weights))
                )
