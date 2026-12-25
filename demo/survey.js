"use strict";
// A folder of recordings: check each one, then show which to look at first.
// Uses the same reader and the same rule as opening one file.
const BINARY = /\.(all|kmall|gsf|s7k)$/i,
  MANY_MARKED = 0.02, // share of marked soundings from which a recording comes first
  BAD_PINGS = 0.05, // or share of pings with a marked part, as in the command line tool
  GROUPS = [
    ["first", "Look at these first", "2% or more of the soundings are marked, or 5% of the pings have a bad part"],
    ["some", "Has large differences", "At least one place is 5% of the depth or more away from the seabed around it"],
    ["quiet", "Little to check", "Only small differences, or none"],
    ["failed", "Not checked", ""],
    ["wait", "Waiting", ""],
  ];
let folder = null; // name, items, others, running workers

function group(item) {
  if (item.error) return "failed";
  if (!item.found) return "wait";
  const { marked, soundings, large, bad, pings } = item.found;
  return marked >= MANY_MARKED * soundings || bad >= BAD_PINGS * pings ? "first" : large ? "some" : "quiet";
}
async function openFiles(files, name = "") {
  const given = [...files], saved = given.filter((f) => /\.json$/i.test(f.name)), all = given.filter((f) => !saved.includes(f)), known = all.filter((f) => BINARY.test(f.name));
  if (given.length === 1 && saved.length && !name) return openDecisions(saved[0]);
  // A folder can hold other JSON files, so problems count only for chosen files.
  const [, problem] = await bring(name ? saved.filter((f) => /\.decisions\.json$/i.test(f.name)) : saved, !name);
  if (problem && !name) return fail(problem);
  if (all.length === 1 && !name) return openFile(all[0]);
  if (!known.length) return fail("No .all, .kmall, .gsf or .s7k recordings here.");
  closeFolder();
  known.sort((a, b) => (a.webkitRelativePath || a.name).localeCompare(b.webkitRelativePath || b.name, "en", { numeric: true }));
  folder = { name: name || known[0].webkitRelativePath?.split("/")[0] || "", items: known.map((file) => ({ file })), others: given.length - known.length - saved.filter((f) => /\.decisions\.json$/i.test(f.name)).length, workers: new Map() };
  showFolder();
  scan();
}
// Files and folders that were dropped on the page.
async function openDrop(transfer) {
  const entries = [...transfer.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean), single = [...transfer.files];
  if (!entries.some((e) => e.isDirectory)) return openFiles(single);
  const found = [], walk = async (entry) => {
    if (entry.isFile) return void found.push(await new Promise((ok, no) => entry.file(ok, no)));
    const reader = entry.createReader();
    // The browser hands over a folder in parts.
    for (let part; (part = await new Promise((ok, no) => reader.readEntries(ok, no))).length; ) for (const e of part) await walk(e);
  };
  try {
    for (const e of entries) await walk(e);
  } catch {
    return fail("This folder cannot be read.");
  }
  openFiles(found, entries.length === 1 ? entries[0].name : "Recordings");
}
function closeFolder() {
  for (const w of folder?.workers.keys() ?? []) w.terminate();
  folder = null;
}

