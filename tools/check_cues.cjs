// Run the browser reader and the Python package on the same line and compare
// every cue. Usage: node tools/check_cues.cjs [line.all line.kmall ...]
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const vm = require("node:vm");
const root = path.join(__dirname, "..");
const worker = {
  self: {}, onmessage: null, TextDecoder,
  geodesic: require("../demo/geographiclib-geodesic.min.js"),
  importScripts(name) {
    const file = name.split("?")[0];
    if (["checks.js", "cleaning.js", "overlap.js", "older.js", "gsf.js", "s7k.js", "export.js"].includes(file))
      vm.runInContext(fs.readFileSync(path.join(root, "demo", file), "utf8"), worker);
  },
};
vm.createContext(worker);
vm.runInContext(fs.readFileSync(path.join(root, "demo/reader.js"), "utf8"), worker);
const python = (code, ...args) =>
  execFileSync("python", ["-c", code, ...args], {
    cwd: root, encoding: "utf8", maxBuffer: 1 << 28,
    env: { ...process.env, PYTHONPATH: path.join(root, "src") },
  });
const folder = fs.mkdtempSync(path.join(os.tmpdir(), "cues-"));
try {
  // A sloping line with false shallow blocks, a noisy stretch and strays.
  const sample = path.join(folder, "line.csv");
  python(`
import sys
import numpy as np
rng = np.random.default_rng(7)
ping, beam = np.indices((160, 64)).reshape(2, -1)
z = 60 + 0.1 * ping + 0.05 * beam + rng.normal(0, 0.2, ping.size)
z[(ping >= 40) & (ping < 43) & (beam > 20)] *= 0.6
z[(ping >= 100) & (ping < 130) & (ping % 2 == 0)] *= 0.7
z[rng.integers(0, z.size, 12)] *= 1.4
np.savetxt(sys.argv[1], np.c_[beam, ping, z, 3 * ping + 5], delimiter=",",
           header="x_m,y_m,depth_m,ping", comments="")
`, sample);
  // Check a fixed cell size and the automatic one.
  for (const [file, cell] of [sample, ...process.argv.slice(2)].flatMap((f) => [[f, 2], [f, null]])) {
    const out = path.join(folder, "out" + cell + path.basename(file));
    python(`
import json, sys
from pathlib import Path
import numpy as np
from sonar_integrity.survey import reconstruct
meta, layers = reconstruct(Path(sys.argv[1]), Path(sys.argv[2]), json.loads(sys.argv[3]), "mean")
Path(sys.argv[2], "all.json").write_text(json.dumps([meta, layers]))
`, file, out, JSON.stringify(cell));
    const [meta, layers] = JSON.parse(fs.readFileSync(path.join(out, "all.json")));
    const raw = fs.readFileSync(file);
    const web = worker.parse(
      raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length),
      path.extname(file).slice(1).toLowerCase(), cell, false,
    );
    assert.equal(web.cell_m, meta.cell_m);
    assert.deepEqual([...web.notes], meta.notes);
    const near = (a, b, key) => {
      if (typeof b === "number" && typeof a === "number")
        assert.ok(Math.abs(a - b) <= 2e-5, key + " " + a + " " + b);
      else if (b && typeof b === "object") {
        assert.equal(Object.keys(a).length, Object.keys(b).length, key);
        for (const k of Object.keys(b)) near(a[k], b[k], key + "." + k);
      } else assert.equal(a, b, key);
    };
    near(web.checks, meta.checks, "checks");
    near(web.unmarked_m, layers.unmarked, "unmarked");
    near(web.marked.map((v, k) => (layers.mean[k] === null ? null : v)), layers.marked, "marked");
    for (const [name, marked] of [["clean.xyz", false], ["marked.csv", true]]) {
      const rows = (text) => text.trim().split("\n").map((r) => r.split(/[ ,]/));
      const a = rows(worker.table(web.soundings, marked).join("")),
        b = rows(fs.readFileSync(path.join(out, name), "utf8"));
      assert.equal(a.length, b.length, name);
      a.forEach((r, i) => r.forEach((v, k) => {
        if (v === b[i][k]) return;
        const limit = k < 2 && meta.origin_lat_lon ? 2e-8 : 1.1e-3;
        assert.ok(Math.abs(v - b[i][k]) <= limit, name + " " + i + " " + v + " " + b[i][k]);
      }));
    }
    const c = meta.checks;
    if (file === sample) assert.ok(c.jump_pings >= 3 && c.unsettled_pings > 5, JSON.stringify(c.places));
    console.log(path.basename(file), web.cell_m + " m, identical cues:", c.marked_pings, "of", c.pings,
      "pings,", c.gaps, "gaps,", c.places.length, "places");
  }
  // A raised block that agrees with itself is missing from the cleaned table.
  const raised = path.join(folder, "raised.csv"), cleaned = path.join(folder, "cleaned.xyz");
  const expected = JSON.parse(python(`
import json, sys
from pathlib import Path
import numpy as np
from sonar_integrity.survey import compare_line
rng = np.random.default_rng(3)
ping, beam = np.indices((80, 64)).reshape(2, -1)
z = 60 + 0.1 * ping + rng.normal(0, 0.05, ping.size)
block = (abs(ping - 40) < 5) & (abs(beam - 30) < 5)
z[block] -= 4
gone = block | (rng.random(z.size) < 0.02)
line = np.c_[beam, ping, z, ping]
np.savetxt(sys.argv[1], line, delimiter=",", header="x_m,y_m,depth_m,ping", comments="")
np.savetxt(sys.argv[2], line[~gone, :3] * [1, 1, -1], fmt="%.3f")
found, removed, *_ = compare_line(Path(sys.argv[1]), Path(sys.argv[2]))
print(json.dumps([found, int(removed.sum()), int(gone.sum())]))
`, raised, cleaned));
  const raw = fs.readFileSync(raised),
    data = worker.parse(raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length), "csv", 1, false),
    web = worker.compareCleaned(
      data.soundings, worker.readTable(fs.readFileSync(cleaned, "utf8"), "cleaned.xyz"));
  assert.equal(web.removed, expected[1]);
  assert.equal(expected[1], expected[2]);
  assert.equal(expected[0].length, 1);
  assert.deepEqual(JSON.parse(JSON.stringify(web.shapes)), expected[0]);
  // The same check with a GSF line and its edited copy.
  const copies = ["raw.gsf", "edited.gsf"].map((name) => path.join(folder, name));
  const edit = JSON.parse(python(`
import json, runpy, sys
from pathlib import Path
from sonar_integrity.survey import compare_line
survey = runpy.run_path("tests/gsf_example.py")["survey"]
raw, edited = map(Path, sys.argv[1:])
raw.write_bytes(survey())
edited.write_bytes(survey(lambda p, b: (abs(p - 40) < 5) & (abs(b - 30) < 5)))
found, removed, *_ = compare_line(raw, edited)
print(json.dumps([found, int(removed.sum())]))
`, ...copies));
  const [whole, kept] = copies.map((p) => {
    const b = fs.readFileSync(p);
    return b.buffer.slice(b.byteOffset, b.byteOffset + b.length);
  });
  const gsf = worker.compareCleaned(worker.parse(whole, "gsf", 1, false).soundings, worker.gsfTable(kept));
  assert.equal(gsf.removed, edit[1]);
  assert.equal(gsf.shapes.length, 1);
  assert.equal(gsf.shapes[0].soundings, edit[0][0].soundings);
  assert.throws(() => worker.parse(whole.slice(0, -7), "gsf", 1, false), /damaged GSF/);
  // The same s7k line in Python and in the browser copy.
  const line = path.join(folder, "line.s7k");
  const rows = JSON.parse(python(`
import json, runpy, sys
from pathlib import Path
from sonar_integrity.survey import load_line
path = Path(sys.argv[1])
path.write_bytes(runpy.run_path("tests/s7k_example.py")["survey"]())
points, origin, line = load_line(path)
print(json.dumps([points[:, :3].ravel().tolist(), origin, [t[0] for t in line[2]]]))
`, line));
  const packed = fs.readFileSync(line),
    whole7 = packed.buffer.slice(packed.byteOffset, packed.byteOffset + packed.length),
    opened = worker.parse(whole7, "s7k", 1, false).soundings;
  assert.equal(opened.pts.length, rows[0].length);
  opened.pts.forEach((v, i) => assert.ok(Math.abs(v - rows[0][i]) < 1e-6, i + " " + v + " " + rows[0][i]));
  rows[1].forEach((v, i) => assert.ok(Math.abs(v - opened.origin[i]) < 1e-12));
  assert.deepEqual([...opened.times].map((t) => t - opened.times[0]), rows[2].map((t) => t - rows[2][0]));
  assert.throws(() => worker.parse(whole7.slice(0, -7), "s7k", 1, false), /damaged s7k/);
  console.log("Identical s7k line:", opened.pts.length / 3, "soundings");
  // Positions of an edited copy far from its first ping, near a pole.
  const far = path.join(folder, "far.gsf");
  const places = JSON.parse(python(`
import json, runpy, sys
from pathlib import Path
from sonar_integrity.cleaning import read_table
g = runpy.run_path("tests/gsf_example.py")
ping, path = g["ping"], Path(sys.argv[1])
path.write_bytes(g["START"] + b"".join(
    ping([500, 500], [-900, 900], [20, 20], lat=70 + i / 10, lon=i / 3, heading=40) for i in range(3)))
print(json.dumps(read_table(path).ravel().tolist()))
`, far));
  const bytes = fs.readFileSync(far),
    listed = worker.gsfTable(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
  assert.equal(listed.length, places.length);
  listed.forEach((v, i) => assert.ok(Math.abs(v - places[i]) < 1e-7, i + " " + v + " " + places[i]));
  console.log("Identical removed group in a GSF line:", gsf.shapes[0].soundings, "soundings");
  // Two passes over the same ground, the second one 2% too deep.
  const passes = ["one.csv", "two.csv"].map((name) => path.join(folder, name));
  const steady = JSON.parse(python(`
import json, sys
from pathlib import Path
import numpy as np
from sonar_integrity.overlap import compare, unmarked
rng = np.random.default_rng(5)
for name, offset, factor in zip(sys.argv[1:], (0, 20), (1, 1.02)):
    ping, beam = np.indices((90, 120)).reshape(2, -1)
    x, y = beam / 2 + offset + 0.13, ping / 2 + 0.17
    z = (100 + 0.1 * x + rng.normal(0, 0.05, x.size)) * factor
    np.savetxt(name, np.c_[x, y, z, ping], delimiter=",", header="x_m,y_m,depth_m,ping", comments="", fmt="%.6f")
print(json.dumps(compare(*(unmarked(Path(p)) for p in sys.argv[1:]))))
`, ...passes));
  const lines = passes.map((p) => {
    const b = fs.readFileSync(p);
    return worker.parse(b.buffer.slice(b.byteOffset, b.byteOffset + b.length), "csv", 5, false).soundings;
  });
  const pair = worker.comparePasses(...lines);
  assert.ok(steady.look && steady.difference_percent > 1.9);
  for (const k of Object.keys(steady))
    assert.ok(Math.abs(pair[k] - steady[k]) < 1e-6, k + " " + pair[k] + " " + steady[k]);
  // Few soundings need larger cells. Same case as in tests/test_overlap.py.
  const sparse = (shift, depth) => {
    const pts = [];
    for (let y = 0; y < 300; y += 4)
      for (let x = 0; x < 300; x += 4) pts.push(x + shift, y + shift, depth);
    return { pts, hidden: Array(pts.length / 3).fill(0), origin: null, times: [] };
  };
  const loose = worker.comparePasses(sparse(0, 100), sparse(1, 102));
  assert.ok(loose.cell_m === 10 && loose.difference_m === 2 && loose.look);
  console.log("Identical difference of two passes:", pair.difference_m.toFixed(2), "m");
  console.log("Identical removed shapes:", web.shapes.length, "group,", web.shapes[0].soundings, "soundings");
} finally {
  fs.rmSync(folder, { recursive: true });
}
