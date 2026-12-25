// The review page: every marked sounding is in exactly one place, marks never
// change here, and the surface uses only soundings without a mark.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const zlib = require("node:zlib");
const demo = path.join(__dirname, "../demo");
const page = {
  self: {}, onmessage: null, importScripts() {},
  geodesic: require("../demo/geographiclib-geodesic.min.js"),
};
vm.createContext(page);
const run = (name) =>
  vm.runInContext(fs.readFileSync(path.join(demo, name), "utf8"), page);
["checks.js", "cleaning.js", "gsf.js", "older.js", "reader.js"].forEach(run);
page.importScripts = undefined;
run("relief.js");
const { corrections } = require("../demo/edit.js");

const file = zlib.gunzipSync(fs.readFileSync(path.join(demo, "example.all.gz")));
const line = page.parse(
  file.buffer.slice(file.byteOffset, file.byteOffset + file.length), "all", null, false);
const { soundings } = line, before = soundings.hidden.slice();
const places = page.queue(soundings, line.checks);
const listed = Array.from(places.flatMap((p) => p.list)).sort((a, b) => a - b);
const marked = [...before.keys()].filter((i) => before[i]);
assert.ok(marked.length > 100);
assert.deepEqual(listed, marked);
assert.deepEqual([...soundings.hidden], [...before]);
const depth = places.filter((p) => p.kind === "depth");
for (let i = 1; i < depth.length; i++) assert.ok(depth[i - 1].share >= depth[i].share);
for (const p of depth) {
  assert.ok(p.list.includes(p.main));
  assert.equal(p.depth, soundings.pts[3 * p.main + 2]);
  assert.equal(p.share, Math.abs(p.depth - p.expected) / p.expected);
  assert.ok(p.slice.includes(p.main));
  assert.ok(p.along.includes(p.main));
  assert.ok(p.along.every((i) => i < 0 || soundings.beam[i] === soundings.beam[p.main]));
}
// Moving a marked sounding must not move the surface. Moving an unmarked one must.
const first = page.relief(soundings, line.shape, line.cell_m).z,
  i = marked[0], usual = before.indexOf(0);
soundings.pts[3 * i + 2] += 50;
assert.deepEqual([...page.relief(soundings, line.shape, line.cell_m).z], [...first]);
soundings.pts[3 * i + 2] -= 50;
soundings.pts[3 * usual + 2] += 50;
assert.notDeepEqual([...page.relief(soundings, line.shape, line.cell_m).z], [...first]);
soundings.pts[3 * usual + 2] -= 50;
// A plane that drops 1 m every 2 m is 26.565 degrees steep and has no spread
// beyond the drop inside one cell.
{
  const pts = [], cell = [];
  for (let i = 0; i < 20; i++) for (let j = 0; j < 20; j++) for (let n = 0; n < 4; n++) {
    pts.push(2 * j, -2 * i, 100 + j);
    cell.push(i * 20 + j);
  }
  const plane = { pts, cell, hidden: new Uint8Array(1600) },
    z = Float32Array.from({ length: 400 }, (_, k) => 100 + (k % 20)),
    { slope, spread, count } = page.layers(plane, z, [20, 20], 2);
  assert.ok(slope.every((v) => Math.abs(v - 26.565) < 0.001));
  assert.ok(spread.every((v) => v === 0) && count.every((v) => v === 4));
}
// The numbers in the list of a folder are those of the recording itself.
{
  const d = page.digest(soundings, line.checks);
  assert.equal(d.soundings, before.length);
  assert.equal(d.marked, before.reduce((a, v) => a + v, 0));
  assert.equal(d.places, places.length);
  assert.equal(d.pauses, places.length - depth.length);
  assert.equal(d.large, depth.filter((p) => p.share >= 0.05).length);
  assert.ok(d.low > 0 && d.high > d.low && d.path.length > 1 && d.share.every((v) => v >= 0 && v <= 1));
}
// Decisions set through put() are counted, and setting them back clears them.
const edits = corrections(line, soundings), own = depth[0].list;
edits.put(own.map((k) => [k, 0]));
assert.equal(edits.changed(), own.length);
assert.equal(soundings.hidden.reduce((a, v) => a + v, 0), marked.length - own.length);
edits.put(own.map((k) => [k, 1]));
assert.equal(edits.changed(), 0);
assert.deepEqual([...soundings.hidden], [...before]);
console.log(`${marked.length} marks in ${places.length} places, surface and decisions passed.`);
