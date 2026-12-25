"""Release contract for the local HTTP UI, adapters and exported surfaces."""

import io
import json
import struct
import threading
import zipfile
from http.client import HTTPConnection

import numpy as np
import pytest

from sonar_integrity.studio import Studio, process
from sonar_integrity.survey import demo, load, surface


def test_session(tmp_path):
    with Studio(tmp_path) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()

        def call(route, body=None, origin=None):
            con = HTTPConnection(*server.server_address, timeout=10)
            con.request(
                "GET" if body is None else "POST",
                route,
                body,
                {
                    "Origin": origin or server.origin,
                    "X-Settings": '{"suffix":".csv","cell":1}',
                },
            )
            response = con.getresponse()
            data = response.read()
            con.close()
            return response.status, data

        try:
            base = "/" + server.token + "/"
            assert call("/")[0] == 404
            assert b"Sonar Integrity" in call(base)[1]
            for asset in ["studio.css", "studio.js", "three.min.js"]:
                assert call(base + asset)[0] == 200
            route = base + "analyze"
            assert call(route, b"bad", "https://example.org")[0] == 403
            assert call(route, b"bad")[0] == 400
            status, data = call(
                route, b"x_m,y_m,depth_m,ping\n0,1,3,1\n0,1,5,2\n1,0,6,3"
            )
            assert status == 200
            result = json.loads(data)
            assert result["layers"]["mean"] == [4, None, None, 6]
            archive = call(base + result["id"] + "/analysis.zip")[1]
            with zipfile.ZipFile(io.BytesIO(archive)) as z:
                assert z.testzip() is None
                assert set(z.namelist()) == {
                    "run.json",
                    "survey.json",
                    "surface.csv",
                    "clean.xyz",
                    "marked.csv",
                    "grids.npz",
                    "checks.json",
                }
                assert b"0.5,0.5,4" in z.read("surface.csv")
        finally:
            server.shutdown()
            thread.join()


def test_imaging_archive(tmp_path):
    p = tmp_path / "input.npz"
    np.savez(
        p,
        images=np.zeros((4, 20, 4), dtype=np.uint8),
        time_ns=np.arange(4) * 1000000,
        ping_id=np.arange(4),
        resolution_m=0.1,
        origin_m=0.1,
    )
    original = p.read_bytes()
    result = process(p, {"order": "near"}, tmp_path)
    assert result["pings"] == 4 and p.read_bytes() == original
    with zipfile.ZipFile(tmp_path / "analysis.zip") as z:
        assert {"index.html", "audit.json", "SHA256SUMS", "pings.csv"} <= set(
            z.namelist()
        )


def test_local():
    g, *_ = surface(demo(), 3, "local")
    assert np.isfinite(g["local"]).all()
    assert np.mean(abs(g["local"] - g["mean"])) < 0.5


def test_balanced():
    i, j = np.indices((48, 48)).reshape(2, -1)
    p = np.c_[j, -i, 10 + 0.03 * j + 0.01 * i + 0.01 * np.sin(j), i]
    g, x, y, step = surface(p, 1, "balanced")
    assert (x, y, step) == (0, 0, 2)
    assert g["balanced"].shape == (24, 24)
    w = np.ones(24)
    w[[0, -1]] = 0.5
    assert abs(w @ (g["balanced"] - g["plane"]) @ w) < 1e-9
    p[0] = p[1]
    with pytest.raises(ValueError):
        surface(p, 1, "balanced")


@pytest.mark.parametrize("ext", [".kmall", ".all"])
def test_truncated(tmp_path, ext):
    p = tmp_path / ("line" + ext)
    p.write_bytes(struct.pack("<I", 1024))
    with pytest.raises(ValueError):
        load(p)


@pytest.mark.parametrize("cell", [0, -1, float("nan"), 1e-10])
def test_cell_limits(cell):
    with pytest.raises(ValueError):
        surface(demo(), cell, "mean")


def test_sparse():
    with pytest.raises(ValueError):
        surface(np.array([[0, 0, 1, 0], [1, 1, 2, 1], [1e6, 0, 3, 2]]), 1, "mean")
