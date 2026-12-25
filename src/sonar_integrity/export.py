"""Write the soundings without the marked ones, and the marked ones apart."""

import numpy as np

from .kongsberg import geographic


def clock(ms):
    """Time of day as HH:MM:SS.mmm."""
    ms = int(ms) % 86400000
    return (
        f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}.{ms % 1000:03}"
    )


def tables(points, hidden, origin, track):
    """Text of both files. Every sounding is in exactly one of them.

    With an origin the positions are WGS 84 longitude and latitude. Without
    one they stay in the metres of the input table.
    """
    x, y = points[:, 0], points[:, 1]
    names, digits = "x_m,y_m", 3
    if origin:
        x, y = geographic(*origin).transform(x, y, direction="INVERSE")
        names, digits = "longitude,latitude", 8
    place = np.char.mod(f"%.{digits}f", np.c_[x, y])
    depth = np.char.mod("%.3f", points[:, 2])
    keep = np.flatnonzero(~hidden)
    clean = [f"{place[i, 0]} {place[i, 1]} {depth[i]}\n" for i in keep]
    times = [clock(t[0]) for t in track] if track else None
    marked = [f"{names},depth_m,ping,time_of_day\n"]
    for i in np.flatnonzero(hidden):
        ping = int(points[i, 3])
        when = times[ping] if times else ""
        marked.append(f"{place[i, 0]},{place[i, 1]},{depth[i]},{ping},{when}\n")
    return "".join(clean), "".join(marked)


def write(folder, name, points, hidden, origin, line):
    """Create both files. An existing file is an error and stays as it is."""
    texts = tables(points, hidden, origin, line[2] if line else None)
    paths = folder / f"{name}clean.xyz", folder / f"{name}marked.csv"
    for path in paths:
        if path.exists():
            raise FileExistsError(f"{path.name} already exists")
    for path, text in zip(paths, texts, strict=True):
        with path.open("x", encoding="utf8", newline="\n") as f:
            f.write(text)
