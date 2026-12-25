"use strict";
// Browser copy of src/sonar_integrity/cleaning.py. tools/check_cues.cjs compares
// both. A removed group with a shape deserves a second look. It can be wrong.
const BOND = 0.01,
  GROUP = 25,
  STAND = 0.02,
  AROUND = 8,
  SAME = 0.9;
function shapes(pts, members, beam, head, removed) {
  const column = columns(members, beam),
    found = [];
  for (const value of new Set(head)) {
    const pings = [];
    let cols = 0,
      count = 0;
    members.forEach((rows, p) => {
      if (head[p] !== value || !rows.length) return;
      pings.push(p);
      count += rows.length;
      for (const i of rows) cols = Math.max(cols, column(i) + 1);
    });
    const size = pings.length * cols;
    if (!size || size > 1e6 + SPARSE * count) continue;
    const index = new Int32Array(size).fill(-1);
    pings.forEach((p, r) => {
      for (const i of members[p]) index[r * cols + column(i)] = i;
    });
    const seen = new Uint8Array(size);
    for (let k = 0; k < size; k++) {
      if (index[k] < 0 || !removed[index[k]] || seen[k]) continue;
      const cells = [k];
      seen[k] = 1;
      let top = pings.length,
        bottom = 0,
        left = cols,
        right = 0;
      for (let at = 0; at < cells.length; at++) {
        const r = Math.floor(cells[at] / cols),
          c = cells[at] % cols,
          z = pts[3 * index[cells[at]] + 2];
        top = Math.min(top, r);
        bottom = Math.max(bottom, r);
        left = Math.min(left, c);
        right = Math.max(right, c);
        for (let i = Math.max(0, r - 1); i <= Math.min(pings.length - 1, r + 1); i++)
          for (let j = Math.max(0, c - 1); j <= Math.min(cols - 1, c + 1); j++) {
            const q = i * cols + j;
            if (seen[q] || index[q] < 0 || !removed[index[q]]) continue;
            const other = pts[3 * index[q] + 2];
            if (Math.abs(z - other) >= BOND * Math.min(z, other)) continue;
            seen[q] = 1;
            cells.push(q);
          }
      }
      if (cells.length < GROUP || bottom - top < 2 || right - left < 2) continue;
      const rest = [];
      let before = false,
        after = false;
      for (let i = Math.max(0, top - NEAR); i <= Math.min(pings.length - 1, bottom + NEAR); i++)
        for (let j = Math.max(0, left - NEAR); j <= Math.min(cols - 1, right + NEAR); j++) {
          const s = index[i * cols + j];
          if (s < 0 || removed[s]) continue;
          rest.push(pts[3 * s + 2]);
          before ||= j < left;
          after ||= j > right;
        }
      if (rest.length < AROUND || !before || !after) continue;
      const of = (axis) => median(cells.map((q) => pts[3 * index[q] + axis])),
        depth = of(2),
        near = median(rest);
      if (Math.abs(depth - near) < STAND * near) continue;
      found.push({
        first: pings[top],
        last: pings[bottom],
        soundings: cells.length,
        east: of(0),
        north: of(1),
        depth,
        kept_depth: near,
      });
    }
  }
  return found.sort((a, b) => a.first - b.first || a.last - b.last || a.east - b.east);
}
// First three columns of a text file: position and depth or elevation.
function readTable(text, name) {
  const rows = [];
  let start = 0,
    number = 0,
    below = true;
  if (text.charCodeAt(0) === 0xfeff) start = 1;
  while (start < text.length) {
    let end = text.indexOf("\n", start);
    if (end < 0) end = text.length;
    const cells = text.slice(start, end).split(/[\s,;]+/).filter(Boolean),
      row = cells.slice(0, 3).map(Number);
    start = end + 1;
    number++;
    if (row.some(Number.isNaN)) {
      if (number === 1) continue; // column names
      throw Error("Line " + number + " of " + name + " is not a number");
    }
    if (row.length === 3) {
      rows.push(...row);
      below &&= row[2] < 0;
    } else if (cells.length)
      throw Error("Line " + number + " of " + name + " needs x, y and depth");
  }
  check(
    rows.length && rows.every(Number.isFinite),
    name + " holds no usable soundings",
  );
  if (below) for (let i = 2; i < rows.length; i += 3) rows[i] *= -1; // elevations
  return rows;
}
// Which soundings of the recording are absent from the cleaned table.
function missing({ pts, origin }, table) {
  const n = pts.length / 3,
    count = table.length / 3,
    reach = 0.2 + 0.002 * median(Float64Array.from({ length: n }, (_, i) => pts[3 * i + 2])),
    key = (x, y) => Math.floor(x / reach) + ":" + Math.floor(y / reach),
    cells = new Map();
  for (let i = 0; i < n; i++) {
    const k = key(pts[3 * i], pts[3 * i + 1]),
      own = cells.get(k);
    if (own) own.push(i);
    else cells.set(k, [i]);
  }
  const removed = new Uint8Array(n).fill(1),
    shift = [],
    at = [];
  for (let r = 0; r < count; r++) {
    let x = table[3 * r],
      y = table[3 * r + 1];
    if (origin) {
      check(
        Math.abs(x) <= 360 && Math.abs(y) <= 90,
        "The cleaned file needs longitude, latitude and depth",
      );
      const { s12, azi1 } = geodesic.Geodesic.WGS84.Inverse(...origin, y, x);
      x = s12 * Math.sin(azi1 * rad);
      y = s12 * Math.cos(azi1 * rad);
    }
    let best = -1,
      least = reach;
    for (const dx of [-reach, 0, reach])
      for (const dy of [-reach, 0, reach])
        for (const i of cells.get(key(x + dx, y + dy)) ?? []) {
          const d = Math.hypot(pts[3 * i] - x, pts[3 * i + 1] - y);
          if (d < least) [best, least] = [i, d];
        }
    if (best < 0) continue;
    removed[best] = 0;
    at.push(best);
    shift.push(table[3 * r + 2] - pts[3 * best + 2]);
  }
  const kept = n - removed.reduce((a, b) => a + b, 0);
  check(
    kept >= SAME * count,
    "Only " + kept + " of " + count + " cleaned soundings are in this " +
      "recording. Export single soundings of the same line, without gridding",
  );
  // Tide or another datum may shift all depths, but not one by one.
  const usual = median(shift),
    fit = shift.filter((s, k) => Math.abs(s - usual) < BOND * pts[3 * at[k] + 2]);
  check(
    fit.length >= SAME * shift.length,
    "The depths of the cleaned file do not fit this recording",
  );
  return removed;
}
function compareCleaned(soundings, table) {
  const { pts, beam, row, head } = soundings,
    members = Array.from({ length: head.length }, () => []),
    removed = missing(soundings, table);
  row.forEach((p, i) => members[p].push(i));
  return {
    removed: removed.reduce((a, b) => a + b, 0),
    total: removed.length,
    shapes: shapes(pts, members, beam, head, removed),
  };
}
