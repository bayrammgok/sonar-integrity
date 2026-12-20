"""Independent MCAP writer check with actual Oculus images and synthetic receipt offsets."""

import argparse
import tempfile
from pathlib import Path

import numpy as np
from mcap_ros2.writer import Writer
from rosbags.typesys import Stores, get_typestore

from sonar_integrity.records import oculus
from sonar_integrity.ros2 import IMAGE, images


def verify(bag, path):
    frames = list(oculus(bag, "near"))
    definition, _ = get_typestore(Stores.ROS2_JAZZY).generate_msgdef(
        IMAGE, ros_version=2
    )
    with path.open("wb") as stream:
        writer = Writer(stream)
        schema = writer.register_msgdef(IMAGE, definition)
        for i, p in enumerate(frames):
            sec, ns = divmod(p.ns, 10**9)
            h, w = p.image.shape
            msg = {
                "header": {"stamp": {"sec": sec, "nanosec": ns}, "frame_id": "sensor"},
                "width": w,
                "height": h,
                "encoding": "mono8",
                "is_bigendian": 0,
                "step": w,
                "data": p.image.tobytes(),
            }
            writer.write_message(
                "/polar",
                schema,
                msg,
                log_time=p.ns + 1234567,
                publish_time=p.ns,
                sequence=i,
            )
        writer.finish()
    actual = images(path, "/polar", "near", frames[0].resolution, frames[0].origin)
    for a, b in zip(frames, actual, strict=True):
        np.testing.assert_array_equal(a.image, b.image)
        if (
            a.ns != b.ns
            or b.receipt != a.ns + 1234567
            or a.resolution != b.resolution
            or a.origin != b.origin
        ):
            raise ValueError("Clock or geometry mismatch")
    print(len(frames), "images, header stamps and log times matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bag", type=Path)
    with tempfile.TemporaryDirectory() as tmp:
        verify(parser.parse_args().bag, Path(tmp) / "independent.mcap")
