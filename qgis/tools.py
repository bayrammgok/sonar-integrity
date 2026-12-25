"""Processing tools that run the package on survey lines."""

from pathlib import Path

import numpy as np
from osgeo import gdal

from qgis.core import (
    QgsColorRampShader,
    QgsCoordinateReferenceSystem,
    QgsFeature,
    QgsFeatureSink,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsMarkerSymbol,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterFile,
    QgsProcessingParameterNumber,
    QgsProcessingParameterRasterDestination,
    QgsRasterShader,
    QgsRuleBasedRenderer,
    QgsSingleBandPseudoColorRenderer,
    QgsSingleSymbolRenderer,
    QgsStyle,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType

from .core import overlap, survey
from .core.export import clock
from .core.kongsberg import geographic

WGS84 = QgsCoordinateReferenceSystem("EPSG:4326")
LIMITS = (
    "Marks are places to look at, not proven errors. No tide or datum correction "
    "is applied. Do not use the result for navigation or charting."
)


def dot(colour, size):
    return QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": colour, "outline_style": "no", "size": str(size)}
    )


def paint_surface(layer):
    """Shallow is light and deep is dark, within this line's own range."""
    stats = layer.dataProvider().bandStatistics(1)
    ramp = QgsStyle.defaultStyle().colorRamp("Viridis")
    if not ramp or stats.minimumValue >= stats.maximumValue:
        return
    ramp.invert()
    colours = QgsColorRampShader(stats.minimumValue, stats.maximumValue, ramp)
    colours.classifyColorRamp(255, 1)
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(colours)
    layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader))


def paint_marked(layer):
    layer.setRenderer(QgsSingleSymbolRenderer(dot("#e5362b", 1.2)))


def paint_passes(layer):
    root = QgsRuleBasedRenderer.Rule(None)
    for rule, label, symbol in (
        ('"look"', "Look again", dot("#e5362b", 4)),
        ('NOT "look"', "The passes agree", dot("#2a9d6f", 3)),
    ):
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, rule, label))
    layer.setRenderer(QgsRuleBasedRenderer(root))


kept = []  # QGIS does not hold a reference to a painter, so this list must


class Painter(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, paint):
        super().__init__()
        self.paint = paint
        kept.append(self)

    def postProcessLayer(self, layer, context, feedback):
        self.paint(layer)
        layer.triggerRepaint()


def style(context, place, paint):
    if context.willLoadLayerOnCompletion(place):
        details = context.layerToLoadOnCompletionDetails(place)
        details.setPostProcessor(Painter(paint))


def columns(**kinds):
    fields = QgsFields()
    for name, kind in kinds.items():
        fields.append(QgsField(name, kind))
    return fields


def feature(fields, x, y, *values):
    row = QgsFeature(fields)
    row.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(float(x), float(y))))
    row.setAttributes(list(values))
    return row


class Tool(QgsProcessingAlgorithm):
    def name(self):
        return self.NAME

    def displayName(self):
        return self.TITLE

    def shortHelpString(self):
        return f"{self.HELP}\n\n{LIMITS}"

    def createInstance(self):
        return type(self)()