/* ---------- checking ---------- */
// One or two recordings at a time, and never more than 128 MiB in both together.
function scan() {
  const mine = folder, lanes = (navigator.hardwareConcurrency ?? 4) >= 8 ? 2 : 1;
  while (mine.workers.size < lanes) {
    const next = mine.items.find((i) => !i.found && !i.error && !i.busy);
    if (!next) break;
    const load = [...mine.workers.values()].reduce((a, i) => a + i.file.size, 0);
    if (load && load + next.file.size > 128 * 1024 ** 2) break;
    next.busy = true;
    read(mine, next);
  }
  drawFolder();
}
function read(mine, item) {
  const end = (worker, error) => {
    worker.terminate();
    mine.workers.delete(worker);
    if (error) item.error = error;
    if (item.error || item.found) item.busy = false;
  };
  const first = new Worker("reader.js?v=17");
  mine.workers.set(first, item);
  first.onerror = () => (end(first, "Cannot read this file."), mine === folder && scan());
  first.onmessage = ({ data }) => {
    if (data.progress) return;
    end(first, data.error);
    if (data.error) return mine === folder && scan();
    const { checks, shape, cell_m, sha256 } = data.result, second = new Worker("relief.js?v=1");
    mine.workers.set(second, item);
    second.onerror = () => (end(second, "Cannot check this file."), mine === folder && scan());
    second.onmessage = ({ data: reply }) => {
      item.found = { ...reply.digest, sha256 };
      item.path = position0(reply.digest.path, data.soundings.origin);
      end(second);
      if (mine === folder) scan();
    };
    second.postMessage({ soundings: data.soundings, shape, size: cell_m, checks, digest: true });
  };
  first.postMessage({ file: item.file, h: null, adaptive: false });
}
// Track points as latitude and longitude, when the recording has a position.
function position0(path, origin) {
  if (!origin || !path.length) return null;
  return path.map(([x, y]) => {
    const { lat2, lon2 } = geodesic.Geodesic.WGS84.Direct(...origin, (Math.atan2(x, y) * 180) / Math.PI, Math.hypot(x, y));
    return [lat2, lon2];
  });
}

/* ---------- the page ---------- */
function showFolder() {
  if (!folder) return;
  leaveLine();
  document.body.classList.add("home", "survey");
  map.night(true);
  drawFolder(true);
}
const percent = (v) => (v === 0 ? "0%" : v < 0.0001 ? "<0.01%" : (100 * v).toFixed(v < 0.01 ? 2 : 1) + "%"),
  // Decisions that this browser keeps for a recording: [done, all].
  reviewed = (item) => {
    try {
      const kept = JSON.parse(localStorage.getItem("sonar-integrity:" + item.found.sha256));
      return [(kept?.status ?? brought.get(item.found.sha256)?.status ?? []).length, item.found.places];
    } catch {
      return [0, item.found.places];
    }
  };
