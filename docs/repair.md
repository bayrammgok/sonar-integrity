# Non-destructive recording repair

Use the recording audit with **--repair** and a new output directory. The result is an alternate analysis view, not an edited bag. Revert by choosing the original input. Never merge these files into a flight controller. Treat the output as private because it can include positions and timestamps.

```sh
sonar-audit demo --repair --out demo-view
sonar-audit oculus ../sonar-data/line.bag --order near --repair --out ../views/line
sonar-audit sovis ../sonar-data/sovis.parquet --bearings ../sonar-data/bearings.csv --repair --out ../views/sovis
sonar-audit aris aris_frame_meta.csv --first 622 --last 681 --dfki-definitions aris_definitions.py --repair --out ../views/aris
```

Install as in the [audit guide](audit.md). Outputs are staged in the destination parent. Existing output paths are refused. Verify SHA256SUMS after copying. The manifest detects accidental changes and is not a signature.

## Use the derived data

1. Group pings.csv by segment, retaining original order. Never connect consecutive segments implicitly. Clock reversal, long intervals, non-increasing IDs and changes in geometry, gain or mode start segments. Even small sound-speed variation can break geometry continuity. Review break_before for the reason. Forward ID skips alone may represent deliberate sampling. No deletion, interpolation or timestamp correction occurs.
2. On the three fingerprint-matched [tank recordings](navigation.md), use body.csv for the candidate tracked body. Each row retains the original quaternion and coordinates. Do not interpolate between body segments. Join pose_before_ns and pose_after_ns in pings.csv to ns in body.csv. Empty bounds mean no reference, not motionless. Use poses.csv to audit every candidate, other stream and rejection. Identity is inferred from the dataset-specific interleave and quaternion pattern. An unfamiliar bag, including a re-export, receives segmentation only. We never apply this heuristic globally.
3. For the selected [DFKI export](transfer.md), supply the [pinned beam definition file](https://raw.githubusercontent.com/dfki-ric/uxo-dataset2024/323ac6cf45bb6129806c8e3ed8ec31e22e1a392d/scripts/common/aris_definitions.py) unchanged. Both metadata and definition file hashes must match. The parser reads numeric literals and does not execute the file. Use bearings.csv instead of approximating 128 centers with a uniform grid. These are model-specific nominal angles, not an individual calibration certificate. A manually supplied --bearings file is user-trusted. Individual PGM hashes are in the output rows.
4. Near-field concentration, high rail values and possible duplicated images remain warnings. Without physical evidence a real target could be lost. Do not infer that a segment boundary resolves an underlying hardware fault.

## Validation

Repeat the Oculus command for circle and L-shape in their own view directories. From the repo root, with the dev and audit extras installed and [the external data](transfer.md) available, run:

```sh
python tools/repair_study.py ../sonar-data ../views ../checks
```

The test compares wrapped yaw increments to trapezoidally integrated IMU Z rate on the same supported intervals. The deliberately naive control pools all in-bounds streams. The derived track is checked against the previous hand-coded extraction. No pose measurements are derived from the IMU. Gyro integration is a consistency check, not ground truth. Start phase is fixed at ping index zero. Do not combine different strides as independent runs.

| Track | Adjacent intervals | Mixed RMSE | Derived RMSE | Previous manual RMSE |
|---|---:|---:|---:|---:|
| line | 240 | 48.436° | 0.297° | 0.297° |
| L-shape | 319 | 43.406° | 0.165° | 0.165° |
| circle | 808 | 38.136° | 0.526° | 0.526° |

95 of 1,493 tracked pings lacked usable reference brackets. No extrapolation across a missing endpoint or a reference interval over 50 ms. The result reproduces prior manual work. It does not improve on it.

On 60 ARIS frames compare the same angular displacement magnitude estimator against mechanical pan, varying threshold (26/40), search weighting, lag (5/10) and sampling (direct/compose). The arithmetic mean of 16 overlapping RMSEs changed from 2.132° to 1.997°. Twelve improved, four worsened. At threshold 40 the mean changed only from 1.859° to 1.853°. The largest adverse change was approximately +0.009° for unweighted direct search, lag 10. No external XY accuracy is claimed.

[Pose results](pose-check.csv) · [Angle results](angle-check.csv)
