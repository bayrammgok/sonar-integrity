"""Compare a native Oculus audit with two portable exports. Use trusted input only."""

import argparse
import tempfile
from pathlib import Path

import h5py
import numpy as np

from sonar_integrity.arrays import recording
from sonar_integrity.inspection import inspect
from sonar_integrity.records import oculus
from sonar_integrity.repair import partition


def check(path):
    pings = list(oculus(path, "near"))
    expected = inspect(pings)
    partition(expected["rows"])
    fields = {
        "images": "image",
        "time_ns": "ns",
        "ping_id": "number",
        "resolution_m": "resolution",
        "origin_m": "origin",
        "bearings_deg": "bearings",
        "gain": "gain",
        "mode": "mode",
        "receipt_ns": "receipt",
    }
    arrays = {
        key: np.stack([getattr(p, attr) for p in pings])
        for key, attr in fields.items()
        if getattr(pings[0], attr) is not None
    }
    with tempfile.TemporaryDirectory() as tmp:
        npz = Path(tmp) / "test.npz"
        h5 = Path(tmp) / "test.h5"
        np.savez(npz, **arrays)
        with h5py.File(h5, "w") as f:
            for key, a in arrays.items():
                f[key] = a
        for file in (npz, h5):
            actual = inspect(recording(file, "near"))
            partition(actual["rows"])
            if actual != expected:
                raise ValueError(f"Audit differs for {path.name} via {file.suffix}")
            print(
                path.name,
                file.suffix,
                actual["pings"],
                "pings: identical audit and segments",
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bags", nargs="+", type=Path)
    for bag in parser.parse_args().bags:
        check(bag)
