"""Soundings from Teledyne Reson s7k files that were logged by Teledyne PDS.

PDS adds the computed depth and position of every beam to the raw detection
record 7027. Files without that part hold only ranges and angles. They need the
sonar mounting and sound speed profile, so they are refused, not guessed.
"""

import struct
from datetime import date

import numpy as np

from .kongsberg import geographic, turn

FRAME = struct.Struct("<HHIIIIHHfBBHIIHHIH")
DETECTIONS = 7027


def require(valid):
    if not valid:
        raise ValueError("Unsupported or damaged s7k file")


def records(buf):
    """Yield the kind, start, end, extra part, head and time of every record."""
    at = 0
    while at < len(buf):
        require(at + 68 <= len(buf))
        _, skip, sync, size, extra, _, year, day, sec, hour, minute, *rest = (
            FRAME.unpack_from(buf, at)
        )
        kind, head, flags = rest[1], rest[4], rest[6]
        end = at + size
        require(sync == 0xFFFF and size >= 68 and end <= len(buf))
        if kind == DETECTIONS:
            require(4 + skip + 99 <= size - 4 and extra <= size - 4)
            total = struct.unpack_from("<I", buf, end - 4)[0]
            if flags & 1 and int(np.frombuffer(buf, "u1", size - 4, at).sum()) != total:
                raise ValueError(f"Bad checksum at {at}")
            require(1 <= day <= 366 and 0 <= sec < 60 and hour < 24 and minute < 60)
            days = date(max(year, 1), 1, 1).toordinal() + day
            time = ((days * 24 + hour) * 60 + minute) * 60000 + round(sec * 1000)
            yield at + 4 + skip, end - 4, extra and at + extra, head, time
        at = end


def pings(buf):
    """Yield origin, detections, beam position 0-1 and (ms, head, east, north)."""
    require(len(buf) >= 8 and buf[4:8] == b"\xff\xff\0\0")
    origin, transform, raw, start = None, None, 0, None
    for at, end, extra, head, time in records(buf):
        multi, beams, width = struct.unpack_from("<HII", buf, at + 12)
        place = at + 99
        require(beams <= 65535 and width >= 18)
        require(place + beams * width <= (extra or end))
        if not extra:
            raw += 1
            continue
        require(end - extra == 45 + 20 * beams)
        lat, lon, heading = struct.unpack_from("<ddf", buf, extra + 4)
        # PDS writes placeholders until the position and the compass are ready.
        if not (abs(lat) <= np.pi / 2 and abs(lon) <= np.pi and abs(heading) < 7):
            continue
        if not beams or lat == lon == 0:
            continue
        lat, lon = np.rad2deg([lat, lon]).tolist()
        fields = {"names": ["flags", "quality"], "formats": ["<u4", "<u4"]}
        found = np.frombuffer(
            buf,
            np.dtype({**fields, "offsets": [10, 14], "itemsize": width}),
            beams,
            place,
        )
        rows = np.frombuffer(buf, "<f4", 5 * beams, extra + 45).reshape(beams, 5)
        depth, along, across = rows[:, :3].T.astype(float)
        good = np.isfinite(depth + along + across) & (depth > 0)
        # A beam found the bottom by magnitude, by phase, or not at all. Quality
        # type 1 adds two tests of the sonar itself, brightness and colinearity.
        good &= found["flags"] & 3 != 0
        tested = (found["flags"] >> 2 & 127) == 1
        good &= ~tested | (found["quality"] & 3 == 3)
        if origin is None:
            origin, start = (lat, lon), time // 86400000 * 86400000
            transform = geographic(*origin)
        x, y = transform.transform(lon, lat)
        heading -= turn(origin, lat, lon)
        c, s = np.cos(heading), np.sin(heading)
        points = np.c_[x + along * s + across * c, y + along * c - across * s, depth]
        yield (
            origin,
            points[good],
            (np.arange(beams) / beams)[good],
            (time - start, head * 256 + multi, x, y),
        )
    if raw and origin is None:
        raise ValueError(
            "This s7k file holds raw ranges without depths. "
            "Open a file logged by Teledyne PDS, or export the line as GSF."
        )
