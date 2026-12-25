"use strict";
// The seabed as a cut relief model, with the marked soundings above or below it.
function seabed(host, onpick, onmove, onhover) {
  const scene = new THREE.Scene(),
    camera = new THREE.PerspectiveCamera(32, 1, 1, 1e6),
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }),
    world = new THREE.Group(),
    calm = matchMedia("(prefers-reduced-motion:reduce)").matches;
  renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  host.append(renderer.domElement);
  scene.add(world);
  const canvas = renderer.domElement,
    ramp = Array.from({ length: 5 }, () => new THREE.Vector3(1, 1, 1));
  let line, // the open line: pts, shape, size, x0, y0
    range = [0, 1],
    centre = [0, 0],
    span = 1,
    tall = 1,
    mesh,
    shadow,
    dots,
    stems,
    ruler,
    border,
    fan,
    view = { az: -0.5, el: 0.66, d: 2, x: 0, y: 0, z: 0 },
    flight = null,
    dirty = true,
    turning = false,
    chosen = 0, // contour step set by the person
    ground = null, // depths of the drawn surface, for reading and picking
    before = null, // the surface drawn last, from which the new one moves
    bottom = 1, // depth at which the side walls end
    rough = null, // the surface with every sounding, drawn left of the curtain
    curtain = null, // its place in the window, or null when it is away
    grown = 0, // time at which the surface began to move
    slow = 1,
    margins = { left: 0, right: 0, bottom: 0 };
  const X = (x) => x - centre[0],
    Z = (y) => centre[1] - y,
    Y = (z) => (range[0] + range[1]) / 2 - z;
  const surfaceMaterial = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    transparent: true,
    uniforms: {
      from: { value: 0 }, to: { value: 1 }, grow: { value: 1 },
      low: { value: 0 }, base: { value: 1 },
      minor: { value: 2 }, major: { value: 10 }, ramp: { value: ramp }, night: { value: 0 }, lines: { value: 1 },
    },
    vertexShader:
      "attribute float depth,shade,wall,tone,past;uniform float grow;varying float z,s,w,q;void main(){z=depth;s=shade;w=wall;q=tone;vec3 p=position;p.y=mix(past,p.y,grow);gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);}",
    fragmentShader: `uniform float low,base,minor,major,night,lines,from,to;uniform vec3 ramp[5];varying float z,s,w,q;
float contour(float step,float width){float g=z/step,d=abs(fract(g-.5)-.5)/max(fwidth(g),1e-6);return (1.-smoothstep(width-.5,width+.5,d))*smoothstep(.45,.15,fwidth(g));}
void main(){
  if(w>.5){float t=clamp((z-low)/(base-low),0.,1.);vec3 side=mix(mix(vec3(.80,.82,.83),vec3(.62,.65,.67),t),mix(vec3(.15,.33,.43),vec3(.025,.09,.14),sqrt(t)),night);gl_FragColor=vec4(side*mix(s,1.,.6*night),mix(1.,1.-smoothstep(.5,1.,t),night));return;}
  bool none=q<-1e8;float t=clamp((q-from)/(to-from),0.,1.)*4.;
  vec3 c=t<1.?mix(ramp[0],ramp[1],t):t<2.?mix(ramp[1],ramp[2],t-1.):t<3.?mix(ramp[2],ramp[3],t-2.):mix(ramp[3],ramp[4],t-3.);
  if(none)c=vec3(.42,.48,.52);
  c=mix(c*c*.55,c,clamp(s,0.,1.))*mix(.62,1.,clamp(s*1.15,0.,1.))+max(0.,s-.92)*.5;
  c=mix(c,vec3(.05,.13,.22),contour(minor,.35)*.16*lines);
  c=mix(c,vec3(.04,.1,.18),contour(major,.6)*.42*lines);
  gl_FragColor=vec4(c*mix(vec3(1.),vec3(.78,.9,.94),night),1.);
}`,
  });
  // state: 0 usual, 1 marked, 2 kept by the person, 3 called an error, 4 in view
  // now, 5 the marked sounding that stands for its place
  const dotMaterial = new THREE.ShaderMaterial({
    transparent: true,
    depthTest: false,
    uniforms: {
      dpr: { value: renderer.getPixelRatio() }, spot: { value: new THREE.Vector3() },
      reach: { value: 0 }, show: { value: 1 }, gap: { value: 6 }, ink: { value: new THREE.Color(0x0c2238) },
    },
    vertexShader: `attribute float state;uniform float dpr,reach,gap,show;uniform vec3 spot;varying float v,fade;
void main(){v=state;float away=distance(position.xz,spot.xz);fade=show;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);
  if(state<.5){fade=reach>0.?show*smoothstep(reach,reach*.8,away):0.;if(fade<=0.)gl_Position=vec4(2.,2.,2.,1.);}
  gl_PointSize=(state<.5?clamp(gap*.42,1.,2.6):state>4.5?8.5:state>3.5?13.:state>2.5?3.:state>1.5?5.:3.6)*dpr;}`,
    fragmentShader: `uniform float gap;uniform vec3 ink;varying float v,fade;
void main(){float r=length(gl_PointCoord-.5)*2.;if(r>1.)discard;float edge=smoothstep(1.,.8,r);
  if(v<.5){gl_FragColor=vec4(ink,edge*fade*clamp(gap*.075,.07,.5));return;}
  vec3 c=v>3.5?vec3(.94,.29,.07):v>2.5?vec3(.55,.6,.63):v>1.5?vec3(.11,.37,.62):vec3(.94,.29,.07);
  if(v>3.5&&r>.7)c=vec3(1.);gl_FragColor=vec4(c,edge*fade*(v>3.5?1.:v>2.5?.45:v>1.5?.9:.6));}`,
  });
  const attribute = (a, n) => new THREE.BufferAttribute(a, n);
  function drop(object) {
    if (!object) return;
    world.remove(object);
    object.geometry.dispose();
  }
  const nice = (v) => {
    const p = 10 ** Math.floor(Math.log10(v));
    return (v / p >= 5 ? 5 : v / p >= 2 ? 2 : 1) * p;
  };
  function open(next) {
    line = next;
    setRough(null);
    const [rows, cols] = line.shape;
    centre = [line.x0 + ((cols - 1) * line.size) / 2, line.y0 - ((rows - 1) * line.size) / 2];
    // Longest direction of the line, so that it lies across the screen.
    const n = line.pts.length / 3;
    let xx = 0, xy = 0, yy = 0;
    for (let i = 0; i < n; i++) {
      const x = line.pts[3 * i] - centre[0], y = line.pts[3 * i + 1] - centre[1];
      xx += x * x; xy += x * y; yy += y * y;
    }
    line.turn = Math.atan2(2 * xy, xx - yy) / 2;
    const c = Math.cos(line.turn), s = Math.sin(line.turn);
    let a = Infinity, b = -Infinity, e = Infinity, f = -Infinity;
    for (let i = 0; i < n; i++) {
      const x = line.pts[3 * i] - centre[0], y = line.pts[3 * i + 1] - centre[1],
        u = x * c + y * s, v = -x * s + y * c;
      a = Math.min(a, u); b = Math.max(b, u); e = Math.min(e, v); f = Math.max(f, v);
    }
    line.box = [b - a, f - e];
    line.gap = Math.sqrt((line.cells * line.size * line.size) / n);
    line.middle = [((a + b) / 2) * c - ((e + f) / 2) * s, -(((a + b) / 2) * s + ((e + f) / 2) * c)];
    span = Math.max(b - a, (f - e) * 1.3, line.size * 4);
    line.reach = Math.max(span * 0.07, line.size * 6);
  }
  function relief({ z, shade, range: found, tall: factor }, first) {
    const [rows, cols] = line.shape, { size } = line;
    drop(mesh);
    drop(shadow);
    if (first) before = null;
    ground = z;
    mesh = shadow = null;
    if (first) {
      range = found ?? [0, 1];
      tall = factor;
    }
    if (!found) return void (dirty = true);
    bottom = range[1] + Math.max((range[1] - range[0]) * 0.13, (span * 0.02) / tall);
    mesh = build(z, shade, (k) => (first ? range[1] : before && before[k] === before[k] ? before[k] : z[k]));
    const u = surfaceMaterial.uniforms, step = chosen || nice((range[1] - range[0]) / 8);
    u.low.value = range[0]; u.base.value = bottom; u.from.value = range[0]; u.to.value = range[1];
    before = z;
    grown = performance.now();
    slow = calm ? 1 : first ? 1300 : 550;
    u.grow.value = 0;
    if (first) dotMaterial.uniforms.show.value = 0;
    u.major.value = step; u.minor.value = step / 5;
    // Soft shadow on the table below the model.
    const small = Object.assign(document.createElement("canvas"), { width: cols, height: rows }),
      image = small.getContext("2d").createImageData(cols, rows);
    for (let k = 0; k < z.length; k++) if (z[k] === z[k]) image.data[4 * k + 3] = 255;
    small.getContext("2d").putImageData(image, 0, 0);
    const soft = Object.assign(document.createElement("canvas"), { width: 512, height: 512 }),
      pen = soft.getContext("2d");
    pen.filter = "blur(20px)";
    pen.globalAlpha = 0.34;
    pen.drawImage(small, 86, 86, 340, 340);
    shadow = new THREE.Mesh(
      new THREE.PlaneGeometry((cols * size * 512) / 340, (rows * size * 512) / 340),
      new THREE.MeshBasicMaterial({ map: new THREE.CanvasTexture(soft), transparent: true, depthWrite: false }),
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.set(span * 0.012, Y(bottom) - 0.01 * (range[1] - range[0]), span * 0.012);
    shadow.visible = !u.night.value;
    world.add(shadow);
    dirty = true;
  }
  function setRough(next) {
    drop(rough);
    rough = next && build(next.z, next.shade, (k) => next.z[k]);
    if (rough) rough.ground = next.z;
    else curtain = null;
    dirty = true;
  }
  // The model of one surface. It moves up from the depths that `from` gives.
  function build(z, shade, from) {
    const [rows, cols] = line.shape, { size } = line, base = bottom,
      position = [], depth = [], light = [], wall = [], faces = [], past = [], source = [],
      id = new Int32Array(rows * cols).fill(-1);
    const point = (i, j, d, s, w) => {
      const k = i * cols + j;
      past.push(Y(w && d !== z[k] ? d : from(k))); source.push(k);
      position.push((j - (cols - 1) / 2) * size, Y(d), (i - (rows - 1) / 2) * size);
      depth.push(d); light.push(s); wall.push(w);
      return depth.length - 1;
    };
    for (let k = 0; k < z.length; k++)
      if (z[k] === z[k]) id[k] = point(Math.floor(k / cols), k % cols, z[k], shade[k], 0);
    const full = (i, j) =>
      i >= 0 && j >= 0 && i < rows - 1 && j < cols - 1 && id[i * cols + j] >= 0 &&
      id[i * cols + j + 1] >= 0 && id[(i + 1) * cols + j] >= 0 && id[(i + 1) * cols + j + 1] >= 0;
    const side = (i, j, a, b, s) => {
      const p = z[i * cols + j], q = z[a * cols + b], low = Math.max(base, p, q),
        n = [point(i, j, p, s, 1), point(a, b, q, s, 1), point(i, j, low, s, 1), point(a, b, low, s, 1)];
      faces.push(n[0], n[2], n[1], n[1], n[2], n[3]);
    };
    for (let i = 0; i < rows - 1; i++)
      for (let j = 0; j < cols - 1; j++) {
        if (!full(i, j)) continue;
        const k = i * cols + j;
        faces.push(id[k], id[k + cols], id[k + 1], id[k + 1], id[k + cols], id[k + cols + 1]);
        if (!full(i - 1, j)) side(i, j, i, j + 1, 0.9);
        if (!full(i + 1, j)) side(i + 1, j, i + 1, j + 1, 1);
        if (!full(i, j - 1)) side(i, j, i + 1, j, 0.95);
        if (!full(i, j + 1)) side(i, j + 1, i + 1, j + 1, 0.86);
      }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", attribute(new Float32Array(position), 3));
    geometry.setAttribute("depth", attribute(new Float32Array(depth), 1));
    geometry.setAttribute("shade", attribute(new Float32Array(light), 1));
    geometry.setAttribute("wall", attribute(new Float32Array(wall), 1));
    geometry.setAttribute("past", attribute(new Float32Array(past), 1));
    geometry.setAttribute("tone", attribute(new Float32Array(depth), 1));
    geometry.setIndex(attribute(new Uint32Array(faces), 1));
    const model = new THREE.Mesh(geometry, surfaceMaterial);
    model.source = source;
    model.frustumCulled = false;
    model.renderOrder = 1;
    world.add(model);
    return model;
  }
  function points(state, lines) {
    drop(dots);
    const n = line.pts.length / 3, position = new Float32Array(3 * n);
    for (let i = 0; i < n; i++) {
      position[3 * i] = X(line.pts[3 * i]);
      position[3 * i + 1] = Y(line.pts[3 * i + 2]);
      position[3 * i + 2] = Z(line.pts[3 * i + 1]);
    }
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", attribute(position, 3));
    geometry.setAttribute("state", attribute(state, 1));
    dots = new THREE.Points(geometry, dotMaterial);
    dots.frustumCulled = false;
    dots.renderOrder = 3;
    world.add(dots);
    stalks(lines);
  }
  // A stem joins a marked sounding to the seabed that its neighbours show.
  function stalks(lines) {
    drop(stems);
    const geometry = new THREE.BufferGeometry();
    geometry.setAttribute("position", attribute(
      new Float32Array(lines.flatMap(([x, y, a, b]) => [X(x), Y(a), Z(y), X(x), Y(b), Z(y)])), 3));
    stems = new THREE.LineSegments(geometry, new THREE.LineBasicMaterial({
      color: 0xf04a12, transparent: true, opacity: 0.75 * dotMaterial.uniforms.show.value, depthTest: false }));
    stems.frustumCulled = false;
    stems.renderOrder = 2;
    world.add(stems);
    dirty = true;
  }
  function fly(to, ms = 750) {
    const from = { ...view }, end = { ...view, ...to };
    let turn = (end.az - from.az) % (2 * Math.PI);
    if (turn > Math.PI) turn -= 2 * Math.PI;
    if (turn < -Math.PI) turn += 2 * Math.PI;
    end.az = from.az + turn;
    flight = { from, end, begin: performance.now(), ms: calm ? 1 : ms };
    dirty = true;
  }
  // Camera distance at which the line fits between the panels.
  function fit(el) {
    const wide = innerWidth - margins.right - margins.left, high = innerHeight - margins.bottom - margins.top,
      half = Math.tan((16 * Math.PI) / 180),
      [a, b] = line.box, depthOnScreen = b * Math.sin(el) + ((range[1] - range[0]) * tall * 1.2 + span * 0.04) * Math.cos(el);
    return Math.max(((a * 1.06 + b * 0.25) * innerHeight) / (2 * half * wide), (depthOnScreen * 1.15 * innerHeight) / (2 * half * high));
  }
  const whole = (top) => {
    const el = top ? 1.5699 : 0.68;
    fly({ az: line.turn + (top ? 0 : -0.35), el, d: fit(el), x: line.middle[0], y: 0, z: line.middle[1] }, 900);
  };
  function lead() {
    turning = true;
    Object.assign(view, { az: line.turn - 0.75, el: 0.52, d: fit(0.52) * 1.4, x: line.middle[0], y: 0, z: line.middle[1] });
    dirty = true;
  }
  // Fly to a place so that both the sounding and the seabed are in view.
  function visit(x, y, z, other = z) {
    turning = false;
    dotMaterial.uniforms.spot.value.set(X(x), 0, Z(y));
    const near = Math.max(line.reach * 5.5, line.size * 30, Math.abs(z - other) * tall * 3.4);
    fly({ x: X(x), y: Y((z + other) / 2) * tall, z: Z(y), d: near,
      el: Math.max(0.32, Math.min(view.el, 1.15)) });
  }
  const spot = new THREE.Vector3();
  function screen(x, y, z) {
    spot.set(X(x), Y(z) * tall, Z(y)).project(camera);
    return [((spot.x + 1) * innerWidth) / 2, ((1 - spot.y) * innerHeight) / 2, spot.z];
  }
  function frame(now) {
    requestAnimationFrame(frame);
    if (flight) {
      const u = Math.min(1, Math.max(0, (now - flight.begin) / flight.ms)),
        e = u < 0.5 ? 4 * u ** 3 : 1 - (2 - 2 * u) ** 3 / 2;
      for (const k in view) view[k] = flight.from[k] + (flight.end[k] - flight.from[k]) * e;
      dirty = true;
      if (u === 1) flight = null;
    } else if (turning && !calm) {
      view.az += 0.0004;
      dirty = true;
    }
    if (grown && line) {
      const u = Math.min(1, (now - grown) / slow), show = dotMaterial.uniforms.show;
      surfaceMaterial.uniforms.grow.value = 1 - (1 - Math.max(0, u)) ** 4;
      show.value = Math.max(show.value, slow > 1000 ? Math.max(0, u * 2 - 1) : 1);
      if (stems) stems.material.opacity = 0.75 * show.value;
      dirty = true;
      if (u === 1) grown = 0;
    }
    if (!dirty || !line) return;
    dirty = false;
    draw();
    onmove();
  }
  function draw(cut = curtain) {
    world.scale.y = tall;
    // Pixels between neighbouring soundings. Dense ones are drawn smaller and paler.
    dotMaterial.uniforms.gap.value = (line.gap * innerHeight) / (0.573 * view.d);
    camera.aspect = innerWidth / innerHeight;
    camera.near = view.d / 200;
    camera.far = view.d * 6 + span * 4;
    camera.position.set(
      view.x + view.d * Math.cos(view.el) * Math.sin(view.az),
      view.y + view.d * Math.sin(view.el),
      view.z + view.d * Math.cos(view.el) * Math.cos(view.az),
    );
    camera.lookAt(view.x, view.y, view.z);
    // Keep the subject in the free part of the window, left of and above the panels.
    camera.setViewOffset(innerWidth, innerHeight, (margins.right - margins.left) / 2, (margins.bottom - margins.top) / 2, innerWidth, innerHeight);
    // Seabed against seabed: no marks on either side of the curtain.
    const side = (raw, marks = false) => {
      if (mesh) mesh.visible = !raw;
      if (rough) rough.visible = raw;
      if (dots) dots.visible = stems.visible = marks;
      renderer.render(scene, camera);
    };
    if (cut == null || !rough) return side(false, true);
    renderer.setScissorTest(true);
    renderer.setScissor(0, 0, cut, innerHeight);
    side(true);
    renderer.setScissor(cut, 0, innerWidth - cut, innerHeight);
    side(false);
    renderer.setScissorTest(false);
  }
  margins.top = 0;
  function resize() {
    renderer.setSize(innerWidth, innerHeight);
    dirty = true;
  }
  addEventListener("resize", resize);
  resize();
  requestAnimationFrame(frame);

  let grab = null;
  const touches = new Map();
  canvas.oncontextmenu = (e) => e.preventDefault();
  canvas.onpointerdown = (e) => {
    canvas.setPointerCapture(e.pointerId);
    touches.set(e.pointerId, [e.clientX, e.clientY]);
    grab = { x: e.clientX, y: e.clientY, moved: touches.size > 1 ? 99 : 0, slide: e.button === 2 || e.shiftKey };
    flight = null;
  };
  const zoom = (f) => {
    view.d = Math.max(line.size * 8, Math.min(span * 8, view.d * f));
    flight = null;
    dirty = true;
  };
  canvas.onpointerleave = () => onhover?.(null);
  canvas.onpointermove = (e) => {
    if (!grab) return void onhover?.(e.clientX, e.clientY);
    if (touches.size === 2) {
      const gap = () => { const [a, b] = [...touches.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]) || 1; },
        before = gap();
      touches.set(e.pointerId, [e.clientX, e.clientY]);
      return zoom(before / gap());
    }
    const x = e.clientX - grab.x, y = e.clientY - grab.y;
    grab.moved += Math.abs(x) + Math.abs(y);
    if (grab.moved < 5) return;
    grab.x = e.clientX; grab.y = e.clientY;
    if (grab.slide) {
      const s = (view.d * 0.573) / innerHeight, c = Math.cos(view.az), n = Math.sin(view.az);
      view.x -= (x * c + y * n) * s;
      view.z -= (-x * n + y * c) * s;
    } else {
      view.az -= x * 0.006;
      view.el = Math.max(0.08, Math.min(1.5699, view.el + y * 0.005));
    }
    dirty = true;
  };
  canvas.onpointerup = (e) => {
    if (grab && grab.moved < 5) onpick(e.clientX, e.clientY);
    touches.delete(e.pointerId);
    grab = null;
  };
  canvas.onpointercancel = (e) => { touches.delete(e.pointerId); grab = null; };
  canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoom(Math.exp(e.deltaY * 0.0011)); }, { passive: false });
  // Seabed position under a point of the window: [east, north, depth]. Walks along
  // the line of sight until it goes below the drawn surface.
  const near = new THREE.Vector3(), far = new THREE.Vector3();
  function hit(x, y) {
    if (!ground || !line) return null;
    near.set((x / innerWidth) * 2 - 1, 1 - (y / innerHeight) * 2, -1).unproject(camera);
    far.set((x / innerWidth) * 2 - 1, 1 - (y / innerHeight) * 2, 1).unproject(camera);
    const [rows, cols] = line.shape, w = ((cols - 1) * line.size) / 2, h = ((rows - 1) * line.size) / 2,
      high = range[1] - range[0], top = Y(range[0] - high) * tall, low = Y(range[1] + high) * tall,
      dx = far.x - near.x, dy = far.y - near.y, dz = far.z - near.z;
    let a = 0, b = 1;
    for (const [p, d, lo, hi] of [[near.x, dx, -w, w], [near.z, dz, -h, h], [near.y, dy, low, top]]) {
      if (Math.abs(d) < 1e-9) { if (p < lo || p > hi) return null; continue; }
      const m = (lo - p) / d, n = (hi - p) / d;
      a = Math.max(a, Math.min(m, n));
      b = Math.min(b, Math.max(m, n));
    }
    if (a >= b) return null;
    const n = Math.max(96, Math.min(4000, Math.ceil((Math.hypot(dx, dz) * (b - a)) / (line.size * 0.5)))),
      from = rough && curtain != null && x < curtain ? rough.ground : ground,
      gap = (t) => {
        const z = level(near.x + dx * t + centre[0], centre[1] - near.z - dz * t, from);
        return near.y + dy * t - Y(z) * tall;
      };
    let past = NaN, t0 = a;
    for (let i = 0; i <= n; i++) {
      let t = a + ((b - a) * i) / n;
      const g = gap(t);
      if (past >= 0 && g < 0) {
        let lo = t0;
        for (let k = 0; k < 14; k++) { const m = (lo + t) / 2; if (gap(m) < 0) t = m; else lo = m; }
        const e = near.x + dx * t + centre[0], north = centre[1] - near.z - dz * t;
        return [e, north, level(e, north, from)];
      }
      past = g;
      t0 = t;
    }
    return null;
  }
  // Depth of the drawn surface between its cells, or NaN outside.
  function level(x, y, from = ground) {
    const [rows, cols] = line.shape, u = (x - line.x0) / line.size, v = (line.y0 - y) / line.size,
      c = Math.floor(u), r = Math.floor(v), a = u - c, b = v - r;
    let sum = 0, weight = 0;
    for (const [i, j, w] of [[r, c, (1 - b) * (1 - a)], [r, c + 1, (1 - b) * a], [r + 1, c, b * (1 - a)], [r + 1, c + 1, b * a]]) {
      const z = i >= 0 && j >= 0 && i < rows && j < cols ? from[i * cols + j] : NaN;
      if (z === z) (sum += z * w), (weight += w);
    }
    return weight > 0.25 ? sum / weight : NaN;
  }
  return {
    open, relief, level, points, stalks, whole, lead, visit, screen, hit, zoom, canvas,
    range: () => range,
    tall: () => tall,
    reach: () => line.reach,
    height(v) { view.y *= v / tall; tall = v; dirty = true; },
    around(on) { dotMaterial.uniforms.reach.value = on ? line.reach : 0; dirty = true; },
    rough: setRough,
    // Draw the rough surface left of this place in the window.
    curtain(x) { curtain = x; dirty = true; },
    // One step of a flight along the line, seen from behind and above.
    ride(x, y, az, d, seconds) {
      const z = level(x, y), k = 1 - Math.exp(-2.6 * seconds), to = { x: X(x), z: Z(y), y: z === z ? Y(z) * tall : view.y, d, el: 0.6 };
      flight = null;
      turning = false;
      for (const n in to) view[n] += (to[n] - view[n]) * k;
      view.az += Math.atan2(Math.sin(az - view.az), Math.cos(az - view.az)) * k * 0.7;
      dirty = true;
    },
    width: () => line.box[1],
    changed() { dots.geometry.attributes.state.needsUpdate = true; dirty = true; },
    night(on) {
      surfaceMaterial.uniforms.night.value = on ? 1 : 0;
      if (shadow) shadow.visible = !on;
      dirty = true;
    },
    margins(next) { Object.assign(margins, next); dirty = true; },
    // Five colours from low to high, and the value of every cell (depth if none).
    colours(stops, values, from, to, own) {
      const u = surfaceMaterial.uniforms;
      stops.forEach((c, i) => ramp[i].set(...c.map((v) => v / 255)));
      u.from.value = from;
      u.to.value = to;
      for (const [m, v] of [[mesh, values], [rough, own]]) {
        if (!m) continue;
        const { tone, depth } = m.geometry.attributes;
        m.source.forEach((k, i) => (tone.array[i] = v ? (v[k] === v[k] ? v[k] : -1e9) : depth.array[i]));
        tone.needsUpdate = true;
      }
      dirty = true;
    },
    // Outline of the area that a person picked, or nothing.
    outline(x, y, z, half) {
      drop(border);
      border = null;
      if (half) {
        const corners = [[-1, -1], [1, -1], [1, 1], [-1, 1]].flatMap(([a, b]) => [X(x) + a * half, Y(z), Z(y) + b * half]);
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", attribute(new Float32Array(corners), 3));
        border = new THREE.LineLoop(geometry, new THREE.LineBasicMaterial({ color: 0xf04a12, depthTest: false }));
        border.renderOrder = 5;
        world.add(border);
      }
      dirty = true;
    },
    contours(step) {
      const u = surfaceMaterial.uniforms;
      u.lines.value = step === 0 ? 0 : 1;
      chosen = step || 0;
      u.major.value = chosen || nice((range[1] - range[0]) / 8);
      u.minor.value = u.major.value / 5;
      dirty = true;
    },
    // Direction of north on the screen and metres in one pixel at the centre.
    look: () => ({ az: view.az, metre: (0.573 * view.d) / innerHeight }),
    // A line over the seabed through the given points.
    ruler(points) {
      drop(ruler);
      ruler = null;
      if (points?.length > 1) {
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", attribute(new Float32Array(points.flatMap(([x, y, z]) => [X(x), Y(z), Z(y)])), 3));
        ruler = new THREE.Line(geometry, new THREE.LineBasicMaterial({ color: 0xf04a12, depthTest: false }));
        ruler.renderOrder = 5;
        world.add(ruler);
      }
      dirty = true;
    },
    // The soundings of one ping, drawn over the seabed.
    trace(points) {
      if (!points?.length && !fan) return;
      drop(fan);
      fan = null;
      if (points?.length) {
        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute("position", attribute(new Float32Array(points.flatMap(([x, y, z]) => [X(x), Y(z), Z(y)])), 3));
        fan = new THREE.Points(geometry, new THREE.PointsMaterial({ color: 0xffffff, size: (points.length > 2 ? 3.4 : 11) * renderer.getPixelRatio(), sizeAttenuation: false, depthTest: false, transparent: true }));
        fan.frustumCulled = false;
        fan.renderOrder = 6;
        world.add(fan);
      }
      dirty = true;
    },
    // The whole line in the middle of a wide picture, for the report.
    portrait() {
      const kept = [{ ...view }, { ...margins }], el = 0.68;
      Object.assign(margins, { left: 0, right: 0, top: 0, bottom: 0 });
      Object.assign(view, { az: line.turn - 0.35, el, d: fit(el) * 1.06, x: line.middle[0], y: 0, z: line.middle[1] });
      draw(null);
      const w = canvas.width, h = Math.min(canvas.height, Math.round(w / 2)), sheet = Object.assign(document.createElement("canvas"), { width: w, height: h }),
        pen = sheet.getContext("2d"), back = pen.createLinearGradient(0, 0, 0, h);
      back.addColorStop(0, "#12384f");
      back.addColorStop(1, "#050f18");
      if (surfaceMaterial.uniforms.night.value) (pen.fillStyle = back), pen.fillRect(0, 0, w, h);
      pen.drawImage(canvas, 0, (canvas.height - h) / 2, w, h, 0, 0, w, h);
      Object.assign(view, kept[0]);
      Object.assign(margins, kept[1]);
      dirty = true;
      return sheet.toDataURL("image/png");
    },
    picture() { dirty = true; draw(); return canvas.toDataURL("image/png"); },
  };
}
