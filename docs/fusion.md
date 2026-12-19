# Gyro-conditioned sonar odometry

![Position RMSE on the three replay tracks at stride five](fusion.png)

**Engineering decision:** use gyro conditioning as a research baseline. Keep intensity weighting experimental. The full estimator beats sonar-only ICP in 8 of 9 track/stride combinations under the sensor-supported negative bearing sign. It beats gyro-conditioned point matching in only 5 and the identical geometric estimator with uniform beam quality in only 3. These are correlated comparisons, not independent trials.

## Reproduce

Install the README dev dependencies (including SciPy), download the three recordings and run the replay first. From the repository root:

```sh
python tools/axis_check.py ../sonar-data ../replay
python tools/fusion.py ../sonar-data ../replay ../fusion.csv
python tools/plot_fusion.py
```

The plot reads [the committed table](fusion.csv). The evaluator uses the same [tracked pose selection, longest blocks, near-first assumption and start alignment](navigation.md). No fitted scale, final alignment or pose feedback. Reference availability selects the evaluation windows. All six modes see identical intervals. DVL is excluded because sensor mounting and velocity conventions were not verified.

## Model

Assume positive recorded bearing to starboard and positive body yaw to port. Use trapezoidal integration of ROS IMU angular velocity Z in rad/s with interpolated boundaries. Offline interpolation may need the next IMU sample. If timestamps do not bracket the interval or a bracketing sample gap exceeds 350 ms, use the original sonar ICP for that step and reset velocity. At stride five this affects 6 of 68 L-shape transitions and none on the other tracks.

Rotate the later scan by integrated yaw. Predict translation p from the last body velocity, decayed by exp(−dt/1.5 s). At each iteration match within 18 cm. Estimate reference normals n by PCA on nine neighbors. For displacement b from a rotated source point to its matched target solve

    H = sum(w n nᵀ) / N
    v = inverse(H + 0.015 I) [sum(w n nᵀ b) / N + 0.015 p]

N counts all source points. Each eigenmode inherits a prior fraction 0.015/(eigenvalue + 0.015), preserving motion along an unconstrained wall. This is local translation conditioning at fixed yaw, not full system observability. The weight combines squared local linearity, a Cauchy residual weight with 25 mm scale and the geometric mean of two qualities q(c) = 0.2 + 0.8c/(10+c), where c is integer break cost. The mapping is heuristic, not a calibrated probability. Under 12 matches the solver returns its prior. Up to ten iterations. Update velocity in the new body frame.

- icp: legacy unconstrained rigid scan matching.
- point: gyro rotation with mean point displacement and zero initialization.
- isotropic: same robust weights and prior as joint, but point residual updates in both directions.
- uniform: joint without break-cost weighting.
- cold: joint with zero translation prior each time.
- joint: full method.

## Sensitivity and limitations

A separate post-hoc sign diagnostic uses no tracking poses. For non-overlapping five-ping intervals with at least 0.03 rad integrated rotation, compare median nearest-neighbor distance after rotation alone. Negative bearing sign wins 19/21 line, 19/19 L-shape and 88/91 circle comparisons. Translation can confound this diagnostic. It does not calibrate the mounting. Both signs are retained. At positive sign, stride five, line error grows from 0.300 to 0.809 m. Even at negative sign the line at stride ten worsens from 0.130 to 0.154 m.

The platform is a tracked tank ROV. These tracks were already explored. Neither field AUV accuracy nor out-of-sample improvement is established. Test a frozen configuration on a new recording with surveyed mounting, clock offsets and an independent tracking frame before deployment.
