"use strict";
// Intersect each displayed triangle with evenly spaced horizontal planes.
// Shared vertices and empty cells have the same topology as the shaded mesh.
function contours(vertices, faces, mid, interval) {
  const points = [];
  for (let i = 0; i < faces.length; i += 3) {
    const indices = faces.slice(i, i + 3).map((n) => 3 * n);
    const z = indices.map((n) => mid - vertices[n + 1]);
    const first = Math.ceil(Math.min(...z) / interval),
      last = Math.floor(Math.max(...z) / interval);
    if (
      !Number.isSafeInteger(first) ||
      !Number.isSafeInteger(last) ||
      last - first > 100 ||
      points.length > 1500000
    )
      throw Error("Increase the contour interval.");
    for (let m = first; m <= last; m++) {
      const level = m * interval,
        segment = [];
      for (let j = 0; j < 3; j++) {
        const b = (j + 1) % 3;
        if (z[j] < level === z[b] < level) continue;
        const t = (level - z[j]) / (z[b] - z[j]),
          a = indices[j],
          c = indices[b];
        segment.push(
          vertices[a] + t * (vertices[c] - vertices[a]),
          mid - level,
          vertices[a + 2] + t * (vertices[c + 2] - vertices[a + 2]),
        );
      }
      if (segment.length === 6) points.push(...segment);
    }
  }
  return points;
}
// Measure on the unscaled grid, independent of camera and vertical exaggeration.
function measureCells(first, k, cols, h, d) {
  const horizontal =
    h *
    Math.hypot(
      (k % cols) - (first % cols),
      Math.floor(k / cols) - Math.floor(first / cols),
    );
  const dz = d[k] - d[first];
  return [horizontal, dz, Math.hypot(horizontal, dz)];
}

function overlay(scene, geo, cloudGeo, vertices, faces, data, mid, draw) {
  const {
    depth_m: d,
    shape: [, cols],
    cell_m: h,
  } = data;
  const color = $("color"),
    measure = $("measure"),
    info = $("distance");
  const makeLine = (color, top) =>
    new THREE.LineSegments(
      new THREE.BufferGeometry(),
      new THREE.LineBasicMaterial({
        color,
        depthTest: !top,
        transparent: true,
        opacity: top ? 1 : 0.78,
      }),
    );
  const bath = makeLine(0x071827, false),
    ruler = makeLine(0xffb043, true);
  ruler.renderOrder = 5;
  scene.add(bath, ruler);
  const update = (line, coords) => {
    line.geometry.dispose();
    line.geometry = new THREE.BufferGeometry();
    line.geometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(coords, 3),
    );
  };
  const step = $("interval");
  step.value = Math.max(
    0.001,
    10 ** Math.floor(Math.log10((data.maximum - data.minimum || 1) / 5)),
  );
  $("lines").checked = false;
  step.onchange = $("lines").onchange = () => {
    $("contourMessage").textContent = "";
    try {
      if (!step.checkValidity() || !(+step.value > 0))
        throw Error("Choose a positive interval.");
      const points = $("lines").checked
        ? contours(vertices, faces, mid, +step.value)
        : [];
      update(bath, points);
      if ($("lines").checked)
        $("contourMessage").textContent = points.length
          ? "Depth lines · " + step.value + " m"
          : "No intersections";
    } catch (e) {
      $("contourMessage").textContent = e.message;
      $("lines").checked = false;
      update(bath, []);
    }
    draw();
  };
  $("contourMessage").textContent = "";
  const original = geo.attributes.color.array.slice();
  color.value = "depth_m";
  color.disabled = !data.residual_m;
  color.onchange = () => {
    const values = data[color.value],
      depth = color.value === "depth_m";
    const valid = values.filter((z) => z != null);
    const lo = depth ? data.minimum : Math.min(...valid),
      hi = depth ? data.maximum : Math.max(...valid);
    const palette = ["#174078", "#23b7b2", "#f7e496", "#fa7248"];
    const shades = palette.map((c) => new THREE.Color(c));
    document.querySelector(".ramp").style.background =
      "linear-gradient(to right," +
      (depth
        ? "#ffe6a1,#ffb469,#5bdfbb,#2fc9d3,#238bd5,#3449aa"
        : palette.join(",")) +
      ")";
    $("low").textContent = lo.toFixed(3) + " m";
    $("high").textContent = hi.toFixed(3) + " m";
    $("meaning").textContent = depth
      ? ""
      : color.value === "spread_m"
        ? "Range of four model estimates. Not a confidence interval."
        : "Robust held-out residual scale, floor 2 mm. Not certified uncertainty.";
    const attr = geo.attributes.color;
    if (depth) attr.array.set(original);
    else
      values.forEach((z, k) => {
        if (z == null) return;
        const t = Math.min(2.99999, ((z - lo) * 3) / (hi - lo || 1)),
          a = Math.floor(t);
        shades[a]
          .clone()
          .lerp(shades[a + 1], t - a)
          .toArray(attr.array, k * 3);
      });
    attr.needsUpdate = true;
    cloudGeo.attributes.color.copyArray(attr.array);
    cloudGeo.attributes.color.needsUpdate = true;
    draw();
  };
  $("meaning").textContent = "";
  let first = null;
  function clear() {
    first = null;
    info.textContent = "";
    measure.setAttribute("aria-pressed", "false");
    update(ruler, []);
  }
  clear();
  measure.onclick = () => {
    if (measure.getAttribute("aria-pressed") === "true") clear();
    else {
      measure.setAttribute("aria-pressed", "true");
      info.textContent = "Select two cells";
    }
    draw();
  };
  return {
    clear,
    scale(y) {
      bath.scale.y = ruler.scale.y = y;
    },
    select(k) {
      if (measure.getAttribute("aria-pressed") !== "true") return;
      if (first == null) {
        first = k;
        update(ruler, []);
        info.textContent = "Select endpoint";
        return;
      }
      const [span, dz, length] = measureCells(first, k, cols, h, d);
      info.textContent =
        "Horizontal " +
        span.toFixed(2) +
        " m   ·   Δ depth " +
        dz.toFixed(2) +
        " m   ·   3D " +
        length.toFixed(2) +
        " m";
      update(ruler, [
        ...vertices.slice(first * 3, first * 3 + 3),
        ...vertices.slice(k * 3, k * 3 + 3),
      ]);
      first = null;
    },
  };
}