let folderTimer = 0;
function drawFolder(now = false) {
  if (!document.body.classList.contains("survey")) return;
  if (!now && folderTimer) return;
  clearTimeout(folderTimer);
  folderTimer = now ? 0 : setTimeout(() => ((folderTimer = 0), drawFolder(true)), 250);
  if (!now) return;
  const { items, name: title, others } = folder, ready = items.filter((i) => i.found || i.error).length, unread = items.filter((i) => i.error).length, all = items.length,
    sorted = Object.fromEntries(GROUPS.map(([id]) => [id, items.filter((i) => group(i) === id)])),
    n = sorted.first.length, big = document.createElement("b");
  for (const id of ["first", "some", "quiet"])
    sorted[id].sort((a, b) => b.found.marked / b.found.soundings - a.found.marked / a.found.soundings);
  big.textContent = count(n);
  $("folderTitle").replaceChildren(...(n ? [big, `of ${count(all)} to look at first`] : [ready < all ? "Checking the recordings" : "Nothing needs you first"]));
  $("folderSub").textContent = (title ? title + ". " : "") + (ready < all ? `${count(ready)} of ${count(all)} checked. You can open one already.` : `${many(all - unread, "recording")} checked${unread ? `, ${count(unread)} could not be read` : ""}.`) +
    (others ? ` ${many(others, "other file")} left out.` : "");
  $("folderBar").hidden = ready === all;
  $("folderBar").value = ready / all;
  $("folderSave").disabled = !items.some((i) => i.found);
  const rows = [], scroll = $("folderList").scrollTop;
  for (const [id, heading, about] of GROUPS) {
    if (!sorted[id].length) continue;
    const head = document.createElement("li"), b = document.createElement("b"), small = document.createElement("span");
    head.className = "band";
    b.textContent = `${heading}, ${count(sorted[id].length)}`;
    small.textContent = about;
    head.append(b, small);
    rows.push(head, ...sorted[id].map((item) => row(item, id)));
  }
  $("folderList").replaceChildren(...rows);
  $("folderList").scrollTop = scroll;
  tracks();
}
function row(item, id) {
  if (item.li && item.kind === id + Boolean(item.busy) && !item.found) return item.li;
  const li = document.createElement("li"), b = document.createElement("button"), words = document.createElement("span"), name = document.createElement("b"),
    small = document.createElement("small"), f = item.found;
  name.textContent = item.file.name;
  li.className = id;
  words.append(name, small);
  b.append(document.createElement("i"), words);
  b.title = item.file.webkitRelativePath || item.file.name;
  if (f) {
    const [done, all] = reviewed(item), share = document.createElement("span"), state = document.createElement("span");
    small.textContent = [f.start == null ? "" : clock(f.start), f.metres ? metres(f.metres) : many(f.pings, "ping"), f.low == null ? "" : `${f.low.toFixed(0)} to ${f.high.toFixed(0)} m`].filter(Boolean).join(", ");
    b.insertAdjacentHTML("beforeend", film(f));
    share.className = "share";
    share.innerHTML = "<b></b><small></small>";
    share.firstChild.textContent = percent(f.marked / f.soundings);
    share.lastChild.textContent = "marked";
    state.className = "state";
    state.innerHTML = "<b></b><small></small>";
    state.firstChild.textContent = !all ? "None" : done >= all ? "Done" : count(all - done);
    state.lastChild.textContent = !all ? "to check" : done >= all ? "all checked" : f.large && !done ? `places, ${count(f.large)} large` : done ? "places left" : all === 1 ? "place" : "places";
    if (all && done >= all) li.classList.add("done");
    b.append(share, state);
    b.onclick = () => openFile(item.file);
  } else {
    small.textContent = item.error ?? (item.busy ? "Checking" : (item.file.size / 1024 ** 2).toFixed(0) + " MB");
    if (item.busy) li.classList.add("busy");
    b.disabled = Boolean(item.error);
    b.onclick = () => openFile(item.file);
  }
  li.onpointerenter = () => light(item, true);
  li.onpointerleave = () => light(item, false);
  li.append(b);
  item.kind = id + Boolean(item.busy);
  return (item.li = li);
}
// The recording from start to end: depth, and the share of marks in each part.
function film({ profile, share, low, high }) {
  const W = 180, H = 34, step = W / share.length, y = (z) => 3 + ((z - low) * (H - 12)) / Math.max(high - low, 0.02 * high);
  let path = "", bars = "", on = false;
  profile.forEach((z, i) => {
    if (z == null) return void (on = false);
    path += (on ? "L" : "M") + ((i + 0.5) * step).toFixed(1) + " " + y(z).toFixed(1);
    on = true;
  });
  share.forEach((v, i) => {
    if (v > 0) bars += `<rect x="${(i * step).toFixed(1)}" y="${H - 5}" width="${(step + 0.2).toFixed(1)}" height="5" opacity="${Math.min(1, 0.2 + v * 8).toFixed(2)}"/>`;
  });
  return `<svg class="film" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" aria-hidden="true"><path d="${path}" vector-effect="non-scaling-stroke"/>${bars}</svg>`;
}
// Where the ship sailed. The tracks take the colour of their group.
function tracks() {
  const svg = $("tracks"), W = svg.clientWidth, H = svg.clientHeight, all = folder.items.filter((i) => i.path);
  $("tracksEmpty").hidden = all.length > 0;
  if (!all.length || !W) return void svg.replaceChildren();
  const [, lon0] = all[0].path[0], turn = (lon) => ((((lon - lon0 + 180) % 360) + 360) % 360) - 180, points = all.flatMap((i) => i.path),
    lats = points.map((p) => p[0]), middle = (Math.min(...lats) + Math.max(...lats)) / 2, k = Math.cos((middle * Math.PI) / 180),
    xs = points.map((p) => turn(p[1]) * k), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...lats), y1 = Math.max(...lats),
    s = Math.min((W - 80) / Math.max(x1 - x0, 1e-5), (H - 110) / Math.max(y1 - y0, 1e-5)),
    X = (lon) => W / 2 + (turn(lon) * k - (x0 + x1) / 2) * s, Y = (lat) => H / 2 - (lat - middle) * s, layers = { quiet: [], some: [], first: [] };
  for (const item of all) {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g"), d = item.path.map(([a, b], i) => (i ? "L" : "M") + X(b).toFixed(1) + " " + Y(a).toFixed(1)).join(""),
      [a, b] = item.path[0], id = group(item);
    g.setAttribute("class", id);
    g.innerHTML = `<path d="${d}" class="wide"/><path d="${d}"/><circle cx="${X(b)}" cy="${Y(a)}" r="3"/><title></title>`;
    g.querySelector("title").textContent = `${item.file.name}, ${percent(item.found.marked / item.found.soundings)} marked`;
    g.onclick = () => openFile(item.file);
    g.onpointerenter = () => (light(item, true), item.li?.scrollIntoView({ block: "nearest" }));
    g.onpointerleave = () => light(item, false);
    item.g = g;
    layers[id].push(g);
  }
  const metre = 111320 * (1 / s), step = nice125(metre * 120), bar = document.createElementNS("http://www.w3.org/2000/svg", "g");
  bar.innerHTML = `<path class="scale" d="M20 ${H - 26}v6h${(step / metre).toFixed(1)}v-6"/><text x="20" y="${H - 34}">${step < 1000 ? step + " m" : step / 1000 + " km"}</text>`;
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.replaceChildren(bar, ...layers.quiet, ...layers.some, ...layers.first);
}
const nice125 = (v) => { const p = 10 ** Math.floor(Math.log10(v)); return [5, 2, 1].map((k) => k * p).find((u) => u <= v); };
function light(item, on) {
  item.li?.classList.toggle("lit", on);
  item.g?.classList.toggle("lit", on);
}
// The next recording that still has places to check, in the order of the list.
function following() {
  if (!folder || !line) return null;
  const order = ["first", "some", "quiet"].flatMap((id) => folder.items.filter((i) => group(i) === id)
    .sort((a, b) => b.found.marked / b.found.soundings - a.found.marked / a.found.soundings));
  return order.find((i) => i.found.sha256 !== line.data.sha256 && reviewed(i)[0] < i.found.places) ?? null;
}
function folderTable() {
  const cell = (v) => { v = v == null ? "" : String(v); return /[",\n]/.test(v) ? '"' + v.replaceAll('"', '""') + '"' : v; },
    head = ["file", "group", "soundings", "marked", "marked_percent", "places", "places_5_percent_or_more", "places_2_to_5_percent", "removed_groups_with_shape", "pauses", "pings", "length_m", "shallowest_m", "deepest_m", "decided", "sha256", "note"];
  return [head, ...folder.items.map((i) => {
    const f = i.found;
    return f
      ? [i.file.webkitRelativePath || i.file.name, group(i), f.soundings, f.marked, ((100 * f.marked) / f.soundings).toFixed(4), f.places, f.large, f.middle, f.shapes, f.pauses, f.pings, f.metres?.toFixed(0), f.low?.toFixed(2), f.high?.toFixed(2), reviewed(i)[0], f.sha256, ""]
      : [i.file.webkitRelativePath || i.file.name, group(i), ...Array(14).fill(""), i.error ?? "not checked yet"];
  })].map((r) => r.map(cell).join(",")).join("\n") + "\n";
}
$("folderSave").onclick = () => save(new Blob([folderTable()], { type: "text/csv" }), (folder.name || "recordings") + "-check.csv");
$("folderClose").onclick = () => { closeFolder(); $("home").click(); };
$("chooseFolder").onclick = () => $("pickFolder").click();
$("resume").onclick = $("back").onclick = () => { stop(); showFolder(); };
$("nextFile").onclick = () => { const next = following(); if (next) openFile(next.file); };
$("pickFolder").onchange = (e) => { openFiles(e.target.files, e.target.files[0]?.webkitRelativePath.split("/")[0] || "Folder"); e.target.value = ""; };
addEventListener("resize", () => folder && drawFolder());
