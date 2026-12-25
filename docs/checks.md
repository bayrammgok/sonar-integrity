# Recording check

Raw sonar files contain depths that are not there. The sonar can lose the bottom, lock on to something in the water, or pause. The recording check lists the places to look at before you trust the map. It never edits the recording.

It runs in the [browser page](https://bayrammgok.github.io/sonar-integrity/), in Studio, and from the command line:

```sh
sonar-check survey-folder --csv result.csv
```

## What it marks

| Mark | Rule |
|---|---|
| Stray sounding | One depth stands out from the median of the four nearest pings and beams on each side. The limit is eight times the usual scatter there, and at least 0.8% of the depth. |
| Sudden depth change | At least 10% of a ping differs from the running median of nearby pings by more than 10% of the depth. On rough ground the limit widens to at most 20%. Only blocks whose median also moved by more than 10% are marked. |
| Unstable depth | In at least half of the ping, a third or more of the nearby pings differ from their own median by more than 10%. |
| Pause | No ping for more than one second and more than three times the usual interval. Sonars that send two pings together and then wait are judged by that wait. |

Stray soundings are marked one by one. A ping is listed as a place to look at when at least 10% of it is marked. Lines without regular beams skip the stray rule, and there every sounding outside the block limit is marked. Where nearby pings disagree in only a few blocks, soundings within 2% of the usual depth keep their place. For whole pings, nearby means ten pings before and ten after, compared in 16 blocks across the track. Dual receivers and separate fans are compared with themselves. CSV files have no clock, so pauses are not checked, and the order of rows inside a ping stands in for the beam number.

*Hide marked soundings* averages each cell again without the marked soundings. The original grid stays in the export as `mean` or `depth_m`. The second grid is `unmarked` or `unmarked_m`, and `marked` counts the marked soundings in each cell.

## Check while the survey runs

```sh
sonar-check recording-folder --watch
```

The command stays open and checks each new recording ten seconds after it stopped growing. A line starts with `ok`, `note` for a few marks, or `LOOK` when at least 5% of the pings are marked or the file cannot be read. Then come the marked pings, the pauses and the start and end time of the longest stretch. On 34 NOAA lines this gave 2 `LOOK` and 10 `note`. The 5% limit was chosen on those lines and has not been tested on others or on a ship. The times come from the clock in the recording. The folder is only read. A recording that is still being written is not checked, so the message comes after the sonar software closes the file. Stop with Ctrl+C.

## Take the result to other software

*Save clean soundings* and *Save marked soundings* in the browser, the Studio ZIP, or the command line write two files per line:

```sh
sonar-check survey-folder --clean cleaned
```

- `clean.xyz`: longitude, latitude and depth of every sounding without a mark, separated by spaces and without a header.
- `marked.csv`: the soundings that were left out, with ping number and time of day.

Every sounding is in exactly one of the two. Positions are WGS 84 and depths are metres, positive down, without tide or datum correction. Files from metric CSV keep their own coordinates. Existing files are not overwritten and the recording is not changed. Clean means only that nothing was marked, so check the result before use.

On three NOAA lines the exported positions were compared with the edited files NOAA publishes. The median distance was 0.2 to 1.3 m, at depths of about 590 to 5,390 m. QGIS 3.44 opens both files as delimited text, and the [QGIS plugin](qgis.md) draws them directly.

## What it misses

- Most errors below about 2% of the depth, and many between 2% and 5%. Rough and shallow ground hides more of them.
- Errors that stay the same along the line, such as a wrong sound speed or draft. A [second pass](#compare-passes-over-the-same-seabed) can show some of them.
- The middle of bad stretches longer than about ten pings, because the wrong depth becomes the usual one.

A wreck, a cliff or steep ground can be marked although the depth is right. Hiding also removes good soundings in unstable stretches. Marks are places to look at, not proven errors. Do not use the result for navigation or charting.

## Tests

### Against edited surveys

NOAA Ocean Exploration publishes raw lines and the edited version of the same lines, in which every sounding is either accepted or rejected. The settings of the stray rule were fixed after looking at four lines from cruises EX1601 and EX1811. It was then run once on one line each from EX1606, EX1703 and EX1806. Rejected soundings that the sonar itself had already marked invalid are left out.

| Rejected soundings, by distance from the accepted ones around them | Version 1.1.0 | With the stray rule |
|---|---:|---:|
| 5% of depth or more | 60 / 237 | 237 / 237 |
| 2% or more | 60 / 522 | 452 / 522 |
| All | 61 / 5,974 | 698 / 5,974 |

Of 395,816 accepted soundings, 66 were marked. The split by size was made after the run. These three lines come from one ship, and some rejections may come from automatic filters instead of a person. The edited version is a careful opinion, not a true depth.

A second run used 18 more lines, chosen by a rule written down before the download, with no change to the settings: nine cruises of E/V Nautilus, four lines from Fugro Brasilis and five further Okeanos Explorer cruises. Three lines could not be compared. In two the edited file has a different number of beams per ping, and in one, from a newer EM304, the beams are in a different order. The other 15 lines gave:

| Rejected soundings, by distance from the accepted ones around them | Version 1.1.0 | With the stray rule |
|---|---:|---:|
| 5% of depth or more | 1,978 / 2,798 | 2,674 / 2,798 |
| 2% or more | 2,036 / 4,982 | 4,164 / 4,982 |
| All | 2,655 / 172,454 | 6,577 / 172,454 |
| Accepted soundings that were marked | 5,085 / 4,702,450 | 7,446 / 4,702,450 |

One Nautilus line (NA082) holds almost half of the errors of 2% or more. Without it, 74% of the errors of 2% or more are found, against 11% in version 1.1.0. About half of all marks fall on soundings that the editors kept, so read a mark as a question. Most of the 172,454 rejections are below 2% of the depth and carry the code of an automatic filter, and nearly all of those come from Fugro Brasilis.

The block rule from version 1.1.0 caused about two thirds of the marks on kept soundings. It was then narrowed, using the 22 lines above, and tested once on nine more unseen lines from the same cruises. The limits for accepting the change were written down first: at most one percentage point fewer of the 5% errors, and fewer marks on kept soundings. One line had a different number of beams. The other eight gave:

| | Before narrowing | After |
|---|---:|---:|
| Rejected, 5% of depth or more | 154 / 168 | 153 / 168 |
| Rejected, 2% or more | 542 / 1,169 | 541 / 1,169 |
| Accepted soundings that were marked | 4,556 / 1,433,597 | 1,021 / 1,433,597 |

Almost all of that gain comes from one line (NA083). About half of the marks still fall on soundings that the editors kept. The table for the 15 lines shows the state before narrowing.

#### Learning from the editors

We also trained small decision trees on 110 to 115 edited lines and tested them on lines from cruises that were left out of the training. The conditions were fixed before each download: at least 5 points more of the rejections of 2% or more, no more accepted soundings marked, at most 1 point lost at 5% or more, and more lines better than worse.

| Test | Rejected, 2% or more | Rejected, 5% or more | Accepted but marked |
|---|---:|---:|---:|
| First, 32 lines | 73.6% to 88.7% | 86.8% to 98.4% | 7,847 to 8,580 |
| Second, 32 lines, stricter | 55.5% to 57.5% | 77.9% to 78.0% | 1,904 to 1,607 |

Each test missed one condition, so the package keeps the fixed rule. In each cell the fixed rule comes first and the trained one second. In the second test the fixed rule alone found 55.5%, less than on the lines above. Expect large differences between surveys.

#### Run it yourself

In a source checkout, after `pip install .`:

```sh
python tools/noaa_exam.py noaa-data
```

This downloads one short line (5 MB) from the NOAA archive and prints how many rejected soundings were marked. Add `unseen` for the eight lines above (200 MB) `random` for the 33 lines drawn at random, or `all` for all 127 lines (2.6 GB). Every file is checked by its SHA-256, and the last column says whether the counts equal the ones in [`tools/noaa_exam.csv`](../tools/noaa_exam.csv). With the current rules:

| Lines | Rejected, 5% or more | Rejected, 2% or more | All rejected | Accepted but marked |
|---|---:|---:|---:|---:|
| 4, used to set the stray rule | 1,502 / 1,601 | 4,393 / 6,370 | 4,873 / 17,573 | 329 / 822,638 |
| 3, first run | 237 / 237 | 452 / 522 | 699 / 5,974 | 66 / 395,816 |
| 15, second run | 2,646 / 2,798 | 4,136 / 4,982 | 6,531 / 172,454 | 5,193 / 4,702,450 |
| 8, unseen | 153 / 168 | 541 / 1,169 | 983 / 7,891 | 1,021 / 1,433,597 |
| 32, held 1 | 4,913 / 5,661 | 6,937 / 9,422 | 8,853 / 137,527 | 7,847 / 2,367,440 |
| 32, held 2 | 2,079 / 2,669 | 3,213 / 5,792 | 4,996 / 162,176 | 1,904 / 2,587,762 |
| 33, random | 680 / 959 | 1,594 / 3,731 | 4,046 / 61,980 | 3,724 / 2,717,589 |

The last four rows, 105 lines, were not used to make the current rules. Together 83% of the rejections of 5% or more, 42% of those of 2 to 5% and 2% of the smaller ones were marked. Of 100 marks, 57 fall on rejected soundings. Seven lines that could not be compared are not in the list.

### Compared with other methods

The same 105 lines were given to simpler rules and to a surface from [CUBE](https://doi.org/10.1029/2002GC000486), computed with the bundled BathyCube. The settings of every method were chosen on the 22 lines above, under the same limit on marked good soundings.

| Method | Rejected, 5% or more | Rejected, 2% or more | Accepted but marked |
|---|---:|---:|---:|
| Full rule of 1.2.0 | 82.7% | 61.1% | 0.159% |
| Stray rule only | 80.6% | 59.9% | 0.061% |
| Scatter, two passes | 82.1% | 62.5% | 0.116% |
| Fixed share of depth, two passes | 91.2% | 67.3% | 0.402% |
| Distance from the CUBE surface | 84.0% | 71.1% | 0.475% |
| Stray rule or CUBE | 90.4% | 73.9% | 0.400% |
| Rule of 1.1.0 | 42.1% | 20.1% | 0.252% |

The full rule is not the best of these. A plainer rule with two medians does as well. The CUBE surface finds more, but marks good soundings on steep ground, and three lines hold 74% of its false marks. The last combination was tried after the other results were known. This is one way to use CUBE, not a test of CUBE as a mapping method.

The counts of every line are in [`tools/noaa_methods.json`](../tools/noaa_methods.json). Print all tables with their 95% intervals from them, without a download:

```sh
python tools/noaa_report.py
```

To run the methods yourself, use `python tools/noaa_methods.py noaa-data` (2.6 GB download) and add `tune` to repeat the choice of settings. [The script](../tools/noaa_methods.py) says how to add another method.

### With inserted errors

`tools/cue_study.py` inserts false depths into two clean lines. In each of five runs, 5% of the pings get a wrong depth over 30–100% of their beams.

| Inserted error | NOAA FA2806, found | CIDCO Rimouski, found |
|---|---:|---:|
| 5% of depth | 50 / 50 | 169 / 170 |
| 12% | 50 / 50 | 170 / 170 |
| 20% | 50 / 50 | 170 / 170 |
| 40% | 50 / 50 | 170 / 170 |

Without inserted errors, 0 of 214 NOAA pings and 1 of 690 CIDCO pings are marked. These errors are synthetic and simpler than real ones.

Three raw lines from the 2025 RV Skagerak cruise off East Greenland:

| Line | Marked pings | Pauses | Longest pause |
|---|---:|---:|---:|
| 0000 | 208 / 364 | 6 | 3.8 s |
| 0001 | 146 / 599 | 0 | |
| 0002 | 406 / 2,324 | 7 | 6.8 s |

There is no independent depth for these lines, so the table does not measure accuracy. The limits were chosen while looking at these five recordings. Test them on your own data. The data providers state that the files are unprocessed and may contain incorrect depths, so marks are expected and say nothing against the survey.

Data: Inall, M., Muchowski, J., Stedt, F., Atherden, F., Murphy, A., Hogan, K., & O'Cofaigh, C. (2026). Raw bathymetry data collected from a hull-mounted Kongsberg EM2040 multibeam echosounder during RV Skagerak SK2514 cruise, 2025. NERC EDS UK Polar Data Centre. [doi:10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4](https://doi.org/10.5285/543cbcd8-4e2c-4927-a91e-52d42e75cfb4). [Open Government Licence v3.0](http://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). The explorer shows line 0000 gridded at 3 m.

`node tools/check_cues.cjs [files]` confirms that the browser and Python give the same marks.

## Check a cleaned file

Cleaning can also remove real seabed, such as the top of a wreck or a ridge. This compares one recording with the soundings that were kept:

```sh
sonar-check line.all --cleaned line.xyz
```

The cleaned file is GSF, or text with longitude, latitude and depth in each row, or x, y and depth for a CSV line. It must hold single soundings of the same line, not a grid. A constant depth shift, such as a tide correction, is allowed. A file that does not fit the recording is refused. That includes edited files whose positions were calculated again with another sound speed or offset: 13 of 50 edited NOAA lines were refused against their raw recordings.

Wrong soundings usually scatter. A removed group is listed when

- at least 25 soundings over at least 3 pings and 3 beams are connected, and neighbours differ by less than 1% of the depth,
- its median lies 2% of the depth or more above or below the kept soundings around it,
- soundings were kept on both sides of it.

A listed group can be real seabed or an error. An empty list does not show that nothing real was lost.

**On edited NOAA lines.** The limits were chosen on 22 of the first [30 lines](../tools/noaa_exam.csv). There the rule lists 5 groups on 3 lines, and 2 groups on 1 of the other 8 lines. Three of the seven lie in pings where the whole signal was lost. The other four lie on steep ground or near the top of a ridge. There is no independent depth, so this says nothing about whether the editors were right.

**With planted objects.** Objects were added to 30 lines and then removed again, 240 times per row. Sizes are in pings and beams, heights in parts of the depth.

| Removed object, 10 × 10 | Listed |
|---|---:|
| Flat top, 3% high | 235 / 240 |
| Rounded, 3% high | 4 / 240 |
| Rounded, 5% high | 194 / 240 |
| Rounded, 10% high | 235 / 240 |

Rounded objects of 6 × 6 are mostly missed. Random scatter in place of the objects was listed 19 times in 2,160. Planted objects are simpler than real ones.

The same rule runs on the automatic marks. The browser says so when the marks would hide a group with a shape. This happened 5 times on the 30 lines.

## Shallow water

The rules were set on lines that are mostly deeper than 200 m. They were then tried, unchanged, on shallow lines against the published map of the same place. The pass conditions were written down first. Lines count when the map covers at least 30% of them and their usual depth is below 150 m.

| Survey | Lines | Depth | Large errors marked | Agrees with the map but marked | The same on slopes above 10° |
|---|---:|---:|---:|---:|---:|
| Baltic Sea, EM2040, 2026 | 4 | 21 to 25 m | 5 of 5 | 0.03% | 0.7% |
| Flower Garden Banks, EM1002, 2004 | 12 | 30 to 99 m | 14 of 16 | 0.21% | 3.2% |

A large error is off by 5% of the depth or more, beyond the relief of the map around it. There were too few of them to say how many the check finds in shallow water. False marks stayed below the limit of 0.5%, except on slopes. The limit there was 1%, and **the coral banks failed it**: at the edge of a reef the check can mark real seabed. On the worst line, 11% of the good soundings on slopes were marked. Look at the marks on reefs, rocks and wrecks before you hide them.

Another 19 lines from the same coral banks gave the same picture: 60 of 68 large errors marked, 0.23% false marks overall and 6.2% on slopes. On the worst of them, a third of the good soundings on slopes were marked. A change to the rule brought the 6.2% down to 0.7%, but on deeper lines edited by surveyors it missed more real errors than the limit set beforehand, so it was not added. A second version was tried on 7 more coral bank lines and 33 more edited lines. It halved the false marks on slopes, from 2.0% to 1.0%, but found 41.2% instead of 42.7% of the errors of 2% or more. That is just over the allowed loss of 1.5 points, so it was not added either.

Data: Hennke, A., & Krüger, M. (2026), raw soundings of cruise AL652/2, https://doi.org/10.1594/PANGAEA.995721, and the processed map, https://doi.org/10.1594/PANGAEA.995658, both CC BY 4.0. NOAA survey H11324, https://www.ngdc.noaa.gov/nos/H10001-H12000/H11324.html.

## Compare passes over the same seabed

A line whose depths are all wrong by the same amount looks normal on its own. A second pass over the same place shows the difference:

```sh
sonar-check survey_folder --overlap --csv passes.csv
```

The command finds the lines that share seabed. It leaves out marked soundings and divides the common area into cells of 2.5% of the depth. Cells with at least 3 soundings from each pass count, and 250 such cells are needed. When a line has too few soundings for that, the cells grow to 5% and then 10% of the depth. It prints **LOOK** when the median difference is above 0.5% of the depth and above 1 m.

Two files whose pings have the same times, such as a raw line and its edited copy, count as one recording and are not compared. CSV lines are compared as if they share one local coordinate system.

It cannot tell which pass is wrong. No tide correction is applied, so check the tide first, above all in shallow water. A roll error can cancel out when the passes overlap on both sides of the ship.

**On NOAA lines.** 11 pairs of lines at 229 to 2,601 m share enough seabed. Their median differences are 0.24% or less, so none is listed. The limit was chosen after seeing these pairs.

**In shallower water.** The limit was then fixed and tried on two other surveys: 3 pairs from the Baltic Sea at 20 to 24 m and 26 pairs from the Flower Garden Banks, Gulf of Mexico, at 23 to 174 m. None of the 29 is listed. The Baltic passes agree within 0.08 m. The Gulf passes differ by up to 0.69 m, without any tide correction. A planted shift of 1.5 m, or 0.75% of the depth where that is more, was listed in 56 of 58 trials. A shift of 0.5 m was listed in 2 of 58, so do not expect this check to find errors below 1 m. The larger cells were added during this test, because the older Gulf sonar left too few soundings in the small ones.

**With a planted error.** One pass of every pair was changed in both directions, 22 trials per row.

| Change of one pass | Listed |
|---|---:|
| None | 0 |
| All depths 0.3% off | 1 |
| All depths 0.5% off | 11 |
| All depths 0.75% off | 22 |
| All depths 1% off | 22 |
| Roll 0.25° off | 9 |
| Roll 0.5° off | 18 |
| Roll 1° off | 20 |
