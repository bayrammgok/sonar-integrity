"""QGIS entry point of Sonar Integrity."""


def classFactory(iface):
    from .plugin import Plugin

    return Plugin(iface)
