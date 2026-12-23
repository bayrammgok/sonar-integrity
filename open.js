"use strict";
let active,
  worker,
  request = 0,
  cleanup;
// Swap in the grid without marked soundings. The loaded data stays unchanged.
function unmarked(data) {
  const valid = data.unmarked_m.filter((z) => z != null);
  return {
    ...data,
    hiding: true,
    depth_m: data.unmarked_m,
    residual_m: undefined,
    spread_m: undefined,
    minimum: valid.reduce((a, b) => Math.min(a, b), Infinity),
    maximum: valid.reduce((a, b) => Math.max(a, b), -Infinity),
    occupied: valid.length,
  };
}
function paint(data) {
  $("occupied").textContent = data.occupied.toLocaleString("en-US");
  $("low").textContent = data.minimum.toFixed(2) + " m";
  $("high").textContent = data.maximum.toFixed(2) + " m";
  $("range").textContent = (data.maximum - data.minimum).toFixed(2) + " m";
}
function show(data, file) {
  cleanup?.();
  active = file;
  $("abort").hidden = true;
  $("estimator").value = data.method;
  $("message").classList.remove("error");
  $("rerun").hidden = !file;
  $("name").textContent = file?.name ?? data.name ?? "FA2806.all";
  $("origin").textContent = file
    ? "Local file · " +
      (data.method === "local" ? "Adaptive local" : "Cell mean")
    : (data.credit ?? "NOAA") + " · " + (data.method === "local" ? "Adaptive local" : "Cell mean");
  $("tag").textContent =
    (file ? "LOCAL" : (data.tag ?? "NOAA")) +
    "   /   " +
    data.shape[1] +
    " × " +
    data.shape[0] +
    "   /   " +
    data.cell_m +
    " M GRID";
  $("count").textContent = data.points.toLocaleString("en-US");
  paint(data);
  $("spacing").textContent = data.cell_m + " m";
  $("message").textContent = [
    ...(data.notes ?? []),
    "Files stay on this device.",
  ].join(" ");
  $("cell").value = data.cell_m;
  $("export").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([JSON.stringify(data)], { type: "application/json" }),
    );
    a.download = "sonar-grid.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  $("scale").value = file || data.name ? 1 : 6;
  $("mode").value = "solid";
  $("row").max = data.shape[0] - 1;
  $("row").value = file || data.name
    ? Math.floor(data.shape[0] / 2)
    : data.method === "mean"
      ? 185
      : Math.round((data.shape[0] - 1) * 0.88);
  $("tip").hidden = true;
  $("loading").hidden = true;
  cleanup = start(data);
  const usable =
    data.checks?.marked_soundings > 0 &&
    data.unmarked_m.some((z) => z != null);
  $("hide").checked = false;
  $("hide").disabled = !usable;
  $("hide").onchange = () => {
    const camera = cleanup.camera(),
      row = $("row").value,
      view = $("hide").checked ? unmarked(data) : data;
    cleanup();
    paint(view);
    cleanup = start(view, camera);
    $("row").value = row;
    $("row").oninput();
  };
  cues(data, (east, north) => cleanup.focus(east, north));
}
function status(text, error = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}
function openFile(file) {
  if (!file) return;
  request++;
  worker?.terminate();
  worker = null;
  $("abort").hidden = true;
  if (!$("cell").value || !$("cell").checkValidity())
    return status("Cell size must be 0.01–10,000 m.", true);
  $("abort").hidden = false;
  status("Processing locally…");
  const current = (worker = new Worker("reader.js?v=6"));
  worker.onmessage = ({ data }) => {
    if (current !== worker) return;
    if (data.progress) return status(data.progress);
    $("abort").hidden = true;
    worker.terminate();
    if (data.error) return status(data.error, true);
    show(data, file);
  };
  worker.onerror = () => {
    if (current !== worker) return;
    $("abort").hidden = true;
    worker.terminate();
    status(
      "Cannot read this file. Check the format or try a smaller line.",
      true,
    );
  };
  worker.postMessage({
    file,
    h: +$("cell").value,
    adaptive: $("estimator").value === "local",
  });
}
$("guide").onclick = () => $("info").showModal();
$("open").onclick = () => $("file").click();
$("file").onchange = (e) => {
  openFile(e.target.files[0]);
  e.target.value = "";
};
$("rerun").onclick = () => openFile(active);
document.ondragover = (e) => {
  e.preventDefault();
  $("open").classList.add("drag");
};
document.ondragleave = () => $("open").classList.remove("drag");
document.ondrop = (e) => {
  e.preventDefault();
  $("open").classList.remove("drag");
  openFile(e.dataTransfer.files[0]);
};
async function example() {
  const id = ++request;
  worker?.terminate();
  worker = null;
  $("abort").hidden = true;
  active = null;
  const local = $("estimator").value === "local";
  if (local) $("sample").value = "noaa";
  const raw = $("sample").value === "greenland";
  status("Loading example…");
  try {
    const data = await (
      await fetch(
        raw ? "greenland.json" : local ? "adaptive.json" : "survey.json",
      )
    ).json();
    if (id === request) show(data, null);
  } catch {
    if (id === request) status("Example unavailable. Open a local file.", true);
  }
}
$("sample").onchange = () => {
  if ($("sample").value === "greenland") $("estimator").value = "mean";
  example();
};
$("abort").onclick = () => {
  request++;
  worker?.terminate();
  worker = null;
  $("abort").hidden = true;
  status("Cancelled. Previous result retained.");
};
$("estimator").onchange = () => {
  if (!active) example();
  else status("Select Rebuild grid to apply the new estimator.");
};
example();
