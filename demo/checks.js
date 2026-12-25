"use strict";
// Browser copy of src/sonar_integrity/checks.py. tools/check_cues.cjs compares
// both on the same soundings. Cues mark data to look at, not proven errors.
const SECTORS = 16,
  HALF = 10,
  SUPPORT = 5,
  JUMP = 0.1,
  SCALE = 1.4826,
  SHARE = 0.1,
  UNSETTLED = 1 / 3,
  SLIGHT = 0.02,
  NEAR = 4,
  WIDE = 12,
  FLOOR = 0.001,
  CYCLE = 0.25,
  SPARSE = 8,
  STRAY = 8;
function median(values) {
  const a = Float64Array.from(values).sort(),
    m = a.length >> 1;
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}
function places(marked, reach = 3) {
  const found = [];
  marked.forEach((on, i) => {
    if (!on) return;
    if (found.length && i - found.at(-1)[1] <= reach) found.at(-1)[1] = i;
    else found.push([i, i]);
  });
  return found;
}
// Move the k-th smallest of the first n values to place k.
function select(a, n, k) {
  let lo = 0,
    hi = n - 1;
  while (lo < hi) {
    const pivot = a[(lo + hi) >> 1];
    let i = lo,
      j = hi;
    while (i <= j) {
      while (a[i] < pivot) i++;
      while (a[j] > pivot) j--;
      if (i <= j) {
        const t = a[i];
        a[i++] = a[j];
        a[j--] = t;
      }
    }
    if (k <= j) hi = j;
    else if (k >= i) lo = i;
    else break;
  }
  return a[k];
}
// Median of the finite values around every cell.
function around(grid, rows, cols, wide) {
  const out = new Float64Array(grid.length).fill(NaN),
    near = new Float64Array((2 * NEAR + 1) * (2 * wide + 1));
  for (let r = 0; r < rows; r++)
    for (let c = 0; c < cols; c++) {
      let n = 0;
      const last = Math.min(cols - 1, c + wide);
      for (let i = Math.max(0, r - NEAR); i <= Math.min(rows - 1, r + NEAR); i++)
        for (let j = Math.max(0, c - wide); j <= last; j++) {
          const z = grid[i * cols + j];
          if (z === z) near[n++] = z;
        }
      if (!n) continue;
      const high = select(near, n, n >> 1);
      let low = high;
      if (n % 2 === 0) {
        low = -Infinity;
        for (let i = 0; i < n >> 1; i++) if (near[i] > low) low = near[i];
      }
      out[r * cols + c] = (low + high) / 2;
    }
  return out;
}
// Beam number of every sounding, from its position 0-1 inside the ping.
function columns(members, beam) {
  let step = Infinity;
  for (const rows of members) {
    const own = Float64Array.from(rows, (i) => beam[i]).sort();
    for (let i = 1; i < own.length; i++) {
      const d = own[i] - own[i - 1];
      if (d > 1e-6 && d < step) step = d;
    }
  }
  // Round half to even, as NumPy does.
  return (i) => {
    if (step === Infinity) return 0;
    const v = beam[i] / step,
      r = Math.round(v);
    return r - v === 0.5 && r % 2 ? r - 1 : r;
  };
}
// Mark single soundings that stand out from the pings and beams around them.
function strays(pts, members, beam, head) {
  const found = new Uint8Array(beam.length),
    compared = found.slice();
  const column = columns(members, beam);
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
    if (!pings.length || pings.length * cols > 1e6 + SPARSE * count) continue;
    const grid = new Float64Array(pings.length * cols).fill(NaN);
    pings.forEach((p, r) => {
      for (const i of members[p]) grid[r * cols + column(i)] = pts[3 * i + 2];
    });
    let good = grid.slice(),
      bad;
    for (let pass = 0; pass < 2; pass++) {
      const middle = around(good, pings.length, cols, NEAR),
        off = grid.map((z, k) => Math.abs(z - middle[k])),
        scatter = around(
          off.map((d, k) => (good[k] === good[k] ? d : NaN)),
          pings.length,
          cols,
          WIDE,
        );
      bad = grid.map((z, k) => {
        const floor = FLOOR * z,
          s = SCALE * scatter[k];
        return off[k] < STRAY * (s > floor ? s : floor) ? 0 : 1;
      });
      good = grid.map((z, k) => (bad[k] ? NaN : z));
    }
    pings.forEach((p, r) => {
      for (const i of members[p]) {
        found[i] = bad[r * cols + column(i)];
        compared[i] = 1;
      }
    });
  }
  return [found, compared];
}
// pts: x, y, depth triples. ping and beam (0-1): one value per sounding.
// head: transducer or fan per ping. track: [ms, east, north] per ping or null.
function review(pts, n, ping, beam, head, track) {
  const pings = head.length,
    sector = Uint8Array.from({ length: n }, (_, i) =>
      Math.min(Math.floor(beam[i] * SECTORS), SECTORS - 1),
    ),
    members = Array.from({ length: pings }, () => []);
  for (let i = 0; i < n; i++) members[ping[i]].push(i);
  const blocks = members.map((rows) => {
    const cells = Array.from({ length: SECTORS }, () => []);
    for (const i of rows) cells[sector[i]].push(pts[3 * i + 2]);
    return cells.map((c) => (c.length ? median(c) : NaN));
  });
  const ref = new Float64Array(pings * SECTORS).fill(NaN),
    scatter = ref.slice(),
    split = ref.slice();
  for (const value of new Set(head)) {
    const rows = [];
    for (let i = 0; i < pings; i++)
      if (head[i] === value && members[i].length) rows.push(i);
    rows.forEach((p, i) => {
      const near = rows.slice(Math.max(0, i - HALF), i + HALF + 1);
      for (let j = 0; j < SECTORS; j++) {
        const v = near.map((q) => blocks[q][j]).filter(Number.isFinite);
        if (v.length < SUPPORT) continue;
        const m = median(v);
        ref[p * SECTORS + j] = m;
        const away = v.map((a) => Math.abs(a - m));
        scatter[p * SECTORS + j] = SCALE * median(away);
        split[p * SECTORS + j] =
          away.filter((a) => a > JUMP * m).length / v.length;
      }
    });
  }
  const [single, compared] = strays(pts, members, beam, head),
    hidden = new Uint8Array(n),
    jump = [],
    unsettled = [],
    middle = [];
  const off = (i) => {
    const r = ref[ping[i] * SECTORS + sector[i]];
    return Number.isFinite(r) ? pts[3 * i + 2] - r : 0;
  };
  members.forEach((rows, p) => {
    let bad = 0,
      known = 0,
      loose = 0;
    for (const i of rows) {
      const k = p * SECTORS + sector[i],
        // Where the stray rule ran, a block must have moved as a whole.
        moved =
          !compared[i] ||
          Math.abs(blocks[p][sector[i]] - ref[k]) > JUMP * ref[k];
      if (
        single[i] ||
        (moved &&
          Math.abs(pts[3 * i + 2] - ref[k]) >
            Math.min(Math.max(6 * scatter[k], JUMP * ref[k]), 2 * JUMP * ref[k]))
      )
        hidden[i] = 1;
      bad += hidden[i];
    }
    for (let k = p * SECTORS; k < (p + 1) * SECTORS; k++) {
      known += Number.isFinite(ref[k]);
      loose += split[k] >= UNSETTLED;
    }
    jump.push(bad > 0 && bad >= SHARE * rows.length);
    unsettled.push(known > 0 && 2 * loose >= known);
    for (const i of rows) {
      const k = p * SECTORS + sector[i];
      if (
        unsettled[p] ||
        (split[k] >= UNSETTLED &&
          (!compared[i] || Math.abs(pts[3 * i + 2] - ref[k]) > SLIGHT * ref[k]))
      )
        hidden[i] = 1;
    }
    middle.push(rows.length ? median(rows.map((i) => pts[3 * i + 2])) : null);
  });
  const marked = jump.map((on, i) => on || unsettled[i]);
  const items = places(marked).map(([first, last]) => {
    let k = -1;
    for (let p = first; p <= last; p++)
      for (const i of members[p])
        if (k < 0 || Math.abs(off(i)) > Math.abs(off(k))) k = i;
    return {
      kind: unsettled.slice(first, last + 1).some(Boolean)
        ? "unsettled"
        : "jump",
      first,
      last,
      east: pts[3 * k],
      north: pts[3 * k + 1],
      depth: pts[3 * k + 2],
      expected: pts[3 * k + 2] - off(k),
    };
  });
  let typical = null,
    gaps = 0;
  if (track) {
    const steps = track.slice(1).map((t, i) => t[0] - track[i][0]),
      positive = steps.filter((s) => s > 0);
    if (positive.length >= SUPPORT) {
      typical = median(positive);
      const waits = positive.filter((s) => s > 3 * typical);
      if (waits.length >= CYCLE * positive.length) typical = median(waits);
      steps.forEach((step, i) => {
        if (step <= Math.max(3 * typical, 1000)) return;
        gaps++;
        items.push({
          kind: "gap",
          first: i,
          last: i + 1,
          seconds: step / 1000,
          metres: Math.hypot(
            track[i + 1][1] - track[i][1],
            track[i + 1][2] - track[i][2],
          ),
        });
      });
    }
  }
  items.sort((a, b) => a.first - b.first);
  const sum = (list) => list.reduce((a, b) => a + Number(b), 0);
  return {
    hidden,
    summary: {
      pings,
      jump_pings: sum(jump),
      unsettled_pings: sum(unsettled),
      marked_pings: sum(marked),
      marked_soundings: hidden.reduce((a, b) => a + b, 0),
      stray_soundings: sum(single.subarray(0, n)),
      shapes: shapes(pts, members, beam, head, hidden),
      typical_interval_ms: typical,
      gaps,
      places: items,
      ping_depth_m: middle,
      ping_state: jump.map((on, i) => Number(on) + 2 * unsettled[i]),
      ping_time_ms: track && track.map((t) => t[0]),
      track: track && track.map((t) => [t[1], t[2]]),
    },
  };
}
