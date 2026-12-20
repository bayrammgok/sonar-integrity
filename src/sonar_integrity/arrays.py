"""Portable ping arrays for labs without a native recording adapter."""

from pathlib import Path
from zipfile import BadZipFile

import numpy as np

from .records import Ping


def iter_arrays(arrays, *, order):
    """Yield pings from a mapping of arrays, reading image stacks one frame at a time."""
    if order not in ("near", "far"):
        raise ValueError("Specify near or far for the first range row")
    required = {"images", "time_ns", "ping_id", "resolution_m", "origin_m"}
    optional = {"bearings_deg", "gain", "mode", "receipt_ns"}
    missing = required.difference(arrays.keys())
    if missing:
        raise ValueError("Missing arrays: " + ", ".join(sorted(missing)))
    images = arrays["images"]
    if images.ndim != 3 or images.dtype != np.uint8 or not images.shape[0]:
        raise ValueError("Expected nonempty uint8 images [ping, range, beam]")
    n, _, beams = images.shape
    columns = {}
    for key in sorted((required | optional).intersection(arrays.keys()) - {"images"}):
        a = np.asarray(arrays[key])
        shapes = [(n,)]
        if key == "bearings_deg":
            shapes = [(beams,), (n, beams)]
        elif key in ("resolution_m", "origin_m"):
            shapes.append(())
        integer = key in ("time_ns", "receipt_ns", "ping_id", "mode")
        if a.shape not in shapes or a.dtype.kind not in ("iu" if integer else "iuf"):
            raise ValueError(
                f"Invalid {key}: expected {'integer' if integer else 'numeric'} shape {shapes}"
            )
        if key == "bearings_deg":
            a = a.astype(float)
        elif a.ndim == 0:
            a = np.broadcast_to(a, (n,))
        columns[key] = a
    angles = columns.get("bearings_deg")
    for i in range(n):
        frame = images[i]
        yield Ping(
            int(columns["ping_id"][i]),
            int(columns["time_ns"][i]),
            frame if order == "near" else frame[::-1],
            float(columns["resolution_m"][i]),
            angles[i] if angles is not None and angles.ndim == 2 else angles,
            origin=float(columns["origin_m"][i]),
            receipt=int(columns["receipt_ns"][i]) if "receipt_ns" in columns else None,
            gain=float(columns["gain"][i]) if "gain" in columns else None,
            mode=int(columns["mode"][i]) if "mode" in columns else None,
        )


def recording(path, order):
    """Load an explicitly mapped NPZ or self-contained HDF5 recording."""
    path = Path(path)
    if path.suffix.lower() == ".npz":
        try:
            archive = np.load(path, allow_pickle=False)
            if not isinstance(archive, np.lib.npyio.NpzFile):
                raise TypeError("Expected a NumPy NPZ archive")
            with archive:
                if len(set(archive.files)) != len(archive.files):
                    raise ValueError("Duplicate NPZ keys")
                yield from iter_arrays(archive, order=order)
        except (BadZipFile, EOFError) as exc:
            raise ValueError("Invalid NPZ recording") from exc
    elif path.suffix.lower() in (".h5", ".hdf5"):
        import h5py

        with h5py.File(path, "r") as f:
            for key in f:
                if not isinstance(f.get(key, getlink=True), h5py.HardLink):
                    raise TypeError(f"Linked HDF5 entry: {key}")
                dataset = f[key]
                if (
                    not isinstance(dataset, h5py.Dataset)
                    or dataset.is_virtual
                    or dataset.external
                    or dataset.shape is None
                ):
                    raise ValueError(f"Expected a local HDF5 dataset: {key}")
            yield from iter_arrays(f, order=order)
    else:
        raise ValueError("Use .npz, .h5 or .hdf5 for array recordings")
