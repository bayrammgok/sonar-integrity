"use strict";
// Corrections by hand. The person picks a cell and decides about its soundings.
// The recording and the first, automatic marks stay as they are.
function corrections(data, points, old) {
  const { hidden, cell } = points,
    [rows, cols] = data.shape,
    first = hidden.slice(),
    changed = new Set(),
    steps = [];
  let version = 0;
  // Soundings of cell k are order[from[k]] to order[from[k + 1] - 1].
  const from = new Uint32Array(rows * cols + 1);
  for (const k of cell) from[k + 1]++;
  for (let k = 0; k < rows * cols; k++) from[k + 1] += from[k];
  const next = from.slice(),
    order = new Uint32Array(cell.length);
  cell.forEach((k, i) => (order[next[k]++] = i));
  function cells(k, reach) {
    const found = [],
      r = Math.floor(k / cols),
      c = k % cols;
    for (let i = Math.max(0, r - reach); i <= Math.min(rows - 1, r + reach); i++)
      for (let j = Math.max(0, c - reach); j <= Math.min(cols - 1, c + reach); j++)
        if (from[i * cols + j + 1] > from[i * cols + j]) found.push(i * cols + j);
    return found;
  }
  const members = (list) =>
    list.flatMap((k) => Array.from(order.subarray(from[k], from[k + 1])));
  // Average every touched cell again.
  function regrid(list) {
    for (const k of list) {
      let marked = 0,
        sum = 0;
      const own = order.subarray(from[k], from[k + 1]);
      for (const i of own)
        if (hidden[i]) marked++;
        else sum += points.pts[3 * i + 2];
      data.marked[k] = marked;
      data.unmarked_m[k] = marked < own.length ? sum / (own.length - marked) : null;
    }
  }
  function apply(changes) {
    version++;
    for (const [i, value] of changes) {
      hidden[i] = value;
      if (value === first[i]) changed.delete(i);
      else changed.add(i);
    }
    regrid(new Set(changes.map(([i]) => cell[i])));
  }
  if (old) apply(old);
  return {
    first,
    describe(k, reach) {
      const list = members(cells(k, reach)),
        z = list.map((i) => points.pts[3 * i + 2]);
      return {
        soundings: list.length,
        marked: list.reduce((a, i) => a + hidden[i], 0),
        low: z.reduce((a, b) => Math.min(a, b), Infinity),
        high: z.reduce((a, b) => Math.max(a, b), -Infinity),
      };
    },
    // Set the mark of every sounding under the brush. Returns how many changed.
    set(k, reach, value) {
      const list = members(cells(k, reach)).filter((i) => hidden[i] !== value);
      if (!list.length) return 0;
      steps.push({ k, before: list.map((i) => [i, hidden[i]]) });
      apply(list.map((i) => [i, value]));
      return list.length;
    },
    undo() {
      const step = steps.pop();
      if (step) apply(step.before);
      return step?.k;
    },
    // Set marks one by one: [sounding, value] pairs. The caller keeps the undo.
    put: apply,
    steps: () => steps.length,
    version: () => version,
    changed: () => changed.size,
    changes: () => Array.from(changed, (i) => [i, hidden[i]]),
  };
}
if (typeof module === "object") module.exports = { corrections };
