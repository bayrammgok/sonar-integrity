# Which part of a sonar image moves the registration?

**Use the signed sector probe for offline diagnosis. Keep automatic factor weighting and failure alarms disabled.** On three tank recordings the probe found a more sensitive sector than a geometry-only selector on 1,227 of 1,356 overlapping pairs. A second baseline saw the same edited images and selected by radial change alone. The probe gave a larger response on 1,239 pairs. These comparisons concern deliberate image edits. The separate, pre-specified navigation test did not show a consistent benefit.

[Review of papers, source and issue reports](prior-art.md) · [Development protocol](../sector-protocol.md) · [Core](../../src/sonar_integrity/sector.py) · [Tests](../../tests/test_sector.py)

![Three tank tracks. The signed selector produces larger median stress responses. The deletion model gives mixed changes in next-edge and trajectory RMSE.](scorecard.png)

## Inspect one match

Run from the root of the research checkout in a fresh Python 3.12 environment. The released 1.0.0 distribution does not include this experiment.

~~~sh
python -m pip install -e ".[dev,audit]"
python tools/sector_audit.py ../sonar-data/line.bag --order near --sign -1 --max-gap-ms 150 --first 1
~~~

Use a trusted local Oculus bag or a supported array recording with explicit beam centers in degrees. Specify range order, bearing sign and maximum time between consecutive pings for your device. The default compares the first and sixth recorded frames. The command checks each adjacent pair for gaps, ping discontinuities and configuration changes. It never writes to the input. All beam intervals are zero-based and exclude the upper endpoint.

For line.bag, IDs 56917 and 56922 are 400.055 ms apart. At an 8-count budget, deleting susceptible picks in [139,171) can remove 12.56% of the supported response in one direction. A 25% loss first becomes possible at 12 counts in [475,507). The signed probe instead selects [473,505) at +8. It predicts 1.973 mm equivalent for one step. Starting the matcher again gives 2.621 mm equivalent at +8 and 0.825 at −8. Inspect this area in the source ping, check gain, boundaries and alternative matches, and retain the original data. No automatic rejection follows.

The JSON distinguishes independently editable pixels from one offset shared by the sector. A missing critical budget means the requested loss is unreachable under the deletion model. Rank below three means an existing weak or absent motion direction. Unsupported signed windows are counted separately. A null full refit means the matcher could not solve that intervention. Treat a low score with poor geometry as inconclusive.

## Experiment 1 · Deletion, forecasting and GTSAM

The [protocol](../sector-protocol.md) was committed at b2a01c4 before scoring this experiment. These development recordings had been inspected in earlier studies. No blind evaluation is implied. We use 1,493 input pings from three [UUV recordings](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet). The longest contiguous tracked intervals retain 241, 344 and 786 pings. All five starting phases of stride five give 1,356 matches, none rank deficient, and 1,341 next-step pairs. Windows overlap and neighboring forecasts share a ping.

Only sonar enters the matcher. There is no gyro, DVL or tracking prior. We assume a planar sensor, coincident tracker and sonar, forward X, negative raw bearing sign, near-first images and zero range origin for these bags. The [tracking selection](../navigation.md) infers the body stream from the interleaved pose messages, interpolates on header timestamps and excludes brackets over 50 ms. Tracking defines eligible intervals and scoring coordinates. Latency and extrinsics have no independent calibration. Submillimetre differences in RMSE should not be read as submillimetre positioning accuracy.

### What the deletion calculation proves

For each source channel form a weighted point-to-line Jacobian row in the second pose's local frame. Use a nearest target within 0.18 m, a nine-point normal and the matcher's linearity and Cauchy weights at scale 0.025 m. Keep zeros at missing or unsupported channels. For local normal n and point p, the unweighted row is (n_x, n_y, p_x n_y − p_y n_x). Use a 1 m lever for yaw in radians.

Let A stack those rows, H = AᵀA, and W be the symmetric inverse square root on eigenmodes above 10⁻⁵ times the largest eigenvalue. For each non-wrapping window S of 32 source channels, retain in A_S only rows whose [first-return break cost](../method.md) lies in 1…8. The three-bin median threshold is 40. A broken return disappears or moves more than 0.25 m.

