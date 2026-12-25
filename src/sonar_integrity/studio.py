"""Session-scoped, loopback-only Studio for trusted local survey files."""

import argparse
import contextlib
import io
import json
import secrets
import shutil
import tempfile
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.metadata import version
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from . import audit
from .survey import reconstruct

LIMIT = 1024**3
KINDS = {
    ".npz": "arrays",
    ".h5": "arrays",
    ".hdf5": "arrays",
    ".bag": "oculus",
    ".db3": "ros2",
    ".mcap": "ros2",
    ".parquet": "sovis",
}
SURVEYS = {".csv", ".all", ".kmall", ".gsf", ".s7k"}
ASSETS = {
    "studio.html": "text/html; charset=utf-8",
    "three.min.js": "text/javascript",
    "studio.js": "text/javascript",
    "studio.css": "text/css",
}


def process(path, options, root):
    suffix = path.suffix.lower() if path else ""
    out = root / "output"
    meta = {"version": version("sonar-integrity"), "options": options}
    if suffix in SURVEYS or (not path and options.get("demo") == "survey"):
        cell = float(options["cell"]) if options.get("cell") else None
        summary, layers = reconstruct(path, out, cell, options.get("method", "mean"))
        result = {"type": "surface", "summary": summary, "layers": layers}
        meta["input_sha256"] = audit.digest(path) if path else None
    else:
        kind = KINDS[suffix] if path else "demo"
        args = [
            kind,
            *([str(path)] if path else []),
            "--out",
            str(out),
            "--threshold",
            str(int(options.get("threshold", 40))),
        ]
        if options.get("repair", True):
            args.append("--repair")
        if kind in ("arrays", "oculus", "ros2"):
            args.extend(["--order", options.get("order", "")])
        if kind == "ros2":
            for key in ("topic", "resolution_m", "origin_m"):
                args.extend(["--" + key.replace("_", "-"), str(options.get(key, ""))])
        err = io.StringIO()
        try:
            with (
                contextlib.redirect_stderr(err),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                audit.main(args)
        except SystemExit as exc:
            raise ValueError(
                err.getvalue().strip().split("error: ")[-1][-350:]
            ) from exc
        data = json.loads((out / "audit.json").read_text(encoding="utf8"))
        result = {"type": "audit", "pings": data["pings"], "beams": data["beams"]}
        meta["input_sha256"] = data["input_sha256"]
    with zipfile.ZipFile(root / "analysis.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.iterdir()):
            z.write(f, f.name)
        z.writestr("run.json", json.dumps(meta, allow_nan=False, indent=2))
    return result


class Studio(ThreadingHTTPServer):
    daemon_threads = False

    def __init__(self, root, port=0):
        super().__init__(("127.0.0.1", port), Handler)
        self.root = root
        self.lock = threading.Lock()
        self.token = secrets.token_urlsafe(24)
        self.origin = f"http://127.0.0.1:{self.server_port}"
        self.url = f"{self.origin}/{self.token}/"
        self.latest = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, data, mime, status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'self'; object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        self.wfile.write(data)

    def route(self):
        s = self.server
        prefix = "/" + s.token + "/"
        if "http://" + self.headers.get(
            "Host", ""
        ) != s.origin or not self.path.startswith(prefix):
            return None
        return urlsplit(self.path).path[len(prefix) :] or "studio.html"

    def do_GET(self):
        r = self.route()
        if r in ASSETS:
            return self.reply(
                files("sonar_integrity").joinpath(r).read_bytes(), ASSETS[r]
            )
        s = self.server
        with s.lock:
            if s.latest and r == s.latest.name + "/analysis.zip":
                return self.reply(
                    (s.latest / "analysis.zip").read_bytes(), "application/zip"
                )
            if s.latest and r == s.latest.name + "/index.html":
                report = s.latest / "output" / "index.html"
                if report.exists():
                    body = report.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header(
                        "Content-Security-Policy",
                        "sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'self'",
                    )
                    self.end_headers()
                    return self.wfile.write(body)
        self.send_error(404)

    def do_POST(self):
        s = self.server
        if (
            self.route() != "analyze"
            or self.headers.get("Origin") != s.origin
            or "X-Settings" not in self.headers
        ):
            return self.send_error(403)
        if not s.lock.acquire(False):
            return self.send_error(409)
        root = None
        try:
            options = json.loads(self.headers["X-Settings"])
            suffix = options.get("suffix", "")
            n = int(self.headers.get("Content-Length", -1))
            if not 0 <= n <= LIMIT or bool(n) != bool(suffix):
                raise ValueError("Use a nonempty file up to 1 GiB.")
            if suffix and suffix not in SURVEYS and suffix not in KINDS:
                raise ValueError("Unsupported file format.")
            root = Path(tempfile.mkdtemp(dir=s.root))
            path = None
            if n:
                path = root / ("recording" + suffix)
                with path.open("wb") as out:
                    while n:
                        block = self.rfile.read(min(n, 1024 * 1024))
                        if not block:
                            raise ValueError("Upload interrupted.")
                        out.write(block)
                        n -= len(block)
            result = process(path, options, root)
            result["id"] = root.name
            payload = json.dumps(result, allow_nan=False).encode()
            if path:
                path.unlink()
            previous = s.latest
            s.latest = root
            if previous:
                shutil.rmtree(previous, ignore_errors=True)
            status = 200
        except Exception as exc:  # noqa: BLE001 - isolate reader failures at the HTTP boundary
            status = 400
            payload = json.dumps(
                {"error": str(exc)[:450] or "Cannot read this recording."}
            ).encode()
        finally:
            if root and root != s.latest:
                shutil.rmtree(root, ignore_errors=True)
            s.lock.release()
        self.reply(payload, "application/json", status)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp, Studio(Path(tmp), args.port) as server:
        print(
            "Sonar Integrity Studio", version("sonar-integrity"), server.url, flush=True
        )
        print("Press Ctrl+C to stop and discard temporary reports.")
        if not args.no_browser:
            webbrowser.open(server.url)
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()


if __name__ == "__main__":
    main()
