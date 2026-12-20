import json
from pathlib import Path

import numpy as np
import pytest
from check_ros2 import TOPIC, bag_workspace, write
from rosbags.rosbag2 import StoragePlugin

from sonar_integrity.audit import main
from sonar_integrity.records import Ping
from sonar_integrity.ros2 import images


def sample():
    return Ping(
        50, 1700000000000000123, np.arange(30, dtype=np.uint8).reshape(10, 3), 0.1, None
    )


@pytest.fixture
def recording_path():
    with bag_workspace() as folder:
        yield Path(folder) / "record"


@pytest.mark.parametrize("plugin", list(StoragePlugin))
def test_file_and_directory(tmp_path, plugin, recording_path):
    path = recording_path
    ping = sample()
    write(path, plugin, [ping, ping])
    file = next(path.glob("*.mcap" if plugin == StoragePlugin.MCAP else "*.db3"))
    for source in [file, path]:
        out = tmp_path / ("file" if source == file else "directory")
        main(
            [
                "ros2",
                str(source),
                "--topic",
                TOPIC,
                "--order",
                "far",
                "--resolution-m",
                "0.1",
                "--origin-m",
                "0.25",
                "--repair",
                "--out",
                str(out),
            ]
        )
        report = json.loads((out / "audit.json").read_text())
        assert report["topic"] == TOPIC
        assert report["pings"] == 2
        assert report["rows"][0]["time_ns"] == ping.ns
        assert report["rows"][0]["origin_m"] == 0.25
        assert "clock_order" in report["rows"][1]["flags"]
        assert report["repair"]["segments"] == 2
        assert report["ping_id_source"] == "reader index"
        a, b = images(source, TOPIC, "far", 0.1, 0.25)
        np.testing.assert_array_equal(a.image, ping.image[::-1])
        assert b.number == 1
    with pytest.raises(ValueError, match="Image topics"):
        list(images(file, "/missing", "near", 0.1, 0))


def test_encoding(tmp_path):
    path = tmp_path / "invalid"
    write(path, StoragePlugin.MCAP, [sample()], encoding="rgb8")
    with pytest.raises(ValueError, match="mono8"):
        list(images(path, TOPIC, "near", 0.1, 0))


def test_changed_dimensions(tmp_path):
    path = tmp_path / "changed"
    other = sample()
    other.image = other.image[:-1]
    write(path, StoragePlugin.MCAP, [sample(), other])
    with pytest.raises(ValueError, match="dimensions changed"):
        list(images(path, TOPIC, "near", 0.1, 0))


def test_no_inferred_geometry(tmp_path):
    with pytest.raises(SystemExit):
        main(
            [
                "ros2",
                "input.mcap",
                "--order",
                "near",
                "--topic",
                TOPIC,
                "--out",
                str(tmp_path / "report"),
            ]
        )
    assert not (tmp_path / "report").exists()
