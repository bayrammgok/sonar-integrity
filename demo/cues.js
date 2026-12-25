"use strict";
// Recording check panel: verdict, timeline, place-by-place review and report.
const clock = (ms) => new Date(ms % 86400000).toISOString().slice(11, 19);
function describe(place, checks) {
  const span =
    place.first === place.last
      ? "Ping " + place.first
      : "Pings " + place.first + "–" + place.last;
  const when = checks.ping_time_ms
    ? " · " + clock(checks.ping_time_ms[place.first])
    : "";
  if (place.kind === "gap")
    return [
      "Pause in the recording",
      "No ping for " +
        place.seconds.toFixed(1) +
        " s. The sonar moved " +
        place.metres.toFixed(0) +
        " m. " +
        span +
        when,
    ];
  if (place.kind === "unsettled")
    return [
      "Unstable depth",
      "Nearby pings disagree with each other. " + span + when,
    ];
  return [
    "Sudden depth change",
    "Reads " +
      place.depth.toFixed(1) +
      " m where nearby pings read about " +
      place.expected.toFixed(1) +
      " m. " +
      span +
      when,
  ];
}
function cues(data, focus) {
  const c = data.checks,
    strip = $("strip"),
    ctx = strip.getContext("2d");
  let at = -1;
  $("check").hidden = $("along").hidden = !c;
  if (!c) return;
  const count = (n, one, many) =>
    n.toLocaleString("en-US") + " " + (n === 1 ? one : many);
  const strays = c.stray_soundings ?? 0,
    found = c.places.length > 0;
  $("verdict").dataset.found = found || strays > 0;
  $("verdict").textContent = found
    ? count(c.places.length, "place to look at", "places to look at")
    : strays
      ? count(strays, "stray sounding", "stray soundings")
      : "No warnings";
  $("verdictText").textContent = found
    ? c.marked_pings.toLocaleString("en-US") +
      " of " +
      count(c.pings, "ping has", "pings have") +
      " unusual depths. " +
      (c.ping_time_ms
        ? count(c.gaps, "pause", "pauses") + " in the recording."
        : "This file has no clock, so pauses are not checked.") +
      (strays
        ? " " + count(strays, "single sounding stands", "single soundings stand") + " out."
        : "")
    : strays
      ? "Single depths that stand out from the soundings around them. No whole ping looks unusual."
      : "Nothing unusual in " +
      count(c.pings, "ping", "pings") +
      ". Small or steady errors can still be present.";
  $("next").disabled = !found;
  $("report").disabled = !found && !strays;
  $("place").replaceChildren();
  const known = c.ping_depth_m.filter((z) => z != null),
    lo = known.reduce((a, b) => Math.min(a, b), Infinity),
    hi = known.reduce((a, b) => Math.max(a, b), -Infinity);
  const x = (i) => 8 + (i * 1184) / Math.max(1, c.pings - 1),
    y = (z) => 12 + ((z - lo) * 86) / (hi - lo || 1);
  function draw() {
    ctx.clearRect(0, 0, 1200, 110);
    ctx.fillStyle = "#ffb043";
    for (const p of c.places)
      if (p.kind === "gap") ctx.fillRect(x(p.first + 0.5) - 1.5, 0, 3, 110);
    if (at >= 0) {
      const p = c.places[at];
      ctx.fillStyle = "rgba(255,255,255,.22)";
      ctx.fillRect(x(p.first) - 7, 0, x(p.last) - x(p.first) + 14, 110);
    }
    c.ping_depth_m.forEach((z, i) => {
      if (z == null) return;
      ctx.fillStyle = c.ping_state[i] ? "#ff5a4f" : "#79e0ce";
      ctx.fillRect(x(i) - 2, y(z) - 2, 4, 4);
    });
  }
  function go(i) {
    at = i;
    const p = c.places[i],
      [title, text] = describe(p, c),
      b = document.createElement("b");
    b.textContent = i + 1 + " / " + c.places.length + " · " + title;
    $("place").replaceChildren(b, " " + text);
    if (p.kind === "gap") {
      const [a, z] = [c.track[p.first], c.track[p.last]];
      focus((a[0] + z[0]) / 2, (a[1] + z[1]) / 2);
    } else focus(p.east, p.north);
    draw();
  }
  $("next").onclick = () => go((at + 1) % c.places.length);
  strip.onclick = (e) => {
    if (!found) return;
    const ping = (((e.offsetX / strip.clientWidth) * 1200 - 8) / 1184) * c.pings;
    const away = (p) => Math.max(p.first - ping, ping - p.last, 0);
    go(
      c.places.reduce(
        (best, p, i) => (away(p) < away(c.places[best]) ? i : best),
        0,
      ),
    );
  };
  $("report").onclick = () => {
    const names = [
      "kind",
      "first",
      "last",
      "seconds",
      "metres",
      "depth",
      "expected",
      "east",
      "north",
    ];
    const rows = c.places.map((p) =>
      [
        ...names.map((k) => p[k] ?? ""),
        c.ping_time_ms ? clock(c.ping_time_ms[p.first]) : "",
      ].join(","),
    );
    save(
      [
        "kind,first_ping,last_ping,pause_s,moved_m,depth_m,nearby_depth_m,east_m,north_m,time_of_day",
        ...rows,
      ].join("\n"),
      "recording-check.csv",
    );
  };
  draw();
}
function save(text, name) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([text], { type: "text/csv" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
