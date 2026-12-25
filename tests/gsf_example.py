"""Synthetic GSF files for the tests."""

import struct

import numpy as np


def record(kind, body, checksum=False):
    body += bytes(-len(body) % 4)
    if checksum:
        head = struct.pack(">III", len(body), kind | 1 << 31, sum(body))
        return head + body
    return struct.pack(">II", len(body), kind) + body


def part(kind, body):
    return struct.pack(">I", kind << 24 | len(body)) + body


def ping(
    depth,
    across,
    along=None,
    flags=None,
    time=1000,
    lon=0.0,
    lat=0.0,
    heading=0.0,
    width="H",
    scales=True,
    echo=0,
    checksum=False,
):
    """One swath record. Depths are stored in cm with an offset of 5 m."""
    n = len(depth)
    body = struct.pack(
        ">iiiihh", time, 500000000, *map(round, (lon * 1e7, lat * 1e7)), n, 0
    )
    body += bytes(10) + struct.pack(">H", round(heading * 100)) + bytes(24)
    assert len(body) == 56
    if scales:
        rows = [(1, 100, -5), (2, 10, 0), (3, 10, 0)]
        table = b"".join(struct.pack(">Iii", k << 24, m, o) for k, m, o in rows)
        body += part(100, struct.pack(">i", 3) + table)
    raw = [round((z - 5) * 100) for z in depth]
    body += part(1, struct.pack(f">{n}{width}", *raw))
    signed = f">{n}{width.lower()}"
    body += part(2, struct.pack(signed, *(round(v * 10) for v in across)))
    if along is not None:
        body += part(3, struct.pack(signed, *(round(v * 10) for v in along)))
    if flags is not None:
        body += part(16, bytes(map(int, flags)))
    if echo:  # declares more bytes than the record holds
        body += struct.pack(">I", 21 << 24 | 8 + echo) + bytes(8)
    return record(2, body, checksum)


START = record(1, b"GSF-v03.09\0\0")


def survey(rejected=None, rows=80, beams=64, start=1000):
    """A rough slope with a raised block. rejected says which soundings to flag."""
    rng = np.random.default_rng(3)
    p, b = np.indices((rows, beams))
    z = 60 + 0.1 * p + rng.normal(0, 0.05, p.shape)
    z[(abs(p - 40) < 5) & (abs(b - 30) < 5)] -= 4
    flags = np.zeros(p.shape, int) if rejected is None else rejected(p, b) * 5
    return START + b"".join(
        ping(z[i], b[i] - beams / 2, flags=flags[i], time=start + i, lat=i * 1e-5)
        for i in range(rows)
    )
