"use strict";
// Sonar Integrity. The t is a sounding line: its bar is the water surface, the lead
// hangs below. The lead is also the orange dot that marks a depth in question.
// The letters are drawn here, so no font is needed.
const LETTERS = { // [width, strokes, bowl]; x-height 20, ascender 32, baseline at 32
  s: [15, "M14.6 15.6C13.2 13.2 10.6 12 7.7 12C4 12 .9 13.9 .9 17C.9 24 15.2 19.6 15.2 26.900C15.2 30.2 11.8 32 7.8 32C4.3 32 1.4 30.6 0 27.9"],
  o: [20, "", [10, 22, 10]],
  n: [18, "M0 12V32M0 21a9 9 0 0 1 18 0V32"],
  a: [20, "M20 12V32", [10, 22, 10]],
  r: [8, "M0 12V32M0 21a9 9 0 0 1 9-9"],
  i: [0, "M0 12V32M0 3V3.01"],
  t: [12, "M6 4V25.5A6.5 6.5 0 0 0 12.5 32M0 12H13"],
  e: [20, "M0 22H20A10 10 0 1 0 17.07 29.07"],
  g: [20, "M20 12V32.500A9.5 9.5 0 0 1 2.6 38", [10, 22, 10]],
  y: [18, "M0 12L9.2 32M18 12L7.8 35.800A6.5 6.5 0 0 1 1 40"],
  line: [13, "M6.5 4V37M0 12H13"],
};
function wordmark() {
  let x = 2.5, body = "", lead = false;
  for (const c of "sonar integrity") {
    if (c === " ") {
      x += 8;
      continue;
    }
    const first = c === "t" && !lead, [width, d, bowl] = LETTERS[first ? "line" : c];
    lead ||= first;
    body += `<g transform="translate(${x} 0)">${d && `<path d="${d}"/>`}${bowl ? `<circle cx="${bowl[0]}" cy="${bowl[1]}" r="${bowl[2]}"/>` : ""}${first ? '<circle cx="6.5" cy="45" r="4.2" class="lead"/>' : ""}</g>`;
    x += width + 9;
  }
  return `<svg class="word" viewBox="0 -3 ${x - 6.5} 53" role="img" aria-label="Sonar Integrity">${body}</svg>` + symbol;
}
// Shown in place of the name where the header is narrow.
const symbol = '<svg class="mark" viewBox="0 0 32 32" aria-hidden="true"><path d="M5 8.5Q10.5 4.5 16 8.5T27 8.5M16 8.5V20"/><circle cx="16" cy="26.7" r="3.6" class="lead"/></svg>';
