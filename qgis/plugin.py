"""Two processing tools and their menu entries."""

from pathlib import Path

import processing

from qgis.core import QgsApplication, QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .tools import CheckLine, ComparePasses

ICON = str(Path(__file__).with_name("icon.svg"))
MENU = "Sonar Integrity"


class Provider(QgsProcessingProvider):
    def id(self):
        return "sonarintegrity"

    def name(self):
        return MENU

    def icon(self):
        return QIcon(ICON)

    def loadAlgorithms(self):
        self.addAlgorithm(CheckLine())
        self.addAlgorithm(ComparePasses())


class Plugin:
    def __init__(self, iface):
        self.iface, self.provider, self.actions = iface, None, []

    def initProcessing(self):
        self.provider = Provider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        for tool in (CheckLine, ComparePasses):
            action = QAction(QIcon(ICON), tool.TITLE + "…", self.iface.mainWindow())
            name = f"sonarintegrity:{tool.NAME}"
            action.triggered.connect(
                lambda _=False, name=name: processing.execAlgorithmDialog(name)
            )
            self.iface.addPluginToMenu(MENU, action)
            self.actions.append(action)
        self.iface.addToolBarIcon(self.actions[0])

    def unload(self):
        for action in self.actions:
            self.iface.removePluginMenu(MENU, action)
            self.iface.removeToolBarIcon(action)
        QgsApplication.processingRegistry().removeProvider(self.provider)
