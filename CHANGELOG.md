# 1.3.0

- Open Teledyne Reson S7K files logged by Teledyne PDS, on the browser page, in Studio and with `sonar-check`. See the [supported parts](docs/studio.md#s7k).
- Compare the rule with simpler rules and a CUBE surface on the same 105 lines: `python tools/noaa_report.py`.

# 1.2.0

- Review a recording on a new browser page: a list of places to check, the seabed in 3D, and the map before and after. The former page stays as [classic.html](docs/browser.md#classic-page).
- Mark single stray soundings by comparing them with the nearest pings and beams. See the [test against edited surveys](docs/checks.md#against-edited-surveys).
- Choose the cell size from the spacing of the soundings, so deep lines open as a surface.
- Save the soundings without the marked ones as XYZ, and the marked ones as CSV, from the browser, Studio and `sonar-check --clean`.
- Mark fewer good soundings on steep and uneven ground.
- Show the test results, with what is missed, on one page. A saved report names the version, the rule, the settings and the SHA-256 of the recording.
- Compare the marks with 127 lines edited by NOAA: `python tools/noaa_exam.py FOLDER`.
- Open ALL lines that cross midnight.
- Stop listing the regular wait of dual-swath sonars as a pause.
- Check a whole folder in the browser and see which recordings to look at first.
- Browser page checked in Firefox 159 and Chromium. Safari is not tested yet.
- Save your decisions as a file and open them again with the same recording, also on another computer.
- Learn the browser page with a short tour on the example.
- Open recordings up to 256 MiB in the browser.
- Check new recordings during a survey with `sonar-check FOLDER --watch`.
- Report the longest stretch to look at, with its start and end time.
- Correct the marks by hand in the browser, undo, and save the changes.
- Compare a recording with its cleaned soundings and list removed groups that may be real seabed: `sonar-check LINE --cleaned FILE`, or in the browser.
- Compare lines where they cover the same seabed, to find a steady shift that one line cannot show: `sonar-check FOLDER --overlap`, or two lines in the browser.
- Open GSF version 3 files, also as the cleaned file of a raw recording. See the [supported parts](docs/studio.md#gsf).
- Check lines and compare passes inside QGIS with a [plugin](docs/qgis.md).
- Keep outer beams in place on long lines far from the equator. The shift was below 1 m on 14 real lines.
- Open older ALL files with D depth datagrams.
- Compare passes of older sonars with few soundings by using larger cells.
- Test the check and the pass comparison in [shallow water](docs/checks.md#shallow-water). It can mark real seabed at the edge of a reef.
- Print file names with letters that the Windows console encoding lacks.

# 1.1.0

- Mark sudden depth changes, unstable stretches and pauses on the seabed map. Step through them, hide them and save a report. See the [method, tests and limits](docs/checks.md).
- Add sonar-check to scan a folder of survey lines.
- Open large areas by choosing a cell size that fits, and dense lines by falling back to Cell mean.
- Add a raw example from Greenland to the browser explorer.

# 1.0.0

- Launch a local browser workspace with sonar-studio. Includes synthetic examples, file selection and ZIP exports.
- Inspect supported imaging recordings using the existing audit and segmented-view pipeline.
- Preview supported Kongsberg ALL, KMALL and metric CSV bottom detections in 3D. Export grids and compare experimental terrain models.
- Keep sonar-audit, sonar-integrity and sonar-clock. The default installation now includes scientific and file reader dependencies previously optional or absent.

Research software. Review [format limits](docs/studio.md) and [validation evidence](docs/validation.md).
