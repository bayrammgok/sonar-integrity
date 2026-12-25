"use strict";
// Browser copy of src/sonar_integrity/s7k.py. Only files that Teledyne PDS
// logged hold a depth for every beam. Others are refused, not guessed.
function* s7kPings(buffer) {
  const bytes = new Uint8Array(buffer),
    v = new DataView(buffer),
    u2 = (i) => v.getUint16(i, true),
    u4 = (i) => v.getUint32(i, true),
    f4 = (i) => v.getFloat32(i, true),
    f8 = (i) => v.getFloat64(i, true),
    need = (test, text = "Unsupported or damaged s7k file") => check(test, text);
  let raw = false,
    first = null;
  need(bytes.length >= 8 && u4(4) === 0xffff);
  for (let at = 0; at < bytes.length; ) {
    need(at + 68 <= bytes.length);
    const start = at,
      size = u4(at + 8),
      extra = u4(at + 12) && at + u4(at + 12),
      end = at + size - 4;
    need(u4(at + 4) === 0xffff && size >= 68 && end + 4 <= bytes.length);
    at += size;
    if (u4(start + 32) !== 7027) continue;
    const body = start + 4 + u2(start + 2);
    need(body + 99 <= end && extra <= end);
    if (u2(start + 48) & 1) {
      let sum = 0;
      for (let i = start; i < end; i++) sum += bytes[i];
      need(sum === u4(end), "Bad checksum at " + start);
    }
    const year = u2(start + 20),
      day = u2(start + 22),
      sec = f4(start + 24),
      hour = bytes[start + 28],
      minute = bytes[start + 29];
    need(day >= 1 && day <= 366 && sec >= 0 && sec < 60 && hour < 24 && minute < 60);
    const multi = u2(body + 12),
      beams = u4(body + 14),
      width = u4(body + 18),
      list = body + 99;
    need(beams <= 65535 && width >= 18 && list + beams * width <= (extra || end));
    if (!extra) {
      raw = true;
      continue;
    }
    need(end - extra === 45 + 20 * beams);
    const lat = f8(extra + 4),
      lon = f8(extra + 12),
      heading = f4(extra + 20);
    // PDS writes placeholders until the position and the compass are ready.
    if (!(Math.abs(lat) <= Math.PI / 2 && Math.abs(lon) <= Math.PI && Math.abs(heading) < 7)) continue;
    if (!beams || (lat === 0 && lon === 0)) continue;
    const days = Date.UTC(Math.max(year, 1), 0, day);
    first ??= days;
    const rows = extra + 45,
      depth = (i) => f4(rows + 20 * i),
      along = (i) => f4(rows + 20 * i + 4),
      across = (i) => f4(rows + 20 * i + 8);
    yield {
      lat: lat / rad,
      lon: lon / rad,
      time: days - first + (hour * 60 + minute) * 60000 + Math.round(sec * 1000),
      head: u2(start + 42) * 256 + multi,
      heading,
      beams,
      depth,
      along,
      across,
      good(i) {
        const flags = u4(list + i * width + 10),
          quality = u4(list + i * width + 14);
        // Found by magnitude, by phase, or not at all. Quality type 1 adds two
        // tests of the sonar itself, brightness and colinearity.
        return (
          depth(i) > 0 &&
          Number.isFinite(depth(i) + along(i) + across(i)) &&
          (flags & 3) !== 0 &&
          (((flags >>> 2) & 127) !== 1 || (quality & 3) === 3)
        );
      },
    };
  }
  need(
    !raw || first !== null,
    "This s7k file holds raw ranges without depths. Open a file logged by Teledyne PDS, or export the line as GSF.",
  );
}
