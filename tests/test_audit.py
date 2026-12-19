import json

import numpy as np
import pytest

from sonar_integrity.audit import main
from sonar_integrity.inspection import inspect
from sonar_integrity.records import Ping, demo, read_table


def frame(n, ns):
    return Ping(
        n,
        ns,
        np.array([[0, 0], [50, 0], [60, 0], [0, 80], [0, 80]], np.uint8),
        0.01,
        np.array([-50.0, 30.0]),
    )


def test_asymmetric_layout_and_border():
    p = frame(1, 0)
    result = inspect([p], 40, 100)
    assert result["levels"][0]["first"] == 1
    assert result["levels"][0]["hits"] == 2
    assert result["levels"][1]["selected"] == 0
    assert result["rows"][0]["outside_grid"] == 1
    p.image = p.image.T
    with pytest.raises(ValueError):
        inspect([p])


def test_duplicate_and_clock():
    series = [frame(i, t) for i, t in [(2, 1), (3, 2), (3, 2), (7, 3), (8, 15)]]
    series[2].gain = 9
    series[3].resolution = 0.02
    events = [set(r["flags"]) for r in inspect(series)["rows"]]
    assert {"id_order", "clock_order", "repeat_image", "gain_change"} <= events[2]
    assert {"geometry_change", "id_gap"} <= events[3]
    assert "time_gap" in events[-1]


def test_demo_output(tmp_path):
    args = ["demo", "--out", str(tmp_path)]
    main(args)
    data = json.loads((tmp_path / "audit.json").read_text())
    assert data["pings"] == 100 and data["rows"][64]["flags"] == ["time_gap"]
    assert "high_rail" in data["rows"][75]["flags"]
    assert "__REPORT__" not in (tmp_path / "index.html").read_text(encoding="utf8")
    assert len((tmp_path / "pings.csv").read_text().splitlines()) == 101
    with pytest.raises(SystemExit):
        main(args)


def test_unknown_calibration():
    p = frame(1, 1)
    p.bearings = None
    assert inspect([p])["rows"][0]["outside_grid"] is None


@pytest.mark.parametrize("b", [[1, 1], [0, np.nan], [2, 4, 5], [-181, 0]])
def test_reject_bad_angles(b):
    p = frame(1, 1)
    p.bearings = np.array(b)
    with pytest.raises(ValueError, match="bearings"):
        inspect([p])


def test_bad_file(tmp_path):
    p = tmp_path / "beams.csv"
    p.write_text("beam,center_deg\n1,0\n0,1\n")
    with pytest.raises(ValueError, match="zero-based"):
        read_table(p, "aris")


def test_ties_and_percentile():
    from sonar_integrity.core import scores

    all_cost = np.concatenate([scores(p.image, p.resolution)[1] for p in demo()])
    level = inspect(demo())["levels"][0]
    assert level["selected"] == sum(all_cost >= np.percentile(all_cost, 75))


def test_sovis_time(tmp_path):
    import io

    pa = pytest.importorskip("pyarrow")
    pq = pytest.importorskip("pyarrow.parquet")
    image = pytest.importorskip("PIL.Image")
    from sonar_integrity.records import sovis

    raw = io.BytesIO()
    image.fromarray(frame(1, 0).image).save(raw, format="PNG")
    file = tmp_path / "test.parquet"
    pq.write_table(
        pa.table(
            {
                "sonar": [{"bytes": raw.getvalue()}],
                "sonar_mode": [1],
                "sonar_ping_id": [12],
                "sonar_timestamp_utc": pa.array(
                    [1720600000001], type=pa.timestamp("ms", tz="UTC")
                ),
                "sonar_gain_percent": [80],
                "sonar_range_resolution_m": [0.01],
            }
        ),
        file,
    )
    assert next(sovis(file, None)).ns == 1720600000001000000


def test_aris_timing(tmp_path):
    image = pytest.importorskip("PIL.Image")
    from sonar_integrity.records import aris

    folder = tmp_path / "aris_raw"
    folder.mkdir()
    image.fromarray(frame(1, 0).image).save(folder / "0001.pgm")
    file = tmp_path / "meta.csv"
    file.write_text(
        "FrameIndex,SamplesPerBeam,ReorderedSamples,SoundSpeed,FrameTime,SamplePeriod,SampleStartDelay,ReceiverGain\n1,5,1,1500,1000,4,900,10\n"
    )
    ping = next(aris(file, None, 1, 1))
    assert (
        ping.ns == 1000000
        and ping.origin == pytest.approx(0.675)
        and ping.resolution == pytest.approx(0.003)
    )
