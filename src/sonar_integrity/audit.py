"""Build an offline audit package from a single recording."""

import argparse
import csv
import hashlib
import json
import sys
import tempfile
from importlib.resources import files
from pathlib import Path

from . import records
from .arrays import recording
from .inspection import inspect
from .repair import DEFINITIONS, dfki_table, prepare


def save(result, out, *, prepared=False):
    raw = json.dumps(result, allow_nan=False, separators=(",", ":"))
    template = (
        files("sonar_integrity").joinpath("audit.html").read_text(encoding="utf8")
    )
    html = template.replace("__REPORT__", raw.replace("<", "\\u003c"))
    out.mkdir(parents=True, exist_ok=True)
    if not prepared and any(out.iterdir()):
        raise ValueError("Choose a new or empty output directory")
    (out / "audit.json").write_text(raw + "\n", encoding="utf8")
    with (out / "pings.csv").open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(result["rows"][0]))
        w.writeheader()
        for row in result["rows"]:
            w.writerow({**row, "flags": "|".join(row["flags"])})
    (out / "index.html").write_text(html, encoding="utf8")


def digest(path):
    if path.is_dir():
        result = hashlib.sha256()
        for file in sorted(
            path.rglob("*"), key=lambda f: f.relative_to(path).as_posix()
        ):
            if file.is_file():
                result.update(file.relative_to(path).as_posix().encode() + b"\0")
                result.update(bytes.fromhex(digest(file)))
        return result.hexdigest()
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(description="Offline imaging sonar recording audit")
    p.add_argument(
        "kind", choices=["demo", "oculus", "sovis", "aris", "arrays", "ros2"]
    )
    p.add_argument("--topic", help="ROS 2 polar sensor_msgs/Image topic")
    p.add_argument("--resolution-m", type=float, help="Metres per range bin")
    p.add_argument("--origin-m", type=float, help="Range at the nearest row in metres")
    p.add_argument("input", type=Path, nargs="?")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--order", choices=["near", "far"])
    p.add_argument("--bearings", type=Path)
    p.add_argument("--first", type=int)
    p.add_argument("--last", type=int)
    p.add_argument("--threshold", type=int, default=40)
    p.add_argument("--compare", type=int)
    p.add_argument("--tolerance", type=float, default=0.25)
    p.add_argument(
        "--repair",
        action="store_true",
        help="Create a separate segmented view in a new directory",
    )
    p.add_argument(
        "--dfki-definitions",
        type=Path,
        help="Pinned ARIS beam definition file, read as literals only",
    )
    a = p.parse_args(argv)
    if a.dfki_definitions and (a.kind != "aris" or not a.repair or a.bearings):
        p.error("--dfki-definitions needs aris --repair without --bearings")
    if a.repair and a.out.exists():
        p.error("Repair requires a new output path")
    if (a.kind == "demo") != (a.input is None):
        p.error("Provide a recording except in demo mode")
    if (a.kind in ("oculus", "arrays", "ros2")) != (a.order is not None):
        p.error("--order is required only for oculus, arrays and ros2")
    settings = (a.topic, a.resolution_m, a.origin_m)
    if a.kind == "ros2":
        if None in settings or not a.topic:
            p.error("ros2 requires --topic, --resolution-m and --origin-m")
        if a.input.is_dir() and (
            not (a.input / "metadata.yaml").is_file()
            or a.out.resolve().is_relative_to(a.input.resolve())
        ):
            p.error(
                "Use a ROS 2 bag directory with metadata.yaml and an external output path"
            )
    elif any(value is not None for value in settings) or (a.input and a.input.is_dir()):
        p.error("ROS 2 options and directories require ros2 mode")
    if a.bearings and a.kind not in ("aris", "sovis", "ros2"):
        p.error("Unexpected calibration file")
    if a.kind != "aris" and (a.first is not None or a.last is not None):
        p.error("Frame bounds apply only to ARIS")
    try:
        if a.out.exists() and any(a.out.iterdir()):
            raise ValueError("Choose a new or empty output directory")
        calibration = digest(a.bearings) if a.bearings else None
        table = records.read_table(a.bearings, a.kind) if a.bearings else None
        fingerprint = digest(a.input) if a.input else None
        if a.dfki_definitions:
            table = dfki_table(fingerprint, a.dfki_definitions)
        if a.kind == "demo":
            frames = records.demo()
        elif a.kind == "ros2":
            from .ros2 import images

            frames = images(
                a.input, a.topic, a.order, a.resolution_m, a.origin_m, table
            )
        elif a.kind == "arrays":
            frames = recording(a.input, a.order)
        elif a.kind == "oculus":
            frames = records.oculus(a.input, a.order)
        elif a.kind == "aris":
            hashes = []
            frames = records.aris(
                a.input, table, a.first, a.last, hashes if a.repair else None
            )
        else:
            frames = records.sovis(a.input, table)
        data = inspect(frames, a.threshold, a.compare, a.tolerance)
        if a.kind == "ros2":
            data.update(
                topic=a.topic, ping_id_source="reader index", geometry_source="user"
            )
        data.update(
            schema_version=1,
            auxiliary=records.timing(a.input, data["rows"])
            if a.kind == "oculus"
            else [],
            source=a.kind,
            order=a.order or "near",
            input_sha256=fingerprint,
            bearings_sha256=calibration,
            definition_sha256=DEFINITIONS if a.dfki_definitions else None,
            comparison="manual" if a.compare is not None else "first frame P95",
        )
        if a.repair:
            a.out.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=a.out.parent) as temp:
                staged = Path(temp) / "view"
                staged.mkdir()
                prepare(data, a.input, staged, table)
                if a.input and digest(a.input) != fingerprint:
                    raise ValueError("Input changed during audit")
                if a.bearings and digest(a.bearings) != calibration:
                    raise ValueError("Bearing file changed during audit")
                if a.kind == "aris":
                    for row, sha in zip(data["rows"], hashes, strict=True):
                        row["frame_sha256"] = sha
                save(data, staged, prepared=True)
                manifest = "".join(
                    f"{digest(file)}  {file.name}\n"
                    for file in sorted(staged.iterdir())
                )
                (staged / "SHA256SUMS").write_text(manifest, encoding="ascii")
                if a.out.exists():
                    raise ValueError("Output already exists")
                staged.rename(a.out)
        else:
            save(data, a.out)
    except ImportError as exc:
        p.error(f"{exc}. Install the audit extra.")
    except (ValueError, OSError, KeyError, TypeError) as exc:
        p.error(str(exc))
    print(
        f"{data['pings']} pings | {data['beams']} beam observations | {(a.out / 'index.html').resolve()}"
    )


if __name__ == "__main__":
    main(sys.argv[1:])
