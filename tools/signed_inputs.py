"""Read the pinned public field excerpts listed in docs/signed/inputs.sha256.

Only the two known Aracati ROS1 records and session-specific Sunboat ranges
are supported. Never execute archive contents or write to an archive path.
"""

import hashlib
import io
import struct
import zipfile
import zlib
from pathlib import Path

import numpy as np
from PIL import Image
from pyproj import Transformer
from scipy.ndimage import map_coordinates


def verify(root, name_list="inputs.sha256"):
    manifest = Path(__file__).resolve().parents[1] / "docs/signed" / name_list
    files = []
    for line in manifest.read_text().splitlines():
        digest, name = line.split()
        path = root / name
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError(f"Unexpected bytes in {name}")
        files.append(path)
    return files


def _parts(data):
    stream = io.BytesIO(data)
    while True:
        n = stream.read(4)
        if not n:
            return
        if len(n) != 4:
            raise ValueError("Partial size")
        size = int.from_bytes(n, "little")
        item = stream.read(size)
        if len(item) != size:
            raise ValueError("Partial field")
        yield item


def _records(data):
    it = _parts(data)
    for h in it:
        yield dict(pair.split(b"=", 1) for pair in _parts(h)), next(it)


def aracati(path):
    """Pinned uncompressed chunks. Connection 0 pose_gt and 1 son/compressed."""
    poses = {}
    images = {}
    for header, chunk in _records(path.read_bytes()):
        if header[b"op"] != b"\x05":
            continue
        if header[b"compression"] != b"none":
            raise ValueError("Unsupported chunk")
        for m, d in _records(chunk):
            if m[b"op"] != b"\x02":
                continue
            k = int.from_bytes(m[b"conn"], "little")
            if k not in (0, 1):
                continue
            seq, t, ns = struct.unpack_from("<III", d)
            key = seq, t * 10**9 + ns
            if key in (poses if k == 0 else images):
                raise ValueError("Duplicate timestamp")
            if k == 0:
                x, y, _, _, _, z, w = struct.unpack("<7d", d[-56:])
                poses[key] = (x, y, np.pi / 2 - 2 * np.arctan2(z, w))
            else:
                images[key] = d[d.index(b"\x89PNG") :]
    if poses.keys() != images.keys():
        raise ValueError("Unpaired sonar and GPS")
    ids = sorted(images)
    return (
        [images[k] for k in ids],
        np.array([k[1] for k in ids]),
        np.array([poses[k] for k in ids]),
    )


def _members(index, path):
    start = int(path.name.split("-")[0])
    data = path.read_bytes()
    with zipfile.ZipFile(index) as archive:
        for entry in archive.infolist():
            p = entry.header_offset + 37630430505 - start
            if p < 0 or p + 30 > len(data) or entry.file_size == 0:
                continue
            if data[p : p + 4] != b"PK\x03\x04":
                raise ValueError("Bad header")
            offset = p + 30 + sum(struct.unpack_from("<HH", data, p + 26))
            end = offset + entry.compress_size
            if end > len(data):
                continue
            raw = zlib.decompress(data[offset:end], -15)
            if zlib.crc32(raw) != entry.CRC or len(raw) != entry.file_size:
                raise ValueError("Bad entry")
            yield Path(entry.filename).name, raw


def sunboat(root, files, session):
    index = root / "index"
    a, b = ("158355", "161151") if session == "am" else ("372543", "376304")

    def table(prefix, name):
        file = next(p for p in files if p.name.startswith(prefix))
        return io.BytesIO(dict(_members(index, file))[name])

    t = np.loadtxt(table(a, "sonar.csv"), delimiter=",", skiprows=1, usecols=0)
    nav = np.loadtxt(table(b, "navigation.csv"), delimiter=",", skiprows=1)
    if not (np.all(np.diff(t) > 0) and np.all(np.diff(nav[:, 0]) > 0)):
        raise ValueError("Clock order")
    x, y = Transformer.from_crs(4326, 32636, always_xy=True).transform(
        nav[:, 2], nav[:, 1]
    )
    ref = np.column_stack([x, y, np.unwrap(np.pi / 2 - nav[:, 4])])
    clips = [
        p
        for p in files
        if "-" in p.name
        and not p.name.startswith((a, b))
        and (p.stat().st_size > 4000000)
        and (p.name.startswith("1") == (session == "am"))
    ]
    for path in sorted(clips):
        entries = list(_members(index, path))
        ids = np.array([int(Path(k).stem) - 1 for k, d in entries])
        if not np.all(np.diff(ids) == 1):
            raise ValueError("Frame gap")
        times = t[ids]
        right = np.searchsorted(nav[:, 0], times)
        if (
            (right == 0).any()
            or (right == len(nav)).any()
            or (nav[right, 0] - nav[right - 1, 0] > 1).any()
        ):
            raise ValueError("Missing navigation bracket")
        truth = np.column_stack([np.interp(times, nav[:, 0], v) for v in ref.T])
        yield [d for _, d in entries], np.rint(times * 1e9).astype(np.int64), truth


def polar(png, maximum):
    """Interpret fan-rendered images in local forward/left coordinates."""
    with Image.open(io.BytesIO(png)) as im:
        a = np.asarray(im)
    if a.ndim == 3:
        a = a.max(axis=2)
    height, width = a.shape
    if (height, width) not in ((848, 1553), (497, 902), (496, 900)):
        raise ValueError("Unexpected fan")
    az = np.deg2rad(np.linspace(65, -65, 512))
    rays = np.column_stack((np.cos(az), np.sin(az)))
    r = np.arange(height)[:, None]
    image = map_coordinates(
        a, [height - 1 - r * rays[:, 0], (width - 1) / 2 - r * rays[:, 1]], order=1
    )
    image[: int(height * 0.1)] = 0
    return image, rays, maximum / (height - 1)
