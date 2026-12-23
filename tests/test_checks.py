"""Behaviour of the review cues on lines with known errors."""

import csv
import json

import numpy as np
import pytest
from test_bathymetry_contract import line as record

from sonar_integrity import checks, survey


def flat(pings=60, beams=48, slope=0.1):
    ping, beam = np.indices((pings, beams)).reshape(2, -1)
    depth = 50 + slope * ping + 0.05 * beam
    points = np.c_[beam, ping, depth, ping].astype(float)
    track = [(1000.0 * i, 0.0, float(i)) for i in range(pings)]
    return points, beam / beams, np.zeros(pings, int), track


def test_clean_slope_is_quiet():
    hidden, result = checks.review(*flat(slope=0.4))
    assert not hidden.any()
    assert result["places"] == [] and result["gaps"] == 0


def test_false_wall_is_located_and_left_in_the_data():
    points, beam, head, track = flat()
    wall = (points[:, 3] >= 30) & (points[:, 3] <= 32) & (beam < 0.5)
    points[wall, 2] *= 0.55
    before = points.copy()
    hidden, result = checks.review(points, beam, head, track)
    np.testing.assert_array_equal(hidden, wall)
    np.testing.assert_array_equal(points, before)
    [place] = result["places"]
    assert (place["kind"], place["first"], place["last"]) == ("jump", 30, 32)
    assert place["expected"] == pytest.approx(place["depth"] / 0.55, rel=0.05)


def test_disagreeing_pings_are_unsettled():
    points, beam, head, track = flat()
    bad = (points[:, 3] >= 20) & (points[:, 3] < 40) & (points[:, 3] % 2 == 0)
    points[bad, 2] *= 0.6
    _, result = checks.review(points, beam, head, track)
    assert "unsettled" in {p["kind"] for p in result["places"]}


def test_small_and_steady_errors_are_missed():
    # Documented limits. A change here needs a change in docs/checks.md.
    points, beam, head, track = flat(slope=0)
    points[points[:, 3] == 30, 2] *= 0.95
    points[:, 2] *= 0.7
    assert not checks.review(points, beam, head, track)[0].any()


def test_heads_are_compared_with_themselves():
    points, beam, _, track = flat(slope=0)
    head = np.arange(60) % 2
    points[head[points[:, 3].astype(int)] == 1, 2] += 20
    assert not checks.review(points, beam, head, track)[0].any()


@pytest.mark.parametrize("extra,count", [(0, 0), (1900, 0), (2500, 1)])
def test_pause(extra, count):
    points, beam, head, track = flat()
    track = [(t + extra * (i > 25), x, y) for i, (t, x, y) in enumerate(track)]
    _, result = checks.review(points, beam, head, track)
    assert result["gaps"] == count
    if count:
        [gap] = result["places"]
        assert (gap["first"], gap["seconds"], gap["metres"]) == (25, 3.5, 1)


def test_csv_order_and_sparse_ids(tmp_path):
    points, *_ = flat()
    points[points[:, 3] == 30, 2] *= 0.5
    points[:, 3] = 7 * points[:, 3] + 3
    path = tmp_path / "line.csv"
    np.savetxt(path, points, delimiter=",", header="x_m,y_m,depth_m,ping", comments="")
    out = tmp_path / "out"
    meta, _ = survey.reconstruct(path, out, 1, "mean")
    assert meta["checks"]["marked_pings"] == 1
    assert meta["checks"]["ping_time_ms"] is None
    assert json.loads((out / "checks.json").read_text()) == meta["checks"]
    with np.load(out / "grids.npz") as grids:
        assert np.nansum(grids["marked"]) == 48
        assert np.isnan(grids["unmarked"]).sum() == 48
        assert np.isfinite(grids["mean"]).all()


@pytest.mark.parametrize("method,cells", [("mean", 180000), ("local", 16000)])
def test_spacing_grows_only_when_needed(method, cells):
    corners = np.array([[0.0, 0, 5, 0], [3000, 1000, 5, 1]])
    h = survey.fit_cell(corners, 0.5, method)
    assert (3000 // h + 1) * (1000 // h + 1) <= cells
    assert survey.fit_cell(corners, 50, method) == 50


def test_scan_reports_unreadable_files(tmp_path, capsys):
    (tmp_path / "good.all").write_bytes(record())
    (tmp_path / "bad.all").write_bytes(record()[:-2] + bytes(2))
    table = tmp_path / "table.txt"
    assert checks.main([str(tmp_path), "--csv", str(table)]) == 1
    rows = list(csv.DictReader(table.open()))
    assert [r["file"] for r in rows] == ["bad.all", "good.all"]
    assert "Bad datagram" in rows[0]["error"] and rows[1]["pings"] == "1"
    assert "not read" in capsys.readouterr().out
