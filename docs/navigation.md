# Does return stability transfer to odometry?

**Do not use this ranking as a default navigation filter.** Our exploratory replay measures horizontal position against recorded tracking, with uncertain extrinsics. It does not measure absolute beam accuracy.

[45 configurations](navigation.csv) · [Source](../tools/navigation.py) · [Dataset](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet)

## Reproduce

After the README replay, run from the repository root:

```sh
python tools/navigation.py ../sonar-data ../replay ../navigation.csv
python tools/figures.py
```

The second command renders both figures from the committed CSVs in docs. The first requires the dataset-specific VRPN layout and near-40 outputs. Compare numerically across platforms because ties, floating point and nearest neighbors can differ. Reference SciPy 1.18.1. Two local executions yielded identical navigation CSV bytes.

## Inspect the reference before interpolating

The authors describe an indoor BlueROV2 with underwater motion capture. The pose topic contains interleaved records. The table shows observed counts. Only sequence numbers divisible by five carry non-identity orientation in these recordings. The script asserts this pattern. We infer this is the rigid body stream, without independent confirmation of the marker frame. Never assume this rule applies to other bags.

| Track | Pose messages | Selected before bounds | Rejected in selected stream | Sonar indices used (inclusive) |
|---|---:|---:|---:|---|
| line | 3323 | 1156 | 0 | 1–241 |
| L-shape | 4892 | 1616 | 0 | 0–343 |
| circle | 12337 | 4308 | 449 | 0–785 |

An initial all-message interpolation mixed different positions and produced implausible turns. We discarded that analysis. Reject nonfinite values and |x| or |y| ≥ 10 m in this small tank. The remaining median pose interval is about 20 ms. The longest circle gap is 7.19 s. Use linear interpolation of XY and unwrapped yaw on ROS header time, excluding extrapolation and brackets over 50 ms. Take the longest consecutive valid ping block before subsampling. No latency compensation. Header time is a proxy for acquisition.

## Matched replay

Project the first returns into a plane using bin index times resolution and bearing units assumed to be 0.01 degrees. Assume forward X, positive bearing toward Y, coincident sonar and tracker frames. No fitted scale or post-hoc alignment. Reference poses initialize the scoring frame and score errors only. The estimator sees sonar alone.

For each stride start at the first valid frame. Keep all detections or floor(75% of each scan), ranking by descending score with a random tie order seeded by scan index. Random uses the same ordering with constant scores. This differs from the pooled retention curve. Register later scans to earlier scans by point-to-point ICP initialized at identity, 0.20 m nearest-neighbor gate, ≥12 inliers, proper SVD rotation, up to 20 iterations. Compose relative poses from the initial reference. This deliberately simple baseline has no IMU, DVL, loop closure or learned features.

Position RMSE in metres, all → exact margin:

| Track | Every 2 | Every 5 | Every 10 |
|---|---:|---:|---:|
| line | 0.312 → 0.336 | 0.300 → 0.356 | 0.572 → 0.570 |
| L-shape | 0.308 → 0.419 | 0.363 → 0.486 | 0.616 → 0.795 |
| circle | 1.043 → 1.085 | 1.460 → 1.262 | 1.542 → 2.023 |

The five-ping circle gain coexists with worse step RMSE (0.059 → 0.103 m). A stationary estimate scores 0.750 m there. Crossing-only selection scores 1.265 m. Reversing bearing sign changes the five-ping line comparison to 0.202 → 0.144 m. The tiny line gain at stride ten is not compelling. The nine settings share only three tracks. Do not treat them as independent trials.

CSV: pairs counts evaluated transitions. step_m is RMS relative translation vector error in the starting body frame. length_m compares translation magnitudes. yaw_deg is RMS relative yaw error. trajectory_m is RMS Euclidean XY error after each transition. mirrored_m reflects lateral motion and yaw. static_step_m and static_m predict no motion.

## Prior work and claim boundary

- [Fainekos and Pappas, 2009](https://georgejpappas.org/papers/J46.pdf) study robust satisfaction of signal specifications. In this application the acceptable event is a conjunction of no earlier crossing and at least one crossing by the deadline. Extremal shifts attain both bounds for a monotone median. The broad idea of distance to failure predates this work.
- [CFAR detection in sonar images](https://doi.org/10.1049/iet-rsn.2020.0230) and [SO-CFAR and ADT for AUV SLAM](https://doi.org/10.1177/00368504241286969) address detection and feature selection. Our margin is conditional on a fixed threshold. It has no false-alarm calibration.
- [The UspIC](https://pmc.ncbi.nlm.nih.gov/articles/PMC3436004/) studies imaging-sonar registration. [ISOPoT](https://arxiv.org/abs/2606.23006) uses multi-frame point tracks. Our single-image margin cannot establish persistent correspondence. No head-to-head comparison with those systems was performed.

The contribution here is a testable implementation of an integer break budget, a dataset-specific pose audit and a reproducible negative transfer result. A targeted literature search cannot establish worldwide priority. A physical range test needs surveyed reflectors, known mounting, verified row and bearing conventions and acquisition timing. Freeze the settings before testing another site and compare a stronger odometry baseline with and without the score.
