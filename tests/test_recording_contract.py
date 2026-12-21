"""Exercise real ROS1 serialization, DVL timing, ARIS and failure paths."""

import hashlib
import json

import numpy as np
import pytest
from PIL import Image
from rosbags.rosbag1 import Writer
from rosbags.typesys import Stores, get_typestore

from sonar_integrity import audit, clocks, records, repair
from sonar_integrity.core import risk, scores


def write_strings(tmp_path, topic, messages):
    path = tmp_path / "test.bag"
    store = get_typestore(Stores.ROS1_NOETIC)
    kind = "std_msgs/msg/String"
    with Writer(path) as writer:
        conn = writer.add_connection(topic, kind, typestore=store)
        for i, payload in enumerate(messages):
            msg = store.types[kind](json.dumps(payload))
            writer.write(
                conn,
                1700000000000000001 + i * 100000000,
                store.serialize_ros1(msg, kind),
            )
    return path


def velocity(i):
    return {
        "type": "velocity",
        "format": "json_v3.1",
        "time_of_validity": 100000 * i,
        "time_of_transmission": 100000 * i + (1200 if i else -50),
        "velocity_valid": i != 1,
    }


def test_dvl_microseconds_and_receipt_not_anchors(tmp_path):
    path = write_strings(
        tmp_path,
        "/dvl/json_data",
        [{"type": "position"}] + [velocity(i) for i in range(40)],
    )
    result = clocks.read_bag(path)
    assert result["dvl_internal"]["invalid_velocity"] == 1
    assert result["dvl_internal"]["negative"] == 1
    assert result["dvl_internal"]["tx_minus_validity_ms_p05_p50_p95"][
        1
    ] == pytest.approx(1.2)
    for src in ("transmission", "validity"):
        r = result["/dvl/json_data/" + src]
        assert r["source"]["median_ms"] == pytest.approx(100)
        assert r["proposal"] is None
    with pytest.raises(SystemExit):
        clocks.main(
            ["ros1", str(path), "--budget-ms", "1", "--out", str(tmp_path / "bad.json")]
        )


@pytest.mark.parametrize(
    "topic,payload,reason",
    [
        ("/other", {}, "No supported"),
        ("/dvl/json_data", {"type": "other"}, "No supported"),
        ("/dvl/json_data", dict(velocity(1), format="legacy"), "json_v3"),
        ("/dvl/json_data", dict(velocity(1), time_of_validity=1.2), "integer"),
        ("/dvl/json_data", dict(velocity(1), time_of_transmission=True), "integer"),
    ],
)
def test_clock_reader_rejects_missing_evidence(tmp_path, topic, payload, reason):
    path = write_strings(tmp_path, topic, [payload])
    with pytest.raises(ValueError, match=reason):
        clocks.read_bag(path)
    assert records.timing(path, []) == []
    with pytest.raises(ValueError, match="OculusPing"):
        list(records.oculus(path, "near"))


def test_aris_round_trip(tmp_path):
    path = tmp_path / "meta.csv"
    path.write_text(
        "FrameIndex,FrameTime,SamplesPerBeam,ReorderedSamples,SoundSpeed,SamplePeriod,SampleStartDelay,ReceiverGain\n"
        "0,100,4,1,1500,20,40,10\n1,200,4,1,1500,20,40,10\n"
    )
    folder = tmp_path / "aris_raw"
    folder.mkdir()
    image = folder / "0001.pgm"
    Image.fromarray(np.array([[0, 0], [60, 90], [50, 40], [0, 0]], np.uint8)).save(
        image
    )
    table = tmp_path / "table.csv"
    table.write_text("beam,center_deg\n0,-5\n1,5\n")
    out = tmp_path / "view"
    audit.main(
        [
            "aris",
            str(path),
            "--bearings",
            str(table),
            "--first",
            "1",
            "--last",
            "1",
            "--repair",
            "--out",
            str(out),
        ]
    )
    report = json.loads((out / "audit.json").read_text())
    [row] = report["rows"]
    assert row["frame_sha256"] == hashlib.sha256(image.read_bytes()).hexdigest()
    assert row["time_ns"] == 200000
    assert row["resolution_m"] == pytest.approx(0.015)
    assert row["origin_m"] == pytest.approx(0.03)
    assert row["base_hits"] == 2
    np.testing.assert_array_equal(
        records.read_table(out / "bearings.csv", "aris"), [[0, -5], [1, 5]]
    )
    for line in (out / "SHA256SUMS").read_text().splitlines():
        digest, name = line.split("  ")
        assert digest == hashlib.sha256((out / name).read_bytes()).hexdigest()


@pytest.mark.parametrize(
    "s", ["", "bad header", "beam,center_deg\n1,20", "beam,center_deg\n0,1,2"]
)
def test_bad_bearings(tmp_path, s):
    f = tmp_path / "angles.csv"
    f.write_text(s)
    with pytest.raises(ValueError):
        records.read_table(f, "aris")


@pytest.mark.parametrize("budget", [0, -1, np.nan, np.inf])
def test_invalid_clock_budget(budget):
    with pytest.raises(ValueError):
        clocks.compare([1], [1], anchor_budget_ms=budget)


@pytest.mark.parametrize("times", [[], [1.0], ["1"], [None]])
def test_invalid_timestamps(times):
    with pytest.raises(ValueError):
        clocks.relative(times)


@pytest.mark.parametrize("threshold", [-1, 0, 256, 40.5, np.nan])
def test_threshold_domain(threshold):
    with pytest.raises(ValueError):
        scores(np.ones((5, 3), np.uint8), 0.01, threshold)


@pytest.mark.parametrize("fraction", [0, -1, 1.01, np.nan])
def test_invalid_retention(fraction):
    with pytest.raises(ValueError):
        risk(np.ones(2), np.zeros(2), fraction)


@pytest.mark.parametrize("gap", [49999999, 50000000, 50000001])
def test_pose_support_boundary(gap):
    t = np.array([1, 1 + gap], np.int64)
    rows = [{"time_ns": x} for x in [0, 1, 2, 1 + gap, 2 + gap]]
    repair.bracket(t, rows)
    assert [a["pose_before_ns"] for a in rows] == [
        None,
        1,
        1 if gap <= 50000000 else None,
        1 + gap,
        None,
    ]


@pytest.mark.parametrize(
    "flag",
    [
        "clock_order",
        "receipt_order",
        "mode_change",
        "gain_change",
        "id_order",
        "time_gap",
        "geometry_change",
        "boundary",
        "id_gap",
        "constant",
        "repeat_image",
        "high_rail",
        "no_hits",
    ],
)
def test_segment_policy_idempotent(flag):
    rows = [{"index": i, "flags": [flag] if i == 1 else []} for i in range(3)]
    split = flag not in {
        "boundary",
        "id_gap",
        "constant",
        "repeat_image",
        "high_rail",
        "no_hits",
    }
    for _ in range(2):
        assert repair.partition(rows) == 1 + split
        assert [r["segment"] for r in rows] == [0, int(split), int(split)]
        assert rows[1]["break_before"] == (flag if split else "")