class CheckLine(Tool):
    NAME, TITLE = "checkline", "Check a sonar recording"
    HELP = (
        "Draws the depth surface of one multibeam line and puts a red point on "
        "every sounding that disagrees with its neighbours. Opens Kongsberg ALL "
        "and KMALL, GSF 3, Reson S7K logged by Teledyne PDS, and CSV with the "
        "header x_m,y_m,depth_m,ping. A CSV has no position on Earth, so its "
        "layers have no coordinate system. The recording itself is not changed."
    )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "INPUT",
                "Recording",
                fileFilter="Sonar recordings (*.all *.kmall *.gsf *.s7k *.csv)",
            )
        )
        self.addParameter(
            QgsProcessingParameterNumber(
                "CELL",
                "Cell size in metres (empty: chosen from the soundings)",
                QgsProcessingParameterNumber.Type.Double,
                optional=True,
                minValue=0.01,
                maxValue=10000,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                "HIDE", "Leave marked soundings out of the surface", True
            )
        )
        self.addParameter(
            QgsProcessingParameterRasterDestination("SURFACE", "Depth surface")
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                "MARKED", "Marked soundings", QgsProcessing.SourceType.TypeVectorPoint
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        path = Path(self.parameterAsFile(parameters, "INPUT", context))
        cell = None
        if parameters.get("CELL") is not None:
            cell = self.parameterAsDouble(parameters, "CELL", context)
        try:
            if path.suffix.lower() not in survey.checks.KINDS:
                raise ValueError("Use an ALL, KMALL, GSF, S7K or CSV recording.")
            points, origin, line = survey.load_line(path)
            survey.validate(points)
            feedback.setProgress(30)
            hidden, summary = survey.inspect_line(points, line)
            feedback.setProgress(60)
            if feedback.isCanceled():
                return {}
            wanted = cell or survey.auto_cell(points, "mean")
            cell = survey.fit_cell(points, wanted, "mean")
            layers, x, y, cell = survey.surface(points, cell, "mean")
        except (OSError, ValueError) as exc:
            raise QgsProcessingException(f"{path.name}: {exc}") from exc
        if cell != wanted:
            feedback.pushInfo(f"The area is too large for {wanted:g} m cells.")
        feedback.pushInfo(f"Cell size {cell:g} m")
        grid = layers["mean"]
        if self.parameterAsBoolean(parameters, "HIDE", context):
            grid = survey.split(points, hidden, cell, layers)[0]
        target = self.parameterAsOutputLayer(parameters, "SURFACE", context)
        self.write(target, grid, x - cell / 2, y + cell / 2, cell, origin)
        style(context, target, paint_surface)
        feedback.setProgress(75)

        kind = QMetaType.Type
        fields = columns(depth_m=kind.Double, ping=kind.Int, time_of_day=kind.QString)
        sink, marked = self.parameterAsSink(
            parameters,
            "MARKED",
            context,
            fields,
            QgsWkbTypes.Type.Point,
            WGS84 if origin else QgsCoordinateReferenceSystem(),
        )
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "MARKED"))
        rows = points[hidden]
        east, north = rows[:, 0], rows[:, 1]
        if origin and len(rows):
            east, north = geographic(*origin).transform(
                east, north, direction="INVERSE"
            )
        for a, b, (depth, ping) in zip(east, north, rows[:, 2:], strict=True):
            when = clock(line[2][int(ping)][0]) if line else None
            sink.addFeature(
                feature(fields, a, b, round(float(depth), 3), int(ping), when),
                QgsFeatureSink.Flag.FastInsert,
            )
        style(context, marked, paint_marked)
        feedback.pushInfo(
            f"{int(hidden.sum())} of {len(points)} soundings are marked. "
            f"{summary['marked_pings']} of {summary['pings']} pings have unusual "
            f"depths. {summary['gaps']} pauses."
        )
        return {
            "SURFACE": target,
            "MARKED": marked,
            "SOUNDINGS": len(points),
            "MARKED_COUNT": int(hidden.sum()),
        }

    @staticmethod
    def write(target, grid, left, top, cell, origin):
        rows, cols = grid.shape
        file = gdal.GetDriverByName("GTiff").Create(
            target, cols, rows, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE"]
        )
        if file is None:
            raise QgsProcessingException(f"Cannot write {target}. Use a .tif file.")
        file.SetGeoTransform((left, cell, 0, top, 0, -cell))
        if origin:
            file.SetProjection(geographic(*origin).target_crs.to_wkt())
        band = file.GetRasterBand(1)
        band.SetNoDataValue(-9999)
        band.SetDescription("depth in metres, positive down")
        band.WriteArray(np.where(np.isfinite(grid), grid, -9999).astype("f4"))
        file.FlushCache()


class ComparePasses(Tool):
    NAME, TITLE = "comparepasses", "Compare lines over the same seabed"
    HELP = (
        "Finds the lines in a folder that cover the same seabed and compares "
        "their depths. A red point means that the two passes differ by more than "
        "0.5% of the depth and more than 1 m, so at least one of them is shifted. "
        "Check the tide first. Reads Kongsberg ALL and KMALL, GSF 3, and Reson S7K "
        "logged by Teledyne PDS."
    )

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFile(
                "INPUT", "Survey folder", QgsProcessingParameterFile.Behavior.Folder
            )
        )
        self.addParameter(
            QgsProcessingParameterFeatureSink(
                "PASSES", "Compared passes", QgsProcessing.SourceType.TypeVectorPoint
            )
        )

    def processAlgorithm(self, parameters, context, feedback):
        folder = Path(self.parameterAsFile(parameters, "INPUT", context))
        kinds = survey.checks.KINDS - {".csv"}
        files = sorted(p for p in folder.rglob("*") if p.suffix.lower() in kinds)
        if not files:
            raise QgsProcessingException(
                "No ALL, KMALL, GSF or S7K files in this folder."
            )
        text, real = QMetaType.Type.QString, QMetaType.Type.Double
        fields = columns(
            first=text,
            second=text,
            look=QMetaType.Type.Bool,
            difference_m=real,
            difference_percent=real,
            depth_m=real,
            cells=QMetaType.Type.Int,
        )
        sink, passes = self.parameterAsSink(
            parameters, "PASSES", context, fields, QgsWkbTypes.Type.Point, WGS84
        )
        if sink is None:
            raise QgsProcessingException(self.invalidSinkError(parameters, "PASSES"))

        def watched():
            for i, path in enumerate(files):
                if feedback.isCanceled():
                    return
                feedback.setProgress(80 * i / len(files))
                yield path

        def skipped(path, reason):
            feedback.reportError(f"{path.name}: not read. {reason}")

        overlap.unmarked.cache_clear()  # a file can change between two runs
        count = look = 0
        for first, second, r in overlap.survey(watched(), skipped):
            if feedback.isCanceled():
                break
            count, look = count + 1, look + r["look"]
            sink.addFeature(
                feature(
                    fields,
                    r["east"],
                    r["north"],
                    first.name,
                    second.name,
                    r["look"],
                    round(r["difference_m"], 2),
                    round(r["difference_percent"], 3),
                    round(r["depth"], 1),
                    r["cells"],
                )
            )
        overlap.unmarked.cache_clear()
        style(context, passes, paint_passes)
        feedback.pushInfo(f"{count} pairs share seabed. {look} need a look.")
        return {"PASSES": passes, "PAIRS": count, "LOOK": look}
