# QGIS plugin

See where to look first in a multibeam line, on the map in your own QGIS project. The plugin puts a red point on every sounding that does not fit the seabed around it. It changes nothing in your recordings and uses no network. It needs QGIS 3.44 on Windows or another QGIS 3.44 build whose Python is 3.11 or newer with NumPy, SciPy and pyproj.

![Depth surface of a NOAA line with marked soundings as red points](qgis.png)

## Install

The plugin is in the [QGIS repository](https://plugins.qgis.org/plugins/sonar_integrity_qgis/), listed as experimental:

1. In QGIS choose *Plugins, Manage and Install Plugins*.
2. Under *Settings*, turn on *Show also Experimental Plugins*.
3. Under *All*, search for Sonar Integrity and choose *Install Experimental Plugin*.

To build it from a source checkout instead, run `python tools/build_qgis.py dist` and open the file from `dist` with *Install from ZIP*.

The two tools are in the *Plugins* menu under *Sonar Integrity* and in the Processing toolbox, where they also run on many files as a batch.

## Check a sonar recording

Takes one ALL, KMALL, GSF 3, S7K (logged by Teledyne PDS) or metric CSV line and adds two layers:

- **Depth surface**: mean depth in each cell, by default without the marked soundings. Light is shallow, dark is deep.
- **Marked soundings**: a red point for every marked sounding, with depth, ping number and time of day.

The [method and its limits](checks.md) are the same as in the command line. A CSV has no position on Earth, so its layers have no coordinate system.

## Compare lines over the same seabed

Takes a folder and adds one point for every pair of lines that share enough seabed. Red means that the passes differ by more than 0.5% of the depth and more than 1 m. See the [rule, tests and limits](checks.md#compare-passes-over-the-same-seabed).

## Verification

```sh
python-qgis tools/check_qgis.py line.all
```

This builds the plugin, runs it in QGIS and compares both layers with the package. Tested with QGIS 3.44.15 on Windows, on two synthetic lines, two NOAA lines, one line from Greenland and three Reson S7K lines. Surfaces and marks were identical. Other systems and QGIS versions have not been tested.
