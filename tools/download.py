"""Fetch the three public ROS bags to a separate directory. Never overwrite a bag."""

import concurrent.futures as cf
import hashlib
import sys
import time
import urllib.request
from pathlib import Path

FILES = {
    "line": ("1zXpRlh0Py1Kpo5hxmEw1c-tEuJFNNgMf", 537657894),
    "L-shape": ("1-9RKfiI95o-LDyXq6VYM7Hbu-J6295Ek", 763243543),
    "circle": ("1zaARZei0Ia0-Ub7ZfkIIesQiDM4kUjie", 2010063099),
}
HASHES = {
    "line": "60ca00ecad6c51249b5ef9ae8b220b0dc9ed6461b16d5474c5b2825c6a2040d3",
    "L-shape": "f753bd9395ce071f468283c99c572b5c6112d8aa749de89867e0fc55fd6cc722",
    "circle": "66cf144e5778366a4a37683f5119f6e5ee4728304edca7b1ebb8493e80539d4e",
}
BLOCK = 32 * 1024**2


def fetch(folder, name, file_id, size):
    dest = folder / (name + ".bag")
    url = f"https://drive.usercontent.google.com/download?id={file_id}&export=download&confirm=t"

    def part(start):
        end = min(size, start + BLOCK) - 1
        file = folder / f"{name}.{start}.part"
        if file.exists() and file.stat().st_size == end - start + 1:
            return file
        for attempt in range(5):
            try:
                request = urllib.request.Request(
                    url, headers={"Range": f"bytes={start}-{end}"}
                )
                with urllib.request.urlopen(request, timeout=90) as response:
                    expected = f"bytes {start}-{end}/{size}"
                    if response.headers.get("Content-Range") != expected:
                        raise ValueError(
                            (expected, response.headers.get("Content-Range"))
                        )
                    data = response.read(BLOCK + 1)
                    if len(data) != end - start + 1:
                        raise ValueError("incomplete response")
                    file.write_bytes(data)
                    return file
            except (ValueError, OSError) as exc:
                print(name, start, exc, flush=True)
                if attempt == 4:
                    raise
                time.sleep(2**attempt)

    if not dest.exists():
        with cf.ThreadPoolExecutor(4) as pool:
            parts = list(pool.map(part, range(0, size, BLOCK)))
        if not parts[0].read_bytes().startswith(b"#ROSBAG V2.0"):
            raise ValueError("invalid ROS bag")
        with dest.open("xb") as out:
            for path in parts:
                out.write(path.read_bytes())
        for path in parts:
            path.unlink()
    if dest.stat().st_size != size:
        raise ValueError("unexpected size")
    with dest.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != HASHES[name]:
            raise ValueError(f"Checksum mismatch for {dest}")
        print(name, size, digest, flush=True)


if __name__ == "__main__":
    target = Path(sys.argv[1])
    target.mkdir(parents=True, exist_ok=True)
    for label, info in FILES.items():
        fetch(target, label, *info)
