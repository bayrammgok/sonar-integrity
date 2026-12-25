"""Supported Kongsberg bottom detections in a local metric frame."""

import struct
from datetime import date

import numpy as np
from pyproj import Geod, Transformer

EARTH = Geod(ellps="WGS84")


def require(valid):
    if not valid:
        raise ValueError("Unsupported or damaged Kongsberg layout")


def modern(p, order):
    """Rewrite a position or an older depth datagram in the current layout.

    Sonars before about 2008 store whole numbers, scaled per ping, and list only
    the valid beams. Some of these files are big-endian.
    """
    model, *head = struct.unpack_from(order + "HIIHH", p, 2)
    start = p[:2] + struct.pack("<HIIHH", model, *head)
    if p[1] == ord("P"):
        place = struct.unpack_from(order + "ii", p, 16)
        return start + struct.pack("<ii", *place) + p[24:]
    heading, speed, draft, beams, valid, dz, dxy = struct.unpack_from(
        order + "HHHBBBB", p, 16
    )
    require(28 + 16 * valid <= len(p) - 4 and valid <= beams)
    # The two deep sonars use the sign bit for depths beyond 32,767 steps.
    depth = "u2" if model in (120, 300) else "i2"
    names = ["depth", "across", "along", "skip", "beam"]
    kinds = [order + depth, order + "i2", order + "i2", "V9", "u1"]
    old = np.frombuffer(p, list(zip(names, kinds, strict=True)), valid, 28)
    require(np.all((old["beam"] >= 1) & (old["beam"] <= beams)))
    rows = np.zeros(beams, "<f4,<f4,<f4,<u2,u1,i1,u1,i1,<i2")
    rows["f6"] = 128  # not detected, unless listed
    slot = old["beam"] - 1
    rows["f0"][slot] = old["depth"] * (dz / 100)
    rows["f1"][slot] = old["across"] * (dxy / 100)
    rows["f2"][slot] = old["along"] * (dxy / 100)
    rows["f6"][slot] = 0
    # Whole 655.36 m steps of the transducer depth are counted apart.
    offset = struct.unpack_from("b", p, 28 + 16 * valid)[0]
    draft = (draft + 65536 * offset) / 100
    info = struct.pack("<HHfHHf4x", heading, speed, draft, beams, valid, 0)
    return start[:1] + b"X" + start[2:] + info + rows.tobytes() + p[-3:]


def read(buf):
    records = {}
    i = 0
    order = "<"
    if len(buf) > 4 and int.from_bytes(buf[:4], "little") > 2**24:
        order = ">"
    while i < len(buf):
        require(i + 4 <= len(buf))
        size = struct.unpack_from(order + "I", buf, i)[0]
        p = buf[i + 4 : i + 4 + size]
        if (
            size < 16
            or len(p) != size
            or p[0] != 2
            or p[-3] != 3
            or sum(p[1:-3]) % 65536 != struct.unpack(order + "H", p[-2:])[0]
        ):
            raise ValueError(f"Bad datagram at {i}")
        if p[1] in b"PXD":
            require(size >= {80: 27, 88: 39, 68: 32}[p[1]])
            records.setdefault(chr(p[1]), []).append(p)
        i += 4 + size
    if "X" not in records and "D" in records:
        records["X"] = [modern(p, order) for p in records["D"]]
        records["P"] = [modern(p, order) for p in records.get("P", [])]
    else:
        require(order == "<")
    require(len(records.get("P", [])) >= 2 and records.get("X"))
    return records


