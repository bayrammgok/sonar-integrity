import numpy as np
import pytest
from gsf_example import START, ping, record, survey

from sonar_integrity import checks, gsf
from sonar_integrity.kongsberg import EARTH, geographic
from sonar_integrity.survey import compare_line, load_line


@pytest.mark.parametrize(
    "heading, xy", [(0, (3, 4)), (90, (4, -3)), (180, (-3, -4)), (270, (-4, 3))]
)
@pytest.mark.parametrize("width", "HI")
def test_rotation_flags_and_widths(heading, xy, width):
    """Even flags are kept, odd flags are not."""
    flags = [0, 5, 2, 1]
    data = START + ping(
        [10, 20, 30, 40], [3] * 4, [4] * 4, flags, heading=heading, width=width
    )
    [(origin, points, beam, (time, *_))] = gsf.pings(data)
    assert origin == (0, 0) and time == 1000500
    np.testing.assert_allclose(points, [[*xy, 10], [*xy, 30]], atol=1e-8)
    np.testing.assert_allclose(beam, [0, 0.5])


def test_scales_carry_over_and_unknown_positions_are_skipped():
    data = START + ping([10, 20], [1, 2])
    data += record(6, b"a comment") + ping([10, 20], [1, 2], lat=91)
    data += ping([11, 21], [1, 2], lon=0.001, scales=False, checksum=True)
    first, second = gsf.pings(data)
    np.testing.assert_allclose(second[1][:, 2], [11, 21])
    np.testing.assert_allclose(second[1][:, 0] - first[1][:, 0], 111.31949, atol=1e-4)


def test_long_echo_series_is_ignored():
    assert len(list(gsf.pings(START + ping([10, 20], [1, 2], echo=3)))) == 1


@pytest.mark.parametrize(
    "data",
    [
        record(1, b"GSF-v02.02\0\0") + ping([10, 20], [1, 2]),
        START + ping([10, 20], [1, 2], scales=False),
        (START + ping([10, 20], [1, 2]))[:-3],
        b"",
    ],
)
def test_refuses_other_versions_and_damage(data):
    with pytest.raises(ValueError, match="Unsupported or damaged GSF"):
        list(gsf.pings(data))


def test_bad_checksum():
    data = bytearray(START + ping([10, 20], [1, 2], checksum=True))
    data[-1] ^= 1
    with pytest.raises(ValueError, match="checksum"):
        list(gsf.pings(bytes(data)))


def test_truncated_file_is_reported(tmp_path, capsys):
    (tmp_path / "line.gsf").write_bytes(survey()[:-7])
    assert checks.main([str(tmp_path)]) == 1
    assert "line.gsf" in capsys.readouterr().out


def test_line_and_cleaned_copy(tmp_path):
    raw, edited = tmp_path / "raw.gsf", tmp_path / "edited.gsf"
    raw.write_bytes(survey())
    edited.write_bytes(survey(lambda p, b: (abs(p - 40) < 5) & (abs(b - 30) < 5)))
    points, origin, _ = load_line(raw)
    assert len(points) == 80 * 64 and origin == (0, 0)
    found, removed, *_ = compare_line(raw, edited)
    assert removed.sum() == 81 and [g["soundings"] for g in found] == [81]


def test_header_with_checksum():
    data = record(1, b"GSF-v03.09\0\0", checksum=True) + ping([10, 20], [1, 2])
    assert len(list(gsf.pings(data))) == 1


def test_damaged_cleaned_copy(tmp_path):
    raw, edited = tmp_path / "raw.gsf", tmp_path / "edited.gsf"
    raw.write_bytes(survey())
    edited.write_bytes(survey()[:-7])
    with pytest.raises(ValueError):
        compare_line(raw, edited)


@pytest.mark.parametrize("lat, lon", [(67, 0.4), (-72, -0.6), (20, 0.2), (0, 0.2)])
def test_outer_beams_keep_their_place_far_from_the_origin(lat, lon):
    """Compare with the direct geodesic from the ship, which needs no plane."""
    data = START + ping([1000, 1000], [0, 0], lat=lat, width="I")
    data += ping(
        [1000, 1000], [-3000, 3000], [50, 50], lat=lat, lon=lon, heading=30, width="I"
    )
    _, (origin, points, *_) = gsf.pings(data)
    found = geographic(*origin).transform(*points[:, :2].T, direction="INVERSE")
    side = np.rad2deg(np.arctan2([-3000, 3000], 50))
    *true, _ = EARTH.fwd([lon] * 2, [lat] * 2, 30 + side, [np.hypot(3000, 50)] * 2)
    assert EARTH.inv(*found, *true)[2] == pytest.approx([0, 0], abs=0.1)
