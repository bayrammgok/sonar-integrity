"""Read polar sensor_msgs/Image topics from trusted ROS 2 recordings."""

from sqlite3 import DatabaseError
from struct import error as StructError

from rosbags.rosbag2 import Reader, ReaderError
from rosbags.serde import SerdeError
from rosbags.typesys import Stores, get_typestore

from .records import Ping

IMAGE = "sensor_msgs/msg/Image"


def images(path, topic, order, resolution, origin, table=None):
    if order not in ("near", "far") or not topic:
        raise ValueError("Specify the polar image topic and first range row")
    store = get_typestore(Stores.ROS2_JAZZY)
    try:
        with Reader(path) as reader:
            channels = [c for c in reader.connections if c.topic == topic]
            if len(channels) != 1 or channels[0].msgtype != IMAGE:
                choices = sorted(
                    {c.topic for c in reader.connections if c.msgtype == IMAGE}
                )
                raise ValueError(
                    f"Expected one {IMAGE} channel for {topic}. Image topics: {choices}"
                )
            if channels[0].ext.serialization_format != "cdr":
                raise ValueError("Expected ROS 2 CDR serialization")
            frame_id = None
            shape = None
            for index, (_, receipt, raw) in enumerate(
                reader.messages(connections=channels)
            ):
                msg = store.deserialize_cdr(raw, IMAGE)
                if frame_id is None:
                    frame_id = msg.header.frame_id
                if frame_id != msg.header.frame_id:
                    raise ValueError(f"Image {index}: frame_id changed")
                if shape is None:
                    shape = (msg.height, msg.width)
                if shape != (msg.height, msg.width):
                    raise ValueError(
                        f"Image {index}: dimensions changed, split the recording"
                    )
                if (
                    msg.encoding not in ("mono8", "8UC1")
                    or msg.step < msg.width
                    or msg.data.size != msg.height * msg.step
                ):
                    raise ValueError(
                        f"Image {index}: expected mono8 or 8UC1 with valid stride"
                    )
                stamp = msg.header.stamp
                if not 0 <= stamp.nanosec < 10**9:
                    raise ValueError(f"Image {index}: invalid nanoseconds")
                image = msg.data.reshape(msg.height, msg.step)[:, : msg.width]
                yield Ping(
                    index,
                    int(stamp.sec) * 10**9 + int(stamp.nanosec),
                    image if order == "near" else image[::-1],
                    resolution,
                    None if table is None else table[:, 1],
                    origin=origin,
                    receipt=int(receipt),
                )
    except (ReaderError, SerdeError, StructError, AssertionError, DatabaseError) as exc:
        raise ValueError(f"Cannot read ROS 2 recording: {exc}") from exc
