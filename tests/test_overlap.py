import csv
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from gsf_example import START, ping

from sonar_integrity import checks
from sonar_integrity.overlap import candidates, compare, unmarked
from sonar_integrity.overlap import survey as passes


def line(path, east=0.0, factor=1.0, seed=1):
    """A sloping seabed, seen by one pass that starts at the given place."""
    rng = np.random.default_rng(seed)
    ping, beam = np.indices((80, 100)).reshape(2, -1)
    x, y = beam / 2 + east + 0.13, ping / 2 + 0.17
    z = (100 + 0.1 * x + rng.normal(0, 0.05, x.size)) * factor
    np.savetxt(
        path,
        np.c_[x, y, z, ping],
        delimiter=",",
        header="x_m,y_m,depth_m,ping",
        comments="",
        fmt="%.6f",
    )
    return path


@pytest.mark.parametrize("factor, look", [(1, False), (1.02, True), (0.98, True)])
def test_steady_difference(tmp_path, factor, look):
    a = line(tmp_path / "a.csv")
    b = line(tmp_path / "b.csv", 10, factor, 2)
    found = compare(unmarked(a), unmarked(b))
    assert found["look"] is look
    assert found["difference_percent"] == pytest.approx(100 * (factor - 1), abs=0.05)
    assert 10 < found["east"] < 50 and 0 < found["north"] < 40


def test_too_little_overlap(tmp_path):
    a, b = line(tmp_path / "a.csv"), line(tmp_path / "b.csv", 48)
    assert compare(unmarked(a), unmarked(b)) is None


def test_shallow_difference_below_a_metre():
    rng = np.random.default_rng(3)
    a = np.c_[rng.uniform(0, 20, (60000, 2)), np.full(60000, 20.0)]
    b = a + [0, 0, 0.5]
    found = compare((a, None), (b, None))
    assert found["difference_percent"] == pytest.approx(2.5)
    assert not found["look"]


def test_candidates_need_touching_areas():
    plain = [(0, 0, 10), (15, 0, 10), (100, 0, 10)]
    assert candidates(plain, [False] * 3) == [(0, 1)]
    assert candidates(plain, [False, True, True]) == []
    assert candidates([(10, 60, 600), (10.02, 60, 600)], [True] * 2) == [(0, 1)]
    assert candidates([(10, 60, 500), (10.02, 60, 500)], [True] * 2) == []


def test_folder(tmp_path, capsys):
    folder = tmp_path / "lines"
    folder.mkdir()
    line(folder / "a.csv")
    line(folder / "b.csv", 10, 1.02, 2)
    line(folder / "far.csv", 5000)
    table = tmp_path / "passes.csv"
    assert checks.main([str(folder), "--overlap", "--csv", str(table)]) == 0
    text = capsys.readouterr().out
    assert "LOOK b.csv" in text and "deeper than a.csv" in text
    with table.open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    assert [(r["first"], r["second"], r["look"]) for r in rows] == [
        ("a.csv", "b.csv", "True")
    ]


def test_folder_with_a_broken_file(tmp_path, capsys):
    line(tmp_path / "a.csv")
    (tmp_path / "b.csv").write_text("nothing", encoding="utf8")
    assert checks.main([str(tmp_path), "--overlap"]) == 1
    text = capsys.readouterr().out
    assert "b.csv: not read" in text and "No two lines share" in text


def test_overlap_works_alone(tmp_path):
    line(tmp_path / "a.csv")
    with pytest.raises(SystemExit):
        checks.main([str(tmp_path), "--overlap", "--clean", str(tmp_path / "out")])


def test_versions_of_one_recording_are_not_two_passes(tmp_path):
    def gsf_line(name, start, step=1):
        path = tmp_path / name
        rng = np.random.default_rng(start)
        path.write_bytes(
            START
            + b"".join(
                ping(
                    50 + rng.normal(0, 0.05, 64),
                    np.arange(64) / 4 - 8,
                    time=start + i,
                    lat=i * 1e-5,
                )
                for i in range(0, 80, step)
            )
        )
        return path

    raw, edited = gsf_line("raw.gsf", 1000), gsf_line("edited.gsf", 1000)
    other = gsf_line("other.gsf", 9000)
    found = [(a.name, b.name) for a, b, _ in passes([raw, edited, other])]
    assert found == [("raw.gsf", "other.gsf"), ("edited.gsf", "other.gsf")]


def test_table_must_be_new(tmp_path):
    a, table = line(tmp_path / "a.csv"), tmp_path / "old.txt"
    table.write_text("keep", encoding="utf8")
    with pytest.raises(SystemExit):
        checks.main([str(a), "--csv", str(table)])
    assert table.read_text(encoding="utf8") == "keep"


def test_names_outside_the_output_encoding(tmp_path):
    line(tmp_path / "şiş 海.csv")
    source = str(Path(checks.__file__).parent.parent)
    done = subprocess.run(
        [sys.executable, "-m", "sonar_integrity.checks", str(tmp_path)],
        env=os.environ | {"PYTHONIOENCODING": "cp1252", "PYTHONPATH": source},
        capture_output=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    assert b"pings to look at" in done.stdout


def test_few_soundings_need_larger_cells():
    y, x = np.mgrid[0:300:4, 0:300:4]
    first = np.c_[x.ravel(), y.ravel(), np.full(x.size, 100.0)]
    second = first + [1.0, 1.0, 2.0]
    result = compare((first, None), (second, None))
    assert result["cell_m"] == pytest.approx(10)
    assert result["difference_m"] == pytest.approx(2)
    assert result["look"]