~~~text
D_S = W A_Sᵀ A_S W
loss = max_S λmax(D_S) = max_{S, v in support(H)} ||A_S v||² / ||A v||², v ≠ 0
~~~

On the retained subspace, changing variables to H^(1/2) v gives the Rayleigh quotient. Each deletion matrix lies between zero and the support projector. The principal eigenvector mapped back through W gives a witness. Prefix sums over outer products scan all windows in linear time at fixed dimension. Increasing the integer budget only adds positive semidefinite terms, so binary search over observed break costs finds the first budget reaching a target (relative equality tolerance 10⁻¹²). This statement holds for fixed correspondences, normals and weights. Row loss does not bound physical error or nonlinear ICP drift.

[Removal replay](removal.csv) re-runs registration after dropping the selected vulnerable returns. On 1,038 pairs the response exceeds that from dropping as many randomly chosen vulnerable returns anywhere. Median counts removed are 22, 25 and 24. No refit failed. This control also changes spatial concentration. The second experiment controls width instead.

### Navigation decision

[Ranking results](ranking.csv) compare retained translation and yaw errors. The joint score is previous travel times the square root of deletion loss. Each score uses a completed edge. The next edge of the same phase starts at that edge's endpoint. Each track retains the lowest-scoring 75%, averaging ties fractionally. This retrospective cutoff uses the score distribution across the track. It provides no online alarm threshold or calibrated probability. Lead zero is a concurrent diagnostic. Lead one is the forecast.

| Track | Forecast pairs | Previous motion | Joint | Equal graph | Deletion graph |
|---|---:|---:|---:|---:|---:|
| Line | 231 | 12.692 | 12.587 | 141.925 | 142.431 |
| L-shape | 334 | 10.582 | 10.565 | 98.989 | 98.613 |
| Circle | 776 | 19.197 | 19.385 | 289.762 | 288.821 |

All errors are horizontal RMSE in mm. Forecast columns use retained edges. Graph columns use all poses in the selected intervals. [Graph results](graph.csv) include a shuffled mask and geometry-only control. The graph uses 1,371 poses, 1,368 unit-weight adjacent edges and 1,356 five-step edges. Anchor the first pose at identity, initialize by adjacent composition, optimize with Levenberg–Marquardt, and score relative to the first reference pose without subsequent alignment. The long-edge weight I − 0.9 D_S attenuates directions on a unit-isotropic baseline. This heuristic has a 0.1 floor and no covariance calibration. Shared sonar data induce correlation. Rank-deficient long edges are skipped.

The circle forecast regresses and the line graph regresses. The shuffled graph has lower error on the line and L-shape, and geometry alone gives 285.921 mm on the circle. The pre-specified consistency requirement fails. Do not deploy the weighting policy.

## Experiment 2 · A signed probe for debugging

These analyses were designed after the initial experiment. We apply a saturating −8 or +8 offset to every range bin in one contiguous source window on a copy. Both signs are reprocessed with the original heading search and full nonlinear registration. Use the larger pose change, measured as the norm of (Δx, Δy, 1 m × Δyaw in radians). Larger means a more sensitive location. This endpoint neither measures ground-truth error nor rewards accurate navigation. The offsets are illustrative digital perturbations with no physical gain calibration.

[First stress control](stress.csv) found a larger response for deletion than for a random window on 1,051 pairs. Against geometry alone it yielded 655 larger, 127 equal and 574 smaller responses. [Mechanism check](mechanism.csv) revealed that on 1,252 pairs neither single sign breaks every flagged pick simultaneously. Across selected windows 31,623 pick occurrences can break independently, compared with 23,586 for the better single sign per window. Another 9,438 unflagged picks shift within tolerance and 203 new detections appear under one of the two edits. Counts refer to overlapping windows. This identifies a mismatch between the models without assigning causal shares of navigation error.

### Replacing measurements instead of deleting rows

Run the beam-local detector once per image state (original, darker, brighter). Recompute associations, normals, residuals and robust weights at the same nominal pose. A channel can appear, disappear or move. For each beam accumulate the normal matrix, right-hand side and correspondence count as one tuple M. For each sign build prefix sums P of the differences between edited and original tuples. Every candidate then uses

~~~text
M_window = M_total + P[stop] − P[start]
step = solve(H_window, b_window)
score = ||step − step_original||
~~~

