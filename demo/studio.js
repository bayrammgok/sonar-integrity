"use strict";
// The review page: open a line, go through the places that need a look, save.
const $ = (id) => document.getElementById(id),
  count = (n) => n.toLocaleString("en-US"),
  many = (n, one, more = one + "s") => count(n) + " " + (n === 1 ? one : more),
  clock = (ms) => new Date(((ms % 864e5) + 864e5) % 864e5).toISOString().slice(11, 19),
  EXAMPLE = "0110_20170528_234610_Nautilus.all",
  LONGEST = 200, // rows of the list drawn at once
  SIZES = [
    ["all", "All", () => true],
    ["large", "5%+", (p) => p.kind === "depth" && p.share >= 0.05],
    ["middle", "2–5%", (p) => p.kind === "depth" && p.share >= 0.02 && p.share < 0.05],
    ["small", "0–2%", (p) => p.kind === "depth" && p.share < 0.02],
    ["pause", "Pauses", (p) => p.kind === "pause"],
    ["shape", "Removed", (p) => p.kind === "shape"],
  ],
  // Colours from low to high. The mark colour is in none of them.
  PALETTES = {
    ocean: ["Ocean", [[224, 243, 240], [156, 208, 216], [98, 157, 186], [45, 101, 145], [22, 52, 92]]],
    contrast: ["Contrast", [[250, 232, 130], [122, 204, 120], [36, 146, 140], [56, 84, 140], [62, 12, 84]]],
    grey: ["Grey", [[240, 241, 241], [196, 200, 202], [148, 154, 158], [98, 105, 110], [48, 54, 60]]],
  },
  LAYERS = {
    depth: ["Depth", "m"],
    slope: ["Steepness", "°", [[238, 238, 242], [203, 196, 224], [156, 143, 200], [108, 88, 168], [60, 38, 118]]],
    spread: ["Spread in a cell", "m", [[238, 241, 238], [226, 198, 214], [204, 142, 180], [162, 82, 138], [98, 30, 88]]],
    count: ["Soundings per cell", "", [[238, 242, 236], [190, 222, 194], [124, 188, 150], [54, 138, 112], [12, 82, 74]]],
  };
let line = null, // the open line: file, data, soundings, edits, places, status
  reader = null,
  helper = null, // draws the surface again after a decision
  waiting = [], // changes that the helper does not have yet
  drawing = false,
  timer = 0,
  at = -1, // place in view
  spot = null, // seabed cell picked by hand
  brush = 1,
  size = "all",
  measuring = null,
  soundingsOn = true,
  errorsIn = false, // the curtain is open: left of it every sounding is in the map
  curtainAt = 0,
  hinted = null, // place under the pointer, in the list or on the map
  riding = null, // flight along the line: ping, speed, time
  layer = "depth",
  palette = "ocean",
  order = "share",
  tab = "todo", // the list shows places to check, or those with a decision
  stripKind = "profile";

const map = seabed($("stage"), pick, follow, hover);

/* ---------- opening ---------- */
function toast(text, ms = 5000, ...buttons) {
  const hide = () => {
    $("toast").hidden = true;
    toast.act = null;
    if (hinted?.length) glow(null);
  };
  $("toast").replaceChildren(text, ...buttons.map(([name, act, about]) => {
    const b = document.createElement("button");
    b.textContent = name;
    b.onclick = () => (hide(), act());
    if (about) {
      b.onpointerenter = b.onfocus = () => glow(about);
      b.onpointerleave = b.onblur = () => glow(null);
    }
    return b;
  }));
  toast.act = buttons.find(([, , about]) => about)?.[1];
  $("toast").hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(hide, ms);
  $("toast").onpointerenter = () => clearTimeout(toast.timer);
  $("toast").onpointerleave = () => (toast.timer = setTimeout(hide, 2500));
}
function busy(text) {
  $("busy").hidden = !text;
  document.body.classList.toggle("busy", Boolean(text));
  if (text) $("step").textContent = text;
}
function fail(text) {
  busy(null);
  if ((line && !document.body.classList.contains("home")) || document.body.classList.contains("survey")) return toast(text, 9000);
  $("fault").textContent = text;
  $("fault").hidden = false;
}
function stop() {
  reader?.terminate();
  reader = null;
  busy(null);
}
function openFile(file, cell = null) {
  if (!file) return;
  stop();
  menu(false);
  $("fault").hidden = true;
  busy("Reading " + file.name);
  const mine = (reader = new Worker("reader.js?v=16"));
  mine.onmessage = ({ data }) => {
    if (mine !== reader) return;
    if (data.progress) return busy(data.progress);
    mine.terminate();
    reader = null;
    if (data.error) return fail("Cannot open " + file.name + ". " + data.error);
    busy("Looking for places to check");
    prepare(file, data.result, data.soundings);
  };
  mine.onerror = () => {
    if (mine !== reader) return;
    stop();
    fail("Cannot read this file. Check the format or try a smaller line.");
  };
  mine.postMessage({ file, h: cell, adaptive: false });
}
function prepare(file, data, soundings) {
  const next = { file, data, soundings, status: new Map(), undo: [], redo: [] },
    worker = new Worker("relief.js?v=1");
  reader = worker; // so that Cancel also stops this step
  let places;
  worker.onerror = () => {
    if (reader === worker) reader = null;
    worker.terminate();
    fail("Could not draw this line.");
  };
  worker.onmessage = ({ data: reply }) => {
    if (reply.places) return void (places = reply.places);
    if (!places && (!line || helper !== worker)) return void (drawing = false); // the line was closed meanwhile
    if (reply.raw) {
      line.raw = reply.raw;
      if (errorsIn) lift();
      return;
    }
    if (places) {
      reader = null;
      helper?.terminate();
      helper = worker;
      next.places = places;
      places = null;
      show(next, reply.relief);
      return;
    }
    drawing = false;
    line.relief = reply.relief;
    drawn(reply.relief);
  };
  worker.postMessage({ soundings, shape: data.shape, size: data.cell_m, checks: data.checks });
}
function show(next, relief) {
  measure(false);
  curtain(false);
  play(false);
  glow(null);
  leavePing();
  line = next;
  const { data, soundings, places } = line;
  waiting = [];
  drawing = false;
  at = -1;
  spot = null;
  size = "all";
  tab = "todo";
  part = null;
  line.edits = corrections(data, soundings);
  // A group of marks with a clear shape can be a real thing on the seabed.
  for (const s of data.checks?.shapes ?? []) {
    let best = null, near = Infinity;
    for (const p of places) {
      if (p.kind !== "depth" || p.at < s.first || p.at > s.last) continue;
      const away = Math.hypot(soundings.pts[3 * p.main] - s.east, soundings.pts[3 * p.main + 1] - s.north);
      if (away < near) [best, near] = [p, away];
    }
    if (best) best.shaped = true;
  }
  line.state = new Float32Array(soundings.hidden.length);
  map.open({ pts: soundings.pts, shape: data.shape, size: data.cell_m, x0: data.x0, y0: data.y0, cells: data.occupied });
  line.relief = relief;
  envelope();
  map.relief(relief, true);
  contours();
  const kept = restore();
  paint();
  map.points(line.state, stalks());
  map.around(false);
  document.body.classList.remove("home", "survey");
  $("back").hidden = !folder;
  map.night(dark);
  busy(null);
  $("file").textContent = line.name ?? line.file.name;
  $("cell").value = data.cell_m;
  $("height").value = map.tall();
  $("times").textContent = map.tall() + "×";
  document.body.classList.remove("alone");
  $("focus").setAttribute("aria-pressed", false);
  recolour();
  facts();
  $("play").hidden = !flies();
  for (const b of document.querySelectorAll("#menu .line")) b.hidden = false;
  layout();
  map.whole(false);
  view("whole");
  const first = queue().findIndex(open);
  at = first < 0 ? (places.length ? 0 : -1) : places.indexOf(queue()[first]);
  refresh();
  tell("open");
  if (brought.has(data.sha256) && (brought.get(data.sha256).chosen || !kept)) take();
}
// The short tour in tour.js listens to these.
const tell = (what) => dispatchEvent(new Event("line:" + what));
// A new surface takes the place of the drawn one.
function drawn(relief) {
  envelope();
  map.relief(relief, false);
  contours();
  recolour();
  if (line.section) cutAgain();
  refresh();
}
/* ---------- curtain between the map with and without the errors ---------- */
const ends = () => (innerWidth > 700 ? [Math.max(0, left()) + 24, innerWidth - Math.max(0, right()) - 24] : [20, innerWidth - 76]);
function curtain(on) {
  if (on === errorsIn || (on && !line)) return;
  errorsIn = on;
  document.body.classList.toggle("compared", on);
  $("errors").setAttribute("aria-pressed", on);
  tell("curtain");
  if (!on) {
    $("curtain").hidden = true;
    map.curtain(null);
  } else if (line.raw) lift();
  else helper.postMessage({ raw: map.tall() });
}
// The curtain comes in from the right, so that the eye sees what it does.
function lift() {
  const begin = performance.now(), calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  if (line.rough !== line.raw) map.rough((line.rough = line.raw)), recolour();
  $("curtain").hidden = false;
  lift.moving = true;
  draw(ends()[1]);
  requestAnimationFrame(function go() {
    if (!errorsIn || !lift.moving) return;
    const u = calm ? 1 : Math.min(1, (performance.now() - begin) / 1100);
    const [a, b] = ends();
    draw(b + ((a + b) / 2 - b) * (1 - (1 - u) ** 3));
    if (u < 1) requestAnimationFrame(go);
    else lift.moving = false;
  });
}
function draw(x) {
  const [a, b] = ends();
  curtainAt = Math.max(a, Math.min(b, x));
  $("curtain").style.transform = `translateX(${curtainAt}px)`;
  $("curtain").setAttribute("aria-valuenow", Math.round((100 * (curtainAt - a)) / (b - a)));
  map.curtain(curtainAt);
}
$("curtain").onpointerdown = (e) => {
  lift.moving = false;
  $("curtain").setPointerCapture(e.pointerId);
  $("curtain").onpointermove = (m) => draw(m.clientX);
  e.preventDefault();
  $("curtain").focus({ focusVisible: false });
};
$("curtain").onpointerup = $("curtain").onpointercancel = () => ($("curtain").onpointermove = null);
$("curtain").onkeydown = (e) => {
  const by = { ArrowLeft: -24, ArrowRight: 24 }[e.key];
  if (!by) return;
  e.preventDefault();
  e.stopPropagation();
  lift.moving = false;
  draw(curtainAt + by);
};

