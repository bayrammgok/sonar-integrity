# Studio field guide

Use a desktop browser with WebGL. The server listens on 127.0.0.1 with a random port and session URL. No remote assets are required at runtime. Do not expose the port or share the URL. Use trusted files only. The local parsers are not a sandbox. Installation needs internet access unless wheels are cached.

## First run

Install from this checkout using `python -m pip install .` in a fresh environment. Run `sonar-studio` or `sonar-studio --no-browser --port 8765`. The second command prints a session-specific URL. The initial seabed ridge is generated, not measured. Drag to orbit, scroll to zoom, select Plan view for north up, and hover to inspect interpolated metres. The Z control changes display exaggeration only.

Drop one recording on **Open recording**, check the settings, then select **Run analysis**. A ZIP export belongs to the last successful analysis. Save it before running again. Close with Ctrl+C in the launching terminal. Temporary files may remain after a forced process kill. A 1 GiB upload limit is not a RAM guarantee. Split long recordings at the source. There is no automatic download of field data.

## Bottom detections

- CSV must start with exactly the following header. Coordinates are local east and north in metres, then strictly positive depth in metres and a nonnegative integer ping identifier. Use coherent acquisition order. No latitude/longitude columns.
- Kongsberg ALL preview uses checksummed, single-track P navigation and X (XYZ88) datagrams. Positions must increase in time. Out-of-bracket pings are skipped. The preview uses heading, draft and onboard detections. Check your installation geometry and lever arms before interpreting it.
- Older ALL files, from before about 2008, hold D depth datagrams and are sometimes big-endian. They open too when the file has no XYZ88 datagrams. Tried on 36 EM1002 lines from 2004.
- KMALL preview reads unpartitioned MRZ layouts 0, 2 and 3 with supported sounding records. Normal detected returns only. Ensemble indices are per datagram; avoid multi-fan data for blocked validation. Unsupported formats must be converted separately.
- Kongsberg coordinates use local azimuthal equidistant projection with the first position as origin. No additional ray tracing, patch test, dynamic tide correction, uncertainty certification or vertical datum transformation. Depth is not a charted sounding.

```csv
x_m,y_m,depth_m,ping
0,0,12.1,0
1,0,12.2,0
0,1,12.3,1
1,1,12.5,1
```

Use 1 m spacing and Cell mean for this example. Cells without observations stay empty. Sparse data may display as points. The renderer draws triangles only between adjacent valid nodes. The color range rescales with the selected layer.

### GSF

Generic Sensor Format version 3, uncompressed. Only the swath ping records are read: position, heading, depth, across-track and along-track distance and beam flags. Soundings with an odd flag were rejected by an editor or a filter and are left out. All beams of a file count as one fan. Older versions are refused.

The reader was compared with the raw ALL recordings of 198 edited NOAA lines, format versions 3.04 to 3.09, at 3.85 million soundings. In the middle line half of the depths agree within 0.002% and 99% within 0.012%. Some lines differ by up to 0.5%, or a few metres, because the depths were calculated again after the survey.

### S7K

Teledyne Reson s7k files that were logged by Teledyne PDS. PDS stores the depth, across-track and along-track distance of every beam next to the raw detections (record 7027). These values are used as they are. Beams without a detection, and beams that failed the brightness or colinearity test of the sonar, are left out. A dual-head sonar counts as two fans.

Files that hold only raw ranges and angles are refused, because their depths need the sonar mounting and the sound speed profile. Export such a line as GSF instead.

The reader was compared with the [CIDCO MBES-lib](https://github.com/CIDCO-dev/MBES-lib) parser on its three sample files with depths, from 2014, 2017 and 2018: the same number of accepted detections in all 1,229 pings that both read, and positions within 3 mm. Depths calculated again from the raw range, angle and sound speed differ by at most 0.7% of the depth, and across-track distances by at most 1.8% (95% of the beams of the middle ping, after removing one constant offset and one roll angle per ping). Other Reson models and other logging software are not tested.

| Mode | Input | Output |
|---|---|---|
| Cell mean | Up to 2 million observations, 180,000 cells, 4,096 per axis | Mean of detections in each occupied cell |
| Adaptive local | Up to 250,000 observations, 16,000 cells, 1,500 returns per cell | Robust plane and quadratic fits at two scales; unsupported cells remain empty |
| Balanced | Complete square 48 × 48 node grid, one positive depth per node, original spacing | Nine experimental 24 × 24 layers at twice the spacing |

Leave the spacing empty to use the smallest one, from 0.5 m, at which the soundings form a surface. For ordinary grids increase spacing if the area is too large. Crop dense recordings if the local fit exceeds its limits. For Balanced, the top-left input node is the first output node. The first two modes report cell centres. BathyCube uses illustrative 0.25 m horizontal and 0.1 m vertical sigmas. A local blocked fit combines residuals; the gate requires two training folds to support changes to the plane. Balanced preserves the integrated plane mean over the complete rectangle. It is not a physical calibration. See [validation](validation.md).

Cell mean and Adaptive local also run the [recording check](checks.md). Red cells hold marked soundings. Choose *mean, marked hidden* to see the grid without them. Spacing grows automatically when the area is too large, and a line that is too dense for Adaptive local opens as Cell mean.

Export includes checks.json (marked places, pauses and per-ping state), surface.csv (finite selected cells with layer columns), grids.npz (full arrays with NaN gaps), survey.json (spacing, origin, dimensions, coverage and depth range) and run.json (version, settings and input SHA-256). Row indices increase southward. Use x0 + column × cell_m and y0 − row × cell_m. Do not treat input coordinates or fingerprints as anonymous.

## Imaging sonar

Use [NPZ or HDF5](arrays.md), a single OculusPing ROS 1 bag, SOVIS Parquet or [ROS 2 MCAP/DB3](ros2.md) with a supported polar Image topic. For ROS 2 specify exact topic, first-row direction, bin size and near origin from acquisition settings. HDF5 must contain local arrays. No geometric scale is inferred from brightness.

The threshold controls first-return detection. Segmentation produces a [non-destructive derived view](repair.md), not filled gaps or rewritten raw data. Save the ZIP and open index.html. Keep audit.json and pings.csv for numerical work. Use [sonar-audit](audit.md) for directories, external bearings and advanced options. A multi-file bag cannot be treated as one uploaded recording.
