// Correct marks at random and compare the grid with one averaged from scratch.
// Usage: node tools/check_edits.cjs [line.all ...]
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { corrections } = require("../demo/edit.js");
const demo = (name) => fs.readFileSync(path.join(__dirname, "../demo", name), "utf8");
const worker = {
  self: {}, TextDecoder, geodesic: require("../demo/geographiclib-geodesic.min.js"),
  importScripts(name) {
    const file = name.split("?")[0];
    if (["checks.js", "cleaning.js", "overlap.js", "older.js", "gsf.js", "s7k.js", "export.js"].includes(file)) vm.runInContext(demo(file), worker);
  },
};
vm.createContext(worker);
vm.runInContext(demo("reader.js"), worker);
let seed = 7;
const random = (n) => (seed = (seed * 48271) % 2147483647) % n;
const rows = [];
for (let p = 0; p < 60; p++)
  for (let b = 0; b < 40; b++)
    rows.push([b, p, 50 + b / 20 + (random(50) ? 0 : 9), p].join(","));
const table = Buffer.from("x_m,y_m,depth_m,ping\n" + rows.join("\n"));
const files = [["line.csv", table], ...process.argv.slice(2).map((f) => [f, fs.readFileSync(f)])];
for (const [name, raw] of files) {
  const parse = (cell) =>
    worker.parse(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length),
      path.extname(name).slice(1), cell, false);
  const data = parse(null), s = data.soundings, before = JSON.stringify([data.marked, data.unmarked_m]);
  const start = performance.now(), edits = corrections(data, s);
  const prepared = performance.now() - start;
  const agree = (d) => {
    const count = new Map(), sum = new Map();
    d.soundings.cell.forEach((k, i) => {
      if (d.soundings.hidden[i]) return;
      count.set(k, (count.get(k) ?? 0) + 1);
      sum.set(k, (sum.get(k) ?? 0) + d.soundings.pts[3 * i + 2]);
    });
    d.unmarked_m.forEach((z, k) =>
      count.has(k) ? assert.ok(Math.abs(z - sum.get(k) / count.get(k)) < 1e-6) : assert.equal(z, null));
    assert.equal(d.marked.reduce((a, b) => a + b, 0), d.soundings.hidden.reduce((a, b) => a + b, 0));
  };
  let slowest = 0;
  for (let n = 0; n < 60; n++) {
    const t = performance.now(), k = s.cell[random(s.cell.length)], reach = [0, 1, 4, 12][random(4)];
    const seen = edits.describe(k, reach), value = random(2), changed = edits.set(k, reach, value);
    assert.equal(changed, value ? seen.soundings - seen.marked : seen.marked);
    slowest = Math.max(slowest, performance.now() - t);
  }
  agree(data);
  // Every sounding is in one file, and the list of changes is complete.
  const lines = (...a) => worker.table(s, ...a).join("").trim().split("\n").filter(Boolean).length;
  if (name === "line.csv") {
    assert.equal(lines(false) + lines(true) - 1, data.points);
    assert.equal(lines(true, edits.first) - 1, edits.changed());
  }
  // Corrections survive another cell size.
  const other = parse(data.cell_m * 2);
  corrections(other, other.soundings, edits.changes());
  assert.deepEqual([...other.soundings.hidden], [...s.hidden]);
  agree(other);
  const made = edits.changed();
  while (edits.steps()) edits.undo();
  assert.equal(edits.changed(), 0);
  const [marked, mean] = JSON.parse(before);
  assert.deepEqual([...data.marked], marked);
  mean.forEach((z, k) => assert.ok(z === data.unmarked_m[k] || Math.abs(z - data.unmarked_m[k]) < 1e-6));
  console.log(path.basename(name), data.points, "soundings,", made, "changed and undone.",
    "Ready in", Math.round(prepared), "ms, slowest edit", Math.round(slowest), "ms");
}
