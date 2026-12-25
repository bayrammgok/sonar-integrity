"""Behaviour of the review cues on lines with known errors."""

import csv
import json
import time

import numpy as np
import pytest
from test_bathymetry_contract import line as record

from sonar_integrity import checks, export, survey
from sonar_integrity.kongsberg import geographic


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


def test_strays_are_marked_one_by_one():
    points, beam, head, track = flat()
    points[:, 2] += np.random.default_rng(1).normal(0, 0.05, len(points))
    bad = np.zeros(len(points), bool)
    bad[[500, 1210, 1211, 2000]] = True
    points[bad, 2] *= 1.03
    hidden, result = checks.review(points, beam, head, track)
    np.testing.assert_array_equal(hidden, bad)
    assert result["stray_soundings"] == 4 and result["places"] == []


def test_strays_ignore_the_order_of_soundings():
    points, beam, head, track = flat()
    points[[500, 1210], 2] *= 0.9
    mix = np.random.default_rng(2).permutation(len(points))
    hidden, _ = checks.review(points, beam, head, track)
    mixed, _ = checks.review(points[mix], beam[mix], head, track)
    np.testing.assert_array_equal(mixed, hidden[mix])


def test_irregular_beams_are_skipped():
    beam = np.array([0, 2e-6, 0.5, 0.9])
    ping = np.arange(200).repeat(4)
    found, compared = checks.strays(
        np.full(800, 9.0), ping, np.tile(beam, 200), np.zeros(200, int)
    )
    assert not found.any() and not compared.any()


def test_a_steep_edge_inside_a_block_is_kept():
    points, beam, head, track = flat(slope=0)
    points[beam > 0.52, 2] *= 1.3  # a cliff that runs along the line
    assert not checks.review(points, beam, head, track)[0].any()


def test_tiny_and_steady_errors_are_missed():
    # Documented limits. A change here needs a change in docs/checks.md.
    points, beam, head, track = flat(slope=0)
    points[points[:, 3] == 30, 2] *= 0.995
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


