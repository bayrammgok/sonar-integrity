"""The plugin archive must be complete and importable without the package."""

import subprocess
import sys
import zipfile

import build_qgis


def test_archive(tmp_path):
    target = build_qgis.build(tmp_path / "out")
    with zipfile.ZipFile(target) as packed:
        packed.extractall(tmp_path)
    root = tmp_path / build_qgis.NAME
    text = (root / "metadata.txt").read_text("utf8")
    assert "@VERSION@" not in text and "version=" in text
    assert (root / "LICENSE").exists() and (root / "icon.svg").exists()
    # -I hides the repository, so a missing module of the package shows up.
    code = f"import sys; sys.path.insert(0, {str(root)!r}); from core import overlap"
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
