"""Compare browser audit exports and every derived segment with Python."""

import argparse
import csv
import json
import os
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

from sonar_integrity import arrays, inspection, records, repair


def verify(page, path, order):
    if path is None:
        stream = records.demo()
    else:
        page.set_input_files("#file", path)
        if path.suffix.lower() == ".parquet":
            stream = records.sovis(path, None)
        else:
            page.select_option("#order", order)
            stream = arrays.recording(path, order)
    page.click("#run")
    ref = inspection.inspect(stream, 40, 80)
    segments = repair.partition(ref["rows"])
    page.wait_for_selector("#stop", state="hidden")
    assert page.is_visible("#report"), page.inner_text("#status")
    with page.expect_download() as download:
        page.click("#json")
    output = json.loads(download.value.path().read_text())
    assert output["segments"] == segments
    assert output["levels"] == ref["levels"]
    for expected, actual in zip(ref["rows"], output["rows"], strict=True):
        for field, value in expected.items():
            if field in ("ping", "time_ns", "receipt_ns") and value is not None:
                assert str(value) == actual[field]
            elif isinstance(value, float):
                np.testing.assert_allclose(actual[field], value, atol=1e-8, rtol=0)
            else:
                assert value == actual[field], field
    indices = []
    for i in range(segments):
        page.select_option("#segments", str(i))
        with page.expect_download() as part:
            page.click("#csv")
        with part.value.path().open() as f:
            for row in csv.DictReader(f):
                assert int(row["segment"]) == i
                indices.append(int(row["index"]))
    assert indices == list(range(ref["pings"]))
    print(path.name if path else "demo", len(indices), "pings", segments, "segments")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--order", choices=["near", "far"])
    args = parser.parse_args()
    if not args.order and any(p.suffix.lower() != ".parquet" for p in args.files):
        parser.error("Specify --order near or --order far for arrays.")
    demo = Path(__file__).resolve().parents[1] / "demo"
    handler = partial(SimpleHTTPRequestHandler, directory=str(demo))
    with (
        ThreadingHTTPServer(("127.0.0.1", 0), handler) as server,
        sync_playwright() as pw,
    ):
        threading.Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(executable_path=os.getenv("STUDIO_CHROME"))
        page = browser.new_page()
        page.set_default_timeout(120000)
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto(f"http://127.0.0.1:{server.server_port}/imaging.html")
        for path in [None, *args.files]:
            verify(page, path, args.order)
        assert not errors, errors
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
