"use strict";
// Browser copy of src/sonar_integrity/export.py. tools/check_cues.cjs compares
// both. Every sounding is in exactly one of the two files. With the first,
// automatic marks, write only the soundings that were changed by hand.
function table({ pts, hidden, ping, origin, times }, marked, first) {
  const parts = [];
  let text = "";
  if (marked)
    text =
      (origin ? "longitude,latitude" : "x_m,y_m") +
      ",depth_m,ping,time_of_day" +
      (first ? ",changed_by_hand\n" : "\n");
  for (let i = 0; i < hidden.length; i++) {
    if (first ? hidden[i] === first[i] : Boolean(hidden[i]) !== marked) continue;
    let x = pts[3 * i],
      y = pts[3 * i + 1];
    const z = pts[3 * i + 2].toFixed(3);
    if (origin) {
      const p = geodesic.Geodesic.WGS84.Direct(
        ...origin,
        Math.atan2(x, y) / rad,
        Math.hypot(x, y),
      );
      x = p.lon2.toFixed(8);
      y = p.lat2.toFixed(8);
    } else {
      x = x.toFixed(3);
      y = y.toFixed(3);
    }
    const when = times
      ? new Date(times[ping[i]] % 86400000).toISOString().slice(11, 23)
      : "";
    text += marked
      ? [x, y, z, ping[i], when].join(",") +
        (first ? (hidden[i] ? ",marked\n" : ",kept\n") : "\n")
      : x + " " + y + " " + z + "\n";
    if (text.length > 1e6) {
      parts.push(text);
      text = "";
    }
  }
  parts.push(text);
  return parts;
}
