"""Run the built QGIS plugin and compare its layers with the package.

Use the Python of a QGIS installation, without a display if needed:
python-qgis tools/check_qgis.py [RECORDING ...]
"""

import os
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "tests")]

import build_qgis
from gsf_example import survey as example
from osgeo import gdal, ogr
from qgis.core import QgsApplication, QgsProcessingFeedback

from sonar_integrity import survey
from sonar_integrity.kongsberg import geographic

gdal.UseExceptions()


def check(processing, path, folder):
    """The surface and the marked soundings must equal those of the package."""
    out = folder / path.stem
    out.mkdir()
    result = processing.run(
        "sonarintegrity:checkline",
        {
            "INPUT": str(path),
            "SURFACE": str(out / "surface.tif"),
            "MARKED": str(out / "marked.gpkg"),
        },
        feedback=QgsProcessingFeedback(False),
    )
    points, origin, line = survey.load_line(path)
    hidden, _ = survey.inspect_line(points, line)
    cell = survey.auto_cell(points, "mean")
    layers, x, y, cell = survey.surface(points, cell, "mean")
    mean = survey.split(points, hidden, cell, layers)[0]
    raster = gdal.Open(result["SURFACE"])
    grid = raster.ReadAsArray()
    grid = np.where(grid == -9999, np.nan, grid)
    np.testing.assert_allclose(grid, mean.astype("f4"))
    left, width, _, top, _, height = raster.GetGeoTransform()
    np.testing.assert_allclose(
        [left + cell / 2, top - cell / 2, width, -height], [x, y, cell, cell]
    )
    assert bool(raster.GetProjection()) == bool(origin)
    source = ogr.Open(result["MARKED"])
    rows = [
        (f.GetGeometryRef().GetX(), f.GetGeometryRef().GetY(), f["depth_m"], f["ping"])
        for f in source.GetLayer()
    ]
    wanted = points[hidden].copy()
    if origin and len(wanted):
        back = geographic(*origin).transform(*wanted[:, :2].T, direction="INVERSE")
        wanted[:, :2] = np.c_[back]
    np.testing.assert_allclose(
        np.array(rows).reshape(-1, 4), wanted, rtol=0, atol=1e-3 if not origin else 6e-4
    )
    if origin and len(wanted):
        np.testing.assert_allclose(np.array(rows)[:, :2], wanted[:, :2], atol=1e-9)
    print(f"{path.name}: identical surface {grid.shape} and {len(rows)} marks")


def main():
    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", ""), True)
    app = QgsApplication([], False)
    app.initQgis()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        folder = Path(tmp)
        with zipfile.ZipFile(build_qgis.build(folder / "zip")) as packed:
            packed.extractall(folder / "plugins")
        plugins = Path(QgsApplication.pkgDataPath(), "python/plugins")
        sys.path[:0] = [str(folder / "plugins"), str(plugins)]
        import processing
        from processing.core.Processing import Processing
        from sonar_integrity_qgis.plugin import Provider

        Processing.initialize()
        provider = Provider()
        QgsApplication.processingRegistry().addProvider(provider)
        line, table = folder / "line.gsf", folder / "plain.csv"
        line.write_bytes(example())
        points = survey.load_line(line)[0]
        names = "x_m,y_m,depth_m,ping"
        np.savetxt(table, points, "%.4f,%.4f,%.3f,%d", header=names, comments="")
        for path in [line, table, *map(Path, sys.argv[1:])]:
            check(processing, path, folder)
        lines = folder / "lines"
        lines.mkdir()
        for name, start in (("a.gsf", 1000), ("copy.gsf", 1000), ("b.gsf", 9000)):
            (lines / name).write_bytes(example(start=start))
        result = processing.run(
            "sonarintegrity:comparepasses",
            {"INPUT": str(lines), "PASSES": str(folder / "passes.gpkg")},
            feedback=QgsProcessingFeedback(False),
        )
        assert (result["PAIRS"], result["LOOK"]) == (2, 0), result
        print("Two equal passes agree, and a copy is not a pass.")


if __name__ == "__main__":
    main()
