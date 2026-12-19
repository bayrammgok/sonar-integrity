"""Build an offline audit package from a single recording."""

import argparse
import csv
import hashlib
import json
import sys
from importlib.resources import files
from pathlib import Path

from . import records
from .inspection import inspect


def save(result, out):
    raw = json.dumps(result, allow_nan=False, separators=(",", ":"))
    template = (
        files("sonar_integrity").joinpath("audit.html").read_text(encoding="utf8")
    )
    html = template.replace("__REPORT__", raw.replace("<", "\\u003c"))
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Choose a new or empty output directory")
    (out / "audit.json").write_text(raw + "\n", encoding="utf8")
    with (out / "pings.csv").open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(result["rows"][0]))
        w.writeheader()
        for row in result["rows"]:
            w.writerow({**row, "flags": "|".join(row["flags"])})
    (out / "index.html").write_text(html, encoding="utf8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main(argv=None):
    p = argparse.ArgumentParser(description="Offline imaging sonar recording audit")
    p.add_argument("kind", choices=["demo", "oculus", "sovis", "aris"])
    p.add_argument("input", type=Path, nargs="?")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--order", choices=["near", "far"])
    p.add_argument("--bearings", type=Path)
    p.add_argument("--first", type=int)
    p.add_argument("--last", type=int)
    p.add_argument("--threshold", type=int, default=40)
    p.add_argument("--compare", type=int)
    p.add_argument("--tolerance", type=float, default=0.25)
    a = p.parse_args(argv)
    if (a.kind == "demo") != (a.input is None):
        p.error("Provide a recording except in demo mode")
    if (a.kind == "oculus") != (a.order is not None):
        p.error("--order is required only for oculus")
    if a.bearings and a.kind not in ("aris", "sovis"):
        p.error("Unexpected calibration file")
    if a.kind != "aris" and (a.first is not None or a.last is not None):
        p.error("Frame bounds apply only to ARIS")
    try:
        if a.out.exists() and any(a.out.iterdir()):
            raise ValueError("Choose a new or empty output directory")
        table = records.read_table(a.bearings, a.kind) if a.bearings else None
        if a.kind == "demo":
            frames = records.demo()
        elif a.kind == "oculus":
            frames = records.oculus(a.input, a.order)
        elif a.kind == "aris":
            frames = records.aris(a.input, table, a.first, a.last)
        else:
            frames = records.sovis(a.input, table)
        data = inspect(frames, a.threshold, a.compare, a.tolerance)
        data.update(
            schema_version=1,
            auxiliary=records.timing(a.input, data["rows"])
            if a.kind == "oculus"
            else [],
            source=a.kind,
            order=a.order or "near",
            input_sha256=digest(a.input) if a.input else None,
            bearings_sha256=digest(a.bearings) if a.bearings else None,
            comparison="manual" if a.compare is not None else "first frame P95",
        )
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
