"use strict";
let active,
  worker,
  request = 0,
  cleanup;
function show(data, file) {
  cleanup?.();
  active = file;
  $("rerun").hidden = !file;
  $("name").textContent = file?.name ?? "FA2806.all";
  $("origin").textContent = file
    ? "Local file · Cell mean"
    : "NOAA Kluster · Example";
  $("tag").textContent =
    (file ? "LOCAL" : "NOAA") +
    "   /   " +
    data.shape[1] +
    " × " +
    data.shape[0] +
    "   /   " +
    data.cell_m +
    " M GRID";
  $("count").textContent = data.points.toLocaleString("en-US");
  $("occupied").textContent = data.occupied.toLocaleString("en-US");
  $("spacing").textContent = data.cell_m + " m";
  $("low").textContent = data.minimum.toFixed(2) + " m";
  $("high").textContent = data.maximum.toFixed(2) + " m";
  $("range").textContent = (data.maximum - data.minimum).toFixed(2) + " m";
  $("message").textContent = "Files stay on this device.";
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
  $("scale").value = file ? 1 : 6;
  $("mode").value = "solid";
  $("row").max = data.shape[0] - 1;
  $("row").value = file ? Math.floor(data.shape[0] / 2) : 185;
  $("tip").hidden = true;
  $("loading").hidden = true;
  cleanup = start(data);
}
function status(text, error = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}
function openFile(file) {
  if (!file) return;
  request++;
  worker?.terminate();
  if (!$("cell").value || !$("cell").checkValidity())
    return status("Cell size must be 0.01–10,000 m.", true);
  status("Processing locally…");
  worker = new Worker("reader.js");
  worker.onmessage = ({ data }) => {
    worker.terminate();
    if (data.error) return status(data.error, true);
    show(data, file);
  };
  worker.onerror = () => {
    worker.terminate();
    status(
      "Cannot read this file. Check the format or try a smaller line.",
      true,
    );
  };
  worker.postMessage({ file, h: +$("cell").value });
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
$("sample").onclick = async () => {
  const id = ++request;
  worker?.terminate();
  status("Loading NOAA example…");
  try {
    const data = await (await fetch("survey.json")).json();
    if (id === request) show(data, null);
  } catch {
    if (id === request) status("Example unavailable. Open a local file.", true);
  }
};
$("sample").click();
