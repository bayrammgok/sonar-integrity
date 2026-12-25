"use strict";
self.window = self;
importScripts("geographiclib-geodesic.min.js");
delete self.window;
importScripts("runtime.js");
importScripts("checks.js?v=9");
importScripts("cleaning.js?v=10");
importScripts("overlap.js?v=3");
importScripts("older.js?v=1");
importScripts("gsf.js?v=4");
importScripts("s7k.js?v=1");
importScripts("export.js?v=9");
const rad = Math.PI / 180;
function check(test, message = "Invalid or unsupported Kongsberg datagram") {
  if (!test) throw Error(message);
}
// Without a cell size h, choose one that fits the soundings.
function parse(buffer, ext, h, adaptive) {
  const auto = h === null;
  check(
    auto || (h >= 0.01 && h <= 10000),
    "Choose a cell size between 0.01 and 10,000 m.",
  );
  if (ext === "all") buffer = currentLayout(buffer);
  const bytes = new Uint8Array(buffer),
    v = new DataView(buffer);
  const u = (i) => v.getUint16(i, true),
    l = (i) => v.getUint32(i, true),
    f = (i) => v.getFloat32(i, true);
  let origin = null,
    n = 0,
    left = Infinity,
    top = -Infinity;
  const pts = new Float64Array(3 * Math.min(2000000, bytes.length));
  let group = -1,
    beam = 0;
  const groups = new Float64Array(pts.length / 3),
    beams = new Float64Array(groups.length),
    heads = [],
    track = [];
  function add(x, y, z) {
    check(
      Number.isFinite(x + y + z) &&
        z > 0 &&
        Math.max(Math.abs(x), Math.abs(y), z) <= 1e9,
      "Expected finite coordinates and positive depth in metres.",
    );
    check(n < 2000000, "Split the line at two million detections.");
    left = Math.min(left, x);
    top = Math.max(top, y);
    pts[n * 3] = x;
    pts[n * 3 + 1] = y;
    pts[n * 3 + 2] = z;
    groups[n] = group;
    beams[n] = beam;
    n++;
  }
  let turn = 0; // from true north to north of the local plane, in radians
  function project(lat, lon) {
    check(
      Math.abs(lat) <= 90 && Math.abs(lon) <= 180,
      "Invalid navigation coordinates.",
    );
    origin ??= [lat, lon];
    const { s12, azi1, azi2 } = geodesic.Geodesic.WGS84.Inverse(...origin, lat, lon);
    turn = (azi2 - azi1) * rad;
    return [s12 * Math.sin(azi1 * rad), s12 * Math.cos(azi1 * rad)];
  }
  if (ext === "csv") {
    const text = new TextDecoder("utf-8", { fatal: true })
      .decode(buffer)
      .trim();
    const lines = text.split(/\r?\n/);
    check(
      lines[0] === "x_m,y_m,depth_m,ping",
      "CSV header must be x_m,y_m,depth_m,ping",
    );
    for (let i = 1; i < lines.length; i++) {
      const fields = lines[i].split(",");
      check(
        fields.length === 4 &&
          fields.every((s) =>
            /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(s.trim()),
          ),
        "Invalid CSV row " + (i + 1),
      );
      const [x, y, z, p] = fields.map(Number);
      check(
        Number.isSafeInteger(p) && p >= 0,
        "Invalid ping ID at row " + (i + 1),
      );
      group = p;
      add(x, y, z);
    }
  } else if (ext === "all") {
    const nav = [],
      frames = [];
    // Milliseconds restart at midnight. Count on from the first day instead.
    let day;
    const clock = (p) => {
      const d = l(p + 4),
        number =
          Date.UTC(Math.floor(d / 1e4), (Math.floor(d / 100) % 100) - 1, d % 100) /
          86400000;
      day ??= number;
      check(
        number === day || number === day + 1,
        "Split recordings that cross midnight more than once.",
      );
      return l(p + 8) + (number - day) * 86400000;
    };
    for (let i = 0; i < bytes.length; ) {
      const size = l(i),
        p = i + 4,
        end = p + size;
      check(
        size >= 16 &&
          end <= bytes.length &&
          bytes[p] === 2 &&
          bytes[end - 3] === 3,
        "Bad frame at byte " + i,
      );
      let sum = 0;
      for (let a = p + 1; a < end - 3; a++) sum += bytes[a];
      check(sum % 65536 === u(end - 2), "Checksum mismatch at byte " + i);
      const kind = bytes[p + 1];
      if (kind === 80 || kind === 88) {
        check(size >= 27);
        const t = clock(p);
        if (kind === 80) {
          check(
            !nav.length || t > nav.at(-1)[0],
            "Position timestamps must increase.",
          );
          check(
            Math.abs(v.getInt32(p + 16, true)) <= 1800000000 &&
              Math.abs(v.getInt32(p + 20, true)) <= 1800000000,
            "Invalid navigation coordinates.",
          );
          nav.push([
            t,
            v.getInt32(p + 16, true) / 2e7,
            v.getInt32(p + 20, true) / 1e7,
          ]);
        } else {
          check(size >= 39 && 36 + 20 * u(p + 24) <= size - 3);
          frames.push([p, t]);
        }
      }
      i = end;
    }
    check(
      nav.length >= 2 && frames.length,
      "Requires P navigation and XYZ88 detections.",
    );
    project(nav[0][1], nav[0][2]);
    for (const [p, t] of frames) {
      if (t < nav[0][0] || t > nav.at(-1)[0]) continue;
      group++;
      let a = 0,
        b = nav.length - 1;
      while (b - a > 1) {
        const m = (a + b) >> 1;
        if (nav[m][0] <= t) a = m;
        else b = m;
      }
      const frac = (t - nav[a][0]) / (nav[b][0] - nav[a][0]);
      const at = (i) => nav[a][i] + frac * (nav[b][i] - nav[a][i]);
      // Interpolate longitude along the shorter arc and wrap for WGS84.
      const delta = nav[b][2] - nav[a][2];
      let longitude = at(2);
      if (Math.abs(delta) > 180) {
        longitude -= Math.sign(delta) * frac * 360;
        if (Math.abs(longitude) > 180) longitude -= Math.sign(longitude) * 360;
      }
      const [x, y] = project(at(1), longitude),
        angle = (u(p + 16) * rad) / 100 - turn,
        c = Math.cos(angle),
        s = Math.sin(angle);
      heads.push(u(p + 14));
      track.push([t, x, y]);
      for (let j = 0; j < u(p + 24); j++) {
        beam = j / u(p + 24);
        const q = p + 36 + j * 20,
          d = f(q),
          r = f(q + 4),
          along = f(q + 8);
        if (bytes[q + 16] < 128 && d > 0 && Number.isFinite(d + r + along))
          add(x + along * s + r * c, y + along * c - r * s, d + f(p + 20));
      }
    }
  } else if (ext === "gsf") {
    for (const p of gsfPings(buffer)) {
      const [x, y] = project(p.lat, p.lon),
        c = Math.cos(p.heading - turn),
        s = Math.sin(p.heading - turn);
      group++;
      heads.push(0);
      track.push([p.time, x, y]);
      for (let j = 0; j < p.beams; j++) {
        beam = j / p.beams;
        const r = p.across[j],
          a = p.along[j];
        if (p.good(j)) add(x + a * s + r * c, y + a * c - r * s, p.depth[j]);
      }
    }
  } else if (ext === "s7k") {
    for (const p of s7kPings(buffer)) {
      const [x, y] = project(p.lat, p.lon),
        c = Math.cos(p.heading - turn),
        s = Math.sin(p.heading - turn);
      group++;
      heads.push(p.head);
      track.push([p.time, x, y]);
      for (let j = 0; j < p.beams; j++) {
        beam = j / p.beams;
        const r = p.across(j),
          a = p.along(j);
        if (p.good(j)) add(x + a * s + r * c, y + a * c - r * s, p.depth(j));
      }
    }
  } else {
    for (let p = 0; p < bytes.length; ) {
      const size = l(p),
        end = p + size - 4;
      check(size >= 24 && end + 4 <= bytes.length && l(end) === size);
      if (l(p + 4) === 0x5a524d23) {
        group++;
        check(
          [0, 2, 3].includes(bytes[p + 8]) &&
            p + 36 <= end &&
            u(p + 20) === 1 &&
            u(p + 22) === 1,
          "Expected unpartitioned MRZ v0, v2 or v3.",
        );
        const i = p + 24 + u(p + 24);
        check(u(p + 24) >= 12 && i + 140 <= end && u(i) >= 140);
        const lat = v.getFloat64(i + 124, true),
          lon = v.getFloat64(i + 132, true);
        check(Math.abs(lat) <= 90 && Math.abs(lon) <= 180, "Invalid MRZ position.");
        if (!origin) project(lat, lon);
        const rx = i + u(i) + u(i + 92) * u(i + 94);
        check(rx + 32 <= end && u(rx) >= 32);
        const count = u(rx + 2),
          stride = u(rx + 6),
          start = rx + u(rx) + u(rx + 28) * u(rx + 30);
        check(stride >= 120 && start + count * stride <= end);
        if (bytes[p + 8] === 3)
          check(u(i) === 152 && u(rx) === 32 && stride === 120);
        heads.push(bytes[p + 29] * 256 + bytes[p + 31]);
        track.push([
          l(p + 12) * 1000 + Math.floor(l(p + 16) / 1e6),
          ...project(lat, lon),
        ]);
        for (let j = 0; j < count; j++) {
          beam = j / count;
          const q = start + j * stride,
            z = f(q + 96) - f(i + 108);
          if (!bytes[q + 3] && bytes[q + 4] > 0 && z > 0 && Number.isFinite(z)) {
            // MRZ offsets can put a sounding across the date line.
            const x = lon + f(q + 92);
            add(...project(lat + f(q + 88), Math.abs(x) > 180 ? x - Math.sign(x) * 360 : x), z);
          }
        }
      }
      p = end + 4;
    }
  }
  let names = groups;
  check(n >= 3, "No usable survey. At least three valid detections required.");
  if (ext === "csv") {
    // Plain XYZ has no beams or clock. Use the order inside each ping instead.
    const ids = [...new Set(groups.subarray(0, n))].sort((a, b) => a - b),
      index = new Map(ids.map((id, i) => [id, i])),
      sizes = new Uint32Array(ids.length),
      seen = new Uint32Array(ids.length);
    names = groups.slice(0, n);
    for (let i = 0; i < n; i++) sizes[index.get(groups[i])]++;
    for (let i = 0; i < n; i++) {
      const p = index.get(groups[i]);
      beams[i] = seen[p]++ / sizes[p];
      groups[i] = p;
      heads[p] = 0;
    }
  }
  const { hidden, summary } = review(
    pts,
    n,
    groups,
    beams,
    heads,
    ext === "csv" ? null : track,
  );
  const row = (i) => Math.floor((top - pts[3 * i + 1]) / h),
    col = (i) => Math.floor((pts[3 * i] - left) / h);
  let asked = h;
  const notes = [];
  let right = -Infinity,
    bottom = Infinity,
    rows = 0,
    cols = 0;
  for (let i = 0; i < n; i++) {
    right = Math.max(right, pts[3 * i]);
    bottom = Math.min(bottom, pts[3 * i + 1]);
  }
  // Coarsen the requested spacing only as far as the grid limits require.
  function fit(cells) {
    const fits = (size) => {
      const a = Math.floor((top - bottom) / size) + 1,
        b = Math.floor((right - left) / size) + 1;
      return Math.max(a, b) <= 4096 && a * b <= cells;
    };
    if (fits(asked)) return asked;
    for (let power = -2; power < 5; power++)
      for (const step of [1, 1.5, 2, 3, 4, 5, 6, 8]) {
        const size = power < 0 ? step / 10 ** -power : step * 10 ** power;
        if (size > asked && size <= 10000 && fits(size)) return size;
      }
    return asked;
  }
  // Smallest spacing, from 0.5 m, at which the soundings form a surface.
  function choose(cells) {
    let best = 10000,
      most = -1;
    for (let power = -2; power < 5; power++)
      for (const step of [1, 1.5, 2, 3, 4, 5, 6, 8]) {
        const size = power < 0 ? step / 10 ** -power : step * 10 ** power;
        const a = Math.floor((top - bottom) / size) + 1,
          b = Math.floor((right - left) / size) + 1;
        if (size < 0.5 || size > 10000 || Math.max(a, b) > 4096 || a * b > cells)
          continue;
        const w = b + 2,
          grid = new Uint8Array((a + 2) * w);
        for (let i = 0; i < n; i++)
          grid[
            (Math.floor((top - pts[3 * i + 1]) / size) + 1) * w +
              Math.floor((pts[3 * i] - left) / size) +
              1
          ] = 1;
        let near = 0,
          total = 0;
        for (let k = w; k < grid.length - w; k++)
          if (grid[k]) {
            total++;
            near += grid[k - 1] + grid[k + 1] + grid[k - w] + grid[k + w];
          }
        const share = near / (4 * total);
        if (share >= 0.85) return size;
        if (share > most) {
          best = size;
          most = share;
        }
      }
    return best;
  }
  const size = (cells) => {
    if (auto) asked = choose(cells);
    return fit(cells);
  };
  h = size(adaptive ? 16000 : 180000);
  if (adaptive) {
    const load = new Map();
    for (let i = 0; i < n; i++) {
      const k = row(i) * 4096 + col(i);
      load.set(k, (load.get(k) || 0) + 1);
    }
    if (n > 250000 || Math.max(...load.values()) > 1500) {
      adaptive = false;
      h = size(180000);
      notes.push(
        "This line is too dense for Adaptive local. Showing Cell mean.",
      );
    }
  }
  if (auto)
    notes.push("Cell size " + h + " m, chosen from the sounding spacing.");
  else if (h !== asked)
    notes.push(
      "The area is too large for " + asked + " m cells. Using " + h + " m.",
    );
  for (let i = 0; i < n; i++) {
    rows = Math.max(rows, row(i) + 1);
    cols = Math.max(cols, col(i) + 1);
  }
  check(
    rows * cols <= 180000 && Math.max(rows, cols) <= 4096,
    "Grid too large. Increase cell size or split the survey.",
  );
  const counts = new Uint32Array(rows * cols),
    total = new Float64Array(counts.length),
    marked = new Uint32Array(counts.length),
    rest = new Float64Array(counts.length),
    cell = new Uint32Array(n);
  for (let i = 0; i < n; i++) {
    const k = row(i) * cols + col(i);
    cell[i] = k;
    counts[k]++;
    total[k] += pts[i * 3 + 2];
    if (hidden[i]) marked[k]++;
    else rest[k] += pts[i * 3 + 2];
  }
  let minimum = Infinity,
    maximum = -Infinity,
    occupied = 0;
  let cloud;
  if (adaptive) {
    cloud = new Float64Array(n * 4);
    for (let i = 0; i < n; i++) {
      cloud.set(pts.subarray(3 * i, 3 * i + 3), 4 * i);
      cloud[4 * i + 3] = groups[i];
    }
  }
  const depth_m = Array.from(total, (sum, k) => {
    if (!counts[k]) return null;
    const z = sum / counts[k];
    minimum = Math.min(minimum, z);
    maximum = Math.max(maximum, z);
    occupied++;
    return z;
  });
  return {
    shape: [rows, cols],
    cell_m: h,
    requested_cell_m: asked,
    notes,
    x0: left + h / 2,
    y0: top - h / 2,
    minimum,
    maximum,
    points: n,
    occupied,
    origin_lat_lon: origin,
    method: "mean",
    depth_m,
    unmarked_m: Array.from(rest, (sum, k) =>
      counts[k] > marked[k] ? sum / (counts[k] - marked[k]) : null,
    ),
    marked: Array.from(marked),
    checks: summary,
    cloud,
    soundings: {
      pts: pts.slice(0, 3 * n),
      hidden,
      ping: names.slice(0, n),
      cell,
      beam: beams.slice(0, n),
      row: groups.slice(0, n),
      head: heads,
      origin,
      times: ext === "csv" ? null : track.map((t) => t[0]),
    },
  };
}
onmessage = async ({ data: { file, h, adaptive, soundings, marked, first, cleaned, pass } }) => {
  try {
    if (cleaned) {
      check(cleaned.size <= 128 * 1024 ** 2, "Limit 128 MiB. Split the cleaned file.");
      const compared = compareCleaned(
        soundings,
        /\.gsf$/i.test(cleaned.name)
          ? gsfTable(await cleaned.arrayBuffer())
          : readTable(await cleaned.text(), cleaned.name),
      );
      return postMessage({ compared });
    }
    if (soundings && !pass) {
      const text = new Blob(table(soundings, marked, first), { type: "text/plain" });
      return postMessage({ text });
    }
    if (pass) file = pass;
    const ext = file.name.split(".").pop().toLowerCase();
    check(
      ["all", "kmall", "gsf", "s7k", "csv"].includes(ext),
      "Open an ALL, KMALL, GSF, S7K or CSV file.",
    );
    check(
      file.size <= 256 * 1024 ** 2 &&
        (ext !== "csv" || file.size <= 32 * 1024 ** 2),
      "Limit 256 MiB binary / 32 MiB CSV. Split this recording.",
    );
    const buffer = await file.arrayBuffer();
    const result = parse(buffer, ext, pass ? null : h, !pass && adaptive);
    if (pass)
      return postMessage({
        passes: comparePasses(soundings, result.soundings) ?? "none",
      });
    result.sha256 = await sha(buffer);
    const cloud = result.cloud;
    delete result.cloud;
    const kept = result.soundings;
    delete result.soundings;
    if (cloud) {
      const [depth, noise, weight, spread] = await compute(
        ["scipy"],
        {
          spacing: result.cell_m,
          nr: result.shape[0],
          nc: result.shape[1],
        },
        "points.bin",
        new Uint8Array(cloud.buffer),
        "adapt",
      );
      result.mean_m = result.depth_m;
      result.depth_m = depth;
      result.residual_m = noise;
      result.spread_m = spread;
      result.quadratic_weight = weight;
      const valid = depth.filter((z) => z != null);
      result.minimum = Math.min(...valid);
      result.maximum = Math.max(...valid);
      result.occupied = valid.length;
      result.method = "local";
    }
    postMessage({ result, soundings: kept }, [
      kept.pts.buffer,
      kept.hidden.buffer,
      kept.ping.buffer,
      kept.cell.buffer,
      kept.beam.buffer,
      kept.row.buffer,
    ]);
  } catch (e) {
    fail(/DataView/.test(e.message) ? Error("This file is damaged or incomplete.") : e);
  }
};
