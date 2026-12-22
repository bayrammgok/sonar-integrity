# Signed sensitivity in sonar-only navigation

**Decision.** Keep the hybrid front end as a research candidate. Leave signed attenuation experimental. The hybrid completes all six final excerpts. Its combined graph improves both metrics against the original equal-weight system on every shared evaluation interval aggregated per clip. The main gain comes from measuring motion in the image. Adding signed sensitivity to an already cycle-weighted hybrid reduces distance error on just two of six complete trajectories. No operating default was changed.

![Matched path error decreases in all six final excerpts. Signed weighting adds a small benefit on two full trajectories and increases error on four.](navigation.png)

## What changed

The [earlier diagnostic](../sector/README.md) predicted how editing a sector affects registration. A large response may also identify useful information. It does not by itself identify a bad measurement. The test here is whether using that direction in the graph improves an unedited trajectory.

* All poses come from sonar. The optimizer sees relative measurements, validity and relative weights. No GPS, fused trajectory, compass, IMU or reference yaw enters estimation. This is offline GTSAM Pose2 replay with a prior at the origin and Levenberg–Marquardt optimization. No field deployment or physical modification to the sonar.
* The original front end extracts first returns and fits point-to-line geometry. The hybrid tracks up to 320 Shi–Tomasi points between fan images with pyramidal Lucas–Kanade flow. It checks forward/backward disagreement below 1.5 pixels, requires at least 12 inliers, estimates a proper planar rigid transform with robust iterative weights and retries a failed fit with a median-displacement seed. When tracking still fails, the original point matcher gets a chance. A failed adjacent match splits the graph. The hybrid used 181 fallback measurements in the six final clips, all at Sunboat. A connected path can still be wrong.
* Signed intervention uses darker and brighter source images (±8 digital counts), 32 adjacent channels out of 512, and local first-return registration at the measured pose. The signed loss D = vvᵀ/(vᵀv + bin²) uses a 1 m yaw lever. Cycle loss C applies the same bounded construction to the discrepancy between the direct and composed motions in the second pose's frame. The scale is one range bin times the square root of the number of edges in the cycle. Combined loss L = C + sqrt(I−C) D sqrt(I−C). Since 0 ≤ D ≤ I, C ≤ L ≤ I. The information weight I − 0.9 L has eigenvalues in [0.1,1]. These are heuristic relative weights on longer factors. Adjacent factors stay unit weighted. The graph reuses correlated observations.
* The image tracker and signed calculation use different residuals. The signed intervention probes the first-return model at the tracked pose. It is not a derivative of the image tracker. When unsupported, the hybrid sets D to zero. The first-return experiment omits unsupported long matches for every policy. A shuffled control permutes the complete operator array, including zero placeholders, before skipping unavailable edges. It need not preserve total retained weight exactly.

## What the recordings support

21 non-overlapping excerpts × 154 images = **3,234 field frames** from two new sites and three recordings. Multiple excerpts and timestamp pairs share context. They are not independent replications. Primary error is RMS disagreement of straight-line horizontal distances between all unordered timestamp pairs within each connected segment. It ignores rigid translation, rotation and reflection, and is sensitive to scale. The secondary metric measures horizontal position RMSE after setting the initial pose to identity, with no post-fit alignment. Segment resets remove cross-gap drift. Both are in metres.

