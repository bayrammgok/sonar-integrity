"use strict";
// Every number of the tests on edited lines is counted here from exam.json.
const at = (id) => document.getElementById(id), count = (n) => n.toLocaleString("en-US"),
  NAMES = { random: "Fourth test, 33 lines drawn at random", "held 2": "Third test, 32 lines", "held 1": "Second test, 32 lines", unseen: "First test, 8 lines" };
at("logo").innerHTML = wordmark();
at("made").textContent = `Sonar Integrity ${ABOUT.version}, rule ${ABOUT.rule}. Saved reports carry the same two values.`;
fetch("exam.json?v=1").then((r) => r.json()).then(({ tests }) => {
  const all = Object.values(tests).flat(), sum = (rows) => rows.reduce((a, r) => a.map((v, i) => v + r[i])),
    [r5, f5, r2, f2, r, f, good, wrong] = sum(all);
  at("lines").textContent = count(all.length);
  at("found").replaceChildren(...[["5% of the depth or more", f5, r5], ["2 to 5%", f2 - f5, r2 - r5], ["Below 2%", f - f2, r - r2]].map(([name, found, of]) => {
    const row = document.createElement("div"), n = Math.round((100 * found) / of);
    row.className = "hundred";
    row.innerHTML = `<div><b></b><span></span></div><svg viewBox="0 0 500 40" role="img">${Array.from({ length: 100 }, (_, i) =>
      `<circle cx="${10 * (i % 50) + 5}" cy="${20 * Math.floor(i / 50) + 10}" r="3.4"${i < n ? ' class="on"' : ""}/>`).join("")}</svg><div class="n"><b>${n}</b><span>of 100 marked</span></div>`;
    row.querySelector("b").textContent = name;
    row.querySelector("span").textContent = `${count(found)} of ${count(of)}`;
    row.querySelector("svg").setAttribute("aria-label", `${n} of 100 marked`);
    return row;
  }));
  groups(tests);
  const few = Object.entries(tests).map(([, rows]) => sum(rows)).map((s) => s[1] / s[0]),
    none = all.filter((l) => l[0] >= 10 && l[1] / l[0] < 0.1).length;
  at("worst").textContent = `The groups range from ${Math.round(100 * Math.min(...few))} to ${Math.round(100 * Math.max(...few))}%.` +
    (none ? ` On ${none} ${none === 1 ? "line" : "lines"} the check found less than a tenth of the large errors.` : "");
  const share = Math.round((100 * wrong) / (wrong + f));
  at("agree").textContent = share + "%";
  at("agreeText").textContent = `of the marks fall on soundings that were kept in the cleaned version. So a mark is a question, not a verdict. ${count(wrong)} of ${count(wrong + f)}.`;
  at("kept").textContent = ((100 * wrong) / good).toFixed(2) + "%";
  at("keptText").textContent = `of the kept soundings are marked. ${count(wrong)} of ${count(good)}.`;
}).catch(() => (at("found").textContent = "The results could not be loaded."));
// One row per group. Lines with nearly the same result are stacked.
function groups(tests) {
  const W = 720, L = 12, R = 708, H = 74, X = (v) => L + v * (R - L), rows = Object.entries(tests), out = [];
  rows.forEach(([name, lines], k) => {
    const y = 58 + k * H, stacks = new Map(), seen = lines.filter((l) => l[0] >= 10).map((l) => [l[1] / l[0], l]).sort((a, b) => a[0] - b[0]),
      mean = lines.reduce((a, l) => a + l[1], 0) / lines.reduce((a, l) => a + l[0], 0);
    out.push(`<text x="${L}" y="${y - 30}" class="name">${NAMES[name]}</text><path d="M${L} ${y}H${R}" class="rule"/>`);
    for (const [v, l] of seen) {
      const slot = Math.round(X(v) / 11), n = stacks.get(slot) ?? 0;
      stacks.set(slot, n + 1);
      out.push(`<circle cx="${Math.min(R - 5, Math.max(L + 5, slot * 11))}" cy="${y - 6 - 10.5 * n}" r="4.6"><title>${count(l[1])} of ${count(l[0])} large errors marked</title></circle>`);
    }
    out.push(`<path d="M${X(mean)} ${y - 3}v12" class="mean"/><text x="${X(mean)}" y="${y + 23}" class="value">${Math.round(100 * mean)}%</text>`);
  });
  const bottom = 58 + (rows.length - 1) * H + 44;
  out.push(...[0, 0.5, 1].map((v) => `<text x="${X(v)}" y="${bottom}" class="tick ${["a", "b", "c"][v * 2]}">${v === 1 ? "All large errors marked" : v ? "Half" : "None"}</text>`));
  at("groups").innerHTML = `<svg viewBox="0 0 ${W} ${bottom + 6}" role="img" aria-label="Share of large errors marked, by line. ${rows.map(([n, l]) => `${NAMES[n]}: ${Math.round((100 * l.reduce((a, v) => a + v[1], 0)) / l.reduce((a, v) => a + v[0], 0))}%`).join(". ")}">${out.join("")}</svg>`;
}
