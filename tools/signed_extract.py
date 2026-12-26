"""Extract only pinned byte ranges from locally obtained research datasets."""

import hashlib
import sys
from pathlib import Path

RANGES = {
    "ara2": (1283154807, 1351910441),
    "ara5": (3208495327, 3275783941),
    "ara8": (5146245815, 5215694309),
    "ara35": (2258264611, 2325888762),
    "ara65": (4178434714, 4248600530),
    "ara10": (648700698, 718057091),
    "ara90": (5788310625, 5857278095),
    "index": (37630430505, 37633430504),
}


def main(bag, archive, out):
    out.mkdir(exist_ok=True, parents=True)
    for manifest in sorted(
        (Path(__file__).resolve().parents[1] / "docs/signed").glob("*.sha256")
    ):
        for line in manifest.read_text().splitlines():
            sha, name = line.split()
            if name in RANGES:
                start, stop = RANGES[name]
            else:
                start, stop = map(int, name.split("-"))
                if not 0 <= start <= stop < 37633430505 or stop - start > 20000000:
                    raise ValueError(name)
            path = out / name
            if path.exists():
                raw = path.read_bytes()
            else:
                with (bag if name.startswith("ara") else archive).open("rb") as f:
                    f.seek(start)
                    raw = f.read(stop - start + 1)
            if hashlib.sha256(raw).hexdigest() != sha:
                raise ValueError(f"Unexpected input: {name}")
            if not path.exists():
                with path.open("xb") as f:
                    f.write(raw)


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
