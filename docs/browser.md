# Multibeam browser workspace

[Open the explorer](https://bayrammgok.github.io/sonar-integrity/). Start with the NOAA example or set cell size and open a trusted survey line. Change spacing and choose Rebuild grid to compare resolutions. The file stays in browser memory. The page fetches static assets from GitHub Pages. Adaptive fitting on local files and imaging audits additionally run Pyodide 0.29.3 from jsDelivr in a worker. These features require network access and trust in the hosting and runtime providers. No survey content is sent to a processing service. For restricted surveys use a reviewed local checkout instead of a hosted page.

The [recording check](checks.md) marks unusual depths in red and pauses in amber. If a survey is too large for the chosen cell size, the page picks the next size that fits and says so. If a line is too dense for Adaptive local, it shows Cell mean.

## Scope

The browser implements the [Studio cell mean workflow](studio.md#bottom-detections) for single-day ALL P/XYZ88, unpartitioned KMALL MRZ 0/2/3 and unquoted UTF-8 CSV with header `x_m,y_m,depth_m,ping`. Use local east, north and positive depth in metres and nonnegative integer ping IDs. Binary limit 128 MiB, CSV 32 MiB. Memory requirements can exceed file size. Up to two million soundings, 180,000 cells and 4,096 cells per axis. No tide, sound-speed or vertical datum correction is applied.

Surface mode connects adjacent valid cell centres. Use Cells to inspect isolated cells. Vertical exaggeration affects display only. The section follows one row. CSV contains occupied cells only. Grid JSON retains gaps as null, input SHA-256 and georeferencing metadata. Rows run south from y0, columns east from x0, both in cell_m increments. Review location data before sharing.

## Verification

Install Studio 1.1.0 and Playwright, then run from this checkout:

~~~sh
python -m playwright install chromium
python tools/browser_parity.py path/to/line.all path/to/line.kmall --cell 2
~~~

The script serves the local demo on loopback and compares the exported grid to the Python grids.npz, including missing cells. On the [NOAA and CIDCO samples](validation.md), both full-precision grids matched in the tested Chromium environment (78,133 and 352,621 detections). Software agreement does not establish physical accuracy. Other surveys near cell boundaries may differ. Research use only.

The browser bundles Three.js and GeographicLib geodesic 2.2.0 under their respective [Three.js](../demo/Three-LICENSE.txt) and [GeographicLib](../demo/GeographicLib-LICENSE.txt) licenses.

## Adaptive and diagnostic layers

Select Adaptive local for a precomputed 5 m NOAA example. For a local file choose spacing first, then open or rebuild. The worker runs the same four fits as the Python local estimator. It needs at least 12 neighbours and two supported ping groups. Unsupported cells stay empty. Limits: 250,000 soundings, 16,000 cells and 1,500 detections per cell. A large neighbourhood can still exhaust browser memory. Use sequential acquisition groups and avoid multi-fan KMALL for group validation.

Colour by residual scale (robust median absolute deviation of held-out errors for the first quadratic model, 2 mm floor) or model spread (range across the four candidate estimates). These are relative uncertainty diagnostics. They exclude common-mode errors and do not estimate absolute vertical uncertainty. Sections and contour lines always use depth. Grid JSON also includes mean_m, residual_m, spread_m and quadratic_weight in adaptive mode.

Choose a contour interval in metres. Lines follow triangles only. With Measure enabled, select two occupied cells. Distances use cell centres and unscaled depths; positive change is deeper. The 3D distance is a straight chord, not seabed distance. Display precision does not imply sensor accuracy.

## Imaging audit

[Open imaging audit](https://bayrammgok.github.io/sonar-integrity/imaging.html). Use Try example or choose [polar arrays](arrays.md) with explicit row order or native SOVIS Parquet. The timeline shows the fraction of beams with first returns at each threshold. Preview images are subsampled, but the detector runs at input resolution. The default tolerance is 0.25 m. JSON stores ping IDs and nanosecond timestamps as decimal strings to preserve integers. Segment labels start at 1 in the interface and 0 in the data.

[Non-destructive segmentation](repair.md) creates a derived view and keeps all warnings, IDs and timestamps. Export all rows or choose one independent segment at a time. CSV and JSON are analysis products, not repaired raw sensor files. No pose association or angle correction is applied. Use desktop adapters for ROS bags and ARIS. Limits: 128 MiB input, 256 MiB unpacked NPZ, 20,000 pings, 3 million beams, 4 million pixels per frame. Previews cover up to 2,000 pings. Use only trusted files. For sensitive data use the desktop software offline.

## Extended verification

Regenerate kernels after changes to Python analysis code. The example generator in the README writes both NOAA grids. Run with the source checkout installed and Playwright Chromium available:

~~~sh
python tools/browser_engine.py
python tools/browser_parity.py --adaptive --cell 5 path/to/FA2806.all
python tools/imaging_parity.py --order near path/to/near.npz path/to/near.h5 path/to/sovis.parquet
node tools/check_layers.cjs
~~~

Chrome on Windows, 5 m NOAA local fit: 2,201 occupied cells, identical missing-cell masks and maximum absolute depth difference below 1e-6 m versus desktop Python. SOVIS at thresholds 40 and 80: 496 pings, 477 with one or more flags and four segments. The per-ping comparison and concatenation of segment exports passed. NPZ and HDF5 tests reused 20 SOVIS pings and are not independent surveys.
