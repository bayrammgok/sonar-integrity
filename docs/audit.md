# Recording audit · User guide

Start in a fresh Python 3.11 or 3.12 environment at the repository root. Run `python -m pip install "."` for demo and ROS1. Install `python -m pip install ".[audit]"` to include the PNG, Parquet and PGM readers. No ROS installation, GPU, browser service or network connection is required to analyze a local file.

## First session

```sh
sonar-audit demo --out demo-report
```

Open **demo-report/index.html** locally with JavaScript enabled. Use Locate to cycle through flagged pings. Switch between first-center share, coverage and 255-level pixels. Select a time on the chart or use the slider. The two horizontal strips show the baseline and comparison across the selected ping's columns. Hover to inspect a beam. The deterministic demo contains a near-field band, a clipped band and a timestamp gap. Its detections are synthetic.

## Recordings

See [ROS 2 and MCAP](ros2.md) for polar Image topics and [portable arrays](arrays.md) for NumPy and HDF5 exports.

Always use a fresh output directory. Inputs are read-only. The audit never repairs clocks, changes gain or removes detections.

```sh
sonar-audit oculus ../sonar-data/line.bag --order near --out line-report
sonar-audit sovis ../sonar-data/sovis.parquet --bearings ../sonar-data/bearings.csv --out haugan-report
sonar-audit aris aris_frame_meta.csv --first 622 --last 681 --out aris-report
```

See [data provenance and example file layout](transfer.md). The [original study](../README.md) includes a download command for the three ROS bags.

| Adapter | Contract and checks |
|---|---|
| oculus | Exactly one OculusPing connection. 8UC1 or mono8, range rows, one column per bearing, angles in hundredths of a degree. Row padding is removed. Explicitly specify whether row zero is near or far. Zero origin assumed. A second pass inventories PoseStamped and Imu clocks without joining or interpreting body IDs. |
| sovis | SOVIS frame Parquet with embedded polar image bytes, sonar UTC, ID, mode, gain and range resolution. Nearest row first, zero origin. Use the authors' CSV with beam,mode1_deg,mode2_deg columns. Subsampling may produce expected ID skips. |
| aris | DFKI export metadata with reordered 8-bit frames in sibling aris_raw/NNNN.pgm files. Inclusive optional frame indices. Range origin and spacing use half sound speed times sample delay and period in microseconds. FrameTime is interpreted as microseconds. Supply an independently verified beam,center_deg CSV via --bearings. |

External angle tables require consecutive zero-based beam indices, finite strictly monotonic angles in degrees and matching width. Missing tables in SOVIS or ARIS disable angle checks. Do not assume a uniform beam distribution. Shape checks cannot identify a transposed flat payload of the same size. Verify sensor orientation and mounting independently.

## Reading the output

- **index.html** embeds its own data, so it can be opened alone. It contains no raw sonar imagery. Treat timestamps, beam summaries and ROS topic names as potentially sensitive. Use print to save the current view.
- **audit.json** contains schema version 1, SHA-256 of the primary file (ARIS metadata only), optional external calibration hash, parameters, per-threshold summaries, auxiliary clock inventory and per-ping rows. Auxiliary span coverage includes internal gaps. Identity quaternions and coordinates over 1,000 km are review cues, not automatic tracking rejection.
- **pings.csv** contains exact integer timestamps in ns, bag minus header in ms when available, acquisition settings, diagnostic counts, per-ping median picked ranges, flags and per-beam strings. Read timestamps as integers. H marks a later detection, F the earliest valid center and a dot no detection. Empty cells represent unavailable values.

The baseline is 40 unless changed with `--threshold`. The comparison is the first ping's integer 95th intensity percentile (minimum 1) or `--compare`. Use `--tolerance 0.25` to specify a nonnegative range tolerance in metres. Both thresholds are fixed across the recording. Compare separate segments if settings change. The [break budget](method.md) measures sensitivity to integer pixel changes only. Each threshold uses its own upper quartile, including ties. Compare detection counts as well as proportions.

## Triage

| Flag | Rule and first check |
|---|---|
| boundary / no_hits | At least half of baseline picks at center 1, or no baseline hits. Check blanking, origin, range order and threshold. |
| high_rail / constant | At least 1% of pixels at 255, or one unique intensity. Check recorded gain and encoding before concluding physical saturation. |
| id_gap / id_order | ID step above one or nonpositive. Review intentional sampling, restarts and counter wrap. |
| clock_order / receipt_order / time_gap | Nonpositive sonar interval, decreasing bag time or interval above twice the median positive interval. Header and receipt need not share a clock. |
| repeat_image | Adjacent pixel arrays match exactly. Static scenes may repeat. |
| geometry_change / gain_change / mode_change | Geometry, reported gain or mode differs from previous ping. Even small sound-speed adjustments may change spacing. |

Angular support counts beams outside ±0.526 rad, the current heading grid plus nearest-beam tolerance. This is an exclusion bound, not a count of final ICP inliers. The tool does not evaluate vehicle safety, synchronize sensors, validate absolute range, detect every error or provide a SLAM accuracy score. Review the [external experiments](transfer.md) before using any margin as a filter.
