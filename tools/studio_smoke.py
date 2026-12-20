"""Exercise the installed Studio with Chromium, optionally on real recordings."""

import argparse
import os
import subprocess
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="*", type=Path)
    parser.add_argument("--screenshot", type=Path)
    args = parser.parse_args()
    server = subprocess.Popen(
        ["sonar-studio", "--no-browser"], stdout=subprocess.PIPE, text=True
    )
    try:
        address = server.stdout.readline().strip().split()[-1]
        assert address.startswith("http://127.0.0.1:")
        with sync_playwright() as pw, tempfile.TemporaryDirectory() as folder:
            browser = pw.chromium.launch(
                executable_path=os.environ.get("STUDIO_CHROME"),
                args=["--enable-unsafe-swiftshader"],
            )
            page = browser.new_page(
                viewport={"width": 1440, "height": 940}, locale="en-US"
            )
            page.set_default_timeout(120000)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.goto(address)
            page.wait_for_selector("#map canvas")
            page.click("#top")
            page.click("#reset")
            page.select_option("#scale", "3")
            page.wait_for_timeout(300)
            if args.screenshot:
                page.screenshot(path=args.screenshot)
            page.select_option("#example", "demo")
            page.frame_locator("#report").locator("h1").wait_for()
            for i, path in enumerate([None, *args.inputs]):
                if path:
                    page.set_input_files("#file", path)
                    if path.name == "M0860005.all":
                        page.fill("#cell", "4")
                    page.click("#run")
                page.wait_for_selector("#run:enabled")
                assert page.get_attribute("#status", "data-error") == "false", (
                    page.inner_text("#status")
                )
                with page.expect_download() as dl:
                    page.click("#save")
                archive = Path(folder) / f"report{i}.zip"
                dl.value.save_as(archive)
                with zipfile.ZipFile(archive) as z:
                    assert z.testzip() is None and "run.json" in z.namelist()
                    assert ("surface.csv" in z.namelist()) == page.is_visible("#scene")
                    assert "surface.csv" in z.namelist() or "pings.csv" in z.namelist()
                print(
                    path.name if path else "demo",
                    page.inner_text("#numbers").replace("\n", " "),
                    flush=True,
                )
            assert not errors, errors
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=10)


if __name__ == "__main__":
    main()