/* ---------- flight along the line ---------- */
// The track without its small turns, and the direction of travel at each ping.
function route() {
  if (line.route) return line.route;
  const track = line.data.checks.track, n = track.length, half = Math.max(1, Math.round(n / 40)), sum = [[0, 0]];
  for (const [x, y] of track) sum.push([sum.at(-1)[0] + x, sum.at(-1)[1] + y]);
  const at = track.map((_, i) => {
    const k = Math.min(half, i, n - 1 - i), a = sum[i - k], b = sum[i + k + 1];
    return [(b[0] - a[0]) / (2 * k + 1), (b[1] - a[1]) / (2 * k + 1)];
  });
  let way = 0, metres = 0;
  const turn = at.map((p, i) => {
    const a = at[Math.max(0, i - half)], b = at[Math.min(n - 1, i + half)], dx = b[0] - a[0], dy = b[1] - a[1];
    if (i) metres += Math.hypot(p[0] - at[i - 1][0], p[1] - at[i - 1][1]);
    return dx || dy ? (way = Math.atan2(-dx, dy)) : way;
  });
  return (line.route = { at, turn, metres });
}
const flies = () => (line?.data.checks?.track?.length ?? 0) > 20;
function play(on) {
  if (on === Boolean(riding) || (on && !flies())) return;
  document.body.classList.toggle("riding", on);
  $("play").setAttribute("aria-pressed", on);
  $("play").querySelector("use").setAttribute("href", on ? "#i-stop" : "#i-play");
  if (!on) {
    line.rode = riding.ping;
    riding = null;
    glow(null);
    return leavePing();
  }
  if (measuring) measure(false);
  part = null;
  strip();
  map.around(false);
  view(null);
  const { at, metres } = route(), n = at.length, far = Math.max(map.width() * 1.7, map.reach() * 5),
    seconds = Math.max(14, Math.min(60, metres / (far * 0.22)));
  riding = { ping: line.rode > 0 && line.rode < n - 2 ? line.rode : 0, speed: (n - 1) / seconds, far, now: performance.now() };
  requestAnimationFrame(roll);
}
function roll(now) {
  if (!riding) return;
  const { at, turn } = route(), last = at.length - 1, dt = Math.max(0, Math.min(0.1, (now - riding.now) / 1000));
  riding.now = now;
  riding.ping = Math.min(last, riding.ping + riding.speed * dt);
  const i = Math.floor(riding.ping), u = riding.ping - i, a = at[i], b = at[Math.min(last, i + 1)];
  map.ride(a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, turn[i], riding.far, dt);
  map.trace(fanOf(i));
  showPing(i, true);
  // The largest difference near the ship gets a name for a moment.
  const near = last * 0.008 + 1;
  if (!(hinted && !hinted.length && Math.abs(hinted.at - i) <= near * 2)) {
    let best = null;
    for (const p of line.places) if (p.kind === "depth" && open(p) && Math.abs(p.at - i) <= near && !((p.share ?? 0) <= (best?.share ?? 0))) best = p;
    glow(best);
  }
  if (riding.ping >= last) {
    play(false);
    line.rode = 0;
    return whole(false);
  }
  requestAnimationFrame(roll);
}
for (const event of ["pointerdown", "wheel"]) $("stage").addEventListener(event, () => play(false), { passive: true });

/* ---------- places under the pointer ---------- */
const name = (p) =>
  p.kind === "pause" ? p.seconds.toFixed(1) + " s without a ping"
  : p.kind === "shape" ? "Removed at " + p.depth.toFixed(1) + " m"
  : p.expected == null ? p.depth.toFixed(1) + " m, alone"
  : Math.abs(p.depth - p.expected).toFixed(1) + " m " + (p.depth > p.expected ? "deeper" : "shallower");
// Rings on the map around one place, with its name, or around several.
function glow(what) {
  if (what === hinted) return;
  hinted = what;
  const all = !what ? [] : what.length ? what.slice(0, 80) : [what];
  $("halos").replaceChildren(...all.map((p) => {
    const ring = document.createElement("i");
    if (!what.length && p !== line.places[at]) ring.dataset.name = name(p);
    return ring;
  }));
  halos();
}
function halos() {
  if (!hinted || !line) return;
  const all = hinted.length ? hinted : [hinted];
  [...$("halos").children].forEach((ring, i) => {
    const [x, y, z] = map.screen(...spotOf(all[i]));
    ring.style.transform = `translate(${x}px,${y}px)`;
    ring.hidden = z > 1;
  });
}
const spotOf = (p) => (p.kind === "depth" ? [...position(p).slice(0, 2), p.depth] : position(p));
function closest(x, y, near = 18) {
  let best = null;
  for (const p of line.places) {
    const [sx, sy, z] = map.screen(...spotOf(p)), away = Math.hypot(sx - x, sy - y);
    if (z < 1 && away < near) [best, near] = [p, away];
  }
  return best;
}

function recolour() {
  const values = layer === "depth" ? null : line.relief.layers[layer], [name, unit, own] = LAYERS[layer],
    stops = own ?? PALETTES[palette][1];
  let [low, high] = map.range();
  if (values) {
    const known = values.filter((v) => v === v).sort();
    low = 0;
    high = known[Math.floor(0.98 * (known.length - 1))] || 1;
  }
  map.colours(stops, values, low, high, values && line.raw?.layers[layer]);
  if (line.fan) line.fan.image = null;
  $("layerName").textContent = name;
  $("legend").querySelector("i").style.background = gradient(stops);
  const digits = high - low < 4 && layer !== "count" ? 1 : 0, text = (v) => v.toFixed(digits) + (unit === "°" ? unit : unit && " " + unit);
  $("low").textContent = text(low);
  $("mid").textContent = text((low + high) / 2);
  $("high").textContent = text(high);
}
const gradient = (stops) => "linear-gradient(90deg," + stops.map((c) => `rgb(${c})`).join(",") + ")";
function choices() {
  const fill = (host, all, now, set) => host.replaceChildren(...all.map(([id, name, stops]) => {
    const b = document.createElement("button"), i = document.createElement("i");
    i.style.background = gradient(stops);
    b.append(name, i);
    b.setAttribute("aria-pressed", id === now);
    b.onclick = () => { set(id); choices(); if (line) recolour(), strip(); };
    return b;
  }));
  fill($("layerList"), Object.entries(LAYERS).map(([id, [name, , own]]) => [id, name, own ?? PALETTES[palette][1]]), layer, (id) => (layer = id));
  fill($("palettes"), Object.entries(PALETTES).map(([id, [name, stops]]) => [id, name, stops]), palette, (id) => { palette = id; layer = "depth"; });
}
function facts() {
  const { track, ping_time_ms: times, pings } = line.data.checks ?? {},
    parts = [];
  if (track) {
    let metres = 0;
    for (let i = 1; i < track.length; i++)
      metres += Math.hypot(track[i][0] - track[i - 1][0], track[i][1] - track[i - 1][1]);
    if (metres > 0) parts.push(metres < 1000 ? metres.toFixed(0) + " m" : (metres / 1000).toFixed(1) + " km");
  }
  if (times?.length > 1) {
    const s = (times.at(-1) - times[0]) / 1000;
    parts.push(s < 90 ? s.toFixed(0) + " s" : (s / 60).toFixed(0) + " min");
  }
  parts.push(many(pings ?? 0, "ping"));
  parts.push(many(line.soundings.hidden.length, "sounding"));
  $("facts").textContent = parts.join(", ");
}

/* ---------- decisions ---------- */
const key = (p) => p.kind + (p.main ?? p.at),
  open = (p) => !line.status.has(key(p)),
  queue = (kind = size) => {
    const all = line.places.filter(SIZES.find(([id]) => id === kind)[2]);
    if (order === "line") all.sort((a, b) => a.at - b.at);
    if (order === "many") all.sort((a, b) => b.list.length - a.list.length);
    return all;
  };
