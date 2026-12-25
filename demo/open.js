"use strict";
let active,
  soundings = null, // of the open file, for the sounding exports
  edits = null, // corrections by hand
  unsaved = false, // corrections since the last export
  typed = false, // the user chose a cell size
  worker,
  request = 0,
  cleanup,
  sample = $("sample").value; // shown in the example menu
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
function show(data, file, points = null) {
  cleanup?.();
  // Rebuilding the grid of the same file keeps the corrections.
  const old = points && file === active ? edits?.changes() : null;
  active = file;
  soundings = points;
  edits = points && corrections(data, points, old);
  if (!old) unsaved = false;
  $("soundings").hidden = !points;
  $("abort").hidden = true;
  $("estimator").value = data.method;
  $("message").classList.remove("error");
  $("rerun").hidden = !file;
  if (file) $("sample").value = sample = "local";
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
  $("hide").checked = false;
  let cell = null;
  data.onpick = (k) => {
    cell = k;
    correct();
  };
  function correct() {
    if (!edits) return;
    const reach = +$("brush").value,
      s = cell == null ? null : edits.describe(cell, reach),
      changed = edits.changed();
    $("picked").textContent = s
      ? s.soundings.toLocaleString("en-US") +
        (s.soundings === 1 ? " sounding, " : " soundings, ") +
        s.marked.toLocaleString("en-US") +
        " marked. " +
        s.low.toFixed(1) +
        " to " +
        s.high.toFixed(1) +
        " m."
      : "Select a place on the map or use Next place.";
    $("good").disabled = !s?.marked;
    $("bad").disabled = !s || s.marked === s.soundings;
    $("undo").disabled = !edits.steps();
    $("saveChanges").disabled = !changed;
    $("changed").textContent = changed
      ? changed.toLocaleString("en-US") + " changed by hand."
      : "";
  }
  function redraw() {
    const some = data.marked?.some(Boolean) ?? false;
    $("hide").disabled = !some || !data.unmarked_m.some((z) => z != null);
    if ($("hide").disabled) $("hide").checked = false;
    $("saveMarked").disabled = !some;
    const camera = cleanup?.camera(),
      row = $("row").value,
      view = $("hide").checked ? unmarked(data) : data;
    cleanup?.();
    paint(view);
    cleanup = start(view, camera);
    if (!camera) return;
    $("row").value = row;
    $("row").oninput();
  }
  cleanup = null;
  redraw();
  $("hide").onchange = redraw;
  function decide(k) {
    unsaved = edits.changed() > 0;
    data.changed_by_hand = edits.changed();
    $("tip").hidden = true;
    redraw();
    const cols = data.shape[1];
    cleanup.focus(
      data.x0 + (k % cols) * data.cell_m,
      data.y0 - Math.floor(k / cols) * data.cell_m,
    );
    data.onpick(k); // also when the cell is empty in the present view
  }
  data.reach = () => (edits ? +$("brush").value : null);
  $("brush").onchange = () => {
    correct();
    cleanup.draw();
  };
  $("good").onclick = () => edits.set(cell, +$("brush").value, 0) && decide(cell);
  $("bad").onclick = () => edits.set(cell, +$("brush").value, 1) && decide(cell);
  $("undo").onclick = () => decide(edits.undo());
  cues(data, (east, north) => cleanup.focus(east, north));
  look(data, data.checks?.shapes ?? []);
}
// Step through removed groups that agree with each other. Without a cleaned
// file these are groups that the automatic marks would hide.
function look(data, found, compared) {
  let at = -1;
  $("shapes").hidden = !soundings && !found.length;
  $("compare").hidden = !soundings;
  $("nextShape").hidden = !found.length;
  const one = found.length === 1,
    head = compared
      ? compared.removed.toLocaleString("en-US") +
        " of " +
        compared.total.toLocaleString("en-US") +
        " soundings were removed. "
      : "";
  $("shapeText").textContent = found.length
    ? head +
      found.length +
      (compared ? " removed" : " marked") +
      (one ? " group has" : " groups have") +
      " a shape and may be real seabed."
    : compared
      ? head + "No removed group has a clear shape. Small or low features can still be lost."
      : "";
  $("nextShape").onclick = () => {
    at = (at + 1) % found.length;
    const g = found[at],
      times = data.checks.ping_time_ms,
      away = g.kept_depth - g.depth;
    cleanup.focus(g.east, g.north);
    $("shapeText").textContent =
      at + 1 + " / " + found.length + " · " +
      g.soundings.toLocaleString("en-US") + " soundings, " +
      Math.abs(away).toFixed(1) + " m " + (away > 0 ? "above" : "below") +
      " the kept ones at " + g.kept_depth.toFixed(1) + " m. Pings " +
      g.first + "–" + g.last +
      (times ? " · " + clock(times[g.first]) : "") +
      ". Real seabed or an error?";
  };
  $("comparePass").hidden = !soundings;
  if (!compared) $("passText").textContent = "";
  $("compare").onclick = () => $("cleaned").click();
  $("comparePass").onclick = () => $("pass").click();
  $("pass").onchange = (e) =>
    beside(e, "comparePass", "pass", ({ passes: p }, name) => {
      if (p === "none") {
        $("passText").textContent =
          "These lines share too little seabed for a comparison.";
        return;
      }
      cleanup.focus(p.east, p.north);
      const size =
        Math.abs(p.difference_m).toFixed(1) +
        " m (" + Math.abs(p.difference_percent).toFixed(2) + "%)";
      $("passText").textContent =
        name + " is " + size +
        (p.difference_m > 0 ? " deeper" : " shallower") +
        " over " + p.cells.toLocaleString("en-US") + " common cells. " +
        (p.look
          ? "Look again: at least one pass is shifted. Check tide first."
          : "The two passes agree.");
    });
  $("cleaned").onchange = (e) =>
    beside(e, "compare", "cleaned", ({ compared }) =>
      look(data, compared.shapes, compared),
    );
}
// Read a second file in a worker and compare it with the open line.
function beside(e, button, kind, finish) {
  const file = e.target.files[0],
    id = request;
  e.target.value = "";
  if (!file) return;
  const helper = new Worker("reader.js?v=16");
  $(button).disabled = true;
  status("Comparing with " + file.name + "…");
  const done = (text, error) => {
    helper.terminate();
    $(button).disabled = false;
    if (id === request) status(text, error);
  };
  helper.onmessage = ({ data: result }) => {
    done(result.error ?? "Compared with " + file.name + ".", Boolean(result.error));
    if (!result.error && id === request) finish(result, file.name);
  };
  helper.onerror = () => done("Could not compare this file.", true);
  helper.postMessage({ soundings, [kind]: file });
}
function status(text, error = false) {
  $("message").textContent = text;
  $("message").classList.toggle("error", error);
}
const leave = () =>
  !unsaved || confirm("Your corrections are not saved. Open another survey anyway?");
