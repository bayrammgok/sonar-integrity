// Reuse the Python suite's synthetic records in the real browser worker.
const assert = require("node:assert/strict");
const { execFileSync } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const worker = {
  self: {}, importScripts() {}, onmessage: null,
  geodesic: require("../demo/geographiclib-geodesic.min.js"),
};
vm.createContext(worker);
for (const name of ["checks.js", "cleaning.js", "gsf.js", "s7k.js", "older.js", "reader.js"])
  vm.runInContext(fs.readFileSync(path.join(__dirname, "../demo", name), "utf8"), worker);
const records = JSON.parse(execFileSync("python", ["-c", `
import json, runpy, struct
fixtures = runpy.run_path("tests/test_bathymetry_contract.py")
line, mrz = fixtures["line"], fixtures["mrz"]
def crossing(a, b):
    record = line(east=(a, b))
    start = record.rfind(b"\\x02X") - 4
    return (record + record[start:]).hex()
packet = bytearray(mrz())
struct.pack_into("<d", packet, 36 + 132, 179.9995)
print(json.dumps([crossing(179.999, -179.999), crossing(-179.999, 179.999),
                  crossing(0, 190), (packet * 2).hex()]))
`], { cwd: path.join(__dirname, ".."), encoding: "utf8" }));
function parse(hex, kind = "all") {
  return worker.parse(Uint8Array.from(Buffer.from(hex, "hex")).buffer, kind, 1, true);
}
for (const [index, sign] of [[0, 1], [1, -1]]) {
  const { cloud, points } = parse(records[index]);
  assert.equal(points, 4);
  assert.ok(Math.abs(cloud[0] - 3 - sign * 111.319490793) < 1e-6);
  assert.equal(cloud[2], 11.25);
}
assert.throws(() => parse(records[2]), /navigation coordinates/);
assert.throws(() => parse(records[0].slice(0, -2)), /Bad frame/);
const kmall = parse(records[3], "kmall");
assert.equal(kmall.points, 4);
assert.ok(Math.abs(kmall.cloud[4] - 111.31949) < 1e-4);
console.log("ALL interpolation, MRZ offsets, invalid coordinates and truncation passed.");
