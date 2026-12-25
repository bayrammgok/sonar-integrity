"""Pack the QGIS plugin with the parts of the package that it needs.

Usage: python tools/build_qgis.py [FOLDER]

The QGIS repository asks for a contact address. Set PLUGIN_EMAIL to add it.
"""

import os
import sys
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE = ["_cube", "checks", "cleaning", "export", "gsf", "kongsberg", "s7k"]
CORE += ["overlap", "survey", "terrain"]
NAME = "sonar_integrity_qgis"


def build(folder):
    version = tomllib.loads((ROOT / "pyproject.toml").read_text("utf8"))
    version = version["project"]["version"]
    package = ROOT / "src/sonar_integrity"
    files = {p.name: p.read_text("utf8") for p in (ROOT / "qgis").glob("*.*")}
    files["metadata.txt"] = files["metadata.txt"].replace("@VERSION@", version)
    if email := os.environ.get("PLUGIN_EMAIL"):
        files["metadata.txt"] += f"email={email}\n"
    files["LICENSE"] = (ROOT / "LICENSE").read_text("utf8")
    files["NOTICE.md"] = (ROOT / "NOTICE.md").read_text("utf8")
    files["core/__init__.py"] = (package / "__init__.py").read_text("utf8")
    for path in [package / f"{n}.py" for n in CORE] + [
        package / "BathyCube-LICENSE.txt"
    ]:
        files[f"core/{path.name}"] = path.read_text("utf8")
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{NAME}-{version}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for name in sorted(files):
            info = zipfile.ZipInfo(f"{NAME}/{name}", (2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            out.writestr(info, files[name])
    return target


if __name__ == "__main__":
    print(build(Path(sys.argv[1] if len(sys.argv) > 1 else "dist")))
