# Sector sensitivity experiment • development protocol

This is a new analysis on previously inspected tank recordings. It is not a blind validation.
Compare a single unweighted sonar scan matcher (search mode) against itself, with no gyro.
Use the near-first threshold 40 replay, tolerance 0.25 m, negative raw bearing sign, longest
tracked contiguous block and **all five starting phases** for stride 5. This is roughly 0.4 s
per edge. Use tracking only to define valid evaluation intervals and measure errors.
No model selection on the evaluation scores. Record unsupported edges explicitly.

* Signal under test: worst fractional loss of local point-to-line support if one sector
  of 32 consecutive source channels loses the picks that can break under at most 8
  intensity counts of perturbation. Use the existing exact margin. These are illustrative
  stress settings, not measured sonar noise. Preserve empty channel positions.
* Primary endpoint: next-edge translation RMSE (m) at 75% retained, per track. Score from
  the preceding edge only. Use fractional tie averaging and the same eligible pairs.
  Report yaw RMSE (degrees) and current-edge ranking separately. This retrospective
  budget comparison does not imply a deployed alarm threshold.
* Controls: all edges, previous travel (1 m yaw lever), symmetric scan disagreement,
  geometry conditioning, fraction of fragile beams, unconditional sector loss,
  shuffled margins (seed 17), and motion only. Compare the joint score
  (travel times square root of worst loss) to replacing loss with its shuffled or
  unconditional control. Treat a gap or unsupported geometry as an abstention.
* Mechanism: compare the linearized prediction to removal and full re-registration
  in the selected sector versus removal of equally many random eligible returns.
  This tests dropout sensitivity, not physical noise or a guarantee on ICP.
* Graph diagnostic: redundant adjacent and stride-5 edges from the same sonar.
  Anchor at identity. Compare equal model, geometry-only sector, shuffled sector
  and budget-aware sector attenuation on long factors. Use a fixed 1 m yaw lever,
  a relative weight floor of 0.1 and identical initialization. Compare horizontal
  trajectory RMSE against the same reference without post-hoc alignment. Shared
  scans correlate edges. Weights are a stress policy, not estimated covariances.
* Require consistent gains over the simpler alternatives on each track before
  recommending use. Report failures and regressions. Independent sites, calibrated
  timing and extrinsics, natural outages and a frozen online threshold remain required.
