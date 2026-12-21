"use strict";
async function compute(packages, params, path, bytes, entry) {
  postMessage({ progress: "Loading scientific runtime…" });
  const root = "https://cdn.jsdelivr.net/pyodide/v0.29.3/full/";
  importScripts(root + "pyodide.js");
  const py = await loadPyodide({ indexURL: root });
  const [, kernels, source] = await Promise.all([
    py.loadPackage(["numpy", ...packages]),
    fetch("kernels.json").then((r) => r.json()),
    fetch("compute.py").then((r) => r.text()),
  ]);
  py.FS.mkdir("kernels");
  py.FS.writeFile("kernels/__init__.py", "");
  for (const [key, module] of Object.entries(kernels))
    py.FS.writeFile("kernels/" + key + ".py", module);
  if (path) py.FS.writeFile(path, bytes);
  py.globals.set("params_json", JSON.stringify(params));
  postMessage({
    progress:
      "Running " +
      (entry === "adapt" ? "adaptive fits" : "ping checks") +
      " on this device…",
  });
  return JSON.parse(
    await py.runPythonAsync(
      source + "\n" + entry + "(**json.loads(params_json))",
    ),
  );
}
async function sha(bytes) {
  return Array.from(
    new Uint8Array(await crypto.subtle.digest("SHA-256", bytes)),
    (b) => b.toString(16).padStart(2, "0"),
  ).join("");
}
function fail(error) {
  postMessage({
    error: String(error.message || error)
      .trim()
      .split("\n")
      .at(-1)
      .slice(0, 240),
  });
}
