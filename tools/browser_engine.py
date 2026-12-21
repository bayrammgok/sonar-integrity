"""Bundle the exact desktop analysis kernels for the browser worker."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/sonar_integrity"


def bundle():
    files = {}
    for name in ["arrays", "records", "core", "inspection", "repair", "terrain"]:
        source = (SRC / f"{name}.py").read_text(encoding="utf8")
        if name == "terrain":
            source = source.split("def blend(")[0].replace(
                "from ._cube import CubeGrid, CubeParameters", ""
            )
        if name == "repair":
            node = next(
                n
                for n in ast.parse(source).body
                if isinstance(n, ast.FunctionDef) and n.name == "partition"
            )
            source = ast.get_source_segment(source, node)
        files[name] = source
    return json.dumps(files, sort_keys=True)


if __name__ == "__main__":
    (ROOT / "demo/kernels.json").write_text(bundle(), encoding="utf8")