// The marks that differ from the automatic ones, and what was said about places.
function decided() {
  const ranges = [];
  for (const [i, value] of line.edits.changes().sort((a, b) => a[0] - b[0])) {
    const last = ranges.at(-1);
    if (last && last[2] === value && last[1] === i - 1) last[1] = i;
    else ranges.push([i, i, value]);
  }
  const status = [...line.status].filter(([, value]) => value);
  return { ranges, status, name: line.file.name, done: status.length, all: line.places.length, when: Date.now() };
}
// Kept in this browser under the fingerprint of the file, never sent.
function store() {
  const now = decided();
  try {
    const name = "sonar-integrity:" + line.data.sha256;
    if (now.ranges.length || now.done) localStorage.setItem(name, JSON.stringify({ rule: 1, ...now }));
    else localStorage.removeItem(name);
    line.kept = true;
  } catch {
    if (line.kept !== false) toast("This browser cannot keep your decisions. Save the results before you leave.", 9000);
    line.kept = false;
  }
}
function restore() {
  let kept;
  try {
    kept = JSON.parse(localStorage.getItem("sonar-integrity:" + line.data.sha256));
  } catch {}
  if (!kept?.ranges) return false;
  const n = line.soundings.hidden.length,
    known = new Set(line.places.map(key)),
    changes = [];
  for (const [a, b, value] of kept.ranges)
    for (let i = a; i <= b && i < n; i++) changes.push([i, value ? 1 : 0]);
  line.edits.put(changes);
  for (const [k, value] of kept.status) if (known.has(k)) line.status.set(k, value);
  send(changes);
  toast("Your earlier decisions for this file are back.");
  return true;
}
// Decisions from files, by the SHA-256 of their recording. They wait here until
// that recording is open. The ones chosen by hand replace what this browser keeps,
// the ones found in a folder only fill in where it keeps nothing.
const brought = new Map();
async function bring(files, chosen) {
  let last = null, problem = "";
  for (const file of files) {
    try {
      if (file.size > 64 * 1024 ** 2) throw Error("This file is too large for decisions.");
      const d = readDecisions(await file.text());
      brought.set(d.sha256, { ...d, chosen });
      last = d;
    } catch (e) {
      problem = file.name + ". " + e.message;
    }
  }
  return [last, problem];
}
async function openDecisions(file) {
  const [d, problem] = await bring([file], true);
  if (problem) return fail(problem);
  if (line && line.data.sha256 === d.sha256) return take();
  const text = line ? `These decisions belong to another recording, ${d.name}. Open it and they appear.` : `Decisions for ${d.name} are ready. Now open that recording.`;
  if (line || document.body.classList.contains("survey")) toast(text, 9000);
  else fail(text);
}
// One step, so that Undo brings back what was there.
function take() {
  const d = brought.get(line.data.sha256), { hidden } = line.soundings, known = new Set(line.places.map(key)), goal = new Map();
  brought.delete(line.data.sha256);
  if (d.soundings !== hidden.length) return fail("These decisions do not fit this recording.");
  for (const [i] of line.edits.changes()) goal.set(i, line.edits.first[i]);
  for (const [a, b, value] of d.ranges) for (let i = a; i <= b; i++) goal.set(i, value);
  const changes = [...goal].filter(([i, value]) => hidden[i] !== value), status = d.status.filter(([k]) => known.has(k)),
    names = new Set([...line.status.keys(), ...status.map(([k]) => k)]);
  line.undo.push({ marks: changes.map(([i]) => [i, hidden[i]]), status: [...names].map((k) => [k, line.status.get(k)]), at, spot, spotAt: line.spotAt });
  line.redo = [];
  if (changes.length) line.edits.put(changes);
  line.status = new Map(status);
  after(changes);
  refresh();
  const lost = d.status.length - status.length;
  toast(many(status.length, "decision") + " opened." + (d.rule === ABOUT.rule ? "" : " They were made with another version of the rule." + (lost ? ` ${count(lost)} no longer fit.` : "")), 9000, ["Undo", () => undo()]);
}
function send(changes) {
  waiting.push(...changes);
  clearTimeout(timer);
  timer = setTimeout(function go() {
    if (!waiting.length) return;
    if (drawing) return void (timer = setTimeout(go, 200));
    drawing = true;
    helper.postMessage({ changes: waiting });
    waiting = [];
  }, 350);
}
// Give soundings a mark and places a decision. One call is one step of undo.
function decide(list, value, places, status) {
  const { hidden } = line.soundings,
    changes = [];
  for (const i of list) if (hidden[i] !== value) changes.push([i, value]);
  line.undo.push({
    marks: changes.map(([i]) => [i, hidden[i]]),
    status: places.map((p) => [key(p), line.status.get(key(p))]),
    at, spot, spotAt: line.spotAt,
  });
  line.redo = [];
  if (changes.length) line.edits.put(changes);
  for (const p of places) line.status.set(key(p), status);
  after(changes);
}
function after(changes) {
  store();
  if (changes.length) send(changes);
  paint();
  map.changed();
  map.stalks(stalks());
}
// Take one step back, or forward again. Each way leaves the opposite step.
function undo(from = "undo") {
  const step = line?.[from].pop();
  if (!step) return;
  $("toast").hidden = true;
  toast.act = null;
  const { hidden } = line.soundings;
  line[from === "undo" ? "redo" : "undo"].push({
    marks: step.marks.map(([i]) => [i, hidden[i]]),
    status: step.status.map(([k]) => [k, line.status.get(k)]),
    at: step.at, spot: step.spot, spotAt: step.spotAt,
  });
  if (step.marks.length) line.edits.put(step.marks);
  for (const [k, value] of step.status)
    if (value) line.status.set(k, value);
    else line.status.delete(k);
  ({ at, spot } = step);
  line.spotAt = step.spotAt;
  after(step.marks);
  if (spot == null && at >= 0) go(at);
  else refresh();
}
function answer(status) {
  if (spot != null) {
    const cells = under(spot);
    if (!cells.length) return;
    decide(cells, status === "bad" ? 1 : 0, [], null);
    return refresh();
  }
  const p = line?.places[at];
  if (!p) return;
  if (p.kind !== "depth") decide([], 0, [p], "seen");
  else decide(p.list, status === "bad" ? 1 : 0, [p], status);
  step(1, true);
  said(p, status);
  tell("decide");
}
// Open places that differ the same way, by a similar amount, in the same beams or
// the same pings. A sonar often repeats an error there. The person decides.
function alike(p) {
  if (p.expected == null) return [];
  const { place } = line.fan, { beam } = line.soundings, own = place.get(beam[p.main]), off = p.depth - p.expected,
    found = [[], []];
  for (const o of line.places) {
    if (o === p || o.kind !== "depth" || o.expected == null || !open(o)) continue;
    const times = (o.depth - o.expected) / off;
    if (times < 0.5 || times > 2) continue;
    if (Math.abs(place.get(beam[o.main]) - own) <= 1) found[0].push(o);
    else if (Math.abs(o.at - p.at) <= 2) found[1].push(o);
  }
  return found[0].length >= found[1].length ? [found[0], "beam"] : [found[1], "ping"];
}
function said(p, status) {
  const word = status === "bad" ? "an error" : "seabed", back = ["Undo", () => undo()], [list, where] = p.kind === "depth" ? alike(p) : [];
  if (!(list?.length > 2)) return toast(p.kind === "depth" ? "Set as " + word + "." : "Seen.", 3000, back);
  toast(`Set as ${word}. ${count(list.length)} more like it on the same ${where}.`, 9000, back,
    [`Set all ${count(list.length)} too`, () => {
      decide(list.flatMap((o) => o.list), status === "bad" ? 1 : 0, list, status);
      toast(many(list.length, "place") + " set as " + (status === "bad" ? "errors." : "seabed."), 5000, back);
      if (open(line.places[at])) refresh();
      else step(1, true);
    }, list]);
}
function answerAll(status) {
  const left = queue().filter((p) => p.kind === "depth" && open(p));
  if (!left.length) return;
  decide(left.flatMap((p) => p.list), status === "bad" ? 1 : 0, left, status);
  toast(many(left.length, "place") + (status === "bad" ? " set as errors." : " set as seabed."), 6000, ["Undo", () => undo()]);
  refresh();
}
function paint() {
  const { state, soundings: { hidden }, places, status } = line;
  const auto = line.edits.first;
  for (let i = 0; i < state.length; i++) state[i] = hidden[i] ? (auto[i] ? 1 : 3) : auto[i] ? 2 : 0;
  for (const p of places) {
    if (p.kind !== "depth") continue;
    const s = status.get(key(p));
    if (!s) state[p.main] = 5;
    else for (const i of p.list) state[i] = hidden[i] ? 3 : 2;
  }
  const now = spot == null ? places[at] : null;
  if (now?.kind === "depth" && open(now)) state[now.main] = 4;
}
function stalks() {
  const { pts } = line.soundings, lines = [];
  for (const p of line.places)
    if (p.kind === "depth" && p.expected != null && open(p))
      for (const i of p.list.length < 9 ? p.list : [p.main])
        lines.push([pts[3 * i], pts[3 * i + 1], pts[3 * i + 2], p.expected]);
  return lines;
}

/* ---------- moving between places ---------- */
function position(p) {
  const { pts } = line.soundings;
  return p.kind === "depth"
    ? [pts[3 * p.main], pts[3 * p.main + 1], p.expected ?? p.depth]
    : [p.x, p.y, p.depth ?? (map.range()[0] + map.range()[1]) / 2];
}
function go(i) {
  play(false);
  at = i;
  spot = null;
  const p = line.places[i];
  if (part && (p.at < part[0] || p.at > part[1])) setPart(p.at - (part[1] - part[0]) / 2, part[1] - part[0]);
  paint();
  map.changed();
  map.visit(...position(p), p.kind === "depth" ? p.depth : undefined);
  map.around(soundingsOn);
  view(null);
  refresh();
}
function step(way, undecided = tab === "todo") {
  if (!line) return;
  const all = queue(),
    from = all.indexOf(line.places[at]);
  for (let n = 1; n <= all.length; n++) {
    const p = all[(((from + way * n) % all.length) + all.length) % all.length];
    if (!undecided || open(p)) return go(line.places.indexOf(p));
  }
  if (undecided && !line.places.some(open)) whole(false);
  paint();
  map.changed();
  refresh();
}
function whole(top) {
  if (!line) return;
  play(false);
  map.whole(top);
  map.around(false);
  view(top ? "top" : "whole");
}
function view(id) {
  for (const b of ["whole", "top"]) $(b).setAttribute("aria-pressed", b === id);
}

