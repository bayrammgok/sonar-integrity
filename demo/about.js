"use strict";
// What a saved report says about the tool that made it. tests/test_noaa_exam.py
// compares every value with the package and with the published counts.
const ABOUT = {
  version: "1.2.0",
  rule: "1e211d287359eeb5", // start of the SHA-256 of checks.py
  settings: [
    ["Single sounding", "more than 8 times the usual scatter of the 4 nearest pings and beams on each side, and at least 0.8% of the depth"],
    ["Whole ping", "10% of the ping or more is off by more than 10% of the depth"],
    ["Unstable depth", "half of the ping or more lies where a third of the nearby pings disagree by more than 10%"],
    ["Pause", "longer than 1 s and 3 times the usual interval"],
  ],
  // Lines that were not used to set the rule: errors marked, all errors.
  lines: 105,
  large: [7825, 9457], // off by 5% of the depth or more
  medium: [4460, 10657], // off by 2 to 5%
};
