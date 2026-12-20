# Clock evidence before alignment

Install from checkout with `python -m pip install ".[dev,audit]"`. Use a fresh output path.

```sh
sonar-clock ros1 ../sonar-data/line.bag --out clocks.json
sonar-clock anchors common-events.csv --budget-ms 0.5 --out fit.json
python tools/clock_study.py ../sonar-data ../replay clock-results
```

The last command uses the [existing near-40 replay](fusion.md). Output files include per-track diagnostics, [alignment](clock-alignment.csv) and [injection controls](clock-injection.csv). These are exploratory ROV tank experiments on previously inspected data.

## What to trust

The ROS 1 command pairs each OculusPing, Imu or DVL_cxf header with its own bag timestamp. Water Linked /dvl/json_data velocity messages also expose device validity and transmission timestamps. The [A50 protocol](https://docs.waterlinked.com/dvl/dvl-json-protocol/) defines these in microseconds at reflection and before transmission respectively. These are different events. A logger clock comparison always returns a null proposal. Apparent slope includes changing latency, buffering and clock effects. Long intervals above twice the median positive spacing do not prove packet loss.

Across 194 line, 275 L-shape and 725 circle velocity reports, median transmission minus validity was 81.946, 132.378 and 6.657 seconds respectively. Two, one and zero reports flagged invalid velocity. All reports count toward timing diagnostics. The apparent validity-to-bag slope differs from unity by roughly 24–25%. Do not subtract these medians from the ROS headers. Establish device firmware, time base, queue behavior and a simultaneous hardware trigger first.

For calibration, provide a CSV with integer source_ns,target_ns columns, one independently identified common event per row in chronological order. Never pair by nearest timestamp. Passing a budget asserts that correspondence. Choose it from application requirements. The example budget is illustrative. A consistent wrong pairing can pass. The tool cannot verify physical correspondence.

The first 75% of pairs form eight consecutive blocks. Fit relative rate from the median of pairwise slopes between block medians of elapsed time and clock difference, then estimate the median intercept. Report the final quarter's absolute residual P95 and the full slope span as sensitivity, not a statistical confidence interval. Reject fewer than 32 pairs, non-increasing time, nonpositive rate, absent budget or any residual beyond budget. Use `sonar_integrity.clocks.map_ns(result["proposal"], stamp)` only inside the anchor span. Never overwrite original clocks. Interior variations between sparse anchors can go undetected.

On real ping schedules with noise-free synthetic event pairs (zero and ±80 ms with corresponding ±45 ppm), maximum held-out discrepancy was 1 ns from rounding. This is an arithmetic check only. Unit tests also cover jitter, outliers, resets and extrapolation.

## Does alignment help navigation?

[Kalibr](https://github.com/ethz-asl/kalibr/blob/master/aslam_offline_calibration/kalibr/python/kalibr_imu_camera_calibration/IccSensors.py) estimates relative timing from rotational signals. Here we use a different diagnostic: minimize mean absolute disagreement between sonar-only ICP yaw increments and integrated gyro Z over five-ping non-overlapping intervals, using the first 65% of ping indices. Search −200 to +200 ms at 10 ms spacing on common gyro support. Reject intervals with gyro gaps above 350 ms. Negative shifts query earlier gyro measurements. Training halves disagree by 20–40 ms. Motion matching alone never authorizes a clock map.

On the remaining intervals compare unweighted point-to-plane position RMSE against the [candidate tracked body](navigation.md), initializing from its pose at each contiguous run start. Use the same valid intervals for all three hypotheses. The gyro-only hypothesis shifts gyro integration and keeps reference times fixed. The sonar hypothesis shifts the sonar epoch, hence both integration and reference times. No DVL velocities enter this estimator.

| Track | Test steps | Candidate | Original chain mm | Gyro only mm | Sonar epoch mm |
|---|---:|---:|---:|---:|---:|
| Line | 15 | −80 ms | 26.41 | 16.15 | 18.12 |
| L-shape | 21 | −80 ms | 75.77 | 55.11 | 45.34 |
| Circle | 40 | −70 ms | 158.64 | 162.13 | 152.30 |

The gyro-only hypothesis worsened yaw RMSE on all three tracks. Changing reference times also changes evaluation targets. ICP bias, mounting, time offsets and tracking latency remain confounded. No physical correction or general navigation benefit is established. Next test: a new synchronized recording with hardware event IDs, independent tracking and a fixed shift selected before replay.
