// A file with decisions comes back unchanged, and a damaged one is refused.
const assert = require("node:assert/strict");
const { writeDecisions, readDecisions } = require("../demo/decisions.js");
const given = {
  sha256: "ab".repeat(32), name: "line.all", soundings: 100, all: 4, tool: "1.2.0", rule: "x", when: 0,
  ranges: [[0, 3, 1], [5, 5, 0], [98, 99, 1]], status: [["depth12", "bad"], ["pause3", "seen"]],
};
const text = writeDecisions(given), back = readDecisions(text);
for (const k of ["sha256", "name", "soundings", "rule", "ranges", "status"]) assert.deepEqual(back[k], given[k]);
const wrong = (change) => {
  const d = JSON.parse(text);
  change(d);
  return JSON.stringify(d);
};
const damaged = [
  "", "{", "null", "[]", text.slice(0, -9),
  ...[
    (d) => (d.kind = "other"), (d) => (d.format = 2), (d) => (d.sha256 = "../x"), (d) => (d.soundings = -1),
    (d) => (d.recording = 5), (d) => (d.ranges = {}), (d) => (d.ranges[0] = [0, 100, 1]), (d) => (d.ranges[0] = [3, 0, 1]),
    (d) => (d.ranges[1] = [2, 6, 0]), (d) => (d.ranges[0][2] = 7), (d) => (d.ranges[0][0] = 0.5), (d) => (d.ranges[0] = null),
    (d) => (d.status[0][1] = "<b>"), (d) => (d.status[0][0] = "__proto__"), (d) => d.status.push(["depth12", "good"]),
    (d) => (d.places = 1), (d) => delete d.rule,
  ].map(wrong),
];
for (const t of damaged) assert.throws(() => readDecisions(t), Error, t);
console.log(`Decisions kept, ${damaged.length} damaged files refused.`);
