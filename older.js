"use strict";
// Browser copy of modern in src/sonar_integrity/kongsberg.py. Sonars before
// about 2008 store depths in D datagrams, some of them big-endian. Rewrite
// these files in the current layout. Other files come back unchanged.
function currentLayout(buffer) {
  const v = new DataView(buffer),
    b = new Uint8Array(buffer);
  if (b.length < 8) return buffer;
  const little = v.getUint32(0, true) <= 2 ** 24,
    u = (i) => v.getUint16(i, little),
    records = [];
  let depths = 0;
  for (let i = 0; i < b.length; ) {
    check(i + 4 <= b.length, "Bad frame at byte " + i);
    const size = v.getUint32(i, little),
      p = i + 4,
      end = p + size;
    check(
      size >= 16 && end <= b.length && b[p] === 2 && b[end - 3] === 3,
      "Bad frame at byte " + i,
    );
    let sum = 0;
    for (let a = p + 1; a < end - 3; a++) sum += b[a];
    check(sum % 65536 === u(end - 2), "Checksum mismatch at byte " + i);
    if (b[p + 1] === 88) {
      check(little);
      return buffer;
    }
    if (b[p + 1] === 80) {
      check(size >= 27);
      records.push([p, 27]);
    } else if (b[p + 1] === 68) {
      const valid = size >= 32 ? b[p + 23] : Infinity;
      check(28 + 16 * valid <= size - 4 && valid <= b[p + 22]);
      records.push([p, 39 + 20 * b[p + 22]]);
      depths++;
    }
    i = end;
  }
  if (!depths) return buffer;
  const out = new ArrayBuffer(records.reduce((n, r) => n + 4 + r[1], 0)),
    w = new DataView(out);
  let q = 0;
  for (const [p, size] of records) {
    w.setUint32(q, size, true);
    q += 4;
    const kind = b[p + 1];
    w.setUint8(q, 2);
    w.setUint8(q + 1, kind === 80 ? 80 : 88);
    for (const i of [2, 12, 14]) w.setUint16(q + i, u(p + i), true);
    for (const i of [4, 8]) w.setUint32(q + i, v.getUint32(p + i, little), true);
    if (kind === 80)
      for (const i of [16, 20]) w.setInt32(q + i, v.getInt32(p + i, little), true);
    else {
      const beams = b[p + 22],
        valid = b[p + 23],
        z = b[p + 24] / 100,
        xy = b[p + 25] / 100,
        // The two deep sonars use the sign bit for more depth.
        deep = [120, 300].includes(u(p + 2));
      w.setUint16(q + 16, u(p + 16), true);
      w.setUint16(q + 18, u(p + 18), true);
      // Whole 655.36 m steps of the transducer depth are counted apart.
      const steps = v.getInt8(p + 28 + 16 * valid);
      w.setFloat32(q + 20, (u(p + 20) + 65536 * steps) / 100, true);
      w.setUint16(q + 24, beams, true);
      w.setUint16(q + 26, valid, true);
      for (let j = 0; j < beams; j++) w.setUint8(q + 36 + 20 * j + 16, 128);
      for (let j = 0; j < valid; j++) {
        const o = p + 28 + 16 * j,
          beam = b[o + 15];
        check(beam >= 1 && beam <= beams);
        const t = q + 36 + 20 * (beam - 1);
        w.setFloat32(t, (deep ? u(o) : v.getInt16(o, little)) * z, true);
        w.setFloat32(t + 4, v.getInt16(o + 2, little) * xy, true);
        w.setFloat32(t + 8, v.getInt16(o + 4, little) * xy, true);
        w.setUint8(t + 16, 0);
      }
    }
    let sum = 0;
    for (let a = q + 1; a < q + size - 3; a++) sum += w.getUint8(a);
    w.setUint8(q + size - 3, 3);
    w.setUint16(q + size - 2, sum % 65536, true);
    q += size;
  }
  return out;
}
