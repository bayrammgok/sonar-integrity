"use strict";
// Prepare a survey line for the review page: the seabed surface with its
// shading, and one entry for every place that needs a look. Runs in a worker.
// The checks decide which soundings are marked. Nothing here changes a mark.
const JOIN = 4, // pings and beams between marked soundings of one place
  FAR = 12, // widest search for soundings that show the seabed nearby
  SIDE = 32, // beams on each side in the drawing of a place
  LIGHTS = [
    [-0.7, -0.7, 0.42],
    [-1, 0, 0.2],
    [0, -1, 0.2],
    [0.7, -0.7, 0.1],
    [-0.7, 0.7, 0.08],
  ],
  WAYS = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]];

function middle(values) {
  if (!values.length) return null;
  const a = Float64Array.from(values).sort(),
    m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

// Weighted average with a Gaussian window, first along rows, then columns.
function blur(source, rows, cols, sigma) {
  const reach = Math.ceil(3 * sigma),
    weight = Array.from({ length: reach + 1 }, (_, i) =>
      Math.exp(-(i * i) / (2 * sigma * sigma)),
    );
  const sum = weight.reduce((a, w, i) => a + (i ? 2 * w : w), 0);
  let from = source;
  for (const [step, count, across] of [[1, cols, true], [cols, rows, false]]) {
    const to = new Float32Array(from.length);
    for (let i = 0; i < rows; i++)
      for (let j = 0; j < cols; j++) {
        const k = i * cols + j,
          at = across ? j : i;
        let v = from[k] * weight[0];
        for (let r = 1; r <= reach; r++) {
          if (at >= r) v += from[k - r * step] * weight[r];
          if (at + r < count) v += from[k + r * step] * weight[r];
        }
        to[k] = v / sum;
      }
    from = to;
  }
  return from;
}

// Mean depth of the unmarked soundings per cell. Small gaps are filled for the
// picture only. Cells without support stay empty (NaN).
function surface({ pts, hidden, cell }, [rows, cols]) {
  const total = new Float64Array(rows * cols),
    count = new Uint32Array(rows * cols);
  for (let i = 0; i < hidden.length; i++)
    if (!hidden[i]) {
      total[cell[i]] += pts[3 * i + 2];
      count[cell[i]]++;
    }
  const mean = Float32Array.from(total, (v, k) => (count[k] ? v / count[k] : 0)),
    has = Float32Array.from(count, (n) => (n ? 1 : 0)),
    near = blur(mean, rows, cols, 0.7),
    nearHas = blur(has, rows, cols, 0.7),
    wide = blur(mean, rows, cols, 1.8),
    wideHas = blur(has, rows, cols, 1.8);
  return Float32Array.from(mean, (_, k) =>
    wideHas[k] < 0.3 && !(count[k] && wideHas[k] > 0.2)
      ? NaN
      : nearHas[k] > 0.35
        ? near[k] / nearHas[k]
        : wide[k] / wideHas[k],
  );
}

// Depths that hold most of the seabed, so that a few soundings left at the
// edge do not take the whole colour scale.
function extent(z) {
  const known = z.filter((v) => v === v).sort();
  if (!known.length) return null;
  const at = (p) => known[Math.round(p * (known.length - 1))];
  const low = at(0.005),
    high = at(0.995);
  return high - low < 0.01 ? [low - 0.05, high + 0.05] : [low, high];
}

// Light from several sides, darkened where the ground around hides the sky.
// One light alone hides every shape that runs along its direction.
function shading(z, [rows, cols], size, tall) {
  const out = new Float32Array(z.length),
    get = (i, j) =>
      i < 0 || j < 0 || i >= rows || j >= cols ? NaN : z[i * cols + j];
  for (let i = 0; i < rows; i++)
    for (let j = 0; j < cols; j++) {
      const own = z[i * cols + j];
      if (own !== own) continue;
      const slope = (a, b) =>
        (((a === a ? a : own) - (b === b ? b : own)) * tall) / (2 * size);
      const gx = slope(get(i, j + 1), get(i, j - 1)),
        gy = slope(get(i + 1, j), get(i - 1, j)),
        length = Math.hypot(gx, gy, 1);
      let light = 0,
        open = 0;
      for (const [a, b, share] of LIGHTS)
        light += share * Math.max(0, (0.72 * (a * gx + b * gy) + 0.69) / length);
      for (const [a, b] of WAYS) {
        let rise = 0;
        for (const r of [1, 2, 4, 7, 11, 16, 24]) {
          const other = get(i + b * r, j + a * r);
          if (other === other)
            rise = Math.max(
              rise,
              ((own - other) * tall) / (r * size * Math.hypot(a, b)),
            );
        }
        open += 1 / Math.sqrt(1 + rise * rise);
      }
      out[i * cols + j] =
        Math.min(1.25, 0.34 + 0.98 * light) * (0.3 + 0.7 * (open / 8) ** 1.6);
    }
  return out;
}

// Three more ways to colour the map: steepness in degrees, spread of the depths
// inside a cell in metres, and soundings per cell.
function layers({ pts, hidden, cell }, z, [rows, cols], size) {
  const count = new Float32Array(z.length),
    total = new Float64Array(z.length),
    square = new Float64Array(z.length),
    slope = new Float32Array(z.length).fill(NaN),
    spread = new Float32Array(z.length).fill(NaN);
  // Depths are taken from the surface first, so that the squares stay small.
  for (let i = 0; i < hidden.length; i++) {
    const k = cell[i],
      d = pts[3 * i + 2] - z[k];
    if (hidden[i] || d !== d) continue;
    count[k]++;
    total[k] += d;
    square[k] += d * d;
  }
  for (let k = 0; k < z.length; k++) {
    if (z[k] !== z[k]) continue;
    if (count[k] > 2)
      spread[k] = Math.sqrt(Math.max(0, (square[k] - (total[k] * total[k]) / count[k]) / (count[k] - 1)));
    const j = k % cols,
      i = (k - j) / cols,
      rise = (a, b, insideA, insideB) => {
        const p = insideA && z[a] === z[a] ? a : k,
          q = insideB && z[b] === z[b] ? b : k,
          steps = (p !== k) + (q !== k);
        return steps ? (z[p] - z[q]) / (steps * size) : 0;
      };
    slope[k] = (Math.atan(Math.hypot(
      rise(k + 1, k - 1, j < cols - 1, j > 0),
      rise(k + cols, k - cols, i < rows - 1, i > 0),
    )) * 180) / Math.PI;
  }
  return { slope, spread, count };
}

function relief(soundings, shape, size) {
  const z = surface(soundings, shape),
    range = extent(z);
  if (!range) return { z, shade: new Float32Array(z.length), range: null, tall: 1 };
  // Height factor that makes the relief visible on a long, flat line, but
  // keeps the marked soundings in the picture.
  let [top, bottom] = range;
  for (let i = 0; i < soundings.hidden.length; i++)
    if (soundings.hidden[i]) {
      top = Math.min(top, soundings.pts[3 * i + 2]);
      bottom = Math.max(bottom, soundings.pts[3 * i + 2]);
    }
  const span = Math.max(...shape) * size,
    factor = Math.min((0.15 * span) / (range[1] - range[0]), (0.4 * span) / (bottom - top)),
    tall = Math.max(1, Math.min(20, Math.round(2 * factor) / 2));
  return { z, range, tall, shade: shading(z, shape, size, Math.min(tall, 8)) };
}

// Join marked soundings that touch each other into places, and find the depth
// of the seabed around each one from soundings without a mark.
function queue({ pts, hidden, beam, row, ping, head }, checks) {
  const members = Array.from(head, () => []);
  row.forEach((p, i) => members[p].push(i));
  const column = columns(members, beam),
    found = [];
  for (const value of new Set(head)) {
    const lines = [];
    let cols = 0,
      count = 0;
    members.forEach((list, p) => {
      if (head[p] !== value || !list.length) return;
      lines.push(p);
      count += list.length;
      for (const i of list) cols = Math.max(cols, column(i) + 1);
    });
    if (!lines.length) continue;
    const regular = lines.length * cols <= 1e6 + 8 * count;
    if (!regular) {
      for (const p of lines)
        for (const i of members[p])
          if (hidden[i]) found.push(entry([i], null, null, p));
      continue;
    }
    const grid = new Int32Array(lines.length * cols).fill(-1);
    lines.forEach((p, r) => {
      for (const i of members[p]) grid[r * cols + column(i)] = i;
    });
    // Unmarked depths within reach of a grid position.
    const around = (r, c, reach) => {
      const depths = [];
      for (let a = Math.max(0, r - reach); a <= Math.min(lines.length - 1, r + reach); a++)
        for (let b = Math.max(0, c - reach); b <= Math.min(cols - 1, c + reach); b++) {
          const i = grid[a * cols + b];
          if (i >= 0 && !hidden[i]) depths.push(pts[3 * i + 2]);
        }
      return depths;
    };
    const seen = new Uint8Array(grid.length);
    for (let k = 0; k < grid.length; k++) {
      if (seen[k] || grid[k] < 0 || !hidden[grid[k]]) continue;
      const stack = [k],
        own = [];
      seen[k] = 1;
      while (stack.length) {
        const at = stack.pop(),
          r = Math.floor(at / cols),
          c = at % cols;
        own.push(at);
        for (let a = Math.max(0, r - JOIN); a <= Math.min(lines.length - 1, r + JOIN); a++)
          for (let b = Math.max(0, c - JOIN); b <= Math.min(cols - 1, c + JOIN); b++) {
            const next = a * cols + b;
            if (!seen[next] && grid[next] >= 0 && hidden[grid[next]]) {
              seen[next] = 1;
              stack.push(next);
            }
          }
      }
      // The sounding furthest from the seabed around it stands for the place.
      let best = own[0],
        expected = null,
        most = -1;
      for (const at of own) {
        const depths = around(Math.floor(at / cols), at % cols, JOIN);
        if (depths.length < 5) continue;
        const usual = middle(depths),
          off = Math.abs(pts[3 * grid[at] + 2] - usual) / usual;
        if (off > most) [best, expected, most] = [at, usual, off];
      }
      const r = Math.floor(best / cols),
        c = best % cols;
      if (expected == null) {
        const depths = around(r, c, FAR);
        if (depths.length >= 5) expected = middle(depths);
      }
      const from = Math.max(0, Math.min(c - SIDE, cols - 2 * SIDE - 1)),
        slice = Array.from(grid.subarray(r * cols + from, r * cols + Math.min(cols, from + 2 * SIDE + 1))),
        begin = Math.max(0, Math.min(r - SIDE, lines.length - 2 * SIDE - 1)),
        along = [];
      for (let a = begin; a <= Math.min(lines.length - 1, begin + 2 * SIDE); a++) along.push(grid[a * cols + c]);
      found.push(entry(own.map((at) => grid[at]).sort((a, b) => a - b), grid[best], expected, lines[r], slice, along));
    }
  }
  function entry(list, best, expected, p, slice = [], along = []) {
    const main = best ?? list[0],
      depth = pts[3 * main + 2];
    return {
      kind: "depth",
      list,
      main,
      depth,
      expected,
      share: expected ? Math.abs(depth - expected) / expected : 1,
      ping: ping[main],
      at: p,
      slice,
      along,
    };
  }
  found.sort((a, b) => b.share - a.share || a.main - b.main);
  for (const p of checks?.places ?? [])
    if (p.kind === "gap") {
      const [a, b] = [checks.track[p.first], checks.track[p.last]];
      found.push({
        kind: "pause",
        list: [],
        seconds: p.seconds,
        metres: p.metres,
        ping: p.first,
        at: p.first,
        x: (a[0] + b[0]) / 2,
        y: (a[1] + b[1]) / 2,
        depth: checks.ping_depth_m[p.first],
      });
    }
  return found;
}

// A recording in a few numbers, for the list of a folder. The marks and places
// are the same as on the page of the recording itself.
function digest(line, checks) {
  const { hidden, row, pts } = line,
    found = queue(line, checks),
    pings = checks.ping_depth_m.length,
    parts = Math.min(90, pings),
    total = new Uint32Array(parts),
    marked = new Uint32Array(parts),
    kept = Array.from({ length: parts }, () => []);
  let low = Infinity,
    high = -Infinity,
    metres = 0;
  for (let i = 0; i < hidden.length; i++) {
    const k = Math.floor((row[i] * parts) / pings);
    total[k]++;
    marked[k] += hidden[i];
    if (hidden[i]) continue;
    low = Math.min(low, pts[3 * i + 2]);
    high = Math.max(high, pts[3 * i + 2]);
  }
  checks.ping_depth_m.forEach((z, i) => z != null && kept[Math.floor((i * parts) / pings)].push(z));
  const track = checks.track ?? [],
    every = Math.max(1, Math.ceil(track.length / 80));
  for (let i = 1; i < track.length; i++)
    metres += Math.hypot(track[i][0] - track[i - 1][0], track[i][1] - track[i - 1][1]);
  const depth = found.filter((p) => p.kind === "depth");
  return {
    soundings: hidden.length,
    marked: marked.reduce((a, b) => a + b, 0),
    pings,
    bad: checks.marked_pings,
    places: found.length,
    large: depth.filter((p) => p.share >= 0.05).length,
    middle: depth.filter((p) => p.share >= 0.02 && p.share < 0.05).length,
    pauses: found.length - depth.length,
    shapes: checks.shapes?.length ?? 0,
    metres,
    low: low < high ? low : null,
    high: low < high ? high : null,
    start: checks.ping_time_ms?.[0] ?? null,
    profile: kept.map(middle),
    share: Array.from(total, (n, k) => (n ? marked[k] / n : 0)),
    path: track.filter((_, i) => i % every === 0 || i === track.length - 1),
  };
}

if (typeof importScripts === "function") {
  importScripts("checks.js?v=9");
  let line, shape, size;
  onmessage = ({ data }) => {
    if (data.digest) return postMessage({ digest: digest(data.soundings, data.checks) });
    if (data.raw) {
      // The same map with every sounding in it, marked or not.
      const every = { ...line, hidden: new Uint8Array(line.hidden.length) },
        z = surface(every, shape);
      return postMessage({ raw: { z, shade: shading(z, shape, size, Math.min(data.raw, 8)), range: extent(z),
        layers: layers(every, z, shape, size) } });
    }
    if (data.soundings) {
      ({ soundings: line, shape, size } = data);
      postMessage({ places: queue(line, data.checks) });
    }
    if (data.changes)
      for (const [i, value] of data.changes) line.hidden[i] = value;
    const picture = relief(line, shape, size);
    picture.layers = layers(line, picture.z, shape, size);
    postMessage({ relief: picture, version: data.version }, [
      picture.z.buffer,
      picture.shade.buffer,
    ]);
  };
}
if (typeof module === "object") module.exports = { surface, relief, queue, extent, layers, digest };
