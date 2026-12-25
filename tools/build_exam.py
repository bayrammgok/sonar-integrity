"""Write demo/exam.json for the page of test results from noaa_exam.csv.

Usage: python tools/build_exam.py
"""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).parents[1]
COUNTS = ["rejected_5", "found_5", "rejected_2", "found_2"]
COUNTS += ["rejected", "found", "accepted", "marked"]
# Lines that no rule was set or adjusted on, in the order of the page.
UNUSED = {"random": 33, "held 2": 32, "held 1": 32, "unseen": 8}


def tests():
    with (ROOT / "tools/noaa_exam.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    result = {}
    for use, number in UNUSED.items():
        lines = [[int(r[c]) for c in COUNTS] for r in rows if r["use"] == use]
        if len(lines) != number:
            raise ValueError(f"{len(lines)} lines in {use}, expected {number}")
        result[use] = lines
    return result


if __name__ == "__main__":
    text = json.dumps({"counts": COUNTS, "tests": tests()}, separators=(",", ":"))
    (ROOT / "demo/exam.json").write_text(text + "\n", encoding="utf-8", newline="\n")
