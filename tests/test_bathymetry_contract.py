"""Small independently constructed records exercise the documented subset."""

import struct

import numpy as np
import pytest

from sonar_integrity import kongsberg, survey


def frame(kind, t, payload, date=20200501):
    data = struct.pack("<BcHIIHH", 2, kind, 2040, date, t, 1, 1) + payload
    return (
        struct.pack("<I", len(data) + 3)
        + data
        + struct.pack("<BH", 3, sum(data[1:]) % 65536)
    )


def line(t=150, heading=0, end=200, east=(0, 0), date=20200501):
    nav = b"".join(
        frame(b"P", stamp, struct.pack("<ii", 0, round(lon * 1e7)) + bytes(10))
        for stamp, lon in zip((100, end), east, strict=True)
    )
    beams = b"".join(
        struct.pack("<fff4xB3x", z, 3, 4, flag)
        for z, flag in [(10, 0), (20, 127), (30, 128), (-2, 0), (float("nan"), 0)]
    )
    return nav + frame(
        b"X", t, struct.pack("<HHfH10x", heading, 0, 1.25, 5) + beams, date
    )


@pytest.mark.parametrize(
    "heading,xy", [(0, (3, 4)), (9000, (4, -3)), (18000, (-3, -4)), (27000, (-4, 3))]
)
def test_frame_rotation_depth_and_filter(heading, xy):
    [(origin, points)] = kongsberg.all_frames(line(heading=heading))
    assert origin == (0, 0)
    np.testing.assert_allclose(points, [[*xy, 11.25], [*xy, 21.25]], atol=1e-8)


@pytest.mark.parametrize("t", [99, 100, 150, 200, 201])
def test_navigation_bracket(t):
    frames = list(kongsberg.all_frames(line(t=t, east=(0, 0.001))))
    if t < 100 or t > 200:
        assert not frames
    else:
        assert frames[0][1][0, 0] == pytest.approx(3 + 111.319490793 * (t - 100) / 100)


@pytest.mark.parametrize("east", [(179.999, -179.999), (-179.999, 179.999)])
def test_short_crossing_at_date_line(east):
    [(_, pts)] = kongsberg.all_frames(line(east=east))
    assert pts[0, 0] - 3 == pytest.approx(np.sign(east[0]) * 111.319490793)


def test_line_across_midnight(tmp_path):
    late, early = 86399900, 100
    position = [
        struct.pack("<ii", 0, round(lon * 1e7)) + bytes(10) for lon in (0, 0.001)
    ]
    fan = struct.pack("<HHfH10x", 0, 0, 1.25, 1) + struct.pack("<fff4xB3x", 10, 0, 0, 0)
    raw = (
        frame(b"P", late, position[0], 20201231)
        + frame(b"P", early, position[1], 20210101)
        + frame(b"X", late + 50, fan, 20201231)
        + frame(b"X", early - 50, fan, 20210101)
    )
    pings = list(kongsberg.all_pings(raw))
    assert [p[3][0] for p in pings] == [86399950, 86400050]
    east = [p[1][0, 0] for p in pings]
    assert east == pytest.approx([111.319490793 * f for f in (0.25, 0.75)])


@pytest.mark.parametrize(
    "bad", ["date", "reversal", "duplicate", "checksum", "longitude", "early"]
)
def test_reject_invalid_all(tmp_path, bad):
    raw = {
        "date": line(date=20200502),
        "reversal": line(end=90),
        "duplicate": line(end=100),
        "checksum": line()[:-2] + bytes(2),
        "longitude": line(east=(0, 190)),
        "early": line(t=42),
    }[bad]
    path = tmp_path / "survey.all"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        survey.load(path)


def mrz(version=3, partition=1, rx_size=32, info_size=152, stride=120):
    data = bytearray(36 + 152 + 32 + 4 * 120 + 4)
    struct.pack_into("<I4sB", data, 0, len(data), b"#MRZ", version)
    struct.pack_into("<HHHH", data, 20, partition, 1, 12, 7)
    struct.pack_into("<H", data, 36, info_size)
    struct.pack_into("<f", data, 36 + 108, 1.5)
    struct.pack_into("<dd", data, 36 + 124, 0, 0)
    struct.pack_into("<HHHH", data, 188, rx_size, 4, 3, stride)
    for j, (kind, method, z) in enumerate(
        [(0, 1, 10), (0, 1, 15), (1, 1, 10), (0, 0, 10)]
    ):
        i = 220 + 120 * j
        struct.pack_into("BB", data, i + 3, kind, method)
        struct.pack_into("<fff", data, i + 88, 0, 0.001 * j, z)
    struct.pack_into("<I", data, len(data) - 4, len(data))
    return bytes(data)


@pytest.mark.parametrize("version", [0, 2, 3])
def test_mrz_projection_and_waterline(version):
    [(origin, points)] = kongsberg.kmall_frames(mrz(version))
    assert origin == (0, 0)
    np.testing.assert_allclose(points, [[0, 0, 8.5], [111.31949, 0, 13.5]], atol=1e-4)


@pytest.mark.parametrize(
    "raw",
    [
        mrz(1),
        mrz(4),
        mrz(partition=2),
        mrz(stride=110),
        mrz(rx_size=16),
        mrz(2, rx_size=0),
        mrz(0, info_size=20),
        mrz()[:-1],
        mrz()[:-4] + bytes(4),
    ],
)
def test_invalid_mrz(raw, tmp_path):
    path = tmp_path / "survey.kmall"
    path.write_bytes(raw)
    with pytest.raises(ValueError):
        survey.load(path)


@pytest.mark.parametrize("lon", [181, -181, float("nan"), float("inf")])
def test_mrz_checks_every_position(lon):
    raw = bytearray(mrz())
    struct.pack_into("<d", raw, 36 + 132, lon)
    with pytest.raises(ValueError):
        list(kongsberg.kmall_frames(mrz() + raw))


@pytest.mark.parametrize("tail", [b"a", b"abc"])
def test_truncated_length(tail):
    with pytest.raises(ValueError):
        list(kongsberg.all_frames(line() + tail))
    with pytest.raises(ValueError):
        list(kongsberg.kmall_frames(mrz() + tail))


@pytest.mark.parametrize("seed", range(5))
def test_grid_conserves_returns_and_holes(seed):
    rng = np.random.default_rng(seed)
    a = rng.uniform([0, 0, 1], [12, 16, 100], (125, 3))
    pts = np.column_stack((a, np.arange(len(a))))
    layers, x, y, h = survey.surface(pts, 1.25, "mean")
    cells = {}
    for east, north, depth in a:
        key = int((y - north) / h + 0.5), int((east - x) / h + 0.5)
        cells.setdefault(key, []).append(depth)
    grid = layers["mean"]
    assert np.isfinite(grid).sum() == len(cells)
    for index, depths in cells.items():
        assert grid[index] == pytest.approx(sum(depths) / len(depths))
    moved = pts + [121, -34, 2, 0]
    other, xx, yy, _ = survey.surface(moved[::-1], h, "mean")
    np.testing.assert_allclose(other["mean"], grid + 2)
    assert (xx, yy) == pytest.approx((x + 121, y - 34))