/* ---------- picking by hand ---------- */
function under(k) {
  const [rows, cols] = line.data.shape, r = Math.floor(k / cols), c = k % cols, { cell } = line.soundings,
    found = [], reach = brush;
  for (let i = 0; i < cell.length; i++)
    if (Math.abs(Math.floor(cell[i] / cols) - r) <= reach && Math.abs((cell[i] % cols) - c) <= reach) found.push(i);
  return found;
}
function pick(x, y) {
  if (!line || document.body.classList.contains("home")) return;
  if (measuring) return ruler(x, y);
  const best = closest(x, y);
  if (best) return go(line.places.indexOf(best));
  const hit = map.hit(x, y);
  if (!hit) return;
  const { data } = line, [rows, cols] = data.shape,
    c = Math.round((hit[0] - data.x0) / data.cell_m), r = Math.round((data.y0 - hit[1]) / data.cell_m);
  if (r < 0 || c < 0 || r >= rows || c >= cols) return;
  spot = r * cols + c;
  line.spotAt = hit;
  paint();
  map.changed();
  map.visit(...hit);
  map.around(true);
  view(null);
  refresh();
}
function measure(on) {
  measuring = on ? [] : null;
  document.body.classList.toggle("measuring", on);
  $("measure").setAttribute("aria-pressed", on);
  $("length").hidden = true;
  map.ruler();
  if (line) (line.section = null), document.body.classList.contains("home") || strip();
  if (on) toast("Click two points on the seabed.");
  else if ($("toast").textContent.startsWith("Click two")) $("toast").hidden = true;
}
function ruler(x, y) {
  const hit = map.hit(x, y);
  if (!hit) return;
  if (measuring.length === 2) measuring = [];
  measuring.push(hit);
  $("length").hidden = measuring.length < 2;
  cutAgain();
  follow();
}
function cutAgain() {
  const [a, b] = measuring;
  line.section = b ? section(a, b) : null;
  map.ruler(line.section?.filter((p) => p[2] != null));
  if (b) {
    const along = Math.hypot(b[0] - a[0], b[1] - a[1]), down = b[2] - a[2];
    $("length").textContent = metres(along) + ", " + Math.abs(down).toFixed(1) + " m " + (down > 0 ? "deeper" : "shallower");
  }
  strip();
}
const metres = (v) => (v < 1000 ? v.toFixed(v < 100 ? 1 : 0) + " m" : (v / 1000).toFixed(2) + " km");
// Seabed depth every half cell between two points: [x, y, depth or null, distance].
function section(a, b) {
  const along = Math.hypot(b[0] - a[0], b[1] - a[1]), n = Math.max(2, Math.min(4000, Math.ceil(along / line.data.cell_m) * 2)), points = [];
  for (let i = 0; i <= n; i++) {
    const x = a[0] + ((b[0] - a[0]) * i) / n, y = a[1] + ((b[1] - a[1]) * i) / n, z = map.level(x, y);
    points.push([x, y, z === z ? z : null, (along * i) / n]);
  }
  return points;
}
// Latitude and longitude, or plain metres when the file has no position.
function where(x, y) {
  const { origin } = line.soundings;
  if (!origin) return x.toFixed(1) + ", " + y.toFixed(1) + " m";
  const { lat2, lon2 } = geodesic.Geodesic.WGS84.Direct(...origin, (Math.atan2(x, y) * 180) / Math.PI, Math.hypot(x, y));
  return Math.abs(lat2).toFixed(5) + "° " + (lat2 < 0 ? "S" : "N") + ", " + Math.abs(lon2).toFixed(5) + "° " + (lon2 < 0 ? "W" : "E");
}
// Ping whose track position is nearest to a point of the map.
function nearest([x, y]) {
  let best = 0, near = Infinity;
  line.data.checks.track.forEach((t, i) => {
    const away = (t[0] - x) ** 2 + (t[1] - y) ** 2;
    if (away < near) [best, near] = [i, away];
  });
  return best;
}
// What is under the pointer.
let pointed = 0;
function hover(x, y) {
  cancelAnimationFrame(pointed);
  if (x == null) {
    $("read").hidden = true;
    if (!riding) glow(null), line && leavePing();
    return;
  }
  pointed = requestAnimationFrame(() => {
    const p = line && !document.body.classList.contains("home") ? map.hit(x, y) : null, { data } = line ?? {};
    if (riding) return;
    const mark = line && !measuring && !document.body.classList.contains("home") ? closest(x, y, 14) : null;
    glow(mark);
    map.canvas.style.cursor = mark ? "pointer" : "";
    $("read").hidden = !p;
    if (!p) return void (line && leavePing());
    if (data.checks?.track && !line.section) showPing(nearest(p), false);
    const k = Math.round((data.y0 - p[1]) / data.cell_m) * data.shape[1] + Math.round((p[0] - data.x0) / data.cell_m),
      { slope, count: n } = (errorsIn && line.raw && x < curtainAt ? line.raw : line.relief).layers, big = document.createElement("b");
    big.textContent = p[2].toFixed(1) + " m";
    $("read").replaceChildren(big, where(p[0], p[1]) + "\n" + (slope[k] === slope[k] ? slope[k].toFixed(0) + "° steep, " : "") + many(n[k] || 0, "sounding") + " in this cell");
  });
}
// Labels follow their place while the camera moves.
function follow() {
  if (!line || document.body.classList.contains("home")) return pin();
  const put = (el, x, y, z) => {
    const [a, b, c] = map.screen(x, y, z), flip = a + el.offsetWidth + 24 > innerWidth - right();
    el.style.transform = `translate(${Math.round(flip ? a - el.offsetWidth - 16 : a + 16)}px,${Math.round(b - el.offsetHeight / 2)}px)`;
    el.style.visibility = c > 1 || b < 60 || b > innerHeight || a < left() ? "hidden" : "";
  };
  const p = spot == null ? line.places[at] : null;
  if (p && !$("tag").hidden) {
    const [x, y] = position(p);
    put($("tag"), x, y, p.depth ?? position(p)[2]);
  }
  halos();
  compass();
  if (measuring?.length === 2) {
    const [a, b] = measuring;
    put($("length"), (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2);
  }
}

function compass() {
  const { az, metre } = map.look(), p = 10 ** Math.floor(Math.log10(metre * 100)),
    step = [5, 2, 1].map((k) => k * p).find((v) => v <= metre * 100);
  $("north").firstElementChild.style.transform = `rotate(${az}rad)`;
  $("ruler").lastElementChild.style.width = step / metre + "px";
  $("ruler").firstElementChild.textContent = step < 1000 ? step + " m" : step / 1000 + " km";
}

/* ---------- words and drawings ---------- */
function refresh() {
  if (!line) return;
  const { places, soundings, data, status } = line,
    left = places.filter(open).length,
    marked = soundings.hidden.reduce((a, v) => a + v, 0),
    changed = line.edits.changed(),
    p = spot == null ? places[at] : null;
  const big = document.createElement("b");
  big.textContent = count(left);
  $("verdict").replaceChildren(...(left ? [big, (left === 1 ? "place" : "places") + " to check"] : [places.length ? "All checked" : "Nothing stands out"]));
  $("sub").textContent = !places.length
    ? "No mark among " + many(soundings.hidden.length, "sounding") + ". Small or steady errors can still be present."
    : left
      ? ""
      : count(marked) + " of " + count(soundings.hidden.length) + " soundings stay out of the map.";
  progress();
  const all = queue();
  $("count").textContent = spot != null ? "Your own selection" : p ? "Place " + count(all.indexOf(p) + 1) + " of " + count(all.length) : "";
  $("redo").disabled = !line.redo.length;
  $("finish").hidden = !places.length || left > 0 || spot != null;
  $("nextFile").hidden = !following();
  $("finishText").textContent = many(marked, "sounding") + (marked === 1 ? " stays" : " stay") + " out. You changed " + many(changed, "automatic mark") + ".";
  $("undo").disabled = !line.undo.length;
  $("prev").disabled = $("next").disabled = !places.length;
  $("acrossBox").hidden = $("alongBox").hidden = p?.kind !== "depth";
  $("numbers").replaceChildren();
  $("act").hidden = !p && spot == null;
  const single = p && p.kind !== "depth";
  $("seen").hidden = !single;
  $("good").hidden = $("bad").hidden = Boolean(single);
  $("tag").hidden = !p || p.kind !== "depth";
  $("act").classList.toggle("own", spot != null);
  const [, cols] = data.shape;
  if (spot == null) map.outline();
  else map.outline(data.x0 + (spot % cols) * data.cell_m, data.y0 - Math.floor(spot / cols) * data.cell_m, line.spotAt[2], (brush + 0.5) * data.cell_m);
  if (spot != null) {
    const list = under(spot);
    let low = Infinity, high = -Infinity, on = 0;
    for (const i of list) {
      low = Math.min(low, soundings.pts[3 * i + 2]);
      high = Math.max(high, soundings.pts[3 * i + 2]);
      on += soundings.hidden[i];
    }
    const wide = (2 * brush + 1) * data.cell_m;
    $("title").textContent = list.length ? many(list.length, "sounding") + " here" : "No soundings here";
    $("text").textContent = list.length
      ? `${low.toFixed(1)} to ${high.toFixed(1)} m, ${count(on)} marked. Area ${+wide.toFixed(2)} × ${+wide.toFixed(2)} m, change with [ and ].`
      : "Click another place on the seabed.";
    $("good").disabled = !on;
    $("bad").disabled = on === list.length;
  } else {
    $("good").disabled = $("bad").disabled = false;
    if (!p) {
      $("title").textContent = "No places to check";
      $("text").textContent = "Click the seabed to look at soundings yourself.";
    } else words(p);
  }
  sizes();
  list();
  strip();
  if (p?.kind === "depth") {
    why($("across"), p, p.slice);
    why($("along"), p, p.along);
  }
  layout();
  follow();
  line.changed = changed;
}
function words(p) {
  const times = line.data.checks?.ping_time_ms,
    when = times?.[p.at] != null ? ", " + clock(times[p.at]) : "",
    near = "near ping " + p.ping + when;
  if (p.kind === "pause") {
    $("title").textContent = "No ping for " + p.seconds.toFixed(1) + " s";
    $("text").textContent = `The sonar moved ${p.metres.toFixed(0)} m in this time, ${near}.`;
  } else if (p.kind === "shape") {
    $("title").textContent = "Removed, but has a shape";
    $("text").textContent = `${many(p.soundings, "sounding")} at ${p.depth.toFixed(1)} m, where the kept ones read ${p.kept.toFixed(1)} m. May be real seabed, ${near}.`;
  } else {
    const off = p.expected == null ? null : p.depth - p.expected;
    $("title").textContent = off == null
      ? "Unusual depth, " + p.depth.toFixed(1) + " m"
      : (off > 0 ? "deeper" : "shallower") + " than the seabed around it";
    if (off != null) {
      const big = document.createElement("b");
      big.textContent = Math.abs(off).toFixed(1) + " m";
      $("title").prepend(big, " ");
    }
    $("text").textContent = (off == null ? "Too few soundings around it to compare." : "") +
      (p.shaped ? " This group has a shape and may be real." : "");
    const share = off == null ? "" : ", " + (100 * p.share).toFixed(p.share < 0.1 ? 1 : 0) + "% off";
    const [x, y] = position(p), facts = [["Here", p.depth.toFixed(1) + " m" + share], ["Around it", off == null ? "Unknown" : p.expected.toFixed(1) + " m"],
      ["Soundings", count(p.list.length)], ["Ping", count(p.ping) + when]];
    $("numbers").replaceChildren(...facts.map(([name, value]) => {
      const box = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
      dt.textContent = name;
      dd.textContent = value;
      box.append(dt, dd);
      box.title = name === "Ping" ? where(x, y) : "";
      return box;
    }));
    $("tag").textContent = p.depth.toFixed(1) + " m here" + (off == null ? "" : ", " + p.expected.toFixed(1) + " m around it");
  }
}
function why(svg, p, row) {
  const { pts, hidden } = line.soundings, W = svg.clientWidth || 320, H = svg.clientHeight || 104,
    ids = row.map((i, n) => [i, n]).filter(([i]) => i >= 0);
  if (!ids.length) return void svg.replaceChildren();
  const depth = (i) => pts[3 * i + 2], z = ids.map(([i]) => depth(i)).concat(p.expected ?? []),
    lo = z.reduce((a, b) => Math.min(a, b)), hi = z.reduce((a, b) => Math.max(a, b)),
    span = Math.max(hi - lo, p.depth * 0.01), from = (lo + hi - span) / 2,
    x = (n) => 8 + (n * (W - 16)) / Math.max(1, row.length - 1), y = (v) => 20 + ((v - from) * (H - 40)) / span,
    own = ids.find(([i]) => i === p.main), px = own ? x(own[1]) : W / 2, py = y(p.depth), ends = px > W * 0.62;
  let path = "", last = -9, dots = "";
  const auto = line.edits.first;
  for (const [i, n] of ids) {
    if (auto[i]) {
      if (i !== p.main) dots += `<circle cx="${x(n)}" cy="${y(depth(i))}" r="3" fill="var(--mark)"/>`;
      continue;
    }
    path += (n - last > 4 ? "M" : "L") + x(n).toFixed(1) + " " + y(depth(i)).toFixed(1);
    last = n;
    dots += `<circle cx="${x(n)}" cy="${y(depth(i))}" r="1.8" fill="var(--sea)"/>`;
  }
  const side = `x="${ends ? px - 11 : px + 11}" text-anchor="${ends ? "end" : "start"}"`;
  let mark = "";
  if (p.expected != null) {
    const ey = y(p.expected), up = py >= ey;
    mark = `<line x1="${px}" x2="${px}" y1="${py}" y2="${ey}" stroke="var(--mark)" stroke-width="1.5" stroke-dasharray="3 3"/>` +
      `<circle cx="${px}" cy="${ey}" r="4" fill="var(--solid)" stroke="var(--sea)" stroke-width="2"/>` +
      `<text ${side} y="${Math.max(11, Math.min(H - 2, ey + (up ? -10 : 18)))}">around it ${p.expected.toFixed(1)} m</text>`;
  }
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = `<path d="${path}" fill="none" stroke="var(--sea)" stroke-width="1.2"/>${dots}${mark}` +
    `<circle cx="${px}" cy="${py}" r="5.5" fill="var(--mark)"/><text class="own" ${side} y="${py + (p.expected != null && p.depth < p.expected ? -8 : 17)}">${p.depth.toFixed(1)} m</text>`;
}
function sizes() {
  const buttons = [];
  for (const [id, name] of SIZES) {
    const all = queue(id);
    if (id !== "all" && !all.length) continue;
    const b = document.createElement("button"), n = document.createElement("b");
    n.textContent = count(all.filter(open).length);
    b.append(name + " ", n);
    b.setAttribute("aria-pressed", id === size);
    b.onclick = () => {
      size = id;
      const first = queue().find(open) ?? queue()[0];
      if (first && !queue().includes(line.places[at])) go(line.places.indexOf(first));
      else refresh();
    };
    buttons.push(b);
  }
  $("sizes").replaceChildren(...buttons);
  $("sizes").hidden = buttons.length < 3;
  const all = queue(), left = all.filter(open).length;
  for (const [id, n] of [["todo", left], ["done", all.length - left]]) {
    $(id).setAttribute("aria-pressed", tab === id);
    $(id).querySelector("b").textContent = count(n);
  }
  const rest = all.filter((p) => p.kind === "depth" && open(p)).length;
  $("all").hidden = rest < 2 || tab === "done";
  $("allText").textContent = `All ${count(rest)} left here are`;
}
// Bar of the work done so far, one colour for each decision.
function progress() {
  const n = { bad: 0, good: 0, seen: 0 }, all = line.places.length;
  for (const p of line.places) if (!open(p)) n[line.status.get(key(p))]++;
  for (const k in n) $("bar").querySelector("." + k).style.width = all ? (100 * n[k]) / all + "%" : "0";
  $("split").replaceChildren(...[["bad", n.bad, "error", "errors"], ["good", n.good, "seabed", "seabed"], ["seen", n.seen, "seen", "seen"]]
    .filter(([k, v]) => k !== "seen" || v)
    .map(([k, v, one, more]) => {
      const s = document.createElement("span");
      s.className = k;
      s.textContent = count(v) + " " + (v === 1 ? one : more);
      return s;
    }));
}
// A small drawing of the soundings beside a place, so that the list shows shapes.
function spark(p) {
  if (p.spark != null) return p.spark;
  const { pts } = line.soundings, auto = line.edits.first,
    ids = p.slice?.map((i, n) => [i, n]).filter(([i]) => i >= 0) ?? [];
  if (ids.length < 3) return (p.spark = "");
  let lo = Infinity, hi = -Infinity;
  for (const [i] of ids) (lo = Math.min(lo, pts[3 * i + 2])), (hi = Math.max(hi, pts[3 * i + 2]));
  const span = Math.max(hi - lo, p.depth * 0.02), from = (lo + hi - span) / 2,
    x = (n) => (3 + (n * 58) / Math.max(1, p.slice.length - 1)).toFixed(1), y = (i) => (4 + ((pts[3 * i + 2] - from) * 20) / span).toFixed(1);
  let path = "", dots = "", last = -9;
  for (const [i, n] of ids) {
    if (auto[i]) dots += `<circle cx="${x(n)}" cy="${y(i)}" r="${i === p.main ? 2.6 : 1.3}"/>`;
    else {
      path += (n - last > 4 ? "M" : "L") + x(n) + " " + y(i);
      last = n;
    }
  }
  return (p.spark = `<path d="${path}"/>${dots}`);
}
function list() {
  const now = spot == null ? line.places[at] : null, all = queue().filter((p) => (tab === "todo" ? p === now || open(p) : !open(p))),
    middle = Math.max(0, all.indexOf(now)), from = Math.max(0, Math.min(middle - LONGEST / 2, all.length - LONGEST)), rows = [];
  let band = null;
  for (const p of all.slice(from, from + LONGEST)) {
    // Sorted by size, the list gets a heading for each group.
    if (order === "share" && size === "all") {
      const next = SIZES.slice(1).find(([, , is]) => is(p));
      if (next !== band) {
        const head = document.createElement("li");
        head.className = "band";
        head.textContent = { large: "5% of the depth or more", middle: "2 to 5% of the depth", small: "Under 2% of the depth", pause: "Pauses", shape: "Removed groups" }[next[0]];
        rows.push(head);
        band = next;
      }
    }
    const li = document.createElement("li"), b = document.createElement("button"), text = document.createElement("span"),
      title = document.createElement("b"), more = document.createElement("small"), s = line.status.get(key(p));
    li.className = s ?? (p.kind === "pause" ? "pause" : "");
    if (p === now) li.setAttribute("aria-current", "true");
    title.textContent = name(p);
    more.textContent = (s ? { good: "Seabed", bad: "Error", seen: "Seen" }[s] : p.kind === "depth" ? many(p.list.length, "sounding") : "Look") + ", ping " + p.ping;
    text.append(title, more);
    li.onpointerenter = () => { glow(p); if (line.data.checks && !line.section) showPing(p.at, false); };
    li.onpointerleave = () => { glow(null); leavePing(); };
    b.append(document.createElement("i"), text);
    const drawing = spark(p);
    if (drawing) b.insertAdjacentHTML("beforeend", `<svg viewBox="0 0 64 28" aria-hidden="true">${drawing}</svg>`);
    b.onclick = () => { document.body.classList.remove("listed"); go(line.places.indexOf(p)); };
    li.append(b);
    if (p.kind === "depth" && !s) {
      const quick = document.createElement("div");
      for (const [status, label] of [["good", "Seabed"], ["bad", "Error"]]) {
        const q = document.createElement("button");
        q.textContent = label;
        q.className = status;
        q.onclick = () => {
          const own = p === line.places[at] && spot == null;
          decide(p.list, status === "bad" ? 1 : 0, [p], status);
          if (own) step(1, true);
          else refresh();
          said(p, status);
        };
        quick.append(q);
      }
      li.append(quick);
    }
    rows.push(li);
  }
  if (!rows.length) {
    const note = document.createElement("p");
    note.textContent = tab === "todo" ? "Nothing left to check here." : "Your decisions will be listed here.";
    rows.push(note);
  }
  const old = $("list").scrollTop;
  $("list").replaceChildren(...rows);
  if (all.length > LONGEST) {
    const note = document.createElement("p");
    note.textContent = `Showing ${LONGEST} of ${count(all.length)}. The arrows go through all of them.`;
    $("list").append(note);
  }
  // Move the list only when the place in view is outside it.
  $("list").scrollTop = old;
  const row = $("list").querySelector("[aria-current]");
  if (row) {
    const top = row.offsetTop - $("list").offsetTop, high = $("list").clientHeight;
    if (top < old + 34 || top + row.offsetHeight > old + high) $("list").scrollTop = top - high * 0.35;
  }
}

/* ---------- the strip below the map ---------- */
// Shallowest and deepest kept sounding of every ping, and where its soundings begin.
function envelope() {
  const { pts, hidden, row, beam } = line.soundings, n = line.data.checks?.ping_depth_m.length ?? 0,
    low = new Float32Array(n).fill(NaN), high = new Float32Array(n).fill(NaN), begin = new Int32Array(n + 1).fill(-1);
  // Beam numbers of a file may have gaps. The drawing uses their order.
  const place = line.fan?.place ?? new Map([...new Set(beam)].sort((a, b) => a - b).map((v, i) => [v, i]));
  for (let i = 0; i < row.length; i++) {
    const r = row[i], z = pts[3 * i + 2];
    if (begin[r] < 0) begin[r] = i;
    if (hidden[i]) continue;
    if (!(low[r] <= z)) low[r] = z;
    if (!(high[r] >= z)) high[r] = z;
  }
  line.fan = { low, high, begin, place, beams: place.size, image: null };
}
// Every sounding of the line: pings from left to right, beams from top to bottom.
function swath() {
  const { fan, soundings: { pts, hidden, row, beam } } = line, n = fan.low.length;
  if (fan.image) return fan.image;
  const wide = Math.min(n, 8192), tall = Math.min(1024, fan.beams), sheet = Object.assign(document.createElement("canvas"), { width: wide, height: tall }),
    pen = sheet.getContext("2d"), image = pen.createImageData(wide, tall), stops = PALETTES[palette][1], [low, high] = map.range();
  for (let i = 0; i < row.length; i++) {
    const x = Math.floor((row[i] * wide) / n), y = Math.floor((fan.place.get(beam[i]) * tall) / fan.beams), k = 4 * (y * wide + x);
    if (hidden[i]) image.data.set([240, 74, 18, 255], k);
    else if (image.data[k + 3] !== 255) {
      const t = Math.max(0, Math.min(3.999, ((pts[3 * i + 2] - low) / (high - low)) * 4)), a = Math.floor(t), u = t - a;
      for (let c = 0; c < 3; c++) image.data[k + c] = stops[a][c] + (stops[a + 1][c] - stops[a][c]) * u;
      image.data[k + 3] = 254; // a mark may still be drawn over it
    }
  }
  pen.putImageData(image, 0, 0);
  return (fan.image = sheet);
}
const GUTTER = 50, // room for the depth scale
  neat = (v) => { const p = 10 ** Math.floor(Math.log10(v)); return (v / p > 5 ? 10 : v / p > 2 ? 5 : v / p > 1 ? 2 : 1) * p; };
let part = null, // first and last ping in the strip, or null for all
  dragging = null;
function frameOf() {
  const n = line.section?.length ?? line.data.checks?.ping_depth_m.length ?? 0, [a, b] = (!line.section && part) || [0, Math.max(1, n - 1)],
    W = $("strip").clientWidth, H = $("strip").clientHeight, scale = (W - GUTTER - 8) / (b - a);
  return { n, a, b, W, H, x: (i) => GUTTER + (i - a) * scale, i: (x) => a + (x - GUTTER) / scale };
}
function strip() {
  const c = line.data.checks, svg = $("strip"), cut = line.section, { n, a, b, W, H, x } = frameOf(), flat = stripKind === "swath" && !cut;
  $("stripName").textContent = cut ? "Section, " + metres(cut.at(-1)[3]) : "Along the line";
  $("kinds").hidden = Boolean(cut);
  $("profile").setAttribute("aria-pressed", !flat);
  $("beams").setAttribute("aria-pressed", flat);
  $("facts").hidden = Boolean(cut);
  $("allPings").hidden = Boolean(cut) || !part;
  $("saveSection").hidden = $("closeSection").hidden = !cut;
  const sheet = $("swath"), pen = sheet.getContext("2d");
  sheet.hidden = !flat;
  if (!n || !W) return void svg.replaceChildren();
  const floor = H - 20, depths = cut ? cut.map((p) => p[2]) : c.ping_depth_m, from = Math.max(0, Math.floor(a)), to = Math.min(n - 1, Math.ceil(b)),
    waiting = cut ? [] : line.places.filter((p) => open(p) && p.at >= from && p.at <= to), now = cut || spot != null ? null : line.places[at];
  let out = "", ticks = "";
  // Depths in view: the seabed, and marked soundings up to the same distance again.
  let low = Infinity, high = -Infinity;
  for (let i = from; i <= to; i++) {
    const p = cut ? depths[i] : line.fan.low[i], q = cut ? depths[i] : line.fan.high[i];
    if (p != null && p === p) (low = Math.min(low, p)), (high = Math.max(high, q));
  }
  if (low > high) [low, high] = map.range();
  const room = Math.max(high - low, 0.2);
  if (!cut) for (const p of waiting) if (p.kind === "depth") (low = Math.min(low, Math.max(p.depth, map.range()[0] - room))), (high = Math.max(high, Math.min(p.depth, map.range()[1] + room)));
  const y = (z) => 8 + ((Math.max(low, Math.min(high, z)) - low) * (floor - 14)) / Math.max(high - low, 0.1),
    beamY = (v) => 4 + ((line.fan.place.get(v) + 0.5) * (floor - 6)) / line.fan.beams;
  // Scale at the left and below.
  if (flat) {
    out += `<text x="${GUTTER - 8}" y="14" text-anchor="end">beam 1</text><text x="${GUTTER - 8}" y="${floor}" text-anchor="end">${line.fan.beams}</text>`;
  } else {
    const every = neat((high - low) / 3);
    for (let z = Math.ceil(low / every) * every; z <= high; z += every)
      out += `<path d="M${GUTTER} ${y(z).toFixed(1)}H${W - 8}" class="rule"/><text x="${GUTTER - 8}" y="${(y(z) + 4).toFixed(1)}" text-anchor="end">${+z.toFixed(2)} m</text>`;
  }
  const label = (i, text) => {
    const at = x(i);
    if (at < GUTTER + 24 || at > W - 30) return;
    ticks += `<path d="M${at.toFixed(1)} ${floor}v4" class="tick"/><text x="${at.toFixed(1)}" y="${H - 3}" text-anchor="middle">${text}</text>`;
  };
  const slots = Math.max(2, Math.floor(W / 150));
  if (cut) {
    const end = cut.at(-1)[3], every = neat(end / slots);
    for (let d = every; d < end; d += every) label((d / end) * (n - 1), metres(d).replace(".00", "").replace(".0 ", " "));
  } else if (c.ping_time_ms) {
    const t = c.ping_time_ms, total = (t[to] - t[from]) / 1000, every = [1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200].find((v) => total / v <= slots) ?? 14400;
    for (let i = from + 1; i <= to; i++)
      if (Math.floor(t[i] / 1000 / every) > Math.floor(t[i - 1] / 1000 / every)) label(i, clock(Math.floor(t[i] / 1000 / every) * every * 1000).slice(0, every < 60 ? 8 : 5));
  } else {
    const every = Math.max(1, neat((b - a) / slots));
    for (let i = Math.ceil(from / every) * every; i <= to; i += every) label(i, "ping " + i);
  }
  if (flat) {
    const dpr = Math.min(2, devicePixelRatio), image = swath(), k = image.width / n;
    sheet.width = W * dpr;
    sheet.height = H * dpr;
    pen.imageSmoothingEnabled = (b - a) * k > W * dpr;
    pen.drawImage(image, a * k, 0, Math.max(1, (b - a) * k), image.height, GUTTER * dpr, 4 * dpr, (W - GUTTER - 8) * dpr, (floor - 6) * dpr);
    // Of the places that would cover each other, the largest difference is drawn.
    const cells = new Map();
    for (const p of waiting) {
      if (p.kind !== "depth") { out += `<rect x="${(x(p.at) - 1).toFixed(1)}" y="4" width="2" height="${floor - 4}" class="pause"/>`; continue; }
      const k = Math.round(x(p.at) / 12) + ":" + Math.round(beamY(line.soundings.beam[p.main]) / 12), old = cells.get(k);
      if (!old || (p.share ?? 0) > (old.share ?? 0)) cells.set(k, p);
    }
    for (const p of cells.values()) out += `<circle cx="${x(p.at).toFixed(1)}" cy="${beamY(line.soundings.beam[p.main]).toFixed(1)}" r="2.6" class="mark dot"/>`;
  } else {
    // One step of the drawing covers one or more pings.
    const every = Math.max(1, Math.floor((to - from) / (W - GUTTER)));
    let path = "", ground = "", top = "", bottom = "", band = "", on = false, end = 0;
    const close = () => {
      if (on) (ground += `L${end} ${floor}Z`), (band += top + bottom + "Z");
      on = false;
    };
    for (let i = from; i <= to; i += every) {
      const z = depths[i];
      if (z == null) { close(); continue; }
      const px = x(i).toFixed(1), step = px + " " + y(z).toFixed(1);
      let p = Infinity, q = -Infinity;
      if (!cut) for (let k = i; k < Math.min(n, i + every); k++) (p = Math.min(p, line.fan.low[k] || p)), (q = Math.max(q, line.fan.high[k] || q));
      if (p > q) p = q = z;
      if (!on) (top = `M${px} ${y(p).toFixed(1)}`), (bottom = `L${px} ${y(q).toFixed(1)}`);
      else (top += `L${px} ${y(p).toFixed(1)}`), (bottom = `L${px} ${y(q).toFixed(1)}` + bottom);
      path += (on ? "L" : "M") + step;
      ground += on ? "L" + step : `M${px} ${floor}L${step}`;
      on = true;
      end = px;
    }
    close();
    const stops = PALETTES[palette][1], [r0, r1] = map.range();
    out = `<defs><linearGradient id="bed" gradientUnits="userSpaceOnUse" x2="0" y1="${y(Math.max(low, r0))}" y2="${Math.max(y(Math.max(low, r0)) + 1, y(Math.min(high, r1)))}">${stops.map((s, i) => `<stop offset="${i / 4}" stop-color="rgb(${s})"/>`).join("")}</linearGradient></defs>` +
      `<path d="${ground}" fill="url(#bed)" opacity=".3"/>` + out + `<path d="${band}" fill="url(#bed)" opacity=".55"/><path d="${path}" class="bed"/>`;
    // Of the places that fall on the same few pixels, the largest difference is drawn.
    const bins = new Map();
    for (const p of waiting) {
      if (p.kind === "pause") { out += `<rect x="${(x(p.at) - 1).toFixed(1)}" y="4" width="2" height="${floor - 4}" class="pause"/>`; continue; }
      const k = Math.round(x(p.at) / 4), old = bins.get(k);
      if (!old || (p.share ?? 0) > (old.share ?? 0)) bins.set(k, p);
    }
    for (const p of bins.values()) {
      const px = x(p.at).toFixed(1);
      out += `<path d="M${px} ${y(p.expected ?? depths[p.at] ?? p.depth).toFixed(1)}V${y(p.depth).toFixed(1)}" class="stem"/><circle cx="${px}" cy="${y(p.depth).toFixed(1)}" r="2.8" class="mark"/>`;
    }
  }
  if (now && now.at >= from && now.at <= to) {
    const px = x(now.at), py = flat ? (now.kind === "depth" ? beamY(line.soundings.beam[now.main]) : floor / 2) : y(now.kind === "depth" ? now.depth : depths[now.at] ?? low);
    out += `<path d="M${px} 0V${floor}" class="now"/><circle cx="${px}" cy="${py}" r="6" class="ring${open(now) ? "" : " done"}"/>`;
  }
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = out + `<path d="M${GUTTER} ${floor}H${W - 8}" class="tick"/>` + ticks;
}
function zoomStrip(f, middle) {
  if (!line || line.section) return;
  const { n, a, b } = frameOf(), wide = Math.max(12, Math.min(n - 1, (b - a) * f)), u = (middle - a) / (b - a);
  setPart(middle - u * wide, wide);
}
function setPart(from, wide) {
  const n = line.data.checks.ping_depth_m.length;
  from = Math.max(0, Math.min(n - 1 - wide, from));
  part = wide >= n - 1.5 ? null : [from, from + wide];
  strip();
}
// The ping under the pointer, in the strip and on the map.
function showPing(i, note) {
  const cut = line.section, c = line.data.checks, { x, W } = frameOf(), box = $("hint"), z = cut ? cut[i][2] : c.ping_depth_m[i];
  $("cursor").hidden = false;
  $("cursor").style.transform = `translateX(${x(i)}px)`;
  $("cursor").style.visibility = x(i) < GUTTER || x(i) > W ? "hidden" : "";
  box.hidden = !note;
  if (note) {
    box.textContent = (z == null ? "no depth" : z.toFixed(1) + " m") + ", " + (cut ? metres(cut[i][3]) : "ping " + i + (c.ping_time_ms ? ", " + clock(c.ping_time_ms[i]) : ""));
    box.style.transform = `translateX(${Math.max(0, Math.min(W - box.offsetWidth, x(i) - box.offsetWidth / 2))}px)`;
  }
}
// The kept soundings of one ping.
function fanOf(i) {
  const { begin } = line.fan, { row, pts, hidden } = line.soundings, fan = [];
  for (let k = begin[i]; k >= 0 && k < row.length && row[k] === i; k++) if (!hidden[k]) fan.push([pts[3 * k], pts[3 * k + 1], pts[3 * k + 2]]);
  return fan;
}
function leavePing() {
  if (riding) return;
  $("cursor").hidden = $("hint").hidden = true;
  if (line) map.trace();
}
const over = (e) => {
  const box = $("strip").getBoundingClientRect(), { n, i } = frameOf();
  return [Math.max(0, Math.min(n - 1, Math.round(i(e.clientX - box.left)))), e.clientX - box.left, e.clientY - box.top];
};
$("strip").onpointerdown = (e) => {
  if (!line) return;
  $("strip").setPointerCapture(e.pointerId);
  dragging = { x: e.clientX, from: frameOf().a, moved: false };
};
$("strip").onpointermove = (e) => {
  if (!line) return;
  if (dragging && !line.section) {
    const { a, b, W } = frameOf(), by = e.clientX - dragging.x;
    if (Math.abs(by) > 4) dragging.moved = true;
    if (dragging.moved && part && !riding) return setPart(dragging.from - (by * (b - a)) / (W - GUTTER - 8), b - a), leavePing();
  }
  if (riding) return;
  const [i] = over(e);
  showPing(i, true);
  if (line.section) return void map.trace([line.section[i], line.section[i]].filter((p) => p[2] != null));
  map.trace(fanOf(i));
};
$("strip").onpointerup = (e) => {
  const moved = dragging?.moved;
  dragging = null;
  if (moved || !line || line.section) return;
  if (riding) return void (riding.ping = over(e)[0]);
  const [, px, py] = over(e), { x, H } = frameOf(), { place, beams } = line.fan, flat = stripKind === "swath";
  let best = null, near = Infinity;
  for (const p of queue()) {
    const dy = flat && p.kind === "depth" ? 4 + (place.get(line.soundings.beam[p.main]) * (H - 26)) / beams - py : 0, away = Math.hypot(x(p.at) - px, dy);
    if (away < near) [best, near] = [p, away];
  }
  if (best) go(line.places.indexOf(best));
};
$("strip").onpointercancel = () => (dragging = null);
$("strip").onpointerleave = leavePing;
$("strip").addEventListener("wheel", (e) => {
  if (!line) return;
  e.preventDefault();
  if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
    const { a, b, W } = frameOf();
    if (part) setPart(a + (e.deltaX * (b - a)) / W, b - a);
  } else zoomStrip(Math.exp(e.deltaY * 0.0014), over(e)[0]);
}, { passive: false });
$("allPings").onclick = $("strip").ondblclick = () => { part = null; if (line) strip(); };
for (const [id, kind] of [["profile", "profile"], ["beams", "swath"]]) $(id).onclick = () => { stripKind = kind; strip(); };
for (const id of ["todo", "done"]) $(id).onclick = () => { tab = id; $("list").scrollTop = 0; refresh(); };
$("drawer").onclick = () => document.body.classList.toggle("listed");
$("closeSection").onclick = () => measure(false);
$("saveSection").onclick = () => {
  save(new Blob(["distance_m,depth_m,x_m,y_m\n" + line.section.map(([x, y, z, d]) => [d.toFixed(2), z?.toFixed(3) ?? "", x.toFixed(2), y.toFixed(2)].join(",")).join("\n") + "\n"], { type: "text/csv" }), line.file.name + ".section.csv");
  toast("Saved the section.");
};
function contours() {
  const v = $("contours").value;
  map.contours(v === "auto" ? null : +v);
}
$("contours").onchange = contours;
$("order").onchange = () => { order = $("order").value; refresh(); };

