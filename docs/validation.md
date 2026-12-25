# Evidence for 1.1.0

The recording check was compared with 30 lines edited by NOAA, tested with inserted errors and tried on three raw lines from Greenland. See [results and limits](checks.md). Browser and Python grids agreed on the NOAA, CIDCO and Greenland lines in Chrome on Windows.

# Evidence for 1.0.0

The browser smoke test exercised selection, local processing and ZIP extraction checks on Windows with Python 3.12 and Chrome. Counts are retained detections, not independent estimates of accuracy.

| Recording | Settings | Observed |
|---|---|---|
| [NOAA Kluster FA2806](https://github.com/noaa-ocs-hydrography/kluster/blob/master/tests/resources/0009_20170523_181119_FA2806.all) | 2 m mean | 78,133 detections |
| [CIDCO Rimouski](https://github.com/CIDCO-dev/MBES-lib/blob/55f22a4e4de1bca9274cac0f2f439794f752e8f2/test/data/kmall/0002_20230524_175652.kmall) | 2 m mean | 352,621 detections |
| [NOC AURORA](https://github.com/noc-mars/aurora_dataset_sample/blob/8dece68a053af51b5af912b668219707892e4a97/JC125/M86/multibeam_echosounder/raw/M0860005.all) | 4 m mean | 915,268 detections. At 2 m the grid exceeds the limit. |
| SOVIS Parquet | Default audit and segmentation | 496 pings, 126,976 beam observations |

No raw recordings are distributed. Run `python tools/studio_smoke.py` after installing the package, Playwright and Chromium. Supply paths in the table order as optional arguments; keep the M0860005.all name for the automatic 4 m setting.

## Research benchmark, separate from browser tests

The development implementation was evaluated on [USGS Missouri surveys](https://doi.org/10.5066/P9YJJQB4) from April 27, 2021. Raw QA is a filename convention: these separate passes were lightly filtered and share an instrument with the main survey. Common bias can cancel. No absolute accuracy or consistent superiority was established.

| Site | Shared QA points | Plane RMSE | BathyCube regrid | Balanced |
|---|---:|---:|---:|---:|
| Monroe Lake B | 853,918 (68.2%) | 29.18 mm | 29.31 mm | 29.21 mm |
| Monroe City Lake | 1,598,835 (79.9%) | 38.24 mm | 32.09 mm | 33.05 mm |

A 0.5 m processed source grid was resampled at 1 m using complete 48 × 48 windows. All models used the same comparison points. The source itself incorporated CUBE processing. The downloaded QA counts differed from the paper. Queue trimming sometimes emitted invalid division warnings in BathyCube. Scored outputs were finite, but numerical neutrality of those warnings is unproven. Do not use this release for operational navigation or hydrographic certification.
