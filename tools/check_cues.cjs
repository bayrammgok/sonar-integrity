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
    if (name === "checks.js")
      vm.runInContext(fs.readFileSync(path.join(root, "demo", name), "utf8"), worker);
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
  for (const file of [sample, ...process.argv.slice(2)]) {
    const out = path.join(folder, "out" + path.basename(file));
    python(`
import json, sys
from pathlib import Path
import numpy as np
from sonar_integrity.survey import reconstruct
meta, layers = reconstruct(Path(sys.argv[1]), Path(sys.argv[2]), 2.0, "mean")
Path(sys.argv[2], "all.json").write_text(json.dumps([meta, layers]))
`, file, out);
    const [meta, layers] = JSON.parse(fs.readFileSync(path.join(out, "all.json")));
    const raw = fs.readFileSync(file);
    const web = worker.parse(
      raw.buffer.slice(raw.byteOffset, raw.byteOffset + raw.length),
      path.extname(file).slice(1).toLowerCase(), 2, false,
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
    const c = meta.checks;
    if (file === sample) assert.ok(c.jump_pings >= 3 && c.unsettled_pings > 5, JSON.stringify(c.places));
    console.log(path.basename(file), "identical cues:", c.marked_pings, "of", c.pings,
      "pings,", c.gaps, "gaps,", c.places.length, "places");
  }
} finally {
  fs.rmSync(folder, { recursive: true });
}
