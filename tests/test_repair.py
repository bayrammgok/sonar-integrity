import json

import numpy as np
import pytest

from sonar_integrity import audit
from sonar_integrity.repair import bracket, classify, dfki_table, partition, prepare


def test_keep_all_and_split_only_on_incompatible_transition():
    rows = [
        {"flags": flags}
        for flags in (
            [],
            ["id_gap"],
            ["boundary", "repeat_image"],
            ["clock_order", "time_gap"],
            ["geometry_change"],
            ["gain_change"],
        )
    ]
    assert partition(rows) == 4
    assert [r["segment"] for r in rows] == [0, 0, 0, 1, 2, 3]


def test_no_extrapolation_or_gap_fill():
    rows = [
        {"time_ns": x}
        for x in (-1, 0, 1, 50_000_000, 50_000_001, 100_000_001, 100_000_002)
    ]
    result = bracket(np.array([0, 50_000_000, 100_000_001]), rows)
    assert result["bracketed_pings"] == 4
    assert [r["pose_before_ns"] for r in rows] == [
        None,
        0,
        0,
        50_000_000,
        None,
        100_000_001,
        None,
    ]


def test_no_filename_inference(tmp_path):
    data = {"source": "oculus", "input_sha256": "unknown", "rows": [{"flags": []}]}
    prepare(data, tmp_path / "line.bag", tmp_path, None)
    assert data["repair"]["profile"] == "segmentation only"
    assert not list(tmp_path.iterdir())


def test_known_stream_guards():
    assert classify(5, [0, 0, 1], [0, 0, 1, 0]) == "candidate_body"
    assert classify(6, [1, 1, 1], [0, 0, 0, 1]) == "other_stream"
    assert classify(5, [np.nan, 1, 1], [0, 0, 1, 0]) == "out_of_bounds"
    assert classify(5, [0, 0, 0], [0, 0, 0, 0]) == "invalid_rotation"
    with pytest.raises(ValueError):
        classify(5, [0, 0, 0], [0, 0, 0, 1])


def test_foreign_definition_refused(tmp_path):
    file = tmp_path / "unknown.py"
    file.write_text("raise SystemExit(123)")
    with pytest.raises(ValueError):
        dfki_table("unknown", file)


def test_isolated_output_and_manifest(tmp_path):
    out = tmp_path / "view"
    args = ["demo", "--repair", "--out", str(out)]
    audit.main(args)
    report = json.loads((out / "audit.json").read_text())
    assert report["repair"]["segments"] == 2
    assert len(report["rows"]) == 100
    for line in (out / "SHA256SUMS").read_text().splitlines():
        sha, name = line.split()
        assert audit.digest(out / name) == sha
    with pytest.raises(SystemExit):
        audit.main(args)


def test_interrupted_run_does_not_publish(tmp_path, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("simulated write failure")

    monkeypatch.setattr(audit, "save", fail)
    with pytest.raises(SystemExit):
        audit.main(["demo", "--repair", "--out", str(tmp_path / "view")])
    assert not list(tmp_path.iterdir())
