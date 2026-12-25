"""Soundings from Generic Sensor Format files, version 3.

Only the swath ping records are read. An odd beam flag means that an editor or
a filter rejected the sounding. Those soundings are left out.
"""

import struct

import numpy as np

from .kongsberg import geographic, turn

DEPTH, ACROSS, ALONG, FLAGS, SCALES = 1, 2, 3, 16, 100
USED = DEPTH, ACROSS, ALONG, FLAGS, SCALES


def require(valid):
    if not valid:
        raise ValueError("Unsupported or damaged GSF file")


def records(buf):
    """Yield the kind, start and end of every record."""
    at = 0
    while at < len(buf):
        require(at + 8 <= len(buf))
        size, word = struct.unpack_from(">II", buf, at)
        at += 8
        if word >> 31:  # the top bit announces a checksum
            require(at + 4 + size <= len(buf))
            total = struct.unpack_from(">I", buf, at)[0]
            at += 4
            if int(np.frombuffer(buf, np.uint8, size, at).sum()) % 2**32 != total:
                raise ValueError(f"Bad checksum at {at}")
        require(at + size <= len(buf))
        yield word & 0x3FFFFF, at, at + size
        at += size


def fields(buf, at, end):
    """Yield the kind, start and size of every part of a ping record."""
    while at + 4 <= end:
        word = struct.unpack_from(">I", buf, at)[0]
        at += 4
        size = word & 0xFFFFFF
        if at + size > end:
            # Some writers count a few bytes too many in the unused echo series.
            require(word >> 24 not in USED)
            return
        yield word >> 24, at, size
        at += size


def values(buf, place, beams, scale, signed):
    """Unpack one number per beam. Files store them in 1, 2 or 4 bytes."""
    at, size = place
    width = size // beams
    require(width in (1, 2, 4) and scale and scale[0] != 0)
    raw = np.frombuffer(buf, f">{'i' if signed else 'u'}{width}", beams, at)
    return raw / scale[0] - scale[1]


def pings(buf):
    """Yield origin, detections, beam position 0-1 and (ms, head, east, north)."""
    first = next(records(buf), None)
    require(first and buf[first[1] : first[1] + 7] == b"GSF-v03")
    scales, origin, transform = {}, None, None
    for kind, at, end in records(buf):
        if kind != 2:
            continue
        require(at + 56 <= end)
        seconds, nanos, lon, lat, beams = struct.unpack_from(">iiiih", buf, at)
        heading = np.deg2rad(struct.unpack_from(">H", buf, at + 30)[0] / 100)
        places = {}
        for name, start, size in fields(buf, at + 56, end):
            if name == SCALES:
                count = struct.unpack_from(">i", buf, start)[0]
                require(0 <= count and 4 + 12 * count <= size)
                for i in range(count):
                    row = struct.unpack_from(">Iii", buf, start + 4 + 12 * i)
                    scales[row[0] >> 24] = row[1:]
            else:
                places[name] = start, size
        lon, lat = lon / 1e7, lat / 1e7
        if beams < 1 or DEPTH not in places or ACROSS not in places:
            continue
        if abs(lat) > 90 or abs(lon) > 180:  # 91 and 181 stand for unknown
            continue
        depth = values(buf, places[DEPTH], beams, scales.get(DEPTH), False)
        across = values(buf, places[ACROSS], beams, scales.get(ACROSS), True)
        along = np.zeros(beams)
        if ALONG in places:
            along = values(buf, places[ALONG], beams, scales.get(ALONG), True)
        good = depth > 0
        if FLAGS in places:
            start, size = places[FLAGS]
            require(size >= beams)
            good &= np.frombuffer(buf, np.uint8, beams, start) % 2 == 0
        if origin is None:
            origin = lat, lon
            transform = geographic(*origin)
        x, y = transform.transform(lon, lat)
        heading -= turn(origin, lat, lon)
        c, s = np.cos(heading), np.sin(heading)
        points = np.c_[x + along * s + across * c, y + along * c - across * s, depth][
            good
        ]
        beam = np.arange(beams)[good] / beams
        yield origin, points, beam, (seconds * 1000 + nanos // 1000000, 0, x, y)
