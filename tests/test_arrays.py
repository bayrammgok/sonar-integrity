import json

import numpy as np
import pytest

from sonar_integrity.arrays import iter_arrays, recording
from sonar_integrity.audit import main
from sonar_integrity.inspection import inspect


def example():
    return {
        "images": np.arange(60, dtype=np.uint8).reshape(3, 10, 2),
        "time_ns": np.array([10**18, 10**18 + 1, 10**18 + 2]),
        "ping_id": np.array([10, 11, 12]),
        "resolution_m": 0.01,
        "origin_m": 0.0,
        "bearings_deg": np.array([10, -10]),
    }


@pytest.mark.parametrize("ext", ["npz", "h5"])
def test_cli(tmp_path, ext):
    source = tmp_path / f"input.{ext}"
    a = example()
    expected = inspect(iter_arrays(a, order="near"))
    a["images"] = a["images"][:, ::-1]
    if ext == "npz":
        np.savez(source, **a)
    else:
        h5py = pytest.importorskip("h5py")
        with h5py.File(source, "w") as f:
            for key, value in a.items():
                f[key] = value
    assert inspect(recording(source, "far")) == expected
    out = tmp_path / "result"
    main(["arrays", str(source), "--order", "far", "--repair", "--out", str(out)])
    report = json.loads((out / "audit.json").read_text())
    assert report["rows"][1]["time_ns"] == 10**18 + 1
    assert report["repair"]["profile"] == "segmentation only"
    assert (out / "SHA256SUMS").is_file()


@pytest.mark.parametrize(
    "key,value",
    [
        ("time_ns", np.zeros(3)),
        ("ping_id", np.arange(2)),
        ("origin_m", -1),
        ("resolution_m", np.nan),
        ("bearings_deg", np.array([1, 1])),
        ("images", np.zeros((3, 10, 2), dtype=float)),
    ],
)
def test_bad_arrays(key, value):
    with pytest.raises(ValueError):
        inspect(iter_arrays({**example(), key: value}, order="near"))


def test_no_pickle(tmp_path):
    path = tmp_path / "bad.npz"
    np.savez(path, **{**example(), "images": np.array([None])})
    with pytest.raises(ValueError, match="Object arrays"):
        list(recording(path, "near"))


def test_no_external_data(tmp_path):
    h5py = pytest.importorskip("h5py")
    path = tmp_path / "linked.h5"
    with h5py.File(path, "w") as f:
        f["images"] = h5py.ExternalLink("other.h5", "/images")
    with pytest.raises(TypeError, match="Linked"):
        list(recording(path, "near"))
