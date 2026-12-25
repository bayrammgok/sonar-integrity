"use strict";
// Decisions as a file, to go on later, on another computer, or by someone else.
// The file holds no depths. It fits only the recording with the same SHA-256.
const KIND = "Sonar Integrity decisions";
function writeDecisions({ sha256, name, soundings, ranges, status, all, tool, rule, when }) {
  return JSON.stringify({ kind: KIND, format: 1, tool, rule, recording: name, sha256, soundings, places: all, saved: new Date(when).toISOString(), ranges, status }) + "\n";
}
// The file can come from anyone, so every value is checked before it is used.
function readDecisions(text) {
  let d;
  try {
    d = JSON.parse(text);
  } catch {
    throw Error("This is not a complete file with decisions.");
  }
  if (d?.kind !== KIND) throw Error("This file holds no Sonar Integrity decisions.");
  if (d.format !== 1) throw Error("These decisions come from a newer version of Sonar Integrity.");
  const whole = (v) => Number.isSafeInteger(v) && v >= 0, bad = () => Error("The decisions in this file are damaged.");
  if (!/^[0-9a-f]{64}$/.test(d.sha256) || !whole(d.soundings) || !whole(d.places) || typeof d.recording !== "string" ||
    typeof d.rule !== "string" || !Array.isArray(d.ranges) || !Array.isArray(d.status)) throw bad();
  let end = -1;
  for (const r of d.ranges) {
    if (!Array.isArray(r) || r.length !== 3 || !whole(r[0]) || !whole(r[1]) || r[0] <= end || r[1] < r[0] || r[1] >= d.soundings || (r[2] !== 0 && r[2] !== 1)) throw bad();
    end = r[1];
  }
  const seen = new Set();
  for (const s of d.status) {
    if (!Array.isArray(s) || s.length !== 2 || !/^[a-z]+\d+$/.test(s[0]) || !["good", "bad", "seen"].includes(s[1]) || seen.has(s[0])) throw bad();
    seen.add(s[0]);
  }
  if (seen.size > d.places) throw bad();
  return { sha256: d.sha256, name: d.recording.slice(0, 200), soundings: d.soundings, rule: d.rule, ranges: d.ranges, status: d.status };
}
if (typeof module === "object") module.exports = { writeDecisions, readDecisions };
