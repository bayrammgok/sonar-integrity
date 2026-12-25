"use strict";
const $ = (id) => document.getElementById(id);
function start(data, camera) {
  const {
    shape: [rows, cols],
    depth_m: d,
    cell_m: h,
    x0,
    y0,
    minimum,
    maximum,
  } = data;
  const cx = (cols - 1) / 2,
    cy = (rows - 1) / 2,
    mid = (minimum + maximum) / 2;
  const width = Math.max(rows, cols) * h,
    relief = maximum - minimum;
  const initialScale = $("scale").value;
  const filled = d.findIndex((z) => z != null);
  const middle = rows - 1 - Number($("row").value);
  if (!d.slice(middle * cols, (middle + 1) * cols).some((z) => z != null))
    $("row").value = rows - 1 - Math.floor(filled / cols);
  const initialRow = $("row").value;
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
    vertices.push((j - cx) * h, mid - (d[k] ?? mid), (i - cy) * h);
    const t = Math.max(
      0,
      Math.min(4.99999, (5 * ((d[k] ?? maximum) - minimum)) / (relief || 1)),
    );
    const a = Math.floor(t);
    rgb.push(
      ...stops[a]
        .clone()
        .lerp(stops[a + 1], t - a)
        .toArray(),
    );
    if (data.marked?.[k] && !data.hiding) rgb.splice(-3, 3, 1, 0.16, 0.13);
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
  const cloudGeo = geo.clone();
  cloudGeo.setIndex(d.flatMap((z, i) => (z == null ? [] : [i])));
  const cloud = new THREE.Points(
    cloudGeo,
    new THREE.PointsMaterial({ size: 4, vertexColors: true }),
  );
  scene.add(cloud);
  $("mode").disabled = !faces.length;
  if (!faces.length) $("mode").value = "point";
  $("mode").onchange = () => draw();
  mesh.material.polygonOffset = true;
  mesh.material.polygonOffsetFactor = 1;
  mesh.material.polygonOffsetUnits = 1;
  const extra = overlay(scene, geo, cloudGeo, vertices, faces, data, mid, draw);
  const light = new THREE.DirectionalLight(0xffffff, 2.1);
  light.position.set(-1, 0.65, -0.5);
  scene.add(light, new THREE.AmbientLight(0xffffff, 1.95));
  const grid = new THREE.GridHelper(width * 1.2, 10, 0x436375, 0x436375);
  grid.material.transparent = true;
  grid.material.opacity = 0.35;
  const line = new THREE.LineSegments(
    new THREE.BufferGeometry(),
    new THREE.LineBasicMaterial({ color: 0xffffff, depthTest: false }),
  );
  line.renderOrder = 2;
  const dot = new THREE.Mesh(
    new THREE.SphereGeometry(width * 0.007, 16, 12),
    new THREE.MeshBasicMaterial({ color: 0xffffff, depthTest: false }),
  );
  dot.renderOrder = 3;
  // Outline of the cells that a correction would change.
  const frame = new THREE.LineLoop(
    new THREE.BufferGeometry().setFromPoints(
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(
        ([x, z]) => new THREE.Vector3(x * h, 0, z * h),
      ),
    ),
    new THREE.LineBasicMaterial({ color: 0xffffff, depthTest: false }),
  );
  frame.renderOrder = 3;
  scene.add(mesh, grid, line, dot, frame);
  // Pauses: a bar over the stretch travelled without a ping.
  const bars = new THREE.Group();
  for (const p of data.checks?.places ?? []) {
    if (p.kind !== "gap") continue;
    const [a, b] = [data.checks.track[p.first], data.checks.track[p.last]];
    const z = data.checks.ping_depth_m[p.first] ?? mid;
    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(width * 0.008, 0.001, Math.max(p.metres, h)),
      new THREE.MeshBasicMaterial({ color: 0xffb043, depthTest: false }),
    );
    bar.position.set(
      (a[0] + b[0]) / 2 - x0 - cx * h,
      mid - z,
      y0 - (a[1] + b[1]) / 2 - cy * h,
    );
    bar.rotation.y = Math.atan2(b[0] - a[0], a[1] - b[1]);
    bar.userData.y = bar.position.y;
    bar.renderOrder = 4;
    bars.add(bar);
  }
  scene.add(bars);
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
    const span = Math.max(width, plan ? 0 : relief * +$("scale").value * 1.35);
    const half = Math.max(0.59 * span, (0.77 * span) / ratio) / zoom;
    cam.near = span * 0.01;
    cam.far = span * 10;
    const distance = ((half * 2) / map.clientHeight) * 85;
    const bar =
      10 ** Math.floor(Math.log10(distance)) *
      ([5, 2, 1].find(
        (a) => a * 10 ** Math.floor(Math.log10(distance)) <= distance,
      ) || 1);
    $("bar").style.width = (bar / distance) * 85 + "px";
    $("bar").textContent = +bar.toPrecision(4) + " m";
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
      .multiplyScalar(span * 4);
    cam.lookAt(0, 0, 0);
    cam.updateProjectionMatrix();
    mesh.scale.y = +$("scale").value;
    grid.position.y = -relief * 0.5 * mesh.scale.y - width * 0.025;
    cloud.scale.copy(mesh.scale);
    cloud.visible = $("mode").value === "point";
    mesh.visible = !cloud.visible;
    extra.scale(mesh.scale.y);
    line.scale.y = mesh.scale.y;
    for (const bar of bars.children)
      bar.position.y = bar.userData.y * mesh.scale.y;
    dot.visible = pick != null;
    if (dot.visible)
      dot.position.fromArray(vertices, pick * 3).multiply(mesh.scale);
    const reach = data.reach?.();
    frame.visible = dot.visible && reach != null;
    if (frame.visible) {
      frame.position.copy(dot.position);
      frame.scale.setScalar(reach + 0.5);
    }
    renderer.render(scene, cam);
  }
  function profile() {
    ctx.clearRect(0, 0, 1200, 300);
    $("download").disabled = !picks.length;
    if (!picks.length) {
      $("readout").textContent = "No detections";
      return;
    }
    ctx.font = "22px monospace";
    const y = (z) => 22 + ((z - minimum) * 198) / (relief || 1);
    const x = (k) =>
      155 + ((k - picks[0]) * 995) / Math.max(1, picks.at(-1) - picks[0]);
    for (const z of relief ? [minimum, mid, maximum] : [minimum]) {
      ctx.fillStyle = "#a5c2d2";
      ctx.fillText(z.toFixed(2), 6, y(z) + 6);
      ctx.fillStyle = "#314556";
      ctx.fillRect(150, y(z), 1010, 1);
    }
    ctx.fillStyle = "#a0b3c0";
    ctx.fillText("W", 155, 276);
    ctx.fillText("E", 1140, 276);
    ctx.fillText(
      +((picks.at(-1) - picks[0]) * h).toFixed(3) + " m span",
      550,
      276,
    );
    ctx.strokeStyle = ctx.fillStyle = "#79e0ce";
    ctx.lineWidth = 4;
    ctx.beginPath();
    picks.forEach((k, n) => {
      ctx[n && k === picks[n - 1] + 1 ? "lineTo" : "moveTo"](x(k), y(d[k]));
      ctx.fillRect(x(k) - 2, y(d[k]) - 2, 4, 4);
    });
    ctx.stroke();
    const fill = ctx.createLinearGradient(0, 20, 0, 228);
    fill.addColorStop(0, "rgba(110,225,209,.38)");
    fill.addColorStop(1, "rgba(110,225,209,.02)");
    ctx.fillStyle = fill;
    for (let n = 1; n < picks.length; n++) {
      const k = picks[n];
      if (picks[n - 1] !== k - 1) continue;
      ctx.beginPath();
      ctx.moveTo(x(k - 1), y(d[k - 1]));
      ctx.lineTo(x(k), y(d[k]));
      ctx.lineTo(x(k), 228);
      ctx.lineTo(x(k - 1), 228);
      ctx.fill();
    }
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
    data.onpick?.(k ?? null);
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
    const i = ((e.offsetX / chart.clientWidth) * 1200 - 155) / 995;
    const k = picks[0] + Math.round(i * (picks.at(-1) - picks[0]));
    pick = picks.includes(k) ? k : null;
    data.onpick?.(pick);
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
    a.download = "section-row-" + row + (data.hiding ? "-unmarked" : "") + ".csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  section();
  // Show the grid cell at an east-north position, or its section if empty.
  function focus(east, north) {
    const j = Math.max(0, Math.min(cols - 1, Math.round((east - x0) / h))),
      i = Math.max(0, Math.min(rows - 1, Math.round((y0 - north) / h))),
      k = i * cols + j;
    $("row").value = rows - 1 - i;
    section(d[k] == null ? undefined : k);
  }
  if (!renderer) return Object.assign(() => {}, { focus, draw, camera: () => null });
  $("loading").hidden = true;
  renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
  map.append(renderer.domElement);
  const observer = new ResizeObserver(() => {
    renderer.setSize(map.clientWidth, map.clientHeight, false);
    draw();
  });
  observer.observe(map);
  view(camera?.plan ?? false);
  if (camera) {
    ({ spin, tilt, zoom } = camera);
    draw();
  }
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
    $("scale").value = initialScale;
    $("row").value = initialRow;
    extra.clear();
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
    ray.params.Points.threshold = (8 * cam.top) / map.clientHeight;
    const p = ray.intersectObject(cloud.visible ? cloud : mesh)[0]?.point;
    if (!p) return;
    const k = Math.round(p.z / h + cy) * cols + Math.round(p.x / h + cx);
    if (d[k] == null) return;
    $("tip").hidden = false;
    $("tip").style.left = Math.min(x + 12, r.width - 105) + "px";
    $("tip").style.top = y + "px";
    $("tip").textContent =
      d[k].toFixed(2) +
      " m" +
      (data.marked?.[k] && !data.hiding ? " · look" : "") +
      ($("color").value === "depth_m"
        ? ""
        : " · " + data[$("color").value][k].toFixed(3) + " m");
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
        extra.select(k);
        section(k);
      }
    }
    drag = null;
  };
  map.onpointercancel = () => (drag = null);
  map.onpointerleave = () => ($("tip").hidden = true);
  const stop = () => {
    observer.disconnect();
    scene.traverse((obj) => {
      obj.geometry?.dispose();
      obj.material?.dispose();
    });
    renderer.domElement.remove();
    renderer.dispose();
    renderer.forceContextLoss();
  };
  return Object.assign(stop, {
    focus,
    draw,
    camera: () => ({ spin, tilt, zoom, plan }),
  });
}
