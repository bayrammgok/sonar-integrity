"use strict";
// Browser copy of compare in src/sonar_integrity/overlap.py. A steady
// difference between two passes means that at least one of them is shifted.
const CELL = 0.025,
  WIDER = [1, 2, 4], // larger cells for lines with few soundings
  EACH = 3,
  CELLS = 250,
  APART = 0.005,
  LEAST = 1;
// Two files whose pings share their times are versions of one line.
function sameRecording(times, others) {
  if (!times?.length || !others?.length) return false;
  if (times.length > others.length) [times, others] = [others, times];
  const day = 86400000,
    known = new Set();
  for (const t of others)
    for (let k = -2; k <= 2; k++) known.add(Math.round(t % day) + k);
  const shared = times.filter((t) => known.has(Math.round(t % day))).length;
  return shared > times.length / 2;
}
function comparePasses(first, second) {
  const a = first.pts,
    b = second.pts,
    earth = geodesic.Geodesic.WGS84;
  check(
    Boolean(first.origin) === Boolean(second.origin),
    "Both lines need geographic positions, or both plain metres.",
  );
  check(
    !sameRecording(first.times, second.times),
    "These are two versions of the same recording. Choose another pass, or use Compare with a cleaned file.",
  );
  let left = Infinity,
    right = -Infinity,
    low = Infinity,
    high = -Infinity;
  const depths = [];
  for (let i = 0; i < first.hidden.length; i++) {
    if (first.hidden[i]) continue;
    left = Math.min(left, a[3 * i]);
    right = Math.max(right, a[3 * i]);
    low = Math.min(low, a[3 * i + 1]);
    high = Math.max(high, a[3 * i + 1]);
    depths.push(a[3 * i + 2]);
  }
  check(depths.length, "Every sounding is marked.");
  const usual = median(depths);
  let cell, columns, one, two, both;
  // Median depth of every cell that holds enough soundings.
  function middles({ pts, hidden }, place) {
    const cells = new Map();
    for (let i = 0; i < hidden.length; i++) {
      if (hidden[i]) continue;
      const [x, y] = place(pts[3 * i], pts[3 * i + 1]);
      if (!(x >= left && x <= right && y >= low && y <= high)) continue;
      const k =
          Math.floor((y - low) / cell) * columns + Math.floor((x - left) / cell),
        own = cells.get(k);
      if (own) own.push(pts[3 * i + 2]);
      else cells.set(k, [pts[3 * i + 2]]);
    }
    for (const [k, own] of cells)
      if (own.length < EACH) cells.delete(k);
      else cells.set(k, median(own));
    return cells;
  }
  const same = (x, y) => [x, y],
    moved = (x, y) => {
      if (!second.origin) return [x, y];
      const p = earth.Direct(
          ...second.origin,
          Math.atan2(x, y) / rad,
          Math.hypot(x, y),
        ),
        { s12, azi1 } = earth.Inverse(...first.origin, p.lat2, p.lon2);
      return [s12 * Math.sin(azi1 * rad), s12 * Math.cos(azi1 * rad)];
    };
  for (const wider of WIDER) {
    cell = wider * CELL * usual;
    columns = Math.floor((right - left) / cell) + 1;
    one = middles(first, same);
    two = middles(second, moved);
    both = [...one.keys()].filter((k) => two.has(k)).sort((p, q) => p - q);
    if (both.length >= CELLS) break;
  }
  if (both.length < CELLS) return null;
  const part = median(both.map((k) => two.get(k) / one.get(k) - 1)),
    metres = median(both.map((k) => two.get(k) - one.get(k))),
    row = (k) => Math.floor(k / columns),
    column = (k) => k % columns,
    r = median(both.map(row)),
    c = median(both.map(column)),
    away = (k) => Math.hypot(row(k) - r, column(k) - c),
    centre = both.reduce((best, k) => (away(k) < away(best) ? k : best));
  return {
    cells: both.length,
    cell_m: cell,
    depth: median(both.map((k) => one.get(k))),
    difference_m: metres,
    difference_percent: 100 * part,
    east: left + (column(centre) + 0.5) * cell,
    north: low + (row(centre) + 0.5) * cell,
    look: Math.abs(part) > APART && Math.abs(metres) > LEAST,
  };
}
