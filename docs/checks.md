# Recording check

Raw sonar files contain depths that are not there. The sonar can lose the bottom, lock on to something in the water, or pause. The recording check lists the places to look at before you trust the map. It never edits the recording.

It runs in the [browser explorer](https://bayrammgok.github.io/sonar-integrity/), in Studio, and from the command line:

```sh
sonar-check survey-folder --csv result.csv
```

## What it marks

| Mark | Rule |
|---|---|
| Sudden depth change | At least 10% of a ping differs from the running median of nearby pings by more than 10% of the depth. On rough ground the limit widens to at most 20%. |
| Unstable depth | In at least half of the ping, a third or more of the nearby pings differ from their own median by more than 10%. |
| Pause | No ping for more than one second and more than three times the usual interval. |

Nearby means ten pings before and ten after, compared in 16 blocks across the track. Dual receivers and separate fans are compared with themselves. CSV files have no clock, so pauses are not checked, and the order of rows inside a ping stands in for the beam number.

*Hide marked soundings* averages each cell again without the marked soundings. The original grid stays in the export as `mean` or `depth_m`. The second grid is `unmarked` or `unmarked_m`, and `marked` counts the marked soundings in each cell.

## What it misses

- Errors below about 10% of the depth.
- Errors that stay the same along the line, such as a wrong sound speed or draft.
- Bad stretches longer than about ten pings, because the wrong depth becomes the usual one.

A wreck, a cliff or steep ground can be marked although the depth is right. Hiding also removes good soundings in unstable stretches. Marks are places to look at, not proven errors. Do not use the result for navigation or charting.

## Tests

`tools/cue_study.py` inserts false depths into two clean lines. In each of five runs, 5% of the pings get a wrong depth over 30–100% of their beams.

| Inserted error | NOAA FA2806, found | CIDCO Rimouski, found |
|---|---:|---:|
| 5% of depth | 0 / 50 | 0 / 170 |
| 12% | 50 / 50 | 170 / 170 |
| 20% | 50 / 50 | 170 / 170 |
| 40% | 50 / 50 | 170 / 170 |

Without inserted errors, 0 of 214 NOAA pings and 1 of 690 CIDCO pings are marked. These errors are synthetic and simpler than real ones.

Three raw lines from the 2025 RV Skagerak cruise off East Greenland:

| Line | Marked pings | Pauses | Longest pause |
|---|---:|---:|---:|
| 0000 | 196 / 364 | 6 | 3.8 s |
| 0001 | 74 / 599 | 0 | |
| 0002 | 222 / 2,324 | 7 | 6.8 s |

There is no independent depth for these lines, so the table does not measure accuracy. The limits were chosen while looking at these five recordings. Test them on your own data. The data providers state that the files are unprocessed and may contain incorrect depths, so marks are expected and say nothing against the survey.

Data: Inall, M., Muchowski, J., Stedt, F., Atherden, F., Murphy, A., Hogan, K., & O'Cofaigh, C. (2026). Raw bathymetry data collected from a hull-mounted Kongsberg EM2040 multibeam echosounder during RV Skagerak SK2514 cruise, 2025. NERC EDS UK Polar Data Centre. [doi:10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4](https://doi.org/10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4). [Open Government Licence v3.0](http://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The explorer shows line 0000 gridded at 3 m.

`node tools/check_cues.cjs [files]` confirms that the browser and Python give the same marks.
