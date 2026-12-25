# Browser pages

[Open the page](https://bayrammgok.github.io/sonar-integrity/) and choose a recording, a folder or the example. Files stay in browser memory and nothing is uploaded. The page loads its own files from GitHub Pages. For restricted surveys use a reviewed local checkout instead of a hosted page. It was tested in Firefox 159 and Chromium, not in Safari.

## Check a line

The list on the left holds the places where a depth does not fit the seabed around it. The panel on the right shows one place across and along the line. Choose **It is seabed** or **It is an error**. Every step can be undone. **Before and after** draws a curtain over the map: left of it is what the sonar recorded, right of it the seabed without the marked depths. Click the seabed to decide about soundings that were not marked.

A place you have not checked keeps its automatic mark, so its soundings are left out of the saved depths.

## Check a folder

**Check a whole folder** reads every ALL, KMALL, GSF and S7K recording and puts first those with 2% or more marked soundings, or with a marked part in 5% of the pings. These levels are a choice, not a proven limit. A recording lower in the list can still hold errors.

## Go on later or hand over

Decisions are kept in the browser under the SHA-256 of the recording. They are lost when the browser data is cleared. **Save results**, **Your decisions** writes them to a small file. Open that file together with the same recording to go on, also on another computer. It holds the name and SHA-256 of the recording and your decisions, but no depths or positions.

## What it finds and misses

[The test page](https://bayrammgok.github.io/sonar-integrity/trust.html) shows the results on 105 survey lines edited by NOAA. The [method](checks.md) is described separately.

## Limits

Binary files up to 256 MiB, CSV up to 32 MiB and up to two million soundings. The supported formats are listed under [scope](#scope).

# Classic page

[The classic page](https://bayrammgok.github.io/sonar-integrity/classic.html) has the adaptive terrain model, contours and measuring. The rest of this document describes it. The page chooses the smallest cell size, from 0.5 m, at which the soundings form a surface. Change spacing and choose Rebuild grid to compare resolutions. Adaptive fitting on local files and imaging audits additionally run Pyodide 0.29.3 from jsDelivr in a worker. These features require network access and trust in the hosting and runtime providers. No survey content is sent to a processing service.

The [recording check](checks.md) marks unusual depths in red and pauses in amber. If a survey is too large for the chosen cell size, the page picks the next size that fits and says so. If a line is too dense for Adaptive local, it shows Cell mean.

## Correct the marks

The check can be wrong in both directions. Open a local file, then select a cell on the map or use **Next place**. The white frame shows the area of the brush.

- **Good, unmark** keeps every sounding in the frame.
- **Bad, mark** marks every sounding in the frame.
- **Undo** takes back the last step.

The clean and marked files follow your corrections. **Save my changes** writes only the soundings whose mark you changed, with `kept` or `marked` in the last column. Corrections stay when you rebuild the grid with another cell size. They are lost when you close the page or open another file, so the page asks first. The recording itself is never changed. The verdict, the timeline and the check report keep showing the automatic result.

A cell can hold good and bad soundings together. The brush decides about all of them, so a smaller cell size gives finer control.

## Check for over-cleaning

**Compare with a cleaned file** takes the soundings that were kept after cleaning the same line, as GSF or as text with longitude, latitude and depth (x, y and depth for a CSV line). **Next shape** then steps through removed groups that agree with each other and differ from the kept soundings. See the [rule, tests and limits](checks.md#check-a-cleaned-file). The same panel appears when the automatic marks themselves hide such a group.

## Compare two passes

**Compare with another pass** takes a second recording that crosses the open line. It reports the usual depth difference and moves to the middle of the common area. See the [rule, tests and limits](checks.md#compare-passes-over-the-same-seabed).

## Scope

The browser implements the [Studio cell mean workflow](studio.md#bottom-detections) for ALL P/XYZ88 (at most one midnight), unpartitioned KMALL MRZ 0/2/3, [GSF 3](studio.md#gsf), [S7K logged by PDS](studio.md#s7k) and unquoted UTF-8 CSV with header `x_m,y_m,depth_m,ping`. Use local east, north and positive depth in metres and nonnegative integer ping IDs. Binary limit 256 MiB, CSV 32 MiB. Memory requirements can exceed file size. Up to two million soundings, 180,000 cells and 4,096 cells per axis. No tide, sound-speed or vertical datum correction is applied.

Surface mode connects adjacent valid cell centres. Use Cells to inspect isolated cells. Vertical exaggeration affects display only. The section follows one row. CSV contains occupied cells only. Grid JSON retains gaps as null, input SHA-256 and georeferencing metadata. Rows run south from y0, columns east from x0, both in cell_m increments. Review location data before sharing.

## Verification

Install Studio 1.3.0 and Playwright, then run from this checkout:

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
