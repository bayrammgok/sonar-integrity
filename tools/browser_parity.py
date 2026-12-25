"""Check the static explorer against the installed Studio on trusted files."""

import argparse
import json
import os
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

from sonar_integrity.survey import reconstruct


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", type=Path, nargs="+")
    parser.add_argument("--cell", type=float, default=2)
    parser.add_argument("--adaptive", action="store_true")
    args = parser.parse_args()
    demo = Path(__file__).resolve().parents[1] / "demo"
    handler = partial(SimpleHTTPRequestHandler, directory=str(demo))
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), handler) as server,
        sync_playwright() as pw,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("STUDIO_CHROME"))
        page = browser.new_page()
        page.set_default_timeout(60000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"http://127.0.0.1:{server.server_port}/classic.html")
        page.wait_for_selector("#map canvas")
        for path in args.files:
            with tempfile.TemporaryDirectory() as folder:
                out = Path(folder) / "out"
                method = "local" if args.adaptive else "mean"
                ref, _ = reconstruct(path, out, args.cell, method)
                if args.adaptive and page.input_value("#estimator") != method:
                    page.select_option("#estimator", method)
                    page.wait_for_selector("#color:enabled")
                page.fill("#cell", str(args.cell))
                page.set_input_files("#file", path)
                page.wait_for_selector("#abort", state="hidden")
                assert not page.locator("#message.error").count(), page.inner_text(
                    "#message"
                )
                with page.expect_download() as download:
                    page.click("#export")
                grid = json.loads(download.value.path().read_text())
                assert grid["method"] == method
                assert list(ref["shape"]) == grid["shape"]
                for key in ("points", "occupied", "cell_m"):
                    assert ref[key] == grid[key], key
                for key in ("x0", "y0"):
                    assert abs(ref[key] - grid[key]) < 1e-6
                with np.load(out / "grids.npz") as layers:
                    actual = np.asarray(grid["depth_m"], float).reshape(grid["shape"])
                    np.testing.assert_allclose(
                        actual, layers[method], atol=1e-6, rtol=0
                    )
                    print(
                        path.name,
                        grid["points"],
                        "max difference (m)",
                        np.nanmax(abs(actual - layers[method])),
                    )
        assert not errors, errors
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