/* ---------- saving and comparing ---------- */
function save(blob, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
// Positions are converted in a worker so that a large file does not block the page.
function write(marked, first, ending, done) {
  const worker = new Worker("reader.js?v=16"), { file, soundings } = line,
    end = (text) => { worker.terminate(); toast(text); };
  toast("Writing the file", 60000);
  worker.onmessage = ({ data }) => {
    if (data.error) return end(data.error);
    save(data.text, file.name + ending);
    end(done);
  };
  worker.onerror = () => end("Could not write the file.");
  worker.postMessage({ soundings, marked, first });
}
$("save").onclick = () => {
  const left = line.places.filter((p) => p.kind === "depth" && open(p)).length,
    marked = line.soundings.hidden.some(Boolean);
  $("left").textContent = left
    ? many(left, "place") + (left === 1 ? " is" : " are") + " not checked yet. Their marks count as errors until you decide."
    : "Every marked place has your decision.";
  $("saveMarked").disabled = !marked;
  $("saveChanges").disabled = !line.edits.changed();
  $("saveList").disabled = !line.places.length;
  $("saveDecisions").disabled = !line.edits.changed() && !line.status.size;
  $("results").showModal();
};
$("saveClean").onclick = () => write(false, undefined, ".clean.xyz", "Saved the depths without the marked soundings.");
$("saveMarked").onclick = () => write(true, undefined, ".marked.csv", "Saved the marked soundings.");
$("saveChanges").onclick = () => write(true, line.edits.first, ".changes.csv", "Saved the soundings you changed.");
$("saveDecisions").onclick = () => {
  const { data: { sha256 }, soundings } = line;
  save(new Blob([writeDecisions({ ...decided(), sha256, soundings: soundings.hidden.length, tool: ABOUT.version, rule: ABOUT.rule })], { type: "application/json" }), line.file.name + ".decisions.json");
  toast("Saved your decisions. Open this file together with the recording to go on.", 7000);
};
$("saveList").onclick = () => {
  const times = line.data.checks?.ping_time_ms, rows = ["kind,decision,ping,time_of_day,soundings,depth_m,nearby_depth_m,difference_percent,east_m,north_m,pause_s"];
  for (const p of line.places) {
    const [x, y] = position(p);
    rows.push([p.kind, { good: "seabed", bad: "error", seen: "seen" }[line.status.get(key(p))] ?? "not checked", p.ping,
      times?.[p.at] != null ? clock(times[p.at]) : "", p.kind === "depth" ? p.list.length : p.soundings ?? "",
      p.depth?.toFixed(3) ?? "", (p.expected ?? p.kept)?.toFixed(3) ?? "", p.kind === "depth" && p.expected != null ? (100 * p.share).toFixed(2) : "",
      x.toFixed(2), y.toFixed(2), p.seconds?.toFixed(1) ?? ""].join(","));
  }
  save(new Blob([rows.join("\n") + "\n"], { type: "text/csv" }), line.file.name + ".places.csv");
  toast("Saved the list of places.");
};
// One page that opens in any browser and prints.
$("saveReport").onclick = () => {
  const safe = (t) => String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]),
    { places, soundings, data } = line, times = data.checks?.ping_time_ms, name = safe(line.file.name),
    said = { good: "Seabed", bad: "Error", seen: "Seen" }, marked = soundings.hidden.reduce((a, v) => a + v, 0),
    date = times?.length ? new Date(times[0]).toISOString().slice(0, 10) : null, [low, high] = map.range(),
    numbers = [["Soundings", count(soundings.hidden.length)], ["Left out", `${count(marked)} (${((100 * marked) / soundings.hidden.length).toFixed(2)}%)`],
      ["Places", count(places.length)], ["Checked by a person", count(places.filter((p) => !open(p)).length)],
      ["Marks changed by a person", count(line.edits.changed())], ["Depth of most seabed", low.toFixed(1) + " to " + high.toFixed(1) + " m"],
      ["Line", $("facts").textContent], ...(date && date > "1980" ? [["Recorded", date + " UTC"]] : [])],
    rows = places.map((p) => {
      const [x, y] = position(p);
      return "<tr>" + [said[line.status.get(key(p))] ?? "Not checked", p.kind === "pause" ? `Pause of ${p.seconds.toFixed(1)} s` : p.depth.toFixed(1) + " m",
        p.kind === "pause" ? "" : (p.expected ?? p.kept) == null ? "Unknown" : (p.expected ?? p.kept).toFixed(1) + " m", p.kind === "depth" ? count(p.list.length) : p.soundings ?? "",
        p.ping, times?.[p.at] != null ? clock(times[p.at]) : "", where(x, y)].map((c) => `<td>${safe(c)}</td>`).join("") + "</tr>";
    }),
    percent = ([a, b]) => Math.round((100 * a) / b) + "%",
    made = [["Tool", `Sonar Integrity ${ABOUT.version}, rule ${ABOUT.rule}`], ["Report made", new Date().toISOString().slice(0, 16).replace("T", " ") + " UTC"],
      ["File", `${line.file.name}, ${count(line.file.size)} bytes`], ["SHA-256 of the file", data.sha256], ["Cell size of the picture", data.cell_m + " m"],
      ...ABOUT.settings,
      ["How far to trust it", `On ${ABOUT.lines} lines cleaned by NOAA, this rule marked ${percent(ABOUT.large)} of the errors of 5% of the depth or more and ${percent(ABOUT.medium)} of those of 2 to 5%. Nearly all smaller ones were missed.`]];
  save(new Blob([`<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>${name}</title><style>
body{font:14px/1.5 "Segoe UI",system-ui,sans-serif;color:#12191e;margin:0 auto;max-width:980px;padding:40px 24px}h1{font-weight:300;font-size:36px;letter-spacing:-.03em;margin:0;overflow-wrap:anywhere}h2{font-weight:400;font-size:22px;margin:40px 0 8px}.made th{width:210px;vertical-align:top}.made td{overflow-wrap:anywhere;white-space:normal}p{color:#4f5b64;max-width:70ch}img{width:100%;border-radius:12px;margin:18px 0}dl{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin:10px 0 30px}dt{color:#69757e;font-size:13px}dd{margin:0;font-size:18px}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 10px 6px 0;border-bottom:1px solid #dfe4e7}th{color:#69757e;font-weight:500}tr{break-inside:avoid}@media(max-width:700px){dl{grid-template-columns:1fr 1fr}}
</style><h1>${name}</h1><p>Soundings that do not fit the seabed around them, and what was decided about them.</p><img alt="Seabed of the line" src="${map.portrait()}"><dl>${numbers.map(([a, b]) => `<div><dt>${a}</dt><dd>${safe(b)}</dd></div>`).join("")}</dl>
<table><thead><tr><th>Decision</th><th>Here</th><th>Around it</th><th>Soundings</th><th>Ping</th><th>Time, UTC</th><th>Position</th></tr></thead><tbody>${rows.join("")}</tbody></table>
<h2>How this was made</h2><table class="made"><tbody>${made.map(([a, b]) => `<tr><th>${a}</th><td>${safe(b)}</td></tr>`).join("")}</tbody></table>
<p>The SHA-256 belongs to this one file. If a copy gives another value, it is not the file that was checked. The same file, tool and decisions give the same numbers.</p>
<p>A mark is a hint, not a proven error. Small errors, and errors that stay the same along the line, are not found. No tide or datum correction. Not for navigation.</p></html>`], { type: "text/html" }), line.file.name + ".report.html");
  toast("Saved the report.");
};
$("picture").onclick = () => {
  menu(false);
  keepPicture(map.picture());
};
function keepPicture(url) {
  const raw = atob(url.split(",")[1]), bytes = Uint8Array.from(raw, (c) => c.charCodeAt(0));
  save(new Blob([bytes], { type: "image/png" }), line.file.name + ".png");
}
function compare(kind, file, finish) {
  if (!file) return;
  const mine = line, worker = new Worker("reader.js?v=16");
  toast("Comparing with " + file.name, 60000);
  worker.onmessage = ({ data }) => {
    worker.terminate();
    if (mine !== line) return;
    if (data.error) return toast(data.error, 9000);
    finish(data, file.name);
  };
  worker.onerror = () => { worker.terminate(); toast("Could not compare this file."); };
  worker.postMessage({ soundings: line.soundings, [kind]: file });
}
$("pickCleaned").onchange = (e) => {
  compare("cleaned", e.target.files[0], ({ compared }) => {
    line.places = line.places.filter((p) => p.kind !== "shape");
    for (const s of compared.shapes)
      line.places.push({ kind: "shape", at: s.first, main: s.first + ":" + s.soundings, ping: line.soundings.ping[line.soundings.row.indexOf(s.first)],
        depth: s.depth, kept: s.kept_depth, soundings: s.soundings, x: s.east, y: s.north, list: [] });
    toast(`${count(compared.removed)} of ${count(compared.total)} soundings were removed. ` +
      (compared.shapes.length ? many(compared.shapes.length, "removed group") + " may be real seabed." : "No removed group has a clear shape."), 9000);
    size = compared.shapes.length ? "shape" : "all";
    if (compared.shapes.length) go(line.places.findIndex((p) => p.kind === "shape"));
    else refresh();
  });
  e.target.value = "";
};
$("pickPass").onchange = (e) => {
  compare("pass", e.target.files[0], ({ passes: p }, name) => {
    if (p === "none") return toast("These lines share too little seabed for a comparison.", 9000);
    map.visit(p.east, p.north, map.range()[0]);
    toast(`${name} is ${Math.abs(p.difference_m).toFixed(1)} m (${Math.abs(p.difference_percent).toFixed(2)}%) ` +
      `${p.difference_m > 0 ? "deeper" : "shallower"} over ${count(p.cells)} common cells. ` +
      (p.look ? "At least one line may be shifted. Check tide first." : "That is below the level this check flags."), 15000);
  });
  e.target.value = "";
};

