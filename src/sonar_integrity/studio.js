"use strict";
const $ = (id) => document.getElementById(id);
let file = null,
  current,
  renderer,
  camera,
  scene,
  mesh,
  extent,
  surface,
  spin,
  tilt,
  zoom,
  drag;
function message(value, error = false) {
  $("status").textContent = value;
  $("status").dataset.error = error;
}
function configure() {
  const ext = file
    ? file.name.slice(file.name.lastIndexOf(".")).toLowerCase()
    : "";
  const survey = file
    ? [".all", ".kmall", ".gsf", ".s7k", ".csv"].includes(ext)
    : $("example").value === "survey";
  $("terrain").hidden = !survey;
  $("imaging").hidden = survey;
  $("ros").hidden = ![".db3", ".mcap"].includes(ext);
  $("row").hidden = !ext || ext === ".parquet";
  $("filename").textContent = file ? file.name : "Open recording";
  return ext;
}
$("file").onchange = () => {
  file = $("file").files[0];
  $("example").selectedIndex = -1;
  configure();
  message("Ready. Check settings and run analysis.");
};
$("example").onchange = () => {
  file = null;
  $("file").value = "";
  configure();
  run();
};

function stats(items) {
  $("numbers").replaceChildren(
    ...items.map(([name, value]) => {
      const b = document.createElement("b"),
        s = document.createElement("span");
      s.textContent = name;
      b.append(s, String(value));
      return b;
    }),
  );
}
function frame() {
  const a = $("map").clientWidth,
    b = $("map").clientHeight;
  if (!a || !b || !mesh) return;
  renderer.setSize(a, b, false);
  const h = (extent * 0.62 * Math.max(1, b / a)) / zoom;
  Object.assign(camera, {
    left: (-h * a) / b,
    right: (h * a) / b,
    top: h,
    bottom: -h,
  });
  camera.position
    .set(
      Math.sin(spin) * Math.cos(tilt),
      Math.sin(tilt),
      Math.cos(spin) * Math.cos(tilt),
    )
    .multiplyScalar(extent * 3);
  camera.lookAt(0, 0, 0);
  camera.updateProjectionMatrix();
  renderer.render(scene, camera);
}
function reset() {
  spin = -0.43;
  tilt = 0.76;
  zoom = 1;
  frame();
}
$("reset").onclick = reset;
$("top").onclick = () => {
  spin = 0;
  tilt = Math.PI / 2 - 0.00001;
  zoom = 1;
  frame();
};
function draw() {
  const m = current.summary,
    [ny, nx] = m.shape,
    d = current.layers[$("layer").value],
    marks = $("layer").value === "unmarked" ? null : current.layers.marked,
    s = m.cell_m;
  let lo = Infinity,
    hi = -Infinity;
  for (const v of d)
    if (v !== null) {
      lo = Math.min(lo, v);
      hi = Math.max(hi, v);
    }
  if (!Number.isFinite(lo)) throw Error("Layer has no data");
  const mid = (lo + hi) / 2,
    k = Number($("scale").value);
  extent = Math.max(nx * s, ny * s, (hi - lo) * k);
  $("legend").textContent =
    lo.toFixed(2) + " m" + "\n".repeat(8) + hi.toFixed(2) + " m";
  stats([
    ["SOUNDINGS", m.points.toLocaleString()],
    ["CELL SIZE", s + " m"],
    ["GRID", nx + " × " + ny],
    ["DEPTH", lo.toFixed(2) + " – " + hi.toFixed(2) + " m"],
    ...(m.checks
      ? [["TO CHECK", m.checks.places.length + (m.checks.places.length === 1 ? " place" : " places")]]
      : []),
  ]);
  if (!renderer) {
    renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    $("map").append(renderer.domElement);
    scene = new THREE.Scene();
    camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0.001, 1e9);
    const light = new THREE.DirectionalLight(0xffffff, 1.2);
    light.position.set(-2, 4, 1);
    scene.add(light, new THREE.AmbientLight(0xffffff, 1.55));
    new ResizeObserver(frame).observe($("map"));
    reset();
  }
  if (mesh) {
    scene.remove(mesh);
    mesh.geometry.dispose();
    mesh.material.dispose();
  }
  const vertices = [],
    colors = [],
    faces = [],
    indices = [],
    palette = ["#49418f", "#299ac4", "#5ee1bc", "#ffd887"].map(
      (x) => new THREE.Color(x),
    );
  const triangle = (a, b, c) => {
    if (d[a] !== null && d[b] !== null && d[c] !== null) faces.push(a, b, c);
  };
  for (let i = 0; i < d.length; i++) {
    const col = i % nx,
      row = Math.floor(i / nx),
      v = d[i] ?? mid;
    vertices.push(
      (col - (nx - 1) / 2) * s,
      (mid - v) * k,
      (row - (ny - 1) / 2) * s,
    );
    const u = ((hi - v) / Math.max(0.000001, hi - lo)) * 3,
      j = Math.min(2, Math.floor(u));
    colors.push(
      ...palette[j]
        .clone()
        .lerp(palette[j + 1], u - j)
        .toArray(),
    );
    if (marks?.length === d.length && marks[i]) colors.splice(-3, 3, 1, 0.16, 0.13);
    if (d[i] !== null) indices.push(i);
    if (col && row) {
      triangle(i - nx - 1, i - 1, i);
      triangle(i - nx - 1, i, i - nx);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  geo.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
  geo.setIndex(faces.length ? faces : indices);
  if (faces.length) geo.computeVertexNormals();
  mesh = faces.length
    ? new THREE.Mesh(
        geo,
        new THREE.MeshLambertMaterial({
          vertexColors: true,
          side: THREE.DoubleSide,
        }),
      )
    : new THREE.Points(
        geo,
        new THREE.PointsMaterial({ vertexColors: true, size: 3 }),
      );
  surface = { s, mid, k, nx, ny, m };
  scene.add(mesh);
  frame();
}
$("map").onpointerdown = (e) => {
  drag = [e.clientX, e.clientY];
  e.currentTarget.setPointerCapture(e.pointerId);
};
$("map").onlostpointercapture = () => (drag = null);
$("map").onwheel = (e) => {
  e.preventDefault();
  zoom = Math.max(0.3, Math.min(15, zoom * Math.exp(-e.deltaY * 0.001)));
  frame();
};
$("map").onpointermove = (e) => {
  if (!mesh) return;
  if (drag) {
    spin -= (e.clientX - drag[0]) * 0.009;
    tilt = Math.max(0.05, Math.min(1.57, tilt + (e.clientY - drag[1]) * 0.009));
    drag = [e.clientX, e.clientY];
    frame();
    return;
  }
  const b = $("map").getBoundingClientRect(),
    ray = new THREE.Raycaster();
  ray.setFromCamera(
    {
      x: (2 * (e.clientX - b.left)) / b.width - 1,
      y: 1 - (2 * (e.clientY - b.top)) / b.height,
    },
    camera,
  );
  const hit = ray.intersectObject(mesh)[0],
    { s, mid, k, nx, ny, m } = surface;
  if (!hit) {
    $("hover").textContent = "Drag to orbit · Scroll to zoom";
    return;
  }
  const p = hit.point;
  $("hover").textContent =
    "E " +
    (m.x0 + p.x + ((nx - 1) * s) / 2).toFixed(2) +
    "   N " +
    (m.y0 - p.z - ((ny - 1) * s) / 2).toFixed(2) +
    "   Depth " +
    (mid - p.y / k).toFixed(2) +
    " m";
};
$("scale").onchange = $("layer").onchange = draw;
async function run() {
  if ($("run").disabled) return;
  const suffix = configure(),
    options = { suffix, demo: $("example").value, repair: $("repair").checked };
  for (const id of [
    "cell",
    "method",
    "order",
    "topic",
    "origin_m",
    "resolution_m",
    "threshold",
  ])
    options[id] = $(id).value;
  if (file && (!file.size || file.size > 1073741824))
    return message("Use a nonempty file up to 1 GiB.", true);
  const label = file ? file.name : "Synthetic example";
  document
    .querySelectorAll("aside input,aside button,aside select")
    .forEach((el) => (el.disabled = true));
  message("Processing locally…");
  try {
    const response = await fetch("analyze", {
      method: "POST",
      headers: { "X-Settings": JSON.stringify(options) },
      body: file || "",
    });
    if (!response.headers.get("Content-Type")?.includes("json"))
      throw Error("Session unavailable or busy.");
    const data = await response.json();
    if (!response.ok) throw Error(data.error);
    $("save").href = data.id + "/analysis.zip";
    $("save").hidden = false;
    $("title").textContent = label;
    $("scene").hidden = data.type !== "surface";
    $("report").hidden = data.type === "surface";
    if (data.type === "surface") {
      current = data;
      $("layer").replaceChildren(
        ...data.summary.layers.map(
          (key) =>
            new Option(key === "unmarked" ? "mean, marked hidden" : key, key),
        ),
      );
      $("layer").value = data.summary.method;
      reset();
      draw();
      const c = data.summary.checks;
      message(
        [
          ...data.summary.notes,
          c?.places.length
            ? "Red cells hold unusual depths. " +
              c.marked_pings +
              " of " +
              c.pings +
              " pings and " +
              c.gaps +
              " pauses to look at. Details are in checks.json."
            : "",
          c?.stray_soundings
            ? c.stray_soundings + " single soundings stand out from the ones around them."
            : "",
          "Research preview · No tide or datum correction. Hover for interpolated coordinates.",
        ]
          .filter(Boolean)
          .join(" "),
      );
    } else {
      $("report").src = data.id + "/index.html";
      stats([
        ["PINGS", data.pings],
        ["BEAM OBSERVATIONS", data.beams],
      ]);
      message("Audit complete. Export to keep this report.");
    }
  } catch (e) {
    message(e.message, true);
  } finally {
    document
      .querySelectorAll("aside input,aside button,aside select")
      .forEach((el) => (el.disabled = false));
  }
}
$("run").onclick = run;
run();
