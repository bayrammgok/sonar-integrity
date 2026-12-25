"""Depth datagrams from before about 2008, in both byte orders."""

import struct

import numpy as np
import pytest

from sonar_integrity import kongsberg


def frame(order, kind, t, payload, model=1002):
    data = struct.pack(order + "BcHIIHH", 2, kind, model, 20040514, t, 1, 1) + payload
    end = struct.pack(order + "BH", 3, sum(data[1:]) % 65536)
    return struct.pack(order + "I", len(data) + 3) + data + end


def old_line(order, beams, draft=125, steps=0, heading=0, model=1002):
    nav = [
        frame(order, b"P", t, struct.pack(order + "ii", 0, 0) + bytes(10), model)
        for t in (100, 200)
    ]
    head = struct.pack(order + "HHHBBBBH", heading, 0, draft, 5, len(beams), 2, 10, 0)
    kind = "H" if model in (120, 300) else "h"
    rows = b"".join(
        struct.pack(order + kind + "hh9xB", z, y, x, n) for z, y, x, n in beams
    )
    depth = frame(order, b"D", 150, head + rows + struct.pack("b", steps), model)
    return nav[0] + depth + nav[1]


@pytest.mark.parametrize("order", "<>")
def test_scale_sides_and_beam_numbers(order):
    data = old_line(order, [(1000, 30, 40, 2), (2000, -30, 40, 5)])
    [(_, points, place, _)] = kongsberg.all_pings(data)
    np.testing.assert_allclose(points, [[3, 4, 21.25], [-3, 4, 41.25]], atol=1e-6)
    np.testing.assert_allclose(place, [0.2, 0.8])


def test_heading_and_deep_transducer():
    data = old_line(">", [(1000, 30, 40, 1)], steps=1, heading=9000)
    [(_, points, *_)] = kongsberg.all_pings(data)
    np.testing.assert_allclose(points, [[4, -3, 20 + 656.61]], atol=1e-4)


def test_deep_sonar_uses_the_sign_bit():
    [(_, points, *_)] = kongsberg.all_pings(
        old_line(">", [(50000, 0, 0, 1)], model=120)
    )
    assert points[0, 2] == pytest.approx(1001.25)


@pytest.mark.parametrize("beam", [0, 6])
def test_beam_number_outside_the_ping(beam):
    with pytest.raises(ValueError):
        list(kongsberg.all_pings(old_line("<", [(1000, 0, 0, beam)])))


def test_every_cut_is_refused():
    data = old_line(">", [(1000, 30, 40, 2)])
    for size in range(len(data)):
        with pytest.raises(ValueError):
            list(kongsberg.all_pings(data[:size]))