/* ---------- controls ---------- */
const right = () => (innerWidth > 700 && $("now").offsetWidth ? $("now").offsetWidth + 32 : 0),
  left = () => (innerWidth > 1000 && $("places").offsetWidth ? $("places").offsetWidth + 32 : 0);
function layout() {
  const alone = document.body.classList.contains("alone");
  if (innerWidth > 700) map.margins({ left: left(), right: right(), bottom: alone ? 70 : document.querySelector("footer").offsetHeight + 70, top: 60 });
  else map.margins({ left: 0, right: 56, bottom: $("now").offsetHeight + 8, top: 60 });
}
function look(on) {
  $("look").hidden = !on;
  $("layers").setAttribute("aria-expanded", on);
}
function menu(on) {
  $("menu").hidden = !on;
  $("more").setAttribute("aria-expanded", on);
}
function theme(dark) {
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("night").textContent = dark ? "Light view" : "Dark view";
  map.night(dark || document.body.classList.contains("home"));
}
let dark = true;
try {
  dark = localStorage.getItem("sonar-integrity:dark") !== "no";
} catch {}
theme(dark);
$("night").onclick = () => {
  theme((dark = !dark));
  try { localStorage.setItem("sonar-integrity:dark", dark ? "yes" : "no"); } catch {}
};
for (const b of document.querySelectorAll("#menu .line")) b.hidden = true;
$("more").onclick = () => menu($("menu").hidden);
addEventListener("pointerdown", (e) => {
  if (!$("look").hidden && !$("look").contains(e.target) && !$("layers").contains(e.target)) look(false);
  if (!$("menu").hidden && !$("menu").contains(e.target) && !$("more").contains(e.target)) menu(false);
});
const choose = (id) => () => { menu(false); $(id).click(); };
$("choose").onclick = $("openFile").onclick = choose("pick");
$("openDecisions").onclick = choose("pickDecisions");
$("pickDecisions").onchange = (e) => { if (e.target.files[0]) openDecisions(e.target.files[0]); e.target.value = ""; };
$("cleaned").onclick = choose("pickCleaned");
$("pass").onclick = choose("pickPass");
$("pick").onchange = (e) => { openFiles(e.target.files); e.target.value = ""; };
$("grid").onsubmit = (e) => { e.preventDefault(); look(false); openFile(line.file, +$("cell").value); };
$("again").onclick = () => {
  menu(false);
  const first = line.edits.first, back = line.edits.changes().map(([i]) => [i, first[i]]);
  if (!back.length && !line.status.size) return toast("There are no decisions to clear.");
  line.undo.push({ marks: line.edits.changes(), status: [...line.status], at, spot, spotAt: line.spotAt });
  line.redo = [];
  if (back.length) line.edits.put(back);
  line.status.clear();
  after(back);
  refresh();
  toast("Your decisions are cleared. Undo brings them back.");
};
$("guide").onclick = () => { menu(false); $("help").showModal(); };
for (const d of document.querySelectorAll("dialog")) {
  d.querySelector(".close").onclick = () => d.close();
  d.onclick = (e) => e.target === d && d.close();
}
$("abort").onclick = stop;
function leaveLine() {
  measure(false);
  play(false);
  curtain(false);
  glow(null);
  $("toast").hidden = true;
  look(false);
  menu(false);
  line = null;
  tell("close");
}
$("home").onclick = () => {
  stop();
  leaveLine();
  document.body.classList.remove("survey");
  document.body.classList.add("home");
  $("fault").hidden = true;
  $("resume").hidden = !folder;
  recent();
  for (const b of document.querySelectorAll("#menu .line")) b.hidden = true;
  hero();
};
$("try").onclick = async () => {
  busy("Loading the example");
  try {
    const reply = await fetch("example.all.gz");
    if (!reply.ok) throw Error();
    const bytes = await new Response(reply.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer();
    openFile(new File([bytes], EXAMPLE));
  } catch {
    fail("The example is not available. Open a file of your own.");
  }
};
$("good").onclick = () => answer("good");
$("bad").onclick = () => answer("bad");
$("seen").onclick = () => answer("seen");
$("drawerClose").onclick = () => document.body.classList.remove("listed");
$("allGood").onclick = () => answerAll("good");
$("allBad").onclick = () => answerAll("bad");
$("undo").onclick = () => undo();
$("redo").onclick = () => undo("redo");
$("finishSave").onclick = () => $("save").click();
$("prev").onclick = () => step(-1);
$("next").onclick = () => step(1);
$("whole").onclick = () => whole(false);
$("top").onclick = () => whole(true);
$("measure").onclick = () => measure(!measuring);
$("errors").onclick = () => curtain(!errorsIn);
$("finishSee").onclick = () => { whole(false); curtain(true); };
$("play").onclick = () => play(!riding);
$("layers").onclick = () => look($("look").hidden);
$("focus").onclick = () => {
  $("focus").setAttribute("aria-pressed", document.body.classList.toggle("alone"));
  layout();
  refresh();
};
$("raw").onclick = () => {
  soundingsOn = !soundingsOn;
  $("raw").setAttribute("aria-pressed", soundingsOn);
  map.around(soundingsOn);
};
$("height").oninput = () => {
  map.height(+$("height").value);
  $("times").textContent = $("height").value + "×";
};
addEventListener("resize", () => line && !document.body.classList.contains("home") && (layout(), refresh(), errorsIn && draw(ends()[0] + ((ends()[1] - ends()[0]) * $("curtain").getAttribute("aria-valuenow")) / 100)));
addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (!$("menu").hidden) return menu(false);
    if (!$("look").hidden) return look(false);
    if (!$("tour").hidden) return $("tourSkip").click();
    if (measuring) return measure(false);
    if (riding) return play(false);
    if (errorsIn) return curtain(false);
    if (spot != null) return (spot = null), paint(), map.changed(), refresh();
  }
  if (!line || document.body.classList.contains("home") || document.body.classList.contains("busy") ||
    document.querySelector("dialog[open]") || e.target.matches?.("input,select,textarea")) return;
  const k = e.key.toLowerCase();
  if ((e.ctrlKey || e.metaKey) && k === "z") return e.preventDefault(), undo(e.shiftKey ? "redo" : "undo");
  if (e.ctrlKey || e.metaKey || e.altKey) return;
  const wide = (n) => () => { if (spot != null) (brush = Math.max(0, Math.min(8, brush + n))), refresh(); };
  const act = {
    k: () => answer("good"), x: () => !$("bad").disabled && answer("bad"), z: () => undo(e.shiftKey ? "redo" : "undo"),
    arrowright: () => step(1), arrowleft: () => step(-1), w: () => whole(false), t: () => whole(true),
    s: () => $("raw").click(), m: () => measure(!measuring), e: () => curtain(!errorsIn), p: () => play(!riding), a: () => toast.act && $("toast").lastElementChild.click(), c: () => $("layers").click(), f: () => $("focus").click(), "[": wide(-1), "]": wide(1), "?": () => $("help").showModal(),
  }[k];
  if (act) e.preventDefault(), act();
});
let inside = 0;
addEventListener("dragenter", () => { inside++; $("over").hidden = false; });
addEventListener("dragleave", () => { if (--inside <= 0) (inside = 0), $("over").hidden = true; });
addEventListener("dragover", (e) => e.preventDefault());
addEventListener("drop", (e) => {
  e.preventDefault();
  inside = 0;
  $("over").hidden = true;
  openDrop(e.dataTransfer);
});

