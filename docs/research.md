# Citing and reproducing Sonar Integrity

## Identify the software you ran

For the **stable Python package** use Gök, B. (2026). *Sonar Integrity* (Version 1.3.0) [Computer software]. Zenodo. [https://doi.org/10.5281/zenodo.25637742](https://doi.org/10.5281/zenodo.25637742)

Use the [all-versions DOI](https://doi.org/10.5281/zenodo.25484405) for the project as a whole. Use the version DOI above for a result produced with 1.3.0. Earlier versions have their own records: [1.2.0](https://zenodo.org/records/25636200), [1.1.0](https://zenodo.org/records/25579881) and [1.0.0](https://zenodo.org/records/25484406).

```bibtex
@software{gok_sonar_integrity_130,
  author  = {Gök, Bayram},
  title   = {Sonar Integrity},
  year    = {2026},
  version = {1.3.0},
  publisher = {Zenodo},
  doi     = {10.5281/zenodo.25637742},
  url     = {https://doi.org/10.5281/zenodo.25637742},
  note    = {Source commit 8ccb3cddb1036b79e065b0c7553572c4d8fa942a}
}
```

[Machine-readable citation](../CITATION.cff) · [Package](https://pypi.org/project/sonar-integrity/1.3.0/) · [Source at release](https://github.com/bayrammgok/sonar-integrity/tree/8ccb3cddb1036b79e065b0c7553572c4d8fa942a)

The [Zenodo record](https://zenodo.org/records/25637742) preserves the tagged source tree. Verify `sonar-integrity-1.3.0.zip` against SHA-256 `909c10aa6b3fe321ea3fa316c0e89d441e5b24f9c4f7c9612b5b8a488336963c`. GitHub-generated archives and PyPI distributions have different packaging and checksums.

The **hosted browser workspace** can change after this release. For a study using it, cite the source permalink, revision, access date and analysis mode. Record the deployed `demo-pages` revision at acquisition time for hosted work. If it is unknown, say so. For reproducible studies, run a pinned source checkout. The default branch and hosted URL can change.

## Evidence by question

[Signed sonar weighting and hybrid navigation on two field datasets](signed/README.md) • experimental branch only.

Development branch only • [Sector sensitivity, next-edge forecasting and GTSAM replay](sector/README.md). These experiments postdate the archived release.

| Question | Experiment and endpoint | Interpretation |
|---|---|---|
| Does a threshold return change under a bounded intensity perturbation? | [First-return replay](replay.md), integer sensitivity and next-ping jumps or losses at equal retention | Temporal consistency depends on motion, range order and threshold. Stable multipath can still be wrong. |
| Does processing affect trajectory error? | [Tracked sequences](navigation.md) and [stride and transfer controls](transfer.md) | Compare the same timestamps and report each track. Overlapping offsets share data. Report adverse results too. |
| Did an audit change the raw record? | [Segmentation policy](repair.md) and per-segment CSV exports | Check original identifiers, timestamps, flags and segment boundaries. Gaps remain unobserved. |
| Are surface calculations reproducible? | [Browser parity](browser.md) and [survey checks](validation.md) | Shared kernels test implementation agreement. Independent control data with known vertical datum are needed for absolute accuracy. |

## Reproduce the checks

Run from the repository root with a clean Python 3.12 environment and Node.js. Record the commit before starting. The first block uses synthetic data after installation.

```sh
git rev-parse HEAD
git status --short
python -m pip install ".[dev,audit]" playwright cffconvert==2.0.0
python -m playwright install chromium
python -m pip freeze > ../sonar-environment.txt
python -m pytest -q
ruff check .
cffconvert --validate
python tools/browser_engine.py
git diff --exit-code -- demo/kernels.json
node tools/check_reader.cjs
node tools/check_layers.cjs
python tools/studio_smoke.py
```

Obtain the following files under the provider's terms and use the local aliases below in a sibling directory named `sonar-data`. Preserve the original file names and provider citations in your study. Verify the bytes against [SHA-256 checksums](research-inputs.sha256). Do not redistribute restricted survey data.

| Provider and location | Local names |
|---|---|
| [UUV sonar dataset](https://github.com/hwgao1101/Sonar_Based_UUV_DataSet) | `line.bag`, `circle.bag`, `L-shape.bag` |
| [Kluster, CIDCO and NOC source links](validation.md) | `FA2806.all`, `cidco.kmall`, `M0860005.all` |
| [SOVIS test recording and terms](transfer.md#independent-transfer-checks) | `sovis.parquet` |

```sh
(cd ../sonar-data && sha256sum -c ../sonar-integrity/docs/research-inputs.sha256)
python tools/replay.py ../sonar-data ../fresh-replay
git diff --no-index --ignore-cr-at-eol docs/results.csv ../fresh-replay/results.csv
python tools/studio_smoke.py ../sonar-data/FA2806.all ../sonar-data/cidco.kmall ../sonar-data/M0860005.all ../sonar-data/sovis.parquet
python tools/browser_parity.py --cell 2 ../sonar-data/FA2806.all ../sonar-data/cidco.kmall
python tools/browser_parity.py --adaptive --cell 5 ../sonar-data/FA2806.all
python tools/imaging_parity.py ../sonar-data/sovis.parquet
```

The checksum command assumes a checkout named `sonar-integrity` and GNU coreutils. On Windows use `Get-FileHash -Algorithm SHA256` to compare the listed files. Browser parity tests require access to runtime packages as described in [the browser guide](browser.md).

### Reference run

Tested [source c914f4f](https://github.com/bayrammgok/sonar-integrity/tree/c914f4fdff85599109eacadf463f4650ef5bac50) on Windows with Python 3.12.10 and Chrome. Its `demo/` tree matches [workspace 406eb02](https://github.com/bayrammgok/sonar-integrity/tree/406eb02f82082f3ca1edf8cd45f8f7539c74918c). The three bags yielded 1,493 pings. The regenerated [60-row table](results.csv) matched the Windows reference byte for byte. Normalize line endings on other platforms. These rows represent multiple settings on **three** recordings.

| Input | End-to-end check | Result |
|---|---|---|
| NOAA, 78,133 detections | Mean at 2 m and local fit at 5 m | Maximum absolute browser–Python differences of 0 m and 5.12 × 10⁻¹⁰ m or less, respectively |
| CIDCO, 352,621 detections | Mean at 2 m | Maximum absolute difference 0 m |
| AURORA, 915,268 detections | Installed Studio at 4 m | Grid and export smoke check only |
| SOVIS, 496 pings | Browser audit and segment export | Four segments. Concatenated exports checked against Python |

The grid comparison checks shape, occupancy, origin, missing cells and depth with an absolute tolerance of 10⁻⁶ m. A separate synthetic test interpolates between 179.999° E and 179.999° W on the equator. The midpoint should lie about 111.31949 m east of the first fix, with the sign reversed in the opposite direction. This tests coordinate handling in software. No field data were acquired for the test.

## Methods checklist

Record the source file hash, acquisition and receipt clocks, instrument and firmware, range-bin order, units, threshold, retention policy, handling of ties, missing values and excluded observations. For surfaces include the horizontal frame, vertical datum, sound-speed and tide treatment, cell size, grid origin and model. Report residual and model-spread layers as diagnostics. Neither supplies a calibrated confidence interval.

Keep development and evaluation surveys separate. State which timestamps, survey lines or cells overlap. Include the reference measurement process, missing coverage and per-site errors. Archive the environment, commands and derived tables with the study, subject to provider terms. Cite the original datasets, software dependencies central to the analysis and [third-party components](../NOTICE.md) separately.
