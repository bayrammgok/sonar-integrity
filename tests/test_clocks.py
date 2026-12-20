import json

import numpy as np
import pytest

from sonar_integrity.clocks import compare, main, map_ns


def clocks():
    x = np.arange(120, dtype=np.int64) * 10**9
    return x + 1700000000000000001, x + 1700000000080000001 + np.arange(120) * 45000


def test_affine_clock():
    x, y = clocks()
    r = compare(x, y, anchor_budget_ms=0.01)
    assert r["held_out"] == 30
    assert r["apparent_ppm"] == pytest.approx(45)
    assert r["proposal"]["target_origin_ns"] == y[0]
    assert r["proposal"]["through_ns"] == x[-1]
    assert r["held_out_p95_ms"] < 1e-6
    assert compare(x, y)["proposal"] is None
    assert map_ns(r["proposal"], x[-1]) == y[-1]
    with pytest.raises(ValueError):
        map_ns(r["proposal"], x[-1] + 1)


def test_jitter_and_delayed_reset():
    x, y = clocks()
    y += np.random.default_rng(17).integers(-50000, 50000, size=len(y))
    r = compare(x, y, anchor_budget_ms=0.2)
    assert r["proposal"] and abs(r["apparent_ppm"] - 45) < 1
    y[-5:] += 5000000
    assert compare(x, y, anchor_budget_ms=0.2)["proposal"] is None


def test_mark_outlier_without_moving_clock():
    x, y = clocks()
    y[3] += 200000000
    r = compare(x, y, anchor_budget_ms=1)
    assert r["apparent_ppm"] == pytest.approx(45)
    assert r["proposal"] is None


def test_refuse_unordered():
    x, y = clocks()
    y[3] = y[2]
    y[5], y[6] = y[6], y[5]
    r = compare(x, y, anchor_budget_ms=1)
    assert r["target"]["duplicates"] == 1
    assert r["target"]["reversals"] == 1
    assert r["proposal"] is None
    assert compare(x[:10], x[:10], anchor_budget_ms=1)["proposal"] is None


def test_cli(tmp_path):
    x, y = clocks()
    table = tmp_path / "events.csv"
    table.write_text(
        "source_ns,target_ns\n"
        + "".join(f"{a},{b}\n" for a, b in zip(x, y, strict=True))
    )
    out = tmp_path / "result.json"
    args = ["anchors", str(table), "--budget-ms", "0.2", "--out", str(out)]
    main(args)
    assert json.loads(out.read_text())["proposal"]["source_origin_ns"] == x[0]
    with pytest.raises(SystemExit):
        main(args)
    with pytest.raises(SystemExit):
        main(["ros1", *args[1:]])


@pytest.mark.parametrize("budget", [0, -1, float("nan"), float("inf")])
def test_bad_budget(budget):
    with pytest.raises(ValueError):
        compare(*clocks(), anchor_budget_ms=budget)
