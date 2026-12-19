# When does the break budget help registration?

**Exploratory result.** Use the unweighted angular search as a control. Weighting is an experimental candidate generator. Do not treat a higher break budget as a calibrated probability of correspondence.

![Two of nine trajectory comparisons drive the gain. Changing the initial ping on the same L-shaped track reverses one gain.](search.png)

## Why did the gyro version win only three times?

The old update scales individual terms of a normal matrix while leaving the motion prior fixed. Even assigning every observation the same quality below one changes the solution. We isolated this by multiplying all weights by the weighted mean quality (scale), or redistributing them while preserving their sum (normalized). Both operate at each iteration, so the resulting correspondences may diverge.

Mean horizontal trajectory RMSE in cm over the same nine negative-bearing cases: uniform 13.37, scale only 13.93, normalized 13.71, original joint 14.24. Total weight loss explains part of the problem. Redistribution alone also hurts on average. Original joint on circle at stride 5 gives 17.25 versus 14.13 uniform and 16.79 normalized. This is a controlled solver intervention, not a unique additive attribution. [All 144 runs including the opposite sign](ablation.csv).

A bounded intensity edit measures first-crossing fragility at a fixed bearing. A stable return may slide along a wall or match a different reflector after rotation. We also tested projecting fragility onto surface normals (projected), ignoring incidence (flat) and shuffling margins. Projected beat geometry in only two of nine cases. We retained these failures.

## A different use for the margin

Estimate rotation before optimizing translation. On a grid of 261 angles spaced 0.004 rad, compare polar range signatures at 161 shifts between ±0.32 rad. Discard support beyond 0.006 rad from a beam. Vote with 1/(1+(range difference/0.08 m)^2). Weight each vote by the geometric mean of c/(10+c) from the two integer break costs c. Unmatched bearings add zero. The angular shift is only an initializer, since translation changes the signature too.

All search variants then use identical unweighted-by-margin planar point-to-line refinement with 9-neighbor normals, linearity and Cauchy weights, an 18 cm gate and a truncated pseudoinverse. The estimator takes two scans and their margins only. No IMU, DVL, tracker, velocity prior or past trajectory enters it. The evaluation retains the [previous tracker windows](navigation.md) and the [previous gyro-informed negative bearing convention](fusion.md). The mirrored column tests the opposite convention. This is not a blind sensor calibration.

| Mean of nine RMSEs | Position cm | Step cm | Yaw degrees |
|---|---:|---:|---:|
| Zero start, geometry only | 66.16 | 5.18 | 2.94 |
| Angular search | 21.13 | 2.73 | 0.715 |
| Angular search, shuffled margins | 21.21 | 2.75 | 0.713 |
| Angular search, real margins | 18.41 | 2.13 | 0.763 |

Most of the improvement comes from the initialization itself. Real margins beat plain search in five of nine trajectories. Seven differences are below 1 mm. The single deterministic shuffle preserves each scan histogram. These are correlated settings, not nine independent trials. [81 results](sonar-only.csv).

## Inspect the exceptions

- L-shape 140 → 150 (zero-based indices): tracked yaw −20.76°, initial angle −2.52° plain and −14.90° weighted. Step error falls from 55.81 to 17.46 cm. But shifting the start to phase 9 increases trajectory RMSE from 14.62 to 41.07 cm. Across ten starts the means are 22.45 and 22.25 cm. A dual-candidate symmetric distance selector performs worse at 24.88 cm. [All phases](phase.csv).
- Circle 310 → 320: step error rises from 8.28 to 25.11 cm despite lower trajectory RMSE. Drift cancellation is possible. At 10 cm or 5 degrees disagreement, only two of 1,092 pooled transitions trigger. Only one of six plain errors above 10 cm is flagged. This cannot serve as a safety monitor.

## Reproduce

Install the dev dependencies and generate the three replay folders per README. From the project root:

```sh
python tools/fusion.py ../sonar-data ../replay ../ablation.csv
python tools/sonar_only.py ../sonar-data ../replay ../sonar-only.csv
python tools/phase_control.py ../sonar-data ../replay ../phase.csv
python tools/disagreement.py ../sonar-data ../replay ../warnings.csv
python tools/plot_search.py
```

The plot uses the committed tables. See [registration](../src/sonar_integrity/registration.py) and [tests](../tests/test_registration.py). This is a development study on previously inspected tank data. Freeze the grid, thresholds, weights and evaluation windows before external replication. Compare multiple independent turns and do not select the starting phase by performance. Related work includes [geometrically stable ICP sampling](https://geometry.stanford.edu/paper/girl-gssia-03/girl-gssia-03.pdf) and [sonar scan matching](https://www.mdpi.com/1424-8220/12/6/7855). No priority claim.
