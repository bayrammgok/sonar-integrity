# Multibeam browser workspace

[Open the explorer](https://bayrammgok.github.io/sonar-integrity/). Start with the NOAA example or set cell size and open a trusted survey line. Change spacing and choose Rebuild grid to compare resolutions. The file stays in browser memory. The page fetches static assets from GitHub Pages, including the parser on first use. No survey content is sent to a processing service. For restricted surveys use a reviewed local checkout instead of a hosted page.

## Scope

The browser implements the [Studio cell mean workflow](studio.md#bottom-detections) for single-day ALL P/XYZ88, unpartitioned KMALL MRZ 0/2/3 and unquoted UTF-8 CSV with header `x_m,y_m,depth_m,ping`. Use local east, north and positive depth in metres and nonnegative integer ping IDs. Binary limit 128 MiB, CSV 32 MiB. Memory requirements can exceed file size. Up to two million soundings, 180,000 cells and 4,096 cells per axis. No imaging-sonar, adaptive fitting, uncertainty model or datum corrections here.

Surface mode connects adjacent valid cell centres. Use Cells to inspect isolated cells. Vertical exaggeration affects display only. The section follows one row. CSV contains occupied cells only. Grid JSON retains gaps as null, input SHA-256 and georeferencing metadata. Rows run south from y0, columns east from x0, both in cell_m increments. Review location data before sharing.

## Verification

Install Studio 1.0.0 and Playwright, then run from this checkout:

~~~sh
python -m playwright install chromium
python tools/browser_parity.py path/to/line.all path/to/line.kmall --cell 2
~~~

The script serves the local demo on loopback and compares the exported grid to the Python grids.npz, including missing cells. On the [NOAA and CIDCO samples](validation.md), both full-precision grids matched in the tested Chromium environment (78,133 and 352,621 detections). Software agreement does not establish physical accuracy. Other surveys near cell boundaries may differ. Research use only.

The browser bundles Three.js and GeographicLib geodesic 2.2.0 under their respective [Three.js](../demo/Three-LICENSE.txt) and [GeographicLib](../demo/GeographicLib-LICENSE.txt) licenses.
