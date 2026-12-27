[![Sonar Integrity. See which soundings need a second look. A strip of seabed in 3D with orange dots on depths that do not fit.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/banner.webp)](https://bayrammgok.github.io/sonar-integrity/)

# Sonar Integrity

[![Tests](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml)
[![PyPI](https://img.shields.io/pypi/v/sonar-integrity?color=09776e)](https://pypi.org/project/sonar-integrity/)
[![QGIS plugin](https://img.shields.io/badge/QGIS-plugin-589632?logo=qgis&logoColor=white)](https://plugins.qgis.org/plugins/sonar_integrity_qgis/)
[![DOI for all versions](https://zenodo.org/badge/DOI/10.5281/zenodo.25484405.svg)](https://doi.org/10.5281/zenodo.25484405)
[![Python 3.11–3.13 tested](https://img.shields.io/badge/tested_Python-3.11–3.13-335673)](https://github.com/bayrammgok/sonar-integrity/actions/workflows/tests.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-475569)](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/LICENSE)

**Check a sonar recording before you trust the map.**

Ships and underwater robots measure the seabed with sound. Sometimes the sonar loses the bottom and records a depth that is not there, or stops for a moment. On the map this looks like a wall, a spike or a hole. Sonar Integrity opens the recording, draws the seabed in 3D and marks the places to look at again. It is free, runs in the browser and keeps your files on your computer.

### [Open it in your browser ↗](https://bayrammgok.github.io/sonar-integrity/)

No recording at hand? Choose **Explore a real example** on the start page. Working in QGIS? Get the [QGIS plugin](https://plugins.qgis.org/plugins/sonar_integrity_qgis/).

[What it does](#what-it-does) · [How well it finds errors](#how-well-it-finds-errors) · [Install](#install) · [Supported files](#supported-files) · [Imaging sonar and research](#imaging-sonar-and-research) · [Cite](#citing-sonar-integrity)

## What it does

**Shows the places to check, the largest first.** Orange dots are depths that do not fit the seabed around them.

![The workspace. A list of 129 places on the left, the seabed in 3D in the middle, one place in detail on the right and the whole line below.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/browser.webp)

**Explains each one.** See how far a depth is from the pings and beams around it. Then decide: seabed or error.

![Close-up of one place. The depth is 153.4 m where the seabed around it is at 135.4 m, 18 m deeper.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/place.webp)

**Flies along the line,** so you see the whole recording in a few seconds.

![Animation. A flight along the recorded line, with the current ping as a white line across the seabed.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/flight.webp)

**Sorts a whole folder.** Find out which recordings to open first.

![Five recordings of one survey in a list, with the share of marked soundings and a map of where the ship sailed.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/folder.webp)

Compare the map before and after, then save the depths, a report or [your decisions](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/browser.md#go-on-later-or-hand-over) to go on elsewhere. The original recording is only read, never changed.

<sub>These pictures show unedited recordings of E/V Nautilus, 2017. Data: NOAA Office of Ocean Exploration and Research.</sub>

## How well it finds errors

NOAA publishes raw survey lines together with the versions its editors cleaned. We ran the check on 105 lines that were not used to set its rules, and counted how many of the rejected soundings it marked.

| Rejected soundings, by distance from the seabed around them | Marked |
|---|---:|
| 5% of the depth or more | **83%** |
| 2% to 5% | **42%** |
| Below 2% | **2%** |

It also marked 0.16% of the soundings that the editors had kept. So it finds most large errors and misses many small ones, and the result changes from survey to survey:

| Lines | Off by 5% or more | Off by 2% or more | Kept by the editors but marked |
|---|---:|---:|---:|
| 8, from known cruises | 91% | 46% | 0.07% |
| 32, first set | 87% | 74% | 0.33% |
| 32, second set | 78% | 56% | 0.07% |
| 33, drawn at random | 71% | 43% | 0.14% |

A mark means look again, not delete. On reefs and other steep ground it can mark [real seabed](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md#shallow-water). [How the check works, all tests and limits](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md) · [The same results as a page](https://bayrammgok.github.io/sonar-integrity/trust.html)

Simpler rules and a CUBE surface were run on the same lines. A plainer rule did as well, and CUBE found more but marked more good soundings: [the comparison](https://github.com/bayrammgok/sonar-integrity/blob/main/docs/checks.md#compared-with-other-methods).

Repeat it from a source checkout with one 5 MB line, or add `all` for every line (2.6 GB):

```sh
python tools/noaa_exam.py noaa-data
```

## Install

The [browser page](https://bayrammgok.github.io/sonar-integrity/) needs no installation. For scripts, whole surveys and larger files, use Python 3.11 to 3.13:

```sh
python -m pip install sonar-integrity==1.3.0
```

**Check a folder.** This lists every line with unusual depths or pauses. With `--clean` it also writes the unmarked soundings as XYZ, and [the marked ones apart](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md#take-the-result-to-other-software).

```sh
sonar-check survey-folder --csv result.csv --clean cleaned
```

| Add | To |
|---|---|
| `--watch` | check each new recording [while the survey runs](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md#check-while-the-survey-runs) |
| `--overlap` | [compare lines over the same seabed](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md#compare-passes-over-the-same-seabed) and find a steady shift that one line cannot show |
| `--cleaned line.gsf` | list places where [cleaning may have removed real seabed](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/checks.md#check-a-cleaned-file) |

**Use it in QGIS.** The [plugin in the QGIS repository](https://plugins.qgis.org/plugins/sonar_integrity_qgis/) draws the surface and the marks on your map. It needs QGIS 3.44 and is listed as experimental: in *Plugins, Manage and Install Plugins*, open *Settings*, turn on *Show also Experimental Plugins*, then search for Sonar Integrity. [Plugin guide](https://github.com/bayrammgok/sonar-integrity/blob/main/docs/qgis.md)

**Start Studio,** the desktop workspace for files up to 1 GiB, terrain models and imaging sonar. With [uv](https://docs.astral.sh/uv/) you can skip the installation:

```sh
uvx --python 3.12 --from sonar-integrity==1.3.0 sonar-studio
```

Two built-in examples work without a recording. If no browser opens, run `sonar-studio --no-browser` and visit the printed address. Press Ctrl+C to stop. [Studio guide](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/studio.md)

## Supported files

| What you have | Where to start | What you get |
|---|---|---|
| Kongsberg ALL (P + XYZ88), supported KMALL MRZ, GSF 3, Reson S7K logged by PDS, or metric XYZ + ping CSV | [Survey](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/studio.md#bottom-detections) · start with Cell mean | 3D preview, surface CSV, NPZ grids and survey metadata |
| Polar intensity arrays | [NumPy NPZ or HDF5](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/arrays.md) · check which row is nearest | Ping timeline, threshold comparison, HTML, CSV and JSON |
| ROS 1 OculusPing, SOVIS Parquet, or [ROS 2 MCAP / DB3](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/ros2.md) with a supported image topic | [Imaging audit](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/audit.md) · confirm range scale and row order | Ping-level diagnostics and optional [derived segments](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/repair.md) |
| Multi-file bags, ARIS frame directories or clock comparisons | [Audit CLI](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/audit.md) · [Clock analysis](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/clocks.md) | Batch diagnostics or timing comparisons |

The browser page opens recordings up to 256 MiB. Processing can need much more memory than the size of the file. [Browser limits and data handling](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/browser.md)

> **Research use only.** Depths are taken as the sonar recorded them. No new sound-speed correction, dynamic tides or vertical datum transformation is applied. Do not use them for navigation, charting or safety decisions.

## Imaging sonar and research

The project began with imaging sonar and still includes those tools: the [imaging audit](https://bayrammgok.github.io/sonar-integrity/imaging.html), the [classic page](https://bayrammgok.github.io/sonar-integrity/classic.html) with terrain models, and a Python API.

<details>
<summary>Measure how easily a detected return can move</summary>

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

[Detector definition and proof](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/method.md) · [Replay scripts and notebook example](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/replay.md) · [Reference CSV](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/results.csv)

</details>

<details>
<summary>What the experiments show</summary>

| Question | Observation | Evidence |
|---|---|---|
| Do high-margin picks persist? | Across 1,493 pings on three tracks, exact margin had the lowest next-ping change rate among three rankings at 75% retention. Results depend strongly on row order. | [Replay comparison](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/replay.md) |
| Does filtering improve navigation? | At stride five, position RMSE fell on one track and rose on two. Gyro conditioning helped, but the extra benefit of reliability weighting varied. | [Navigation](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/navigation.md) · [Fusion](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/fusion.md) · [Rotation](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/search.md) · [Transfer](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/transfer.md) |
| Which surface model wins? | The local plane had the lowest RMSE at Monroe Lake B and BathyCube at Monroe City Lake. Neither comparison establishes absolute depth accuracy. | [Shared QA points and limitations](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/validation.md) |

</details>

<details>
<summary>Studio with a real survey strip</summary>

![NOAA FA2806 in Studio. A narrow survey strip rises toward the upper end. Empty cells remain visible at both ends.](https://raw.githubusercontent.com/bayrammgok/sonar-integrity/v1.3.0/docs/noaa-fa2806.png)

NOAA [Kluster FA2806 sample](https://github.com/noaa-ocs-hydrography/kluster/blob/master/tests/resources/0009_20170523_181119_FA2806.all), 78,133 detections on a 2 m grid, 3× display exaggeration. Open the same file in Studio at 2 m spacing. The exported ZIP includes the settings and the input SHA-256 in `run.json`, so a colleague can repeat the analysis. To rebuild the grid on the classic page, run `python tools/build_demo.py PATH_TO_ALL` in a source checkout.

</details>

## Citing Sonar Integrity

Gök, B. (2026). *Sonar Integrity* (Version 1.3.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25637742](https://doi.org/10.5281/zenodo.25637742)

Use [CITATION.cff](https://github.com/bayrammgok/sonar-integrity/blob/main/CITATION.cff) for the stable package. If you used the browser workspace or a source checkout, record its exact revision separately. The [research guide](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/research.md) includes BibTeX, dataset provenance, input checksums and a reproducible validation workflow.

## Development

From a source checkout in a fresh virtual environment:

```sh
python -m pip install ".[dev]"
python -m pytest -q
ruff check .
```

[Contributing](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/CONTRIBUTING.md) · [Release checks](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/docs/release.md) · [MIT license](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/LICENSE) · [Third-party notices](https://github.com/bayrammgok/sonar-integrity/blob/v1.3.0/NOTICE.md)

Raw survey recordings are not bundled. Follow the original providers’ terms and citation guidance, including those for the [UUV replay dataset](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet).
