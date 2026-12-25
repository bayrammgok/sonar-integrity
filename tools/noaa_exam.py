"""Compare the stray marks with soundings that NOAA editors rejected.

Usage: python tools/noaa_exam.py FOLDER [quick | unseen | random | all]

quick   one short line, 5 MB (default)
unseen  eight lines that no rule was adjusted on, 200 MB
random  33 lines drawn at random, also unused
all     every line in noaa_exam.csv, 2.6 GB

The raw and the edited version of each line come from the public NOAA archive.
Files already in FOLDER are used again. Every file is checked by its SHA-256.
A rejection is an editor's or filter's opinion, not a measured error.
"""

import csv
import gzip
import hashlib
import os
import struct
import sys
import tempfile
import urllib.request
from pathlib import Path

import numpy as np

from sonar_integrity import checks
from sonar_integrity.survey import load_line

ARCHIVE = "https://data.ngdc.noaa.gov/platforms/ocean/ships/"
LINES = Path(__file__).with_name("noaa_exam.csv")
COUNTS = ["rejected_5", "found_5", "rejected_2", "found_2"]
COUNTS += ["rejected", "found", "accepted", "marked"]
DAY = 86400000


def fetch(folder, path, digest):
    """Return a verified local copy of one archive file."""
    target = folder / path.rsplit("/", 1)[1]
    if not target.exists():
        print("downloading", target.name, file=sys.stderr, flush=True)
        part = target.with_name(target.name + ".part")
        with (
            urllib.request.urlopen(ARCHIVE + path, timeout=90) as source,
            part.open("wb") as out,
        ):
            while block := source.read(1 << 20):
                out.write(block)
        os.replace(part, target)
    with target.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {target}")
    return target


def edited(data):
    """Time of day and beam flags of every ping in a GSF file.

    Only ping records are read. Subrecord 16 holds one flag per beam, and an
    odd flag means that the sounding is not to be used.
    """
    times, flags = [], []
    at = 0
    while at + 8 <= len(data):
        size, kind = struct.unpack_from(">II", data, at)
        at += 8 + 4 * (kind >> 31)  # the top bit announces a checksum
        if kind & 0x3FFFFF == 2:
            seconds, nanos = struct.unpack_from(">ii", data, at)
            beams = struct.unpack_from(">h", data, at + 16)[0]
            i = at + 56
            while i + 4 <= at + size:
                word = struct.unpack_from(">I", data, i)[0]
                i += 4
                if word >> 24 == 16:
                    times.append((seconds * 1000 + nanos / 1e6) % DAY)
                    flags.append(np.frombuffer(data, np.uint8, beams, i))
                i += word & 0xFFFFFF
        at += size
    if not flags or len({len(f) for f in flags}) != 1:
        raise ValueError("The edited pings differ in their number of beams")
    return np.array(times), np.array(flags)


def compare(raw, reference):
    """Count rejected and accepted soundings, and how many of each are marked."""
    points, _, (beam, head, track) = load_line(raw)
    marked, _ = checks.review(points, beam, head, track)
    depth, ping = points[:, 2], points[:, 3].astype(int)
    times, flags = edited(reference)
    clock = np.array([t[0] for t in track], float) % DAY
    match = np.array([np.abs(times - t).argmin() for t in clock])
    paired = np.abs(times[match] - clock) < 3
    if paired.mean() < 0.9:
        raise ValueError("Fewer than 90% of the pings match by time")
    column = np.rint(beam * flags.shape[1]).astype(int)
    known = paired[ping]
    rejected = known & (flags[match[ping], column] % 2 == 1)
    accepted = known & ~rejected
    # Distance from the median of the accepted soundings around each one.
    grid = np.full((len(head), flags.shape[1]), np.nan)
    grid[ping[accepted], column[accepted]] = depth[accepted]
    near = checks.around(grid, checks.NEAR)[ping, column]
    away = np.abs(depth - near) / near
    counts = []
    for group in (
        rejected & (away >= 0.05),
        rejected & (away >= 0.02),
        rejected,
        accepted,
    ):
        counts += [int(group.sum()), int((group & marked).sum())]
    return counts


def main():
    folder = Path(sys.argv[1])
    choice = sys.argv[2] if len(sys.argv) > 2 else "quick"
    if choice not in ("quick", "unseen", "random", "all"):
        raise SystemExit(__doc__)
    folder.mkdir(parents=True, exist_ok=True)
    with LINES.open(encoding="utf-8", newline="") as stream:
        lines = list(csv.DictReader(stream))
    if choice == "quick":
        lines = lines[:1]
    elif choice != "all":
        lines = [r for r in lines if r["use"] == choice]
    print("line,use," + ",".join(COUNTS) + ",as_published")
    total = np.zeros(len(COUNTS), int)
    for row in lines:
        raw = fetch(folder, row["raw"], row["raw_sha256"])
        reference = fetch(folder, row["edited"], row["edited_sha256"])
        with tempfile.TemporaryDirectory() as tmp:
            survey = Path(tmp) / "line.all"
            survey.write_bytes(gzip.decompress(raw.read_bytes()))
            counts = compare(survey, gzip.decompress(reference.read_bytes()))
        same = counts == [int(row[c]) for c in COUNTS]
        total += counts
        name = raw.name.split(".")[0]
        cells = [name, row["use"], *counts, "yes" if same else "no"]
        print(*cells, sep=",", flush=True)
    print("total", choice, *total, "", sep=",")


if __name__ == "__main__":
    main()