function openFile(file) {
  if (!file || (file !== active && !leave())) return;
  request++;
  worker?.terminate();
  worker = null;
  $("abort").hidden = true;
  if (!$("cell").checkValidity())
    return status("Cell size must be 0.01–10,000 m.", true);
  $("abort").hidden = false;
  status("Processing locally…");
  const current = (worker = new Worker("reader.js?v=16"));
  worker.onmessage = ({ data }) => {
    if (current !== worker) return;
    if (data.progress) return status(data.progress);
    $("abort").hidden = true;
    worker.terminate();
    if (data.error) return status(data.error, true);
    show(data.result, file, data.soundings);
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
    h: typed ? +$("cell").value : null,
    adaptive: $("estimator").value === "local",
  });
}
// Positions are converted in a worker so that a large file does not block the page.
function saveSoundings(button, marked, first) {
  const file = active,
    mine = edits,
    version = edits.version(),
    helper = new Worker("reader.js?v=16");
  button.disabled = true;
  status("Writing " + soundings.hidden.length.toLocaleString("en-US") + " soundings…");
  const done = (text, error) => {
    helper.terminate();
    button.disabled = false;
    status(text, error);
  };
  helper.onmessage = ({ data }) => {
    if (data.error) return done(data.error, true);
    // Corrections made while the file was written are not in it.
    if (mine === edits && version === edits.version()) unsaved = false;
    save(
      data.text,
      file.name + (first ? ".changes.csv" : marked ? ".marked.csv" : ".clean.xyz"),
    );
    done(
      first
        ? "Saved the soundings you changed."
        : marked
        ? "Saved the marked soundings."
        : "Saved the soundings without a mark. Check them before use.",
    );
  };
  helper.onerror = () => done("Could not write the soundings.", true);
  helper.postMessage({ soundings, marked, first });
}
$("saveClean").onclick = (e) => saveSoundings(e.currentTarget, false);
$("saveMarked").onclick = (e) => saveSoundings(e.currentTarget, true);
$("saveChanges").onclick = (e) =>
  saveSoundings(e.currentTarget, true, edits.first);
onbeforeunload = (e) => {
  if (unsaved) e.preventDefault();
};
$("guide").onclick = () => $("info").showModal();
$("open").onclick = () => $("file").click();
$("file").onchange = (e) => {
  openFile(e.target.files[0]);
  e.target.value = "";
};
$("rerun").onclick = () => openFile(active);
$("cell").oninput = () => (typed = $("cell").value !== "");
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
  if (local) $("sample").value = sample = "noaa";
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
  if (!leave()) return ($("sample").value = sample);
  sample = $("sample").value;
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