def day_number(record):
    stamp = struct.unpack_from("<I", record, 4)[0]
    return date(stamp // 10000, stamp // 100 % 100, stamp % 100).toordinal()


def geographic(lat, lon):
    return Transformer.from_crs(
        4326,
        f"+proj=aeqd +lat_0={lat} +lon_0={lon} +ellps=WGS84 +units=m",
        always_xy=True,
    )


def turn(origin, lat, lon):
    """Radians between true north at a position and north of the local plane.

    Meridians meet at the poles, so this grows with the distance from the
    origin and with the latitude. Subtract it from a true heading.
    """
    start, back, _ = EARTH.inv(origin[1], origin[0], lon, lat)
    return np.deg2rad((back - start) % 360 - 180)


def all_pings(buf):
    """Yield origin, detections, beam position 0-1 and (ms, head, east, north)."""
    data = read(buf)
    require(data["P"] and data["X"])
    # Milliseconds restart at midnight. Count on from the first day instead.
    days = {p[4:8]: day_number(p) for p in data["P"] + data["X"]}
    first = min(days.values())
    require(max(days.values()) - first <= 1)

    def clock(p):
        return struct.unpack_from("<I", p, 8)[0] + (days[p[4:8]] - first) * 86400000

    nav = np.array([(clock(o), *struct.unpack_from("<ii", o, 16)) for o in data["P"]])
    nav = nav.astype(float)
    nav[:, 1:] /= [2e7, 1e7]
    require(np.all(np.diff(nav[:, 0]) > 0))
    require(np.all(np.abs(nav[:, 1:]) <= [90, 180]))
    # Interpolate along the short arc across the antimeridian.
    longitude = np.unwrap(nav[:, 2], period=360.0)
    tr = geographic(*nav[0, 1:])
    for rec in data["X"]:
        t = clock(rec)
        if not nav[0, 0] <= t <= nav[-1, 0]:
            continue
        lon, lat = (np.interp(t, nav[:, 0], v) for v in (longitude, nav[:, 1]))
        x, y = tr.transform(lon, lat)
        hd, _, draft, k = struct.unpack_from("<HHfH", rec, 16)
        require(36 + 20 * k <= len(rec) - 3)
        h = np.deg2rad(hd / 100) - turn(nav[0, 1:], lat, lon)
        v = np.frombuffer(rec, "<f4,f4,f4,u2,u1,i1,u1,i1,i2", k, 36)
        d, r, a = [v["f" + str(i)].astype(float) for i in range(3)]
        keep = (v["f6"] < 128) & (d > 0) & np.isfinite(d + r + a)
        yield (
            (float(nav[0, 1]), float(nav[0, 2])),
            np.c_[
                x + a * np.sin(h) + r * np.cos(h),
                y + a * np.cos(h) - r * np.sin(h),
                d + draft,
            ][keep],
            (np.arange(k) / max(k, 1))[keep],
            (t, struct.unpack_from("<H", rec, 14)[0], x, y),
        )


def all_frames(buf):
    return (record[:2] for record in all_pings(buf))


def kmall_pings(buf):
    """Yield origin, detections, beam position 0-1 and (ms, fan, east, north)."""
    offset = 0
    tr = None
    fmt = "<2H1f6B1H11f2h2B1H1I3f2H1f2H6f4B"
    while offset < len(buf):
        start = offset
        require(start + 20 <= len(buf))
        size, kind, version, _, _, sec, ns = struct.unpack_from("<I4sBBHII", buf, start)
        offset += size
        require(
            size >= 24
            and offset <= len(buf)
            and struct.unpack_from("<I", buf, offset - 4)[0] == size
        )
        if kind != b"#MRZ":
            continue
        require(
            size >= 40
            and version in (0, 2, 3)
            and struct.unpack_from("<HH", buf, start + 20) == (1, 1)
        )
        common, _counter = struct.unpack_from("<HH", buf, start + 24)
        i = start + 24 + common
        require(common >= 12 and i + 140 <= offset - 4)
        fields = struct.unpack_from(fmt, buf, i)
        require(fields[0] >= 140)
        lat, lon = struct.unpack_from("<dd", buf, i + struct.calcsize(fmt))
        require(abs(lat) <= 90 and abs(lon) <= 180)
        if not tr:
            tr = geographic(lat, lon)
            origin = (lat, lon)
        j = i + fields[0] + fields[33] * fields[34]
        require(j + 32 <= offset - 4)
        rx = struct.unpack_from("<4H4f4H", buf, j)
        require(rx[0] >= 32)
        if version == 3:
            require(fields[0] == 152 and rx[0] == 32 and rx[3] == 120)
        j += rx[0] + rx[10] * rx[11]
        require(rx[3] >= 120 and j + rx[1] * rx[3] <= offset - 4)
        dt = np.dtype(
            {
                "names": ["kind", "method", "lat", "lon", "z"],
                "formats": ["u1", "u1", "<f4", "<f4", "<f4"],
                "offsets": [3, 4, 88, 92, 96],
                "itemsize": rx[3],
            }
        )
        a = np.frombuffer(buf, dt, rx[1], j)
        v = a[(a["kind"] == 0) & (a["method"] > 0)]
        x, y = tr.transform(lon + v["lon"].astype(float), lat + v["lat"].astype(float))
        d = v["z"].astype(float) - fields[38]
        keep = np.isfinite(x + y + d) & (d > 0)
        # Dual-swath and multi-fan records view different strips of seabed.
        fan, along = buf[start + 29], buf[start + 31]
        beam = np.flatnonzero((a["kind"] == 0) & (a["method"] > 0)) / max(rx[1], 1)
        east, north = tr.transform(lon, lat)
        yield (
            origin,
            np.c_[x, y, d][keep],
            beam[keep],
            (sec * 1000 + ns // 1000000, fan * 256 + along, east, north),
        )


def kmall_frames(buf):
    return (record[:2] for record in kmall_pings(buf))
