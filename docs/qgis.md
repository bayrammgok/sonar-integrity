# QGIS plugin

Check multibeam lines inside QGIS and see the doubtful soundings on the map. The plugin holds everything it needs and uses no network. It needs QGIS 3.44 on Windows or another QGIS 3.44 build whose Python is 3.11 or newer with NumPy, SciPy and pyproj.

![Depth surface of a NOAA line with marked soundings as red points](qgis.png)

## Install

```sh
python tools/build_qgis.py dist
```

In QGIS choose *Plugins, Manage and Install Plugins, Install from ZIP* and open the file from `dist`. The two tools are in the *Plugins* menu under *Sonar Integrity* and in the Processing toolbox, where they also run on many files as a batch.

## Check a sonar recording

Takes one ALL, KMALL, GSF 3, S7K or metric CSV line and adds two layers:

- **Depth surface**: mean depth in each cell, by default without the marked soundings. Light is shallow, dark is deep.
- **Marked soundings**: a red point for every marked sounding, with depth, ping number and time of day.

The [method and its limits](checks.md) are the same as in the command line. A CSV has no position on Earth, so its layers have no coordinate system.

## Compare lines over the same seabed

Takes a folder and adds one point for every pair of lines that share enough seabed. Red means that the passes differ by more than 0.5% of the depth and more than 1 m. See the [rule, tests and limits](checks.md#compare-passes-over-the-same-seabed).

## Verification

```sh
python-qgis tools/check_qgis.py line.all
```

This builds the plugin, runs it in QGIS and compares both layers with the package. Tested with QGIS 3.44.15 on Windows, on two synthetic lines, two NOAA lines and one line from Greenland. Surfaces and marks were identical. Other systems and QGIS versions have not been tested.
