# Sonar Integrity

Inspect imaging sonar recordings and explore georeferenced bottom detections in a local browser. Export portable analysis bundles without uploading a survey to a cloud service.

**1.0.0 · Research software.** For trusted data only. Not for navigation, chart production or safety decisions. No absolute depth accuracy claim.

![Synthetic ridge in the local Studio viewer](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.0.0/docs/studio.png)

## Launch Studio

With [uv](https://docs.astral.sh/uv/) and Git installed, run:

```sh
uvx --python 3.12 --from git+https://github.com/bayrammgok/sonar-integrity.git@v1.0.0 sonar-studio
```

For the PyPI distribution, use `python -m pip install sonar-integrity==1.0.0` followed by `sonar-studio`.

Or, in a Python 3.11–3.13 virtual environment at this checkout:

```sh
python -m pip install .
sonar-studio
```

Start with the synthetic ridge or select **Imaging audit**. Drop a supported file, confirm geometry and press **Run analysis**. Download **Export ZIP** before the next run. Ctrl+C ends the session. Use **sonar-studio --no-browser** to open the printed loopback URL manually.

[Studio guide](docs/studio.md) · [Validation and limits](docs/validation.md) · [Release checklist](docs/release.md) · [Third-party notices](NOTICE.md)

- **Survey** — supported Kongsberg ALL and KMALL bottom detections, or metric CSV. Compare layers, inspect a 3D surface and export CSV, NPZ and JSON.
- **Imaging** — NPZ, HDF5, Oculus ROS 1, SOVIS Parquet and supported ROS 2 image recordings. Generate HTML, CSV and JSON. Segmentation preserves the original.
- **Command line** — keep using sonar-audit, sonar-clock and sonar-integrity. ARIS frame folders and calibration tables remain CLI workflows.

## First-return analysis

**How much would a sonar image have to change to move a detected return by more than 25 cm or erase it?**

This offline Python tool answers that question for each beam of a fixed first-return detector. Inspect fragile picks before fitting landmarks, compare detector settings on a recorded mission, or export a mask for a downstream experiment. No ROS installation or GPU required.

[Method and proof](docs/method.md) · [All replay results](docs/results.csv) · [Tests](tests/test_integrity.py) · [Contributing](CONTRIBUTING.md)

![Next-ping change rate versus fraction retained on three trajectories. At 75% retention the exact margin has the lowest event rate on all three.](docs/risk.png)

## Audit a recording

[Clock diagnostics and alignment experiments](docs/clocks.md) · Inspect sonar, IMU and DVL clocks before fusion. Only independently matched events can produce a bounded clock proposal.

**[ROS 2 and MCAP quick start](docs/ros2.md)** · Audit a polar mono8 or 8UC1 Image topic in a rosbag2 directory, SQLite DB3 or ROS 2 MCAP file. Supply the range scale and row order from your instrument settings.

**Bring your own sonar data** · [NumPy and HDF5 quick start, schema and independent trial](docs/arrays.md).
Use your own decoder and export raw polar intensity arrays. No ROS installation is needed.

Run the synthetic example in a fresh Python environment from this checkout:

```sh
python -m pip install "."
sonar-audit demo --out demo-report
```

Open **demo-report/index.html**. Inspect individual pings, compare two detector thresholds and locate clock gaps or near-field concentration. The standalone report comes with CSV and JSON for analysis. The original `sonar-integrity` command remains available.

[Non-destructive repair views](docs/repair.md) · [Recording audit guide](docs/audit.md) · Oculus ROS1 · SOVIS Parquet · DFKI ARIS exports

![Synthetic audit showing detection coverage, near-field concentration and an interactive ping trace](docs/audit-demo.png)

### What happened on real recordings?

We replayed all 1,493 pings from three [public UUV recordings](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet). Each column below measures how often the next ping's detection on the same beam moved by more than 0.25 m or disappeared. Lower means greater temporal consistency. The last three columns keep the same 75% budget per recording, with ties averaged.

| Recording | Eligible comparisons | Keep all | Crossing | Prefix peak | Exact margin |
|---|---:|---:|---:|---:|---:|
| line | 123,904 | 12.91% | 11.53% | 8.67% | **6.61%** |
| L-shape | 175,460 | 9.21% | 7.91% | 5.47% | **2.98%** |
| circle | 460,737 | 12.95% | 11.77% | 8.49% | **6.38%** |

These exploratory comparisons assume row zero is nearest and threshold 40 on 8-bit intensity. Confirm row order with your driver. Reversing it changes the line result from 6.61% to 0.14%. The [full table](docs/results.csv) includes both orders at 40 and near-first at 20 and 60. Rates there are fractions.

**A stable echo can be wrong.** Motion and scene edges can cause real changes. No point correspondence, acoustic calibration, navigation accuracy or safety guarantee is established. Avoid discarding rare returns solely because they score low.

## Does it improve navigation?

**No consistent improvement.** At a stride of five, filtering reduced horizontal position RMSE on the circle segment and increased it on both other tracks. On the circle, even a stationary predictor beat both ICP estimates. Check the tracking stream and sensor axes before interpreting a gain.

![Position RMSE for all detections, random selection and exact margin on three tracked tank runs](docs/navigation.png)

[Reproduce the motion-capture comparison and read the literature review](docs/navigation.md) · [Download the results](docs/navigation.csv)

### Motion-aware extension

[Gyro-conditioned scan matching](docs/fusion.md) compares six estimators at three sampling strides and both bearing conventions. Gyro conditioning helped on these tracks. The extra benefit of beam reliability weighting was inconsistent.

### Sonar-only rotation search

[Paired experiments, failure cases and reproduction](docs/search.md) isolate the contribution of detector margins from the effect of rotation initialization. Two turns dominate the apparent gain.

[All starting offsets and two external angular checks](docs/transfer.md) show how processing intermediate scans changes sensitivity to the start frame.

## Quick start

Use Python 3.11 or 3.12 in a fresh virtual environment. From the repository root:

```sh
python -m pip install ".[dev]"
python -m pytest -q
python tools/download.py ../sonar-data
sonar-integrity ../sonar-data/line.bag --order near --out ../line-audit
```

Skip the download for your own ROS1 bag with one compatible OculusPing connection. Use a fresh output folder per run. Existing output files with matching names are replaced. The downloader checks locally observed SHA-256 fingerprints and needs approximately 5.4 GB free during assembly. If the host limits downloads, use the authors' links and rerun the checker with the three named bags in place.

### Use the scores in a notebook

```python
import numpy as np

with np.load("../line-audit/beams.npz") as d:
    picks = d["center_bin"]
    # Illustrative budget of four intensity counts per pixel.
    keep = (picks >= 0) & (d["break_cost"] > 4)
    print(keep.sum(axis=1))  # robust picks per ping
```

For other sonar formats, pass a near-first uint8 array shaped (range bins, beams) directly to the detector:

```python
from sonar_integrity.core import scores
import numpy as np

image = np.array([[0], [45], [52], [0], [0]], dtype=np.uint8)
bins, margin, crossing, prefix = scores(image, resolution=0.01, threshold=40)
assert (bins.item(), margin.item()) == (1, 6)
```

## Reproduce the study

```sh
python tools/replay.py ../sonar-data ../replay
```

Compare the resulting results.csv with [the reference](docs/results.csv). The script also writes risk.png and detailed per-run diagnostics. Reference environment: Python 3.12.10, NumPy 2.5.5, rosbags 0.11.11, Matplotlib 3.11.2. The test suite uses synthetic inputs only.

## Scope and attribution

Independent research software released under [MIT](LICENSE). The data remain with the [dataset authors](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet). Consult their terms and citation instructions before use. No recordings are distributed here. The term integrity refers only to detector sensitivity under the specified intensity model.