/* ---------- start page ---------- */
// A real piece of seabed with one depth in question.
let scenery = null;
async function hero() {
  try {
    scenery ??= await (await fetch("hero.json")).json();
  } catch {
    return;
  }
  if (!document.body.classList.contains("home")) return;
  const { shape: [rows, cols], size: cell, x0, y0, marks } = scenery, pts = [];
  scenery.z.forEach((z, k) => z && pts.push(x0 + (k % cols) * cell, y0 - Math.floor(k / cols) * cell, z / 10));
  const n = pts.length / 3;
  for (const m of marks) pts.push(m[0], m[1], m[2]);
  map.open({ pts: Float64Array.from(pts), shape: [rows, cols], size: cell, x0, y0, cells: n });
  map.night(true);
  map.relief({ z: Float32Array.from(scenery.z, (z) => (z ? z / 10 : NaN)), shade: Float32Array.from(scenery.shade, (v) => v / 100),
    range: scenery.range, tall: scenery.tall }, true);
  const state = new Float32Array(pts.length / 3);
  state.fill(5, n);
  state[n] = 4;
  map.colours(PALETTES.ocean[1], null, ...scenery.range);
  map.contours(null);
  map.points(state, marks.slice(1).map(([x, y, z, e]) => [x, y, z, e]));
  map.around(false);
  map.margins(innerWidth > 900 ? { left: 0, right: -innerWidth * 0.56, bottom: -innerHeight * 0.3, top: 0 } : { left: 0, right: 0, bottom: -innerHeight * 0.55, top: 0 });
  map.lead();
}
function pin() {
  if (!scenery) return;
  const [x, y, z, around] = scenery.marks[0], [sx, sy] = map.screen(x, y, z), box = $("pin");
  box.hidden = innerWidth < 700;
  box.classList.toggle("flip", sx > innerWidth - 210);
  box.style.transform = `translate(${sx}px,${sy}px)`;
  box.querySelector("b").textContent = z.toFixed(1) + " m here";
  box.querySelector("span").textContent = around.toFixed(1) + " m around it";
}
// Files with decisions in this browser. The page cannot open them by itself.
function recent() {
  const found = [];
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const name = localStorage.key(i);
      if (!/^sonar-integrity:[0-9a-f]{64}$/.test(name)) continue;
      const kept = JSON.parse(localStorage.getItem(name));
      if (kept?.name) found.push(kept);
    }
  } catch {}
  found.sort((a, b) => b.when - a.when);
  $("recent").hidden = !found.length;
  $("recent").querySelector("ul").replaceChildren(...found.slice(0, 3).map((k) => {
    const li = document.createElement("li"), b = document.createElement("button"), name = document.createElement("b"), done = document.createElement("small");
    name.textContent = k.name;
    done.textContent = `${count(k.done)} of ${count(k.all)} checked`;
    b.title = "Your decisions are here. Choose the same file again to go on.";
    b.append(name, done);
    b.onclick = () => $(k.name === EXAMPLE ? "try" : "choose").click();
    li.append(b);
    return li;
  }));
}
$("home").innerHTML = wordmark();
choices();
recent();
hero();
