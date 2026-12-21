"""Independent spectral, channel-order, pose-frame and information checks."""

from dataclasses import replace

import numpy as np
import pytest
from scipy.linalg import eigvalsh
from sector_audit import audit_pair
from sector_scores import scores as rank_scores
from sector_stress import shift

from sonar_integrity.motion import rotation
from sonar_integrity.records import demo
from sonar_integrity.sector import (
    critical_budget,
    relative_information,
    sector_loss,
    support_rows,
)


@pytest.mark.parametrize("seed", range(6))
def test_explicit_sector_enumeration(seed):
    rng = np.random.default_rng(seed)
    a = rng.normal(size=(28, 3))
    mask = rng.random(28) < 0.6
    for width in (1, 7, 28):
        result = sector_loss(a, mask, width)

        def brute(i, width=width):
            lost = (a * mask[:, None])[i : i + width]
            return eigvalsh(lost.T @ lost, a.T @ a)[-1]

        assert result.fraction == pytest.approx(
            max(brute(i) for i in range(len(a) - width + 1))
        )
        response = (a @ result.direction) ** 2
        np.testing.assert_allclose(
            (response * mask)[result.start : result.stop].sum() / response.sum(),
            result.fraction,
        )
        assert sector_loss(1e80 * a, mask, width).fraction == pytest.approx(
            result.fraction
        )
        assert sector_loss(a[::-1], mask[::-1], width).fraction == pytest.approx(
            result.fraction
        )


def test_absent_channels_are_not_compacted_or_wrapped():
    a = np.zeros((9, 3))
    a[[0, 2, 8], 0] = 1
    r = sector_loss(a, np.ones(9, bool), 2)
    assert r.rank == 1
    assert r.fraction == pytest.approx(1 / 3)
    assert sector_loss(a, np.zeros(9, bool), 2).fraction == 0
    with pytest.raises(ValueError, match="Rank-deficient"):
        relative_information(r.whitened_loss, r.rank)


@pytest.mark.parametrize("width", [0, -1, 4, 0.5, True])
def test_bad_width(width):
    with pytest.raises(ValueError):
        sector_loss(np.eye(3), np.ones(3, bool), width)


@pytest.mark.parametrize(
    "a,mask",
    [
        (np.zeros((2, 3)), [True, False]),
        (np.eye(3), [1, 2, 3]),
        (np.eye(3), [False]),
        (np.full((2, 3), np.nan), [True, True]),
    ],
)
def test_invalid_rows(a, mask):
    with pytest.raises(ValueError):
        sector_loss(a, mask, 1)


def test_minimum_budget_against_exhaustive_search():
    rng = np.random.default_rng(763)
    a = rng.normal(size=(29, 3))
    costs = rng.integers(1, 15, len(a))
    costs[3] = 0
    a[3] = 0
    curve = [sector_loss(a, (costs > 0) & (costs <= b), 7).fraction for b in range(16)]
    assert np.min(np.diff(curve)) >= -1e-12
    for f in [0.05, 0.25, 0.5, 0.75, 1]:
        witness = critical_budget(a, costs, 7, f)
        assert (witness[0] if witness else None) == next(
            (i for i, x in enumerate(curve) if x >= f), None
        )
    assert critical_budget(np.eye(3), [20, 8, 2], 1, 1)[0] == 2
    with pytest.raises(ValueError):
        critical_budget(np.eye(3), [1, 2, 0], 1, 1)


def test_local_coordinates_and_missing_channel_indices():
    target = np.column_stack([np.linspace(-2, 2, 21), np.ones(21)])
    pose = np.array([0.5, -0.4, 0.7])
    r = rotation(pose[2])
    source = (target - pose[:2]) @ r
    ids = 2 * np.arange(len(source))
    a = support_rows(target, source, pose, ids, 42)
    assert not a[1::2].any()

    # Numeric right perturbation about the second sonar, target wall y=1.
    def distance(delta):
        return ((source @ rotation(delta[2]).T + delta[:2]) @ r.T + pose[:2])[:, 1] - 1

    j = np.column_stack([(distance(x) - distance(-x)) / 2e-6 for x in np.eye(3) * 1e-6])
    np.testing.assert_allclose(a.T @ a, j.T @ j, atol=2e-8)
    with pytest.raises(ValueError):
        support_rows(target, source, pose, ids * 0, 42)


@pytest.mark.parametrize(
    "bad",
    [
        np.diag([-1, 1, 1]),
        np.diag([0, 2, 1]),
        np.full((3, 3), np.nan),
        np.triu(np.ones((3, 3))),
    ],
)
def test_reject_invalid_operators(bad):
    with pytest.raises(ValueError):
        relative_information(bad, 3)


def test_factor_weights_preserve_orthogonal_components():
    v = np.array([1, -2, 2]) / 3
    d = np.outer(v, v)
    w = relative_information(d, 3)
    np.testing.assert_allclose(w @ v, 0.1 * v)
    np.testing.assert_allclose(w @ [2, 1, 0], [2, 1, 0], atol=1e-12)


