"use strict";
const $ = (id) => document.getElementById(id);
let file = null,
  worker;
function note(text, err = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", err);
}
function stop() {
  worker?.terminate();
  worker = null;
  $("run").disabled = false;
  $("stop").hidden = true;
}
function reset() {
  stop();
  $("report").hidden = true;
  $("intro").hidden = false;
  note("Ready to analyze.");
}
function choose(f) {
  reset();
  file = f;
  $("fileName").textContent = f?.name ?? "Synthetic example";
  $("order").disabled = !f || /\.parquet$/i.test(f.name);
  $("order").value = "";
}
$("open").onclick = () => $("file").click();
$("file").onchange = (e) => {
  if (e.target.files[0]) choose(e.target.files[0]);
  e.target.value = "";
};
document.ondragover = (e) => e.preventDefault();
document.ondrop = (e) => {
  e.preventDefault();
  if (e.dataTransfer.files[0]) choose(e.dataTransfer.files[0]);
};
$("order").disabled = true;
for (const id of ["order", "base", "alt"]) $(id).oninput = reset;
$("stop").onclick = () => {
  stop();
  note("Cancelled.");
};
$("example").onclick = () => {
  choose(null);
  $("run").click();
};
$("run").onclick = () => {
  reset();
  if (!$("order").disabled && !$("order").value)
    return note("Select the recorded range row order.", true);
  for (const id of ["base", "alt"])
    if (!$(id).value || !$(id).checkValidity())
      return note("Use integer thresholds 1–255.", true);
  const w = (worker = new Worker("audit-worker.js"));
  $("stop").hidden = false;
  $("run").disabled = true;
  note("Opening…");
  w.onerror = () => {
    if (w === worker) {
      stop();
      note("Worker unavailable. Check the network or file size.", true);
    }
  };
  w.onmessage = ({ data }) => {
    if (w !== worker) return;
    if (data.progress) return note(data.progress);
    stop();
    if (data.error) return note(data.error, true);
    display(data);
    note("Audit complete. Original unchanged.");
  };
  w.postMessage({
    file,
    order: $("order").value,
    threshold: +$("base").value,
    compare: +$("alt").value,
  });
};
function save(name, text, type) {
  const a = document.createElement("a");
  a.download = name;
  a.href = URL.createObjectURL(new Blob([text], { type }));
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
function display(report) {
  const { rows, previews, ...audit } = report;
  $("intro").hidden = true;
  $("report").hidden = false;
  const n = rows.length;
  const reason = rows
    .filter((r) => r.break_before)
    .flatMap((r) => r.break_before.split("|"));
  const unique = [...new Set(reason)];
  $("summary").textContent =
    n +
    " / " +
    n +
    " pings retained. " +
    (reason.length
      ? "Split reasons: " +
        unique
          .map(
            (s) =>
              s.replaceAll("_", " ") +
              " (" +
              reason.filter((x) => x === s).length +
              ")",
          )
          .join(", ") +
        "."
      : "No continuity breaks detected.");
  $("numbers").replaceChildren();
  for (const [value, title] of [
    [n, "Pings"],
    [rows.filter((r) => r.flags.length).length, "Flagged"],
    [audit.segments, "Segments"],
    [audit.median_dt_ms ?? "—", "Median Δt (ms)"],
  ]) {
    const box = document.createElement("div"),
      b = document.createElement("b");
    b.textContent = value;
    box.append(b, title);
    $("numbers").append(box);
  }
  const slider = $("cursor"),
    plot = $("timeline"),
    ctx = plot.getContext("2d");
  slider.max = n - 1;
  function inspect(i) {
    slider.value = i;
    const r = rows[i];
    ctx.clearRect(0, 0, 1600, 210);
    for (const [key, color] of [
      ["base_hits", "#79e0ce"],
      ["alt_hits", "#8498ff"],
    ]) {
      ctx.strokeStyle = color;
      ctx.lineWidth = 3;
      ctx.beginPath();
      rows.forEach((v, j) => {
        const x = ((j + 0.5) * 1600) / n,
          y = 184 - (165 * v[key]) / v.beams;
        if (v.break_before || j === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
        ctx.fillStyle = color;
        ctx.fillRect(x - 1, y - 1, 3, 3);
      });
      ctx.stroke();
    }
    ctx.fillStyle = "#ffb043";
    rows.forEach((v, j) => {
      if (v.break_before) ctx.fillRect((j * 1600) / n, 0, 3, 207);
    });
    ctx.fillStyle = "white";
    ctx.fillRect(((i + 0.5) * 1600) / n, 0, 3, 210);
    $("ping").textContent = "Ping " + r.ping;
    $("segment").textContent =
      "SEGMENT " +
      (r.segment + 1) +
      " / " +
      audit.segments +
      "   ·   " +
      (i + 1) +
      " OF " +
      n;
    $("flags").textContent = r.flags.join(" · ") || "No flags";
    $("details").replaceChildren();
    for (const [key, value] of [
      ["Interval", r.dt_ms == null ? "—" : r.dt_ms.toFixed(2) + " ms"],
      ["A · hits", r.base_hits + " / " + r.beams],
      ["B · hits", r.alt_hits + " / " + r.beams],
      [
        "A · median range",
        r.base_median_m == null ? "—" : r.base_median_m.toFixed(3) + " m",
      ],
      ["New segment", r.break_before || "—"],
    ]) {
      const dt = document.createElement("dt"),
        dd = document.createElement("dd");
      dt.textContent = key;
      dd.textContent = value;
      $("details").append(dt, dd);
    }
    const canvas = $("frame");
    canvas.hidden = !previews[i];
    $("caption").textContent = previews[i]
      ? "Intensity preview · nearest row at top · beam index →"
      : "Image previews limited to first 2,000 pings.";
    if (previews[i]) {
      const [height, width, raw] = previews[i];
      canvas.width = width;
      canvas.height = height;
      const c = canvas.getContext("2d"),
        img = c.createImageData(width, height),
        a = atob(raw);
      for (let j = 0; j < a.length; j++) {
        const v = a.charCodeAt(j);
        img.data.set([v * 0.78, v * 1.35, v * 1.5 + 14, 255], j * 4);
      }
      c.putImageData(img, 0, 0);
    }
  }
  slider.oninput = () => inspect(+slider.value);
  plot.onclick = (e) =>
    inspect(Math.min(n - 1, Math.floor((e.offsetX * n) / plot.clientWidth)));
  $("next").onclick = () => {
    for (let j = 1; j <= n; j++) {
      const k = (+slider.value + j) % n;
      if (rows[k].flags.length) return inspect(k);
    }
  };
  $("next").disabled = !rows.some((r) => r.flags.length);
  const segments = $("segments");
  segments.replaceChildren(new Option("All segments", "all"));
  for (let i = 0; i < audit.segments; i++)
    segments.add(new Option("Segment " + (i + 1), i));
  $("json").onclick = () =>
    save("audit.json", JSON.stringify({ ...audit, rows }), "application/json");
  $("csv").onclick = () => {
    const keys = Object.keys(rows[0]);
    const records = rows.filter(
      (r) => segments.value === "all" || r.segment === +segments.value,
    );
    save(
      "pings-" +
        (segments.value === "all" ? "all" : Number(segments.value) + 1) +
        ".csv",
      [
        keys.join(","),
        ...records.map((r) =>
          keys.map((k) => (k === "flags" ? r.flags.join("|") : r[k])).join(","),
        ),
      ].join("\n"),
      "text/csv",
    );
  };
  inspect(
    Math.max(
      0,
      rows.findIndex((r) => r.break_before),
    ),
  );
}

for (const id of ["example", "open", "run"]) $(id).disabled = false;