This gives the exact batch normal equations for **one** local iteration at that pose because detection and source-to-target association are separable over beams. No candidate can alter the target. An angular filter across channels or a joint assignment would invalidate that shortcut. Reject systems with fewer than 12 matches or deficient rank. Select the largest supported score across both signs and all starts. The exhaustive test recomputes each mixed point cloud and compares with a direct least-squares solve. Full re-registration, which can choose another heading or correspondence basin, remains a separate check. This evaluation tests the chosen sector, not whether the predicted sign, vector or magnitude always agrees. It does not measure regret against the globally worst nonlinear window.

[Signed probe results](response.csv) give paired comparisons. Geometry uses unconditional directional deletion. Radial uses exactly the same edited images and selects the largest total absolute range change, capping each jump at 0.18 m and assigning that cost to appearances and disappearances. Other controls use vulnerable count, deletion or a uniform start. Each selector receives two full refits for scoring. The signed and radial selectors know the edit model, giving them more information than geometry alone.

| Recording | Pairs | Geometry | Radial | Signed | Larger / tied / smaller vs geometry |
|---|---:|---:|---:|---:|---:|
| Oculus line | 236 | 2.394 | 2.590 | 5.303 | 211 / 10 / 15 |
| Oculus L-shape | 339 | 2.906 | 2.577 | 5.741 | 310 / 11 / 18 |
| Oculus circle | 781 | 3.914 | 3.473 | 7.862 | 706 / 21 / 54 |
| ARIS nominal | 21 | 9.768 | 4.359 | 9.912 | 9 / 9 / 3 |
| SOVIS recorded | 475 | 57.943 | 57.335 | 103.856 | 318 / 82 / 75 |

Medians in mm equivalent. No paired refit was lost. [Transfer exclusions](transfer.csv) matter. ARIS uses frames 622–681 with nominal beam centers. Only 21 of 55 windows pass continuity and configuration checks. Uniform angles reuse the same frames. On SOVIS, strict consecutive identifiers admit **zero** of 491 windows. A separate exploratory analysis allows increments of one or two, without filling gaps. It excludes 15 changed windows and one deficient fit. Width is one sixteenth of the fan for these other devices. Neither transfer set supplies verified horizontal truth here. These are previously inspected records, not independent trials or evidence of field performance.

## Reproduce

Use the [data inventory and checksums](../research.md), [recording layout and credits](../transfer.md), and the [pinned DFKI definitions](../repair.md). Keep source recordings outside Git. Credit the SOVIS authors under CC BY-SA 4.0, the DFKI dataset authors and the UUV dataset authors. The scripts write only derived products outside the checkout except for the figure command.

~~~sh
python -m pytest -q
python tools/replay.py ../sonar-data ../study
python tools/sector_replay.py ../sonar-data ../study ../sector-out
python tools/sector_scores.py ../sector-out
python tools/sector_stress.py ../sonar-data ../sector-out
python tools/sector_mechanism.py ../sonar-data ../sector-out
python tools/sector_transfer.py ../sonar-data ../sector-out ../aris_definitions.py
python tools/sector_response.py ../sonar-data ../sector-out ../aris_definitions.py
python tools/plot_sector.py
~~~

The figure reads the committed aggregate CSVs in this directory. Compare regenerated files there before substituting new results. For the graph only, in a separate Linux Python 3.12 environment with access to the same output directory:

~~~sh
python -m pip install numpy scipy gtsam==4.3.0
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
python tools/check_sector_graph.py
python tools/sector_graph.py ../sector-out
~~~

Reference runs used Windows Python 3.12.10, NumPy 2.5.5 and SciPy 1.18.1 for replay and Ubuntu 24.04 with GTSAM 4.3.0 for the graph. Seed 17 controls masks and random removal, 42 controls location. Repeating the same inputs tests numerical repeatability only. Compare numerically across machines because nearest-neighbor and eigenvector ties may differ.

**Next validation.** Freeze both selectors, record independent sessions with synchronized reference motion and measured natural gain transitions or dropouts, and split by session. Compare localization of sensitivity against the same-input radial control. Separately test a fixed causal alarm with time-to-warning and false alarms per hour. Only after that evaluate trajectory changes. The signed method has not been validated as a forecast or graph weight.
