"""Checks of the method comparison that need no download."""

import json
from pathlib import Path

import cube_fast
import noaa_methods
import noaa_report
import numpy as np

from sonar_integrity import _cube, checks

COUNTS = json.loads(noaa_report.COUNTS.read_text(encoding="utf-8"))


def small_line():
    rng = np.random.default_rng(3)
    ping, beam = (g.ravel() for g in np.mgrid[:40, :60])
    z = 100 + 0.2 * beam + rng.normal(0, 0.05, len(ping))
    wrong = rng.choice(len(z), 25, replace=False)
    z[wrong] *= 1.2
    return {
        "x": beam * 2.0,
        "y": ping * 2.0,
        "z": z,
        "ping": ping,
        "column": beam,
        "head": np.zeros(40, int),
    }, wrong


def test_the_faster_cube_gives_the_same_surface():
    line, _ = small_line()
    x, y, z = line["x"], line["y"], line["z"]
    box = float(x.min()), float(y.max()), 24, 16
    fast = cube_fast.surface(x, y, z, 5.0, 0.001, box)
    slow = cube_fast.surface(x, y, z, 5.0, 0.001, box, module=_cube)
    assert np.isfinite(fast).any()
    np.testing.assert_array_equal(fast, slow)


def test_local_rules_find_inserted_errors():
    line, wrong = small_line()
    wanted = {k: [v] for k, v in noaa_methods.CHOSEN.items()}
    for name, mark in noaa_methods.local_rules(line, wanted).items():
        assert mark[wrong].all(), name
        assert np.delete(mark, wrong).mean() < 0.01, name


def test_window_sum_counts_the_neighbourhood():
    grid = np.random.default_rng(1).integers(0, 2, (15, 20)).astype(float)
    total = noaa_methods.window_sum(grid)
    assert total[0, 0] == grid[:5, :5].sum()
    assert total[7, 9] == grid[3:12, 5:14].sum()


def test_kept_counts_agree_with_the_line_list():
    rows = noaa_methods.rows()[noaa_methods.TUNING :]
    assert len(COUNTS) == len(rows) == 105
    for result, row in zip(COUNTS, rows, strict=True):
        five, two, rest, accepted = result["soundings"]
        found = result["marked"]["full"]
        assert [five, five + two, five + two + rest, accepted] == [
            int(row[k]) for k in ("rejected_5", "rejected_2", "rejected", "accepted")
        ]
        assert [found[0], sum(found[:2]), sum(found[:3]), found[3]] == [
            int(row[k]) for k in ("found_5", "found_2", "found", "marked")
        ]


def test_the_old_rule_is_a_copy():
    text = Path(noaa_methods.checks_110.__file__).read_text(encoding="utf-8")
    assert "def review" in text
    assert checks.SCALE == noaa_methods.checks_110.SCALE
