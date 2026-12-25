"""Synthetic s7k files for the tests."""

import struct

import numpy as np


def record(kind, body, extra=b"", second=0.5, day=149, head=0, checksum=True):
    offset = 64 + len(body) if extra else 0
    size = 68 + len(body) + len(extra)
    frame = struct.pack(
        "<HHIIIIHHfBBHIIHHIHHIII",
        *(5, 60, 0xFFFF, size, offset, 1, 2017, day, second, 23, 59, 1),
        *(kind, 7125, 0, head, 0, int(checksum), 0, 0, 0, 0),
    )
    assert len(frame) == 64
    data = frame + body + extra
    return data + struct.pack("<I", sum(data) if checksum else 0)


def ping(
    depth, across, along=None, marks=None, lat=0.0, lon=0.001, heading=0.0, **more
):
    """One detection record. marks holds the detection flags and the quality."""
    n, wide = len(depth), more.pop("wide", 0)
    marks = marks or [(5, 3)] * n
    along = along or [0] * n
    body = struct.pack("<QIHIIBIff64x", 0, 1, 0, n, 22 + wide, 2, 0, 34482.0, 0)
    for i, mark in enumerate(marks):
        body += struct.pack("<HffIIf", i, 100, 0, *mark, 0) + bytes(wide)
    place = struct.pack("<fddf", 4e5, *np.deg2rad([lat, lon, heading]))
    extra = place + struct.pack("<Bfffff", 0, 0, 0, 0, 0, 0)
    for row in zip(depth, along, across, strict=True):
        extra += struct.pack("<5f", *row, 0, 0)
    return record(7027, body, b"" if more.pop("raw", False) else extra, **more)


START = record(7200, bytes(44))


def survey(rows=80, beams=64):
    rng = np.random.default_rng(3)
    p, b = np.indices((rows, beams))
    z = 60 + 0.1 * p + rng.normal(0, 0.05, p.shape)
    z[(abs(p - 40) < 5) & (abs(b - 30) < 5)] -= 4
    return START + b"".join(
        ping(z[i], b[i] - beams / 2, lat=i * 1e-5, second=i / 2, heading=20)
        for i in range(rows)
    )
