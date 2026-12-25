"""The exam runs on small synthetic files here. Real lines need a download."""

import csv
import hashlib
import json
import struct
import tomllib
from itertools import chain
from pathlib import Path

import build_exam
import noaa_exam
import numpy as np
import pytest
from test_bathymetry_contract import frame

from sonar_integrity import checks


def edited(times, flags):
    out = struct.pack(">II", 12, 1) + b"GSF-v03.09\0\0"
    for time, row in zip(times, flags, strict=True):
        ping = struct.pack(">iiiih", time // 1000, time % 1000 * 10**6, 0, 0, len(row))
        ping += bytes(56 - len(ping)) + struct.pack(">I", 1 << 24 | 4) + bytes(4)
        ping += struct.pack(">I", 16 << 24 | len(row)) + bytes(int(v) for v in row)
        out += struct.pack(">III", len(ping), 1 << 31 | 2, 0) + ping
    return out


def survey(times, depths):
    out = frame(b"P", times[0] - 50, struct.pack("<ii", 0, 0) + bytes(10))
    for time, row in zip(times, depths, strict=True):
        beams = b"".join(
            struct.pack("<fff4xB3x", z, 0, i, 0) for i, z in enumerate(row)
        )
        fan = struct.pack("<HHfH10x", 0, 0, 0, len(row))
        out += frame(b"X", time, fan + beams)
    return out + frame(b"P", times[-1] + 50, struct.pack("<ii", 0, 9000) + bytes(10))


def test_rejected_and_accepted_soundings_are_counted(tmp_path):
    times = [1000 + 400 * i for i in range(40)]
    depths = np.full((40, 64), 100.0)
    flags = np.zeros((40, 64), int)
    depths[20, 30], flags[20, 30] = 80, 5  # rejected and far off
    depths[10, 12], flags[10, 12] = 103, 9  # rejected, 3% off
    flags[5, 5] = 1  # rejected although it fits
    depths[30, 40], flags[30, 40] = 80, 2  # far off but accepted
    raw = tmp_path / "line.all"
    raw.write_bytes(survey(times, depths))
    counts = noaa_exam.compare(raw, edited(times, flags))
    assert counts == [1, 1, 2, 2, 3, 2, 40 * 64 - 3, 1]
    with pytest.raises(ValueError, match="match by time"):
        noaa_exam.compare(raw, edited([t + 10**5 for t in times], flags))
    with pytest.raises(ValueError, match="number of beams"):
        noaa_exam.edited(edited([0, 400], [[0] * 5, [0] * 6]))


def test_list_and_checksum(tmp_path):
    with noaa_exam.LINES.open(encoding="utf-8", newline="") as stream:
        lines = list(csv.DictReader(stream))
    assert len({r["raw"] for r in lines}) == 127
    assert sum(r["use"] == "unseen" for r in lines) == 8
    for r in lines:
        for all_, part in (("rejected_5", "found_5"), ("rejected", "found")):
            assert int(r[part]) <= int(r[all_])
    (tmp_path / "x.gz").write_bytes(b"data")
    digest = hashlib.sha256(b"data").hexdigest()
    assert noaa_exam.fetch(tmp_path, "a/x.gz", digest).exists()
    with pytest.raises(ValueError, match="Checksum"):
        noaa_exam.fetch(tmp_path, "a/x.gz", "0" * 64)


def test_published_results_match_the_counts():
    demo = Path(__file__).parents[1] / "demo"
    tests = build_exam.tests()
    assert json.loads((demo / "exam.json").read_text())["tests"] == tests
    total = [sum(c) for c in zip(*chain(*tests.values()), strict=True)]
    about = (demo / "about.js").read_text(encoding="utf-8")
    source = Path(checks.__file__).read_bytes().replace(b"\r\n", b"\n")
    rule = hashlib.sha256(source).hexdigest()[:16]
    project = (demo.parent / "pyproject.toml").read_text(encoding="utf-8")
    version = tomllib.loads(project)["project"]["version"]
    assert f'version: "{version}"' in about
    assert f'rule: "{rule}"' in about
    assert f"lines: {sum(map(len, tests.values()))}," in about
    assert f"large: [{total[1]}, {total[0]}]" in about
    assert f"medium: [{total[3] - total[1]}, {total[2] - total[0]}]" in about
    assert f"more than {checks.STRAY} times" in about
    assert f"the {checks.NEAR} nearest" in about
    assert f"{100 * checks.STRAY * checks.FLOOR:.1f}% of the depth" in about
    assert f"{100 * checks.SHARE:.0f}% of the ping" in about
    assert f"more than {100 * checks.JUMP:.0f}% of the depth" in about
