# Sonar Integrity

[![Tests](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/sonar-integrity?color=09776e)](https://pypi.org/project/sonar-integrity/)
[![DOI for Sonar Integrity 1.0.0](https://zenodo.org/badge/DOI/10.5281/zenodo.25484406.svg)](https://doi.org/10.5281/zenodo.25484406)
[![Python 3.11–3.13 tested](https://img.shields.io/badge/tested_Python-3.11–3.13-335673)](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-475569)](LICENSE)

**Inspect a sonar recording before you trust the map.** Find gaps in ping timing, see which first returns are sensitive to noise, or turn multibeam bottom detections into a 3D surface. Studio runs on your computer and keeps survey files local.

**[Explore bathymetry ↗](https://bayrammgok.github.io/sonar-integrity/)** · **[Audit imaging sonar ↗](https://bayrammgok.github.io/sonar-integrity/imaging.html)** · [Launch Studio](#launch-studio) · [Supported inputs](#bring-a-recording) · [Python example](#measure-first-return-sensitivity) · [Validation](docs/validation.md) · [Releases](https://github.com/bayrammgok/sonar-integrity/releases)

![Studio showing a synthetic seabed ridge with a depth scale, survey controls and grid statistics](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.0.0/docs/studio.png)

*Built-in ridge example · 13,824 synthetic soundings · 2 m cells · 3× vertical exaggeration for display.*

## Browser workspace

Choose **Adaptive local** on the NOAA example to inspect the residual scale and model spread. Turn on contours or select **Measure** and pick two cells. For imaging sonar, try the built-in audit or open a compatible NPZ, HDF5 or SOVIS Parquet recording. Review flagged pings and export separate segments without modifying the source. Advanced tools download Python dependencies from jsDelivr. [Limits, data handling and checks](docs/browser.md).

## Launch Studio

With [uv](https://docs.astral.sh/uv/) installed, run this in a terminal on Windows, macOS or Linux:

```sh
uvx --python 3.12 --from sonar-integrity==1.0.0 sonar-studio
```

**First session.** Orbit the ridge, switch to **Plan view**, then select **Imaging audit** from the example menu. Look for the gap in the ping timeline. Both examples work without a recording. Save **Export ZIP** before the next analysis. Press Ctrl+C in the terminal to stop Studio.

<details>
<summary>Install with pip or generate a report without starting Studio</summary>

In a Python 3.11–3.13 virtual environment:

```sh
python -m pip install sonar-integrity==1.0.0
sonar-studio
```

If a browser does not open, run `sonar-studio --no-browser` and visit the printed loopback address. For a standalone example report, run:

```sh
sonar-audit demo --out demo-report
```

Open `demo-report/index.html` and use **Locate** to cycle through flagged pings. Choose a fresh output directory for each run.

</details>

## Bring a recording

Drop one trusted file on **Open recording**, check the acquisition settings and select **Run analysis**. The [Studio guide](docs/studio.md) lists the supported datagrams, grid limits, coordinate conventions and export schema.

| What you have | Where to start | What you get |
|---|---|---|
| Kongsberg ALL (P + XYZ88), supported KMALL MRZ, or metric XYZ + ping CSV | [Survey](docs/studio.md#bottom-detections) · start with Cell mean | 3D preview, surface CSV, NPZ grids and survey metadata |
| Polar intensity arrays | [NumPy NPZ or HDF5](docs/arrays.md) · check which row is nearest | Ping timeline, threshold comparison, HTML, CSV and JSON |
| ROS 1 OculusPing, SOVIS Parquet, or [ROS 2 MCAP / DB3](docs/ros2.md) with a supported image topic | [Imaging audit](docs/audit.md) · confirm range scale and row order | Ping-level diagnostics and optional [derived segments](docs/repair.md) |
| Multi-file bags, ARIS frame directories or clock comparisons | [Audit CLI](docs/audit.md) · [Clock analysis](docs/clocks.md) | Batch diagnostics or timing comparisons |

Studio accepts files up to 1 GiB. Processing can require substantially more RAM. Check coordinates and metadata before sharing an export.

### A real survey strip

![NOAA FA2806 in Studio. A narrow survey strip rises toward the upper end. Empty cells remain visible at both ends.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/main/docs/noaa-fa2806.png)

*NOAA [Kluster FA2806 sample](https://github.com/noaa-ocs-hydrography/kluster/blob/master/tests/resources/0009_20170523_181119_FA2806.all) · 78,133 detections · 185 × 211 grid · 2 m cell mean · 3× display exaggeration.*

In the [browser demo](https://bayrammgok.github.io/sonar-integrity/), select a cell or move the northing slider to inspect an east–west depth section. Download the occupied cells as CSV. The NOAA example uses a precomputed grid. **Open sonar file** processes supported ALL, KMALL and metric CSV locally in a browser worker. No installation or file upload is required. See [browser limits and verification](docs/browser.md). To regenerate it from the linked ALL file with version 1.0.0, run `python tools/build_demo.py PATH_TO_ALL` in a source checkout.

In Studio, try the same file at 2 m spacing. Compare the gaps at the edges with the missing cells in `grids.npz`. The ZIP includes the settings and input SHA-256 in `run.json` so a colleague can identify the recording and repeat the analysis.

**Research use only.** The preview uses onboard bottom detections. It does not apply a new sound-speed correction, dynamic tides or a vertical datum transformation. Do not use these depths for navigation, charting or safety decisions.

## Measure first-return sensitivity

How much would the intensity values have to change to move a detected return by more than 25 cm or erase it? The Python API computes the smallest such perturbation for each beam under a specified detector model.

```python
import numpy as np
from sonar_integrity.core import scores

# One beam, nearest bin first. Each row spans 1 cm.
image = np.array([[0], [45], [52], [0], [0]], dtype=np.uint8)
bins, margin, crossing, prefix = scores(image, resolution=0.01, threshold=40)
assert (bins.item(), margin.item()) == (1, 6)
```

The first three samples have median 45. Lowering 45 by five counts still meets the threshold of 40. Lowering it by six removes the detection. The margin measures sensitivity in intensity counts. A stable echo can still be wrong.

[Detector definition and proof](docs/method.md) · [Replay scripts and notebook example](docs/replay.md) · [Reference CSV](docs/results.csv)

## What the experiments show

| Question | Observation | Evidence |
|---|---|---|
| Do high-margin picks persist? | Across 1,493 pings on three tracks, exact margin had the lowest next-ping change rate among three rankings at 75% retention. Results depend strongly on row order. | [Replay comparison](docs/replay.md) |
| Does filtering improve navigation? | At stride five, position RMSE fell on one track and rose on two. Gyro conditioning helped, but the extra benefit of reliability weighting varied. | [Navigation](docs/navigation.md) · [Fusion](docs/fusion.md) · [Rotation](docs/search.md) · [Transfer](docs/transfer.md) |
| Which surface model wins? | The local plane had the lowest RMSE at Monroe Lake B and BathyCube at Monroe City Lake. Neither comparison establishes absolute depth accuracy. | [Shared QA points and limitations](docs/validation.md) |

## Citing Sonar Integrity

Gök, B. (2026). *Sonar Integrity* (Version 1.0.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25484406](https://doi.org/10.5281/zenodo.25484406)

Use [CITATION.cff](CITATION.cff) for the stable package. If you used the browser workspace or a source checkout, record its exact revision separately. The [research guide](docs/research.md) includes BibTeX, dataset provenance, input checksums and a reproducible validation workflow.

## Development

From a source checkout in a fresh virtual environment:

```sh
python -m pip install ".[dev]"
python -m pytest -q
ruff check .
```

[Contributing](CONTRIBUTING.md) · [Release checks](docs/release.md) · [MIT license](LICENSE) · [Third-party notices](NOTICE.md)

Raw survey recordings are not bundled. Follow the original providers’ terms and citation guidance, including those for the [UUV replay dataset](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet).
