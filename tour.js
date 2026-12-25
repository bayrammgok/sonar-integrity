"use strict";
// Three steps on the example: what a mark is, how to decide, what it changes.
// The page stays usable, and doing what a step asks for goes on to the next one.
const TOUR = [
  {
    at: () => [innerWidth > 1000 ? $("places") : $("drawer"), innerWidth > 1000 ? "right" : "below"],
    title: "Orange does not fit",
    text: () => `Each orange dot is a depth that does not fit the seabed around it. There are ${count(line.places.length)} in this line, the largest first.`,
  },
  {
    at: () => [$("now"), innerWidth > 700 ? "left" : "above"],
    title: "You decide",
    text: () => {
      const p = line.places[at];
      return (p?.kind === "depth" && p.expected != null
        ? `The sonar says ${p.depth.toFixed(0)} m here. The seabed around it lies at ${p.expected.toFixed(0)} m. `
        : "Look at the drawings of this place. ") + "Is it seabed or an error? Choose one. You can undo it.";
    },
  },
  {
    at: () => [$("errors"), "above", innerWidth > 700 ? $("errors") : $("now")],
    title: "See the difference",
    text: () => errorsIn
      ? "Drag the line across the map. Left is what the sonar recorded, right is the seabed without the marked depths."
      : "This button shows the map before and after. Try it.",
  },
];
let stage = -1, wanted = false;
const seenTour = () => {
  try { return localStorage.getItem("sonar-integrity:tour") === "yes"; } catch { return true; }
};
function tour(n) {
  document.querySelector(".toured")?.classList.remove("toured");
  const from = stage;
  stage = n < TOUR.length && line ? n : -1;
  $("tour").hidden = stage < 0;
  if (stage < 0) return;
  // Once it has been shown, it comes back only from the menu.
  try { localStorage.setItem("sonar-integrity:tour", "yes"); } catch {}
  $("toast").hidden = true;
  const last = stage === TOUR.length - 1;
  $("tourTitle").textContent = TOUR[stage].title;
  $("tourText").textContent = TOUR[stage].text();
  $("tourStep").textContent = `${stage + 1} of ${TOUR.length}`;
  $("tourNext").textContent = last ? "Done" : "Next";
  $("tourSkip").hidden = last;
  TOUR[stage].at()[0].classList.add("toured");
  document.body.classList.remove("listed");
  // The whole line shows best what the errors do to the map.
  if (last && from !== stage) whole(false);
  $("tour").classList.toggle("fresh", from < 0);
  settle();
}
// Beside the part it speaks about, and always inside the window.
function settle() {
  if (stage < 0) return;
  const [part, side, beside = part] = TOUR[stage].at(), r = beside.getBoundingClientRect(), { offsetWidth: w, offsetHeight: h } = $("tour"), gap = 14,
    x = { right: r.right + gap, left: r.left - w - gap }[side] ?? r.left + r.width / 2 - w / 2,
    y = { above: r.top - h - gap, below: r.bottom + gap, left: side === "left" && r.height > 200 ? r.top + 40 : r.top + r.height / 2 - h / 2 }[side] ?? r.top + 40,
    left = Math.max(8, Math.min(innerWidth - w - 8, x)), top = Math.max(8, Math.min(innerHeight - h - 8, y));
  $("tour").style.transform = `translate(${Math.round(left)}px,${Math.round(top)}px)`;
}
$("tourNext").onclick = () => tour(stage + 1);
$("tourSkip").onclick = () => tour(TOUR.length);
$("showTour").onclick = () => {
  menu(false);
  if (line?.places.some((p) => p.kind === "depth")) return curtain(false), tour(0);
  wanted = true;
  $("try").click();
};
addEventListener("line:open", () => {
  const example = line.file.name === EXAMPLE;
  if (example && (wanted || !seenTour())) setTimeout(() => line?.file.name === EXAMPLE && tour(0), 900);
  else tour(TOUR.length);
  wanted = false;
});
addEventListener("line:close", () => tour(TOUR.length));
addEventListener("line:decide", () => stage >= 0 && stage < 2 && tour(2));
addEventListener("line:curtain", () => stage === 2 && tour(2));
addEventListener("resize", settle);
// The panel of a place grows and shrinks with what it shows.
new ResizeObserver(settle).observe($("now"));
