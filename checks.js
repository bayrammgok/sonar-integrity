"use strict";
// Browser copy of src/sonar_integrity/checks.py. tools/check_cues.cjs compares
// both on the same soundings. Cues mark data to look at, not proven errors.
const SECTORS = 16,
  HALF = 10,
  SUPPORT = 5,
  JUMP = 0.1,
  SCALE = 1.4826,
  SHARE = 0.1,
  UNSETTLED = 1 / 3;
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
// pts: x, y, depth triples. ping and sector: one value per sounding.
// head: transducer or fan per ping. track: [ms, east, north] per ping or null.
function review(pts, n, ping, sector, head, track) {
  const pings = head.length,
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
  const hidden = new Uint8Array(n),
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
      const k = p * SECTORS + sector[i];
      if (
        Math.abs(pts[3 * i + 2] - ref[k]) >
        Math.min(Math.max(6 * scatter[k], JUMP * ref[k]), 2 * JUMP * ref[k])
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
    for (const i of rows)
      if (unsettled[p] || split[p * SECTORS + sector[i]] >= UNSETTLED)
        hidden[i] = 1;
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