def test_pair_reports_and_boundary_checks():
    p = list(demo())[:6]
    result = audit_pair(p, 1, 8, 8, 0.25, 150)
    assert result["ping_ids"] == [0, 5]
    assert 0 <= result["loss_fraction"] <= 1
    for change in (
        {"gain": 2},
        {"mode": 2},
        {"ns": 0},
        {"number": 99},
        {"bearings": None},
        {"resolution": 1},
    ):
        with pytest.raises(ValueError):
            audit_pair([p[0], replace(p[1], **change), *p[2:]], 1, 8, 8, 0.25, 150)


def test_saturation_preserves_input():
    raw = np.array([[0, 1, 255, 255]], dtype=np.uint8)
    assert shift(raw, 1, 2, -8).tolist() == [[0, 0, 247, 255]]
    assert shift(raw, 1, 2, 8).tolist() == [[0, 9, 255, 255]]
    assert raw.tolist() == [[0, 1, 255, 255]]


def test_forecast_does_not_read_future_alarm():
    d = {
        k: np.arange(10, dtype=float)
        for k in (
            "travel",
            "loss",
            "fragile",
            "shuffled",
            "geometry",
            "residual",
            "conditioning",
        )
    }
    d.update(
        rank=np.full(10, 3),
        truth=np.zeros((15, 3)),
        pose=np.zeros((10, 3)),
        error=np.arange(30).reshape(10, 3),
    )
    a = list(rank_scores(d, 1))
    d["travel"][5:] = np.nan
    d["loss"][5:] = np.nan
    d["error"][:5] = 1000
    assert list(rank_scores(d, 1)) == a
    assert a[0][1] == 5
    assert a[0][3] == pytest.approx(
        np.sqrt(np.mean(np.sum(d["error"][5:, :2] ** 2, axis=1)))
    )


def test_coherent_step_matches_exhaustive_rematching():
    from sonar_integrity.sector import _system, coherent_response

    angles = np.linspace(-0.65, 0.65, 65)
    rays = np.column_stack([np.cos(angles), np.sin(angles)])
    bins = (200 + 30 * np.sin(angles * 13)).astype(int)
    target = rays * bins[:, None] * 0.01
    bins[28] = -1
    darker = bins.copy()
    darker[7:18] += 5
    darker[33:38] = -1
    brighter = bins.copy()
    brighter[28] = 194
    brighter[44:49] -= 8
    pose = np.array([0.01, 0.0, 0.005])

    def step(v):
        ids = np.flatnonzero(v >= 0)
        source = rays[ids] * v[ids, None] * 0.01
        a, b, _ = _system(target, source, pose, ids, len(v))
        return np.linalg.lstsq(a, b, rcond=np.sqrt(1e-5))[0]

    base = step(bins)
    results = {}
    for offset, other in ((-8, darker), (8, brighter)):
        for start in range(len(bins) - 8 + 1):
            v = bins.copy()
            v[start : start + 8] = other[start : start + 8]
            results[offset, start] = step(v) - base
    answer = coherent_response(
        target, pose, [bins, darker, brighter], rays, 0, 0.01, 8, 8
    )
    np.testing.assert_allclose(
        answer.local_delta, results[answer.offset, answer.start], atol=1e-12
    )
    assert np.linalg.norm(answer.local_delta) == pytest.approx(
        max(map(np.linalg.norm, results.values()))
    )
    assert answer.unsupported == 0
    none = np.full_like(bins, -1)
    result = coherent_response(
        target, pose, [bins, none, bins], rays, 0, 0.01, len(bins), 8
    )
    assert result.unsupported == 1
    assert result.offset == 8
    with pytest.raises(ValueError, match="unsupported"):
        coherent_response(target, pose, [bins, none, none], rays, 0, 0.01, len(bins), 8)


def test_coherent_break_sets_are_not_jointly_attainable():
    from sector_mechanism import outcomes

    old = np.array([10, 12, 10, -1])
    alternatives = np.array([[-1, 12, 11, -1], [10, 9, 10, 5]])
    broken, small, new = outcomes(old, alternatives, 0.1)
    assert broken.any(axis=0).sum() == 2
    assert broken.sum(axis=1).max() == 1
    assert small.sum() == 1 and new.sum() == 1


def test_audit_reports_signed_refit_only_for_positive_budget():
    p = list(demo())[:6]
    assert (
        audit_pair(p, 1, 8, 0, 0.25, 150)["coherent_stress"]["status"] == "zero budget"
    )
    d = audit_pair(p, 1, 8, 8, 0.25, 150)["coherent_stress"]
    assert d["status"] == "local prediction"
    assert set(d["full_refit_change_m_equiv"]) == {"-8", "8"}