[Aracati 2017](https://github.com/matheusbg8/aracati2017/tree/bb00a847e02087f012c9094126120ea5f0a9324c) provides synchronized surface-board DGPS-derived poses at Rio Grande, Brazil. We match exact sequence and header time in /pose_gt and /son/compressed. The [display transform](https://github.com/matheusbg8/aracati2017/blob/bb00a847e02087f012c9094126120ea5f0a9324c/src/SonShape.cpp#L13-L31) motivates initial yaw π/2 minus reported yaw. The board may move relative to the sonar. We use the nominal 50 m range. [DISO's configuration](https://github.com/SenseRoboticsLab/DISO/blob/64d75b84c61f7295dc5f5b05d11fa1fb77af7003/config/config_aracati2017.yaml) notes a scale issue and uses reference alignment. We did not fit scale to the test data.

[ALICE Sunboat, Red Sea](https://zenodo.org/records/10544811) provides fused dead reckoning, **not ground truth**. We use the 07-58-37 and 11-37-57 sessions from 03 September 2023, WGS84 to UTM 36N and interpolation at image time with brackets at most 1 s. The published yaw units say degrees, but values span roughly −π to π. We assume radians clockwise from north for the secondary metric only. The nominal 20 m range and 130° aperture are assumptions for these rendered RGB fans, especially 900×496 frames instead of 902×497. Both datasets are resampled from bottom-center Cartesian fan images to 512 rays. Treating the maximum RGB channel as intensity cannot recover raw acoustic energy. No gain calibration or latency correction. Planar assumptions ignore pitch, roll, depth and lever arms.

## Evaluation sequence and adverse results

1. [Tank development](development/navigation.csv). Signed vs equal horizontal RMSE increased from 141.925 to 143.706 mm on line and from 98.989 to 108.520 mm on L-shape. Circle decreased from 289.762 to 287.788 mm.
2. [First protocol](protocol.md), d8e32f0. [First returns](pilot-picks/summary.csv) and [later image tracker](pilot-flow/summary.csv). On Aracati 80 the sum of adjacent estimated translations was 0.081 m while reference path length was 8.092 m. The two distance RMSEs for original equal and signed are almost identical at 3.3633 m. Changing weights cannot recover a missing motion measurement. The tracker improved this case but fragmented other paths.
3. [Reserve protocol](extension.md), c3f62b6. [Original](reserve-picks/summary.csv) and [image](reserve-flow/summary.csv). Signed first-return weights improved five of six aggregate distance scores against equal. Cycle alone improved all six, including two fragmented excerpts. The image graph split on all four Sunboat excerpts. [Matched original](reserve-matched-picks/summary.csv) and [matched image](reserve-matched-flow/summary.csv) restrict both to identical connected intervals. Only 30 of 154 timestamps were jointly usable at Sunboat PM 35.
4. [Final protocol](final-protocol.md), f1d9920. A new hybrid with fallback was frozen before scoring 10% and 90% windows. [Original coverage](final-picks/coverage.csv) and [hybrid coverage](final-hybrid/coverage.csv). Compare [original](final-matched-picks/summary.csv) and [hybrid](final-matched-hybrid/summary.csv) with identical resets and timestamps. The last column isolates the additional signed contribution on [full hybrid paths](final-hybrid/summary.csv). Negative values favor signed weighting.

| Final clip | Matched original equal (m) | Matched hybrid equal (m) | Matched hybrid combined (m) | Full combined − cycle (mm) |
|---|---:|---:|---:|---:|
| Aracati 10 | 2.1641 | 0.0611 | 0.0616 | +0.003 |
| Aracati 90 | 4.4205 | 0.5786 | 0.5683 | +0.237 |
| Sunboat AM 10 | 6.8259 | 5.8998 | 5.6402 | −9.471 |
| Sunboat AM 90 * | 1.4781 | 1.3527 | 1.3073 | +5.513 |
| Sunboat PM 10 * | 3.3432 | 2.4007 | 2.3525 | −0.501 |
| Sunboat PM 90 | 0.7004 | 0.5222 | 0.5201 | +4.489 |

\* The original splits once. Both matched paths restart at this gap. Without resets the combined hybrid scores 2.2090 and 5.4690 m respectively. The largest full distance RMSE is 5.6402 m. The largest full initial-frame XY RMSE is 8.7406 m. Submillimetre score differences have no demonstrated physical significance. The hybrid with equal weights already improves six of six matched scores. The signed term fails the incremental decision rule. No claim of superiority on unseen vehicles, polar data or full missions.

## Reproduce from a research checkout

The exact research data remain external. Obtain the [Aracati ROS1 bag](https://drive.google.com/file/d/1dbpfd3jElTdHmnceKE5RL8hzU-BDYaW-/view) and Sunboat_03-09-2023.zip from the dataset above under their authors' terms. We used HTTP byte ranges, not whole archives. The extraction helper also supports full local archives. Aracati byte offsets and the ZIP index are listed in [the extractor](../../tools/signed_extract.py). Other Sunboat names specify inclusive byte offsets. Check [pilot](inputs.sha256), [reserve](reserve.sha256) and [final](final.sha256) SHA-256 lists. Selected ZIP entries also have CRC checks. Hashes refer to excerpts only.

Run in a new directory layout with empty output paths. Windows Python 3.12.10 used NumPy 2.5.5, SciPy 1.18.1 and an isolated OpenCV 4.12.0.88 wheel installed without dependencies. The optional GTSAM phase used Ubuntu 24.04, Python 3.12, GTSAM 4.3.0. Floating point and feature selection can vary by build.

~~~sh
python -m pip install -e ".[dev,audit]"
python -m pip install --no-deps opencv-python-headless==4.12.0.88
python tools/signed_extract.py ../aracati.bag ../Sunboat_03-09-2023.zip ../field
python tools/signed_field.py ../field ../field/eval1 pilot
python tools/signed_flow.py ../field ../field/flow1 pilot
python tools/signed_field.py ../field ../field/eval2 reserve
python tools/signed_flow.py ../field ../field/flow2 reserve
python tools/signed_common.py ../field/eval2 ../field/flow2 ../field/common
python tools/signed_field.py ../field ../field/field3 final
python tools/signed_flow.py ../field ../field/flow3 final
python tools/signed_common.py ../field/field3 ../field/flow3 ../field/common3
python -m pytest -q
~~~

For the older development check use [sector replay](../sector/README.md) first, then run python tools/signed_development.py ../sonar-data ../sector-out ../field/dev. In the Linux environment, from the checkout root:

~~~sh
python -m pip install numpy scipy pytest gtsam==4.3.0
export PYTHONPATH=src OPENBLAS_NUM_THREADS=1
python tools/check_sector_graph.py
python -m pytest -q tests/test_signed.py -k stationary_reference
python tools/signed_graph.py ../field/dev
for split in eval1 flow1 eval2 flow2 common/picks common/flow field3 flow3 common3/picks common3/flow
do
  extra=""
  case "$split" in *3*) extra="--extended" ;; esac
  python tools/signed_graph.py "../field/$split" $extra
  python tools/signed_summary.py "../field/$split"
done
python tools/plot_signed.py
~~~

The figure reads the committed summaries. The summary regression test recomputes denominator-weighted results from the committed segment tables. A stationary control holds every position at the segment origin. Pair counts are denominators, not sample sizes for significance tests. The experimental tools are separate from Studio and the release defaults.

Next validation should freeze the hybrid on longer continuous recordings from a third site with independently measured sonar poses and calibrated fan geometry. Compare against image-only tracking and cycle consistency before considering default deployment.