def test_paired_pings_are_not_pauses():
    points, beam, head, _ = flat()
    track = [(2000.0 * (i // 2) + 15 * (i % 2), 0.0, float(i)) for i in range(60)]
    assert checks.review(points, beam, head, track)[1]["gaps"] == 0
    track = [(t + 9000 * (i >= 30), x, y) for i, (t, x, y) in enumerate(track)]
    assert checks.review(points, beam, head, track)[1]["gaps"] == 1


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


@pytest.mark.parametrize("gap,expected", [(1, 1), (40, 40), (100, 100)])
def test_automatic_spacing_follows_the_soundings(gap, expected):
    y, x = np.indices((40, 40)).reshape(2, -1) * float(gap)
    points = np.c_[x, y, np.full(1600, 50.0), y / gap]
    h = survey.auto_cell(points, "mean")
    assert h == expected
    assert survey.filled(points, h) >= survey.FILLED > survey.filled(points, h / 2)


def test_automatic_spacing_with_two_far_soundings():
    points = np.array([[0.0, 0, 5, 0], [3000, 1000, 5, 1]])
    assert survey.fits(points, survey.auto_cell(points, "mean"), "mean")


def test_clean_export_loses_nothing(tmp_path):
    points, *_ = flat()
    bad = np.zeros(len(points), bool)
    bad[[500, 1210]] = True
    points[bad, 2] *= 0.8
    points[:, 3] = 7 * points[:, 3] + 3
    path = tmp_path / "line.csv"
    head = "x_m,y_m,depth_m,ping"
    np.savetxt(path, points, delimiter=",", header=head, comments="")
    before = path.read_bytes()
    out = tmp_path / "clean"
    assert checks.main([str(path), "--clean", str(out)]) == 0
    kept = np.loadtxt(out / "line.csv.clean.xyz")
    np.testing.assert_allclose(kept, points[~bad, :3], atol=6e-4)
    rows = list(csv.DictReader((out / "line.csv.marked.csv").open()))
    assert [int(r["ping"]) for r in rows] == points[bad, 3].tolist()
    assert path.read_bytes() == before
    # A second run must not overwrite the first result.
    first = (out / "line.csv.clean.xyz").read_bytes()
    assert checks.main([str(path), "--clean", str(out)]) == 1
    assert (out / "line.csv.clean.xyz").read_bytes() == first


def test_export_positions_return_to_the_same_place():
    points = np.array([[1500.0, -900, 40, 0], [-20, 30, 41, 1]])
    origin = -41.5, 179.995  # east of here crosses the antimeridian
    clean, marked = export.tables(
        points, np.array([False, True]), origin, [(1000, 0, 0), (3723004, 0, 0)]
    )
    lon, lat, depth = map(float, clean.split())
    assert depth == 40 and -180 <= lon <= 180
    x, y = geographic(*origin).transform(lon, lat)
    assert (x, y) == pytest.approx((1500, -900), abs=2e-3)
    assert marked.splitlines()[1].endswith("41.000,1,01:02:03.004")


def test_scan_reports_unreadable_files(tmp_path, capsys):
    (tmp_path / "good.all").write_bytes(record())
    (tmp_path / "bad.all").write_bytes(record()[:-2] + bytes(2))
    table = tmp_path / "table.txt"
    assert checks.main([str(tmp_path), "--csv", str(table)]) == 1
    rows = list(csv.DictReader(table.open()))
    assert [r["file"] for r in rows] == ["bad.all", "good.all"]
    assert "Bad datagram" in rows[0]["error"] and rows[1]["pings"] == "1"
    assert "not read" in capsys.readouterr().out


def test_scan_skips_its_own_results_and_impossible_depths(tmp_path, capsys):
    (tmp_path / "good.all").write_bytes(record())
    clean = tmp_path / "clean"
    command = [str(tmp_path), "--clean", str(clean)]
    assert checks.main(command) == 0
    (tmp_path / "bad.csv").write_text("x_m,y_m,depth_m,ping\n0,0,-5,1\n1,1,5,1\n")
    before = (clean / "good.all.clean.xyz").read_bytes()
    capsys.readouterr()
    assert checks.main(command) == 1
    out = capsys.readouterr().out
    assert "marked.csv:" not in out
    assert "bad.csv: not read. Use positive depths" in out
    assert "good.all: not saved. good.all.clean.xyz already exists" in out
    assert (clean / "good.all.clean.xyz").read_bytes() == before


def test_watch_waits_until_a_recording_is_complete(tmp_path):
    line = tmp_path / "line.all"
    line.write_bytes(record()[:50])
    rounds = checks.finished([tmp_path], settle=0.2)
    assert next(rounds) is None  # still growing
    line.write_bytes(record())
    assert next(rounds) is None
    time.sleep(0.25)
    assert [next(rounds), next(rounds), next(rounds)] == [line, None, None]
    line.write_bytes(record() + record())
    assert next(rounds) is None
    time.sleep(0.25)
    assert next(rounds) == line


def test_only_a_large_marked_part_is_urgent():
    row = {"error": "", "marked_pings": 0, "pings": 100, "pauses": 0}
    assert checks.urgency(row) == "ok  "
    assert checks.urgency(row | {"pauses": 1}) == "note"
    assert checks.urgency(row | {"marked_pings": 4}) == "note"
    assert checks.urgency(row | {"marked_pings": 5}) == "LOOK"
    assert checks.urgency(row | {"error": "not read."}) == "LOOK"


def cleaned_line(tmp_path, gone):
    """A 60 m deep line with a raised block, and its cleaned soundings."""
    ping, beam = np.indices((60, 48)).reshape(2, -1)
    depth = 60 + 0.02 * ping
    depth[(abs(ping - 30) < 5) & (abs(beam - 24) < 5)] -= 4
    points = np.c_[beam, ping, depth, ping]
    raw, cleaned = tmp_path / "line.csv", tmp_path / "cleaned.xyz"
    np.savetxt(raw, points, delimiter=",", header="x_m,y_m,depth_m,ping", comments="")
    np.savetxt(cleaned, points[~gone(ping, beam), :3], fmt="%.3f")
    return raw, cleaned


def test_removed_shape_is_reported(tmp_path, capsys):
    raw, cleaned = cleaned_line(
        tmp_path, lambda p, b: (abs(p - 30) < 5) & (abs(b - 24) < 5)
    )
    assert checks.main([str(raw), "--cleaned", str(cleaned)]) == 0
    text = capsys.readouterr().out
    assert "81 of 2880 soundings are not in" in text
    assert "with a shape: 1" in text and "4.0 m above" in text


def test_removed_flat_ground_and_scatter_stay_quiet(tmp_path):
    rng = np.random.default_rng(1)
    raw, cleaned = cleaned_line(
        tmp_path, lambda p, b: (p < 15) & (b < 15) | (rng.random(p.size) < 0.05)
    )
    found, removed, *_ = survey.compare_line(raw, cleaned)
    assert found == [] and removed.sum() > 300


def test_shift_and_negative_depths_still_match(tmp_path):
    raw, cleaned = cleaned_line(tmp_path, lambda p, b: p > 50)
    table = np.loadtxt(cleaned)
    table[:, 2] = -(table[:, 2] + 1.5)
    np.savetxt(cleaned, table, delimiter=",", header="x,y,z", comments="")
    _, removed, *_ = survey.compare_line(raw, cleaned)
    assert removed.sum() == 9 * 48


@pytest.mark.parametrize(
    "rows, reason",
    [
        ("500 500 60\n510 500 60\n", "Only 0 of 2"),
        ("1 1 60\n2 1 90\n3 1 30\n", "do not fit"),
        ("1 1 60\n1 x 60\n", "Line 2"),
        ("1 1\n", "needs x, y and depth"),
        ("x y z\n", "no usable"),
    ],
)
def test_wrong_cleaned_files_are_refused(tmp_path, capsys, rows, reason):
    raw, cleaned = cleaned_line(tmp_path, lambda p, b: p < 0)
    cleaned.write_text(rows)
    assert checks.main([str(raw), "--cleaned", str(cleaned)]) == 1
    assert reason in capsys.readouterr().out
