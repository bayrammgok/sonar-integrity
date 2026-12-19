# Separating output cadence from scan matching

![All ten offsets for weighted heading search](phases.png)

The experiment uses every offset for strides 2, 5 and 10 on the same [tracked blocks](navigation.md). Each offset starts a new trajectory. The skip condition registers every kth scan directly. The compose condition registers every adjacent pair and chains those transforms in SE(2) before reporting on the identical timestamps. It needs intermediate scans and up to k times as many registrations for one starting offset. It cannot repair missing pings. Neither estimator reads an IMU. Bearing convention is inherited from the development study.

Across 51 overlapping track/stride/offset settings the arithmetic mean of trajectory RMSE was 18.95 cm for weighted skip and 15.29 cm for weighted composition. Without margin weighting the means were 19.38 and 15.34 cm. The larger effect is processing more scans. This average gives stride ten more weight because it has more offsets. With weighting, the max-minus-min spread decreased in all nine track/stride groups. Mean error increased on the line at every stride. Do not infer independence, better calibration or universal improvement. [204 rows](all-phases.csv)

## Independent transfer checks

[External table](external.csv). These checks measure **absolute angular displacement magnitude**, not signed yaw or position. At lags 5 and 10, all overlapping start indices are evaluated, including all offsets. Compare absolute unwrapped reference change with the magnitude of the estimated rotation. No tracker-based correction. Invalid estimates are counted separately. Threshold 40 and the integer first-image 95th percentile are separate conditions. The previous heading search grid stays fixed. Both sensors differ in aperture and radiometry.

* [SOVIS](https://huggingface.co/datasets/weitung1121/SOVIS/tree/559ca7cd4ec2e073f415bd45b458ea7d11d23be1): use data/frames/test/2024-07-10_12-15-12-000.parquet as sonar-data/sovis.parquet and calibration/sonar_bearings.csv as sonar-data/bearings.csv. Haugan, 496 rows. Read only sonar and metadata. Use per-frame resolution, near-first zero origin and the supplied mode table. The overlay heading is smoothed and potentially delayed. No time-shift fitting. At threshold 40 the margin changes none of the four aggregate RMSEs. At threshold 155 and lag five direct search improves from 6.76 to 6.65 degrees, while lag ten composition worsens from 10.59 to 10.73 degrees. Credit the SOVIS authors and follow their CC BY-SA 4.0 terms.
* [DFKI](https://zenodo.org/records/11068046): use the data_export_recordings.7z subset for 2023-09-20_171105 under sonar-data/aris100, with aris_frame_meta.csv alongside aris_raw/0622.pgm through 0681.pgm. Only those 60 consecutive complete raw frames enter scoring. Range origin and bin width use half sound speed times sample delay and period in microseconds. Assumed uniform 28-degree field across 128 columns. PanAbsPosition is a mechanical angle proxy. Tilt, beam calibration and translation are unresolved. At threshold 40 and lag ten, direct error goes from 1.772 to 1.775 degrees. Small changes are not evidence of transfer.

Neither proxy validates a vehicle path. A decisive next evaluation needs a separate tracked site with known extrinsics, timestamps and independently measured position. No source images are distributed.

## Reproduce

Use the README dev environment and replay outputs. Add pyarrow and Pillow for the external adapter. The external data layout is specified above.

```sh
python tools/all_phases.py ../sonar-data ../replay ../phases.csv
python tools/external.py ../sonar-data ../external-results.csv
python tools/plot_phases.py
```

The plot reads the committed phase CSV. The input Parquet SHA-256 is 063b0f402c9d108f324dc5ad432cb77157073771d9f6459203d74651f95eee94. Bearing CSV SHA-256 is 8a20677dee2c39c79560eb92c52702dec1cbc93e2b09f33c7433cb68e303471b.
