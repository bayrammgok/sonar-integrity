"use strict";
const $ = (id) => document.getElementById(id);
fetch("survey.json")
  .then((r) => r.json())
  .then(start)
  .catch((e) => {
    $("loading").hidden = false;
    $("loading").textContent =
      "Survey unavailable. Reload or download the grid.";
    console.error(e);
  });

function start(data) {
  const {
    shape: [rows, cols],
    depth_m: d,
    cell_m: h,
    x0,
    y0,
    minimum,
    maximum,
  } = data;
  const colors = [
    "#ffe6a1",
    "#ffb469",
    "#5bdfbb",
    "#2fc9d3",
    "#238bd5",
    "#3449aa",
  ];
  document.querySelector(".ramp").style.background =
    "linear-gradient(to right," + colors.join(",") + ")";
  const stops = colors.map((c) => new THREE.Color(c));
  const map = $("map"),
    chart = $("chart"),
    ctx = chart.getContext("2d");
  const scene = new THREE.Scene(),
    cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 1, 4000);
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  } catch {
    $("loading").textContent = "3D requires WebGL. Explore sections below.";
    document
      .querySelectorAll("section button,select")
      .forEach((b) => (b.disabled = true));
  }
  const vertices = [],
    rgb = [],
    faces = [];
  for (let k = 0; k < d.length; k++) {
    const j = k % cols,
      i = Math.floor(k / cols);
    vertices.push((j - 92) * h, 83 - (d[k] ?? 83), (i - 105) * h);
    const t = Math.max(
      0,
      Math.min(
        4.99999,
        (5 * ((d[k] ?? maximum) - minimum)) / (maximum - minimum),
      ),
    );
    const a = Math.floor(t);
    rgb.push(
      ...stops[a]
        .clone()
        .lerp(stops[a + 1], t - a)
        .toArray(),
    );
    if (j && i && d[k] != null && d[k - cols - 1] != null) {
      if (d[k - cols] != null) faces.push(k - cols - 1, k, k - cols);
      if (d[k - 1] != null) faces.push(k - cols - 1, k - 1, k);
    }
  }
  const geo = new THREE.BufferGeometry();
  geo.setAttribute("position", new THREE.Float32BufferAttribute(vertices, 3));
  geo.setAttribute("color", new THREE.Float32BufferAttribute(rgb, 3));
  geo.setIndex(faces);
  geo.computeVertexNormals();
  const mesh = new THREE.Mesh(
    geo,
    new THREE.MeshLambertMaterial({
      vertexColors: true,
      side: THREE.DoubleSide,
    }),
  );
  const light = new THREE.DirectionalLight(0xffffff, 2.1);
  light.position.set(-1, 0.65, -0.5);
  scene.add(light, new THREE.AmbientLight(0xffffff, 1.95));
  const grid = new THREE.GridHelper(500, 10, 0x436375, 0x436375);
  grid.material.transparent = true;
  grid.material.opacity = 0.35;
  const line = new THREE.LineSegments(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({ color: 0xffffff, depthTest: false }),
  );
  line.renderOrder = 2;
  const dot = new THREE.Mesh(
    new THREE.SphereGeometry(3, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false }),
  );
  dot.renderOrder = 3;
  scene.add(mesh, grid, line, dot);
  let spin = 0.48,
    tilt = 0.62,
    zoom = 1,
    plan = false,
    drag,
    row,
    picks,
    pick;
  function draw() {
    if (!renderer) return;
    const ratio = map.clientWidth / map.clientHeight;
    const half = Math.max(250, 325 / ratio) / zoom;
    cam.left = -half * ratio;
    cam.right = half * ratio;
    cam.top = half;
    cam.bottom = -half;
    cam.position
      .set(
        Math.sin(spin) * Math.cos(tilt),
        Math.sin(tilt),
        Math.cos(spin) * Math.cos(tilt),
      )
      .multiplyScalar(1200);
    cam.lookAt(0, 0, 0);
    cam.updateProjectionMatrix();
    mesh.scale.y = +$("scale").value;
    grid.position.y = -12 * mesh.scale.y;
    line.scale.y = mesh.scale.y;
    dot.visible = pick != null;
    if (dot.visible)
      dot.position.fromArray(vertices, pick * 3).multiply(mesh.scale);
    renderer.render(scene, cam);
  }
  function profile() {
    ctx.clearRect(0, 0, 600, 300);
    ctx.font = "21px monospace";
    const y = (z) => 18 + (z - 73) * 10;
    const x = (k) =>
      60 + ((k - picks[0]) * 512) / Math.max(1, picks.at(-1) - picks[0]);
    for (const z of [75, 80, 85, 90]) {
      ctx.fillStyle = "#a0b3c0";
      ctx.fillText(z, 6, y(z) + 6);
      ctx.fillStyle = "#324655";
      ctx.fillRect(58, y(z), 520, 1);
    }
    ctx.fillStyle = "#a0b3c0";
    ctx.fillText("W", 60, 265);
    ctx.fillText("E", 557, 265);
    ctx.fillText((picks.at(-1) - picks[0]) * h + " m span", 240, 265);
    ctx.strokeStyle = ctx.fillStyle = "#79e0ce";
    ctx.lineWidth = 3;
    ctx.beginPath();
    picks.forEach((k, n) => {
      ctx[n && k === picks[n - 1] + 1 ? "lineTo" : "moveTo"](x(k), y(d[k]));
      ctx.fillRect(x(k) - 2, y(d[k]) - 2, 4, 4);
    });
    ctx.stroke();
    if (pick != null) {
      ctx.fillStyle = "white";
      ctx.beginPath();
      ctx.arc(x(pick), y(d[pick]), 7, 0, 7);
      ctx.fill();
      $("readout").textContent = d[pick].toFixed(2) + " m depth";
    } else {
      const z = picks.map((k) => d[k]);
      $("readout").textContent =
        Math.min(...z).toFixed(2) + " – " + Math.max(...z).toFixed(2) + " m";
    }
  }
  function section(k) {
    pick = k;
    row = rows - 1 - Number($("row").value);
    picks = [];
    const points = [];
    for (let n = row * cols; n < (row + 1) * cols; n++)
      if (d[n] != null) {
        if (picks.at(-1) === n - 1)
          points.push(...vertices.slice((n - 1) * 3, (n + 1) * 3));
        picks.push(n);
      }
    line.geometry.dispose();
    line.geometry = new THREE.BufferGeometry();
    line.geometry.setAttribute(
      "position",
      new THREE.Float32BufferAttribute(points, 3),
    );
    $("north").textContent = (y0 - row * h).toFixed(1) + " m";
    profile();
    draw();
  }
  $("row").oninput = () => section();
  chart.onclick = (e) => {
    const i = ((e.offsetX / chart.clientWidth) * 600 - 60) / 512;
    const k = picks[0] + Math.round(i * (picks.at(-1) - picks[0]));
    pick = picks.includes(k) ? k : null;
    profile();
    draw();
  };
  $("download").onclick = () => {
    const csv = [
      "east_m,north_m,depth_m",
      ...picks.map((k) => [x0 + (k % cols) * h, y0 - row * h, d[k]].join(",")),
    ];
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([csv.join("\n")], { type: "text/csv" }),
    );
    a.download = "FA2806-row-" + row + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  section();
  if (!renderer) return;
  $("loading").hidden = true;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  map.append(renderer.domElement);
  new ResizeObserver(() => {
    renderer.setSize(map.clientWidth, map.clientHeight, false);
    draw();
  }).observe(map);
  function view(flat) {
    plan = flat;
    spin = flat ? 0 : 0.48;
    tilt = flat ? 1.57079 : 0.62;
    zoom = flat ? 0.86 : 1;
    $("plan").setAttribute("aria-pressed", flat);
    $("orbit").setAttribute("aria-pressed", !flat);
    $("scale").disabled = flat;
    draw();
  }
  $("plan").onclick = () => view(true);
  $("orbit").onclick = () => view(false);
  $("reset").onclick = () => {
    $("scale").value = 6;
    $("row").value = 185;
    view(false);
    section();
  };
  $("scale").onchange = draw;
  function magnify(f) {
    zoom = Math.max(0.6, Math.min(3, zoom * f));
    draw();
  }
  $("plus").onclick = () => magnify(1.2);
  $("minus").onclick = () => magnify(1 / 1.2);
  map.onwheel = (e) => {
    e.preventDefault();
    magnify(Math.exp(-e.deltaY * 0.001));
  };
  function rotate(x, y) {
    if (!plan) {
      spin += x;
      tilt = Math.max(0.1, Math.min(1.56, tilt + y));
      draw();
    }
  }
  map.onkeydown = (e) => {
    const step = {
      ArrowLeft: [-0.1, 0],
      ArrowRight: [0.1, 0],
      ArrowUp: [0, 0.1],
      ArrowDown: [0, -0.1],
    }[e.key];
    if (step) {
      e.preventDefault();
      rotate(...step);
    }
    if (["+", "-", "="].includes(e.key)) magnify(e.key === "-" ? 0.85 : 1.18);
  };
  const ray = new THREE.Raycaster();
  function hit(e) {
    const r = map.getBoundingClientRect(),
      x = e.clientX - r.left,
      y = e.clientY - r.top;
    ray.setFromCamera(
      { x: (x / r.width) * 2 - 1, y: 1 - (y / r.height) * 2 },
      cam,
    );
    const p = ray.intersectObject(mesh)[0]?.point;
    if (!p) return;
    const k = Math.round(p.z / h + 105) * cols + Math.round(p.x / h + 92);
    if (d[k] == null) return;
    $("tip").hidden = false;
    $("tip").style.left = Math.min(x + 12, r.width - 105) + "px";
    $("tip").style.top = y + "px";
    $("tip").textContent = d[k].toFixed(2) + " m";
    return k;
  }
  map.onpointerdown = (e) => {
    map.setPointerCapture(e.pointerId);
    drag = { x: e.clientX, y: e.clientY, moved: false };
  };
  map.onpointermove = (e) => {
    $("tip").hidden = true;
    if (!drag) {
      hit(e);
      return;
    }
    const x = e.clientX - drag.x,
      y = e.clientY - drag.y;
    if (!drag.moved && Math.hypot(x, y) < 4) return;
    rotate(-x * 0.007, y * 0.007);
    drag = { x: e.clientX, y: e.clientY, moved: true };
  };
  map.onpointerup = (e) => {
    if (drag && !drag.moved) {
      const k = hit(e);
      if (k != null) {
        $("row").value = rows - 1 - Math.floor(k / cols);
        section(k);
      }
    }
    drag = null;
  };
  map.onpointercancel = () => (drag = null);
  map.onpointerleave = () => ($("tip").hidden = true);
}
