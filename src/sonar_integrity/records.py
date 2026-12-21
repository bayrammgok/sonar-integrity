"""Read-only adapters. Angles in degrees, ranges in metres, clocks in ns."""

import csv
import io
from dataclasses import dataclass

import numpy as np


@dataclass
class Ping:
    number: int
    ns: int
    image: np.ndarray
    resolution: float
    bearings: np.ndarray | None
    origin: float = 0.0
    receipt: int | None = None
    gain: float | None = None
    mode: int | None = None


def demo():
    rng = np.random.default_rng(8)
    for i in range(100):
        a = rng.integers(0, 28, (180, 96), dtype=np.uint8)
        x = np.arange(96)
        j = (80 + 26 * np.sin(x / 12 + i / 9)).astype(int)
        for k in range(4):
            a[j + k, x] = 140
        if 25 <= i < 55:
            a[:3, : 2 * (i - 24)] = 80
        if 75 <= i < 80:
            a[10:20] = 255
        yield Ping(
            i,
            int(i >= 64) * 500000000 + i * 100000000,
            a,
            0.01,
            np.linspace(-45, 45, 96),
        )


def oculus(path, order):
    from rosbags.highlevel import AnyReader

    with AnyReader([path]) as reader:
        channels = [c for c in reader.connections if c.msgtype.endswith("/OculusPing")]
        if len(channels) != 1:
            raise ValueError("Expected exactly one OculusPing connection")
        for c, t, data in reader.messages(connections=channels):
            p = reader.deserialize(data, c.msgtype)
            i = p.ping
            if (
                i.encoding not in ("8UC1", "mono8")
                or i.width != len(p.bearings)
                or i.step < i.width
                or i.data.size != i.height * i.step
            ):
                raise ValueError(
                    f"Ping {p.ping_id}: check encoding, stride and bearing count"
                )
            a = i.data.reshape(i.height, i.step)[:, : i.width]
            stamp = p.header.stamp
            fire = getattr(p, "fire_msg", None)
            yield Ping(
                int(p.ping_id),
                stamp.sec * 10**9 + stamp.nanosec,
                a if order == "near" else a[::-1],
                float(p.range_resolution),
                np.asarray(p.bearings) * 0.01,
                receipt=int(t),
                gain=getattr(fire, "gain", None),
                mode=getattr(fire, "mode", None),
            )


def sovis(path, table):
    import pyarrow as pa
    import pyarrow.parquet as pq
    from PIL import Image

    f = pq.ParquetFile(path)
    columns = [
        "sonar",
        "sonar_mode",
        "sonar_range_resolution_m",
        "sonar_ping_id",
        "sonar_timestamp_utc",
        "sonar_gain_percent",
    ]
    for batch in f.iter_batches(batch_size=16, columns=columns):
        col = batch.schema.get_field_index("sonar_timestamp_utc")
        stamps = batch.column(col)
        if not pa.types.is_timestamp(stamps.type) or stamps.type.tz is None:
            raise ValueError("Expected timezone-aware sonar timestamps")
        ns = stamps.cast(pa.timestamp("ns", tz="UTC")).cast(pa.int64())
        for row in batch.set_column(col, "sonar_timestamp_utc", ns).to_pylist():
            mode = int(row["sonar_mode"])
            if mode not in (1, 2):
                raise ValueError("Unknown SOVIS sonar mode")
            with Image.open(io.BytesIO(row["sonar"]["bytes"])) as im:
                a = np.array(im)
            stamp = row["sonar_timestamp_utc"]
            if stamp is None:
                raise ValueError("Missing UTC sonar timestamp")
            yield Ping(
                int(row["sonar_ping_id"]),
                stamp,
                a,
                float(row["sonar_range_resolution_m"]),
                None if table is None else table[:, mode],
                gain=row["sonar_gain_percent"],
                mode=mode,
            )


def aris(path, table, first, last, hashes=None):
    import hashlib

    from PIL import Image

    with path.open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            n = int(row["FrameIndex"])
            if (first is not None and n < first) or (last is not None and n > last):
                continue
            file = path.parent / "aris_raw" / f"{n:04d}.pgm"
            raw = file.read_bytes()
            if hashes is not None:
                hashes.append(hashlib.sha256(raw).hexdigest())
            with Image.open(io.BytesIO(raw)) as im:
                a = np.array(im)
            if (
                len(a) != int(row["SamplesPerBeam"])
                or int(row["ReorderedSamples"]) != 1
            ):
                raise ValueError(f"Frame {n}: check sample layout and reordering")
            factor = float(row["SoundSpeed"]) * 0.5e-6
            yield Ping(
                n,
                int(row["FrameTime"]) * 1000,
                a,
                factor * float(row["SamplePeriod"]),
                None if table is None else table[:, 1],
                factor * float(row["SampleStartDelay"]),
                gain=float(row["ReceiverGain"]),
            )


def read_table(path, kind):
    with path.open(encoding="utf-8-sig") as f:
        header = next(csv.reader(f), None)
    expected = (
        ["beam", "mode1_deg", "mode2_deg"]
        if kind == "sovis"
        else ["beam", "center_deg"]
    )
    if header != expected:
        raise ValueError(f"Expected columns {expected}")
    a = np.loadtxt(path, delimiter=",", skiprows=1, ndmin=2)
    if a.shape[1] != len(expected) or not np.array_equal(a[:, 0], np.arange(len(a))):
        raise ValueError("Expected consecutive zero-based beam rows")
    return a


def timing(path, rows):
    """Inventory auxiliary clocks without assigning a rigid-body identity."""
    from rosbags.highlevel import AnyReader

    clocks = {}
    with AnyReader([path]) as r:
        aux = [
            c
            for c in r.connections
            if c.msgtype in ("geometry_msgs/msg/PoseStamped", "sensor_msgs/msg/Imu")
        ]
        if not aux:
            return []
        for c, _, raw in r.messages(connections=aux):
            msg = r.deserialize(raw, c.msgtype)
            key = (c.topic, c.msgtype)
            clock = clocks.setdefault(
                key,
                {
                    "topic": c.topic,
                    "kind": c.msgtype.split("/")[-1],
                    "times": [],
                    "identity": 0,
                    "extreme": 0,
                },
            )
            stamp = msg.header.stamp
            clock["times"].append(stamp.sec * 10**9 + stamp.nanosec)
            if clock["kind"] == "PoseStamped":
                q = msg.pose.orientation
                pos = msg.pose.position
                clock["identity"] += int(q.x == q.y == q.z == 0 and abs(q.w) == 1)
                clock["extreme"] += int(
                    any(
                        not np.isfinite(x) or abs(x) > 1e6
                        for x in (pos.x, pos.y, pos.z)
                    )
                )
    for clock in clocks.values():
        t = np.asarray(clock.pop("times"), dtype=np.int64)
        dt = np.diff(t)
        left, right = t.min(), t.max()
        clock.update(
            count=len(t),
            nonincreasing=int((dt <= 0).sum()),
            max_gap_ms=float(dt.max() / 1e6) if len(dt) else None,
            inside=sum(int(left <= a["time_ns"] <= right) for a in rows),
        )
    return list(clocks.values())
