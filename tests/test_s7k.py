import numpy as np
import pytest
from s7k_example import START, ping, record, survey

from sonar_integrity import checks, s7k
from sonar_integrity.survey import load_line


@pytest.mark.parametrize(
    "heading, xy", [(0, (3, 4)), (90, (4, -3)), (180, (-3, -4)), (270, (-4, 3))]
)
@pytest.mark.parametrize("wide", [0, 12])
def test_rotation_and_rejected_beams(heading, xy, wide):
    """Beams without a detection and beams that failed a sonar test are left out."""
    marks = [(5, 3), (0, 0), (5, 1), (6, 2), (4, 3), (7, 3), (1, 0)]
    depth = [10, 20, 30, 40, 50, 60, 70]
    data = START + ping(depth, [3] * 7, [4] * 7, marks, heading=heading, wide=wide)
    [(origin, points, beam, (time, *_))] = s7k.pings(data)
    np.testing.assert_allclose(origin, (0, 0.001), atol=1e-12)
    assert time == (23 * 60 + 59) * 60000 + 500
    np.testing.assert_allclose(points[:, 2], [10, 60, 70])
    np.testing.assert_allclose(points[:, :2], [xy] * 3, atol=1e-6)
    np.testing.assert_allclose(beam, [0, 5 / 7, 6 / 7])


def test_midnight_heads_and_placeholders():
    data = START + ping([10], [1]) + ping([9], [1], heading=3.7e6)
    data += ping([9], [1], lon=0) + ping([9], [1], lat=100)
    data += ping([11], [1], day=150, head=1)
    first, second = s7k.pings(data)
    assert second[3][0] - first[3][0] == 86400000
    assert (first[3][1], second[3][1]) == (0, 256)


def test_unusable_depths_are_left_out():
    data = START + ping([np.nan, -1, 0, 8], [1, 1, 1, 1])
    [(_, points, *_)] = s7k.pings(data)
    np.testing.assert_allclose(points[:, 2], [8])


def test_raw_ranges_are_refused_with_a_reason(tmp_path, capsys):
    (tmp_path / "raw.s7k").write_bytes(START + ping([10], [1], raw=True))
    assert checks.main([str(tmp_path)]) == 1
    assert "raw ranges without depths" in capsys.readouterr().out


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"GSF-v03.09",
        survey()[:-7],
        START + bytes(100),
        START + record(7027, bytes(20)),
        START + ping([10], [1], day=0),
    ],
)
def test_refuses_damage(data):
    with pytest.raises(ValueError, match="Unsupported or damaged s7k"):
        list(s7k.pings(data))


def test_checksum_counts_only_where_it_is_used():
    good = START + ping([10], [1], checksum=False)
    other = bytearray(record(7610, bytes(8)))
    other[-1] ^= 1
    assert len(list(s7k.pings(good + bytes(other)))) == 1
    bad = bytearray(START + ping([10], [1]))
    bad[-30] ^= 1
    with pytest.raises(ValueError, match="checksum"):
        list(s7k.pings(bytes(bad)))


def test_opens_as_a_line(tmp_path):
    path = tmp_path / "line.S7K"
    path.write_bytes(survey())
    points, _, line = load_line(path)
    assert len(points) == 80 * 64 and len(line[2]) == 80
