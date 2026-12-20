"""Replay real polar samples through ROS 2 containers. No native sensor IDs in Image."""

import argparse
import tempfile
from itertools import groupby
from pathlib import Path

import numpy as np
from rosbags.rosbag2 import StoragePlugin, Writer
from rosbags.typesys import Stores, get_typestore

from sonar_integrity import records
from sonar_integrity.inspection import inspect
from sonar_integrity.ros2 import IMAGE, images

TOPIC = "/sonar/polar"
STORE = get_typestore(Stores.ROS2_JAZZY)


def bag_workspace():
    # rosbags 0.11 passes a raw SQLite URI. A '#' truncates the temp path.
    return tempfile.TemporaryDirectory(
        dir=Path.cwd() if "#" in tempfile.gettempdir() else None
    )


def write(path, plugin, frames, encoding="mono8"):
    types = STORE.types
    with Writer(path, version=9, storage_plugin=plugin) as writer:
        channel = writer.add_connection(TOPIC, IMAGE, typestore=STORE)
        other = writer.add_connection("/camera", IMAGE, typestore=STORE)
        for i, p in enumerate(frames):
            t = types["builtin_interfaces/msg/Time"](*divmod(p.ns, 10**9))
            header = types["std_msgs/msg/Header"](t, "sonar")
            h, w = p.image.shape
            raw = np.pad(p.image, ((0, 0), (0, 2))).ravel()
            msg = types[IMAGE](header, h, w, encoding, 0, w + 2, raw)
            payload = STORE.serialize_cdr(msg, IMAGE)
            if i == 0:
                writer.write(other, p.ns, payload)
            writer.write(channel, p.ns, payload)


def verify(name, source):
    count = groups = 0
    for geometry, run in groupby(
        source, lambda p: (p.resolution, p.origin, p.image.shape)
    ):
        frames = list(run)
        expected = [
            records.Ping(i, p.ns, p.image, p.resolution, None, p.origin, p.ns)
            for i, p in enumerate(frames)
        ]
        report = inspect(expected)
        for plugin in StoragePlugin:
            with bag_workspace() as tmp:
                path = Path(tmp) / "bag"
                write(path, plugin, frames)
                file = next(
                    path.glob("*.mcap" if plugin == StoragePlugin.MCAP else "*.db3")
                )
                actual = list(images(file, TOPIC, "near", *geometry[:2]))
                for a, b in zip(expected, actual, strict=True):
                    np.testing.assert_array_equal(a.image, b.image)
                if inspect(actual) != report:
                    raise ValueError(f"Audit mismatch: {name} {plugin}")
        count += len(frames)
        groups += 1
    print(
        name,
        count,
        "pings",
        groups,
        "constant geometry runs: DB3 and MCAP matched",
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("aris_metadata", type=Path)
    args = parser.parse_args()
    for name in ("line", "L-shape", "circle"):
        verify(name, records.oculus(args.root / (name + ".bag"), "near"))
    verify("sovis", records.sovis(args.root / "sovis.parquet", None))
    verify("aris", records.aris(args.aris_metadata, None, 622, 681))
