"use strict";
// Browser copy of src/sonar_integrity/gsf.py. Soundings with an odd beam flag
// were rejected by an editor or a filter and are left out.
const DEPTH_PART = 1,
  ACROSS_PART = 2,
  ALONG_PART = 3,
  FLAG_PART = 16,
  SCALE_PART = 100;
function* gsfPings(buffer) {
  const bytes = new Uint8Array(buffer),
    v = new DataView(buffer),
    need = (test, text = "Unsupported or damaged GSF file") => check(test, text),
    scales = new Map(),
    used = [DEPTH_PART, ACROSS_PART, ALONG_PART, FLAG_PART, SCALE_PART];
  // One number per beam. Files store them in 1, 2 or 4 bytes.
  function values([at, size], beams, scale, signed) {
    const width = Math.floor(size / beams),
      bits = 8 * width;
    need([1, 2, 4].includes(width) && scale && scale[0] !== 0);
    const read = (signed ? "getInt" : "getUint") + bits;
    return Float64Array.from(
      { length: beams },
      (_, i) => v[read](at + i * width) / scale[0] - scale[1],
    );
  }
  let opened = false;
  need(bytes.length);
  for (let at = 0; at < bytes.length; ) {
    need(at + 8 <= bytes.length);
    const size = v.getUint32(at),
      word = v.getUint32(at + 4);
    at += 8;
    if (word >>> 31) {
      // the top bit announces a checksum
      need(at + 4 + size <= bytes.length);
      const total = v.getUint32(at);
      at += 4;
      let sum = 0;
      for (let i = at; i < at + size; i++) sum += bytes[i];
      need(sum % 2 ** 32 === total, "Bad checksum at " + at);
    }
    const start = at,
      end = at + size;
    need(end <= bytes.length);
    at = end;
    if (!opened)
      need(
        new TextDecoder("latin1").decode(bytes.subarray(start, start + 7)) ===
          "GSF-v03",
      );
    opened = true;
    if ((word & 0x3fffff) !== 2) continue;
    need(start + 56 <= end);
    const beams = v.getInt16(start + 16),
      parts = new Map();
    for (let i = start + 56; i + 4 <= end; ) {
      const head = v.getUint32(i),
        kind = head >>> 24,
        length = head & 0xffffff;
      i += 4;
      if (i + length > end) {
        // Some writers count a few bytes too many in the unused echo series.
        need(!used.includes(kind));
        break;
      }
      if (kind === SCALE_PART) {
        const count = v.getInt32(i);
        need(count >= 0 && 4 + 12 * count <= length);
        for (let k = 0; k < count; k++) {
          const q = i + 4 + 12 * k;
          scales.set(v.getUint32(q) >>> 24, [v.getInt32(q + 4), v.getInt32(q + 8)]);
        }
      } else parts.set(kind, [i, length]);
      i += length;
    }
    const lon = v.getInt32(start + 8) / 1e7,
      lat = v.getInt32(start + 12) / 1e7;
    if (beams < 1 || !parts.has(DEPTH_PART) || !parts.has(ACROSS_PART)) continue;
    // 91 and 181 stand for unknown
    if (Math.abs(lat) > 90 || Math.abs(lon) > 180) continue;
    const part = (kind, signed) =>
        values(parts.get(kind), beams, scales.get(kind), signed),
      depth = part(DEPTH_PART, false),
      across = part(ACROSS_PART, true),
      along = parts.has(ALONG_PART)
        ? part(ALONG_PART, true)
        : new Float64Array(beams),
      flags = parts.get(FLAG_PART);
    need(!flags || flags[1] >= beams);
    yield {
      lat,
      lon,
      time:
        v.getInt32(start) * 1000 + Math.floor(v.getInt32(start + 4) / 1e6),
      heading: (v.getUint16(start + 30) / 100) * (Math.PI / 180),
      beams,
      depth,
      across,
      along,
      good: (i) => depth[i] > 0 && !(flags && bytes[flags[0] + i] % 2),
    };
  }
}
// Longitude, latitude and depth of every kept sounding, in one flat list. The
// offsets are added in the plane around the first ping, as for an opened line.
function gsfTable(buffer) {
  const rows = [],
    earth = geodesic.Geodesic.WGS84;
  let origin;
  for (const p of gsfPings(buffer)) {
    origin ??= [p.lat, p.lon];
    const { s12, azi1, azi2 } = earth.Inverse(...origin, p.lat, p.lon),
      heading = p.heading - (azi2 - azi1) * rad,
      c = Math.cos(heading),
      s = Math.sin(heading),
      x = s12 * Math.sin(azi1 * rad),
      y = s12 * Math.cos(azi1 * rad);
    for (let i = 0; i < p.beams; i++) {
      if (!p.good(i)) continue;
      const east = x + p.along[i] * s + p.across[i] * c,
        north = y + p.along[i] * c - p.across[i] * s,
        { lat2, lon2 } = earth.Direct(
          ...origin,
          Math.atan2(east, north) / rad,
          Math.hypot(east, north),
        );
      rows.push(lon2, lat2, p.depth[i]);
    }
  }
  check(rows.length, "This GSF file holds no usable soundings");
  return rows;
}
