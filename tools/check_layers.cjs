// Pure geometry regressions. No GPU or DOM required.
const fs = require("node:fs");
const path = require("node:path");
const assert = require("node:assert/strict");
const vm = require("node:vm");
const context = {};
vm.runInNewContext(
  fs.readFileSync(path.join(__dirname, "../demo/layers.js"), "utf8"),
  context,
);

// Two triangles separated by a missing strip. No contour may bridge the gap.
const vertices = [0, 1, 0, 1, -1, 0, 0, -1, 1, 4, 1, 0, 5, -1, 0, 4, -1, 1];
const lines = Array.from(context.contours(vertices, [0, 1, 2, 3, 4, 5], 10, 5));
assert.deepEqual(lines, [0.5, 0, 0, 0, 0, 0.5, 4.5, 0, 0, 4, 0, 0.5]);
assert.equal(context.contours(vertices, [], 10, 5).length, 0);
assert.throws(() => context.contours(vertices, [0, 1, 2], 10, 0.0001));
console.log("Contour interpolation, missing strip and interval guard passed.");
const depth = Array(24).fill(0);
depth[23] = 12;
assert.deepEqual(
  Array.from(context.measureCells(0, 23, 5, 1, depth)),
  [5, 12, 13],
);
assert.deepEqual(
  Array.from(context.measureCells(23, 0, 5, 1, depth)),
  [5, -12, 13],
);
console.log("Unscaled 3D distance and signed depth reversal passed.");
