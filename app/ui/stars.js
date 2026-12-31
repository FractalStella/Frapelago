/* Draws the fractal stars and the sky behind the page. A star goes wherever the page has an element made by star().
   Without WebGL the page still works, just without stars. */
const COLORS = ["#d4b830", "#c85878", "#5288c8", "#5a9a6a", "#c47838", "#8a6ad0", "#8aa63a", "#c84848"];
const NAMES = ["#e8c93c", "#ee8aa4", "#86b4ee", "#86cc98", "#eba468", "#b9a0f0", "#b8d266", "#f08a8a"];
const WHITE = "#dcd8f0";

const { star, wake } = (() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const rgb = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16) / 255);
  const sky = document.getElementById("sky"), shown = document.getElementById("stars");
  // Drawn out of sight and then copied. On Windows, a 3D canvas on the page lost the parts opposite the buttons.
  const canvas = document.createElement("canvas"), copy = shown.getContext("2d");
  const meshes = new Map(), arrived = new Map();
  let gl, at, uniform, slow = 0, last = 0, lively = 0, was = 0, empty = false;

  function paintSky() {
    const [w, h, d] = [innerWidth, innerHeight, devicePixelRatio];
    sky.width = w * d; sky.height = h * d;
    const x = sky.getContext("2d"); x.scale(d, d);
    let seed = 4;
    const random = () => { seed = Math.imul(seed ^ seed >>> 15, seed | 1) + 0x6D2B79F5 | 0; return ((seed ^ seed >>> 14) >>> 0) / 4294967296; };
    for (let i = 0; i < w * h / 2500; i++) {
      x.globalAlpha = .25 + random() * .7; x.fillStyle = ["#fff", "#cdd8ff", "#ffe9c8"][random() * 3 | 0];
      x.beginPath(); x.arc(random() * w, random() * h, random() ** 6 * 1.7 + .35, 0, 7); x.fill();
    }
  }

  /** One star. Every point of it grows a smaller copy of the whole star. `points` colours the six big points. */
  function build(depth, core, points, wire) {
    const out = [], ratio = .455, w = .2;
    (function grow(o, r, d, color, skip) {
      const c = rgb(color);
      for (let axis = 0; axis < 3; axis++) for (const sign of [-1, 1]) {
        const point = axis * 2 + (sign > 0 ? 1 : 0);
        if (point === skip) continue;
        const place = (a, b, c) => { const t = [0, 0, 0]; t[axis] = a * sign; t[(axis + 1) % 3] = b; t[(axis + 2) % 3] = c; return t; };
        const tip = place(1, 0, 0), base = [[1, 1], [1, -1], [-1, -1], [-1, 1]].map(([y, z]) => place(w, y * w, z * w));
        const put = (q, n) => out.push(o[0] + q[0] * r, o[1] + q[1] * r, o[2] + q[2] * r, ...n, ...c);
        for (let k = 0; k < 4; k++) {
          const a = base[k], b = base[(k + 1) % 4];
          if (wire) { for (const q of [tip, a, a, b]) put(q, [0, 0, 1]); continue; }
          const u = a.map((q, j) => q - tip[j]), v = b.map((q, j) => q - tip[j]);
          const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]];
          const s = Math.sign(n.reduce((t, q, j) => t + q * (a[j] + b[j]), 0)) / Math.hypot(...n);
          for (const q of [tip, a, b]) put(q, n.map(q => q * s));
        }
        if (d > 0) grow(tip.map((q, j) => o[j] + q * r), r * ratio, d - 1, d === depth && points ? points[point] : color, point ^ 1);
      }
    })([0, 0, 0], 1, depth, core, -1);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(out), gl.STATIC_DRAW);
    return { buffer, count: out.length / 9 };
  }

  function mesh({ depth, core, points, wire }) {
    const key = [depth, core, points, wire].join();
    if (!meshes.has(key)) meshes.set(key, build(depth, core, points, wire));
    return meshes.get(key);
  }

  function setUp() {
    meshes.clear();
    gl = canvas.getContext("webgl", { antialias: true, premultipliedAlpha: false });
    if (!gl) return;
    const program = gl.createProgram();
    const add = (type, text) => { const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s); gl.attachShader(program, s); };
    add(gl.VERTEX_SHADER, `attribute vec3 p, n, c; uniform vec2 at, page; uniform float size; uniform vec3 turn; varying vec3 N, C; varying float Z;
      mat3 rx(float a) { float s = sin(a), c = cos(a); return mat3(1, 0, 0, 0, c, s, 0, -s, c); }
      mat3 ry(float a) { float s = sin(a), c = cos(a); return mat3(c, 0, -s, 0, 1, 0, s, 0, c); }
      mat3 rz(float a) { float s = sin(a), c = cos(a); return mat3(c, s, 0, -s, c, 0, 0, 0, 1); }
      void main() {
        mat3 m = rz(turn.z) * rx(turn.x) * ry(turn.y); vec3 q = m * p; N = m * n; C = c; Z = q.z;
        vec2 s = at + q.xy * size * vec2(1, -1) / (1. - q.z * .11);
        gl_Position = vec4(s.x / page.x * 2. - 1., 1. - s.y / page.y * 2., -q.z * .12, 1);
      }`);
    add(gl.FRAGMENT_SHADER, `precision mediump float; varying vec3 N, C; varying float Z; uniform float wire;
      void main() {
        if (wire > 0.) { gl_FragColor = vec4(C, wire); return; }
        vec3 n = normalize(N);
        float key = max(dot(n, normalize(vec3(-.5, .75, .6))), 0.), rim = max(dot(n, normalize(vec3(.8, -.3, .35))), 0.);
        vec3 o = C * (.10 + key * 1.05) + vec3(.2, .28, .62) * rim * .55 + vec3(1.) * pow(key, 9.) * .3;
        gl_FragColor = vec4(o * clamp(.8 + Z * .16, .35, 1.1), 1);
      }`);
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) { gl = null; return; }
    gl.useProgram(program);
    gl.enable(gl.DEPTH_TEST); gl.enable(gl.BLEND);
    gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    at = ["p", "n", "c"].map(name => gl.getAttribLocation(program, name));
    uniform = Object.fromEntries(["at", "page", "size", "turn", "wire"].map(name => [name, gl.getUniformLocation(program, name)]));
  }

  function draw(now) {
    const d = devicePixelRatio, [w, h] = [innerWidth, innerHeight];
    if (canvas.width !== Math.round(w * d) || canvas.height !== Math.round(h * d)) {
      canvas.width = shown.width = Math.round(w * d); canvas.height = shown.height = Math.round(h * d); paintSky();
    }
    const stars = document.querySelectorAll(".star");
    if (!stars.length && empty) return;
    empty = !stars.length;
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.uniform2f(uniform.page, w, h);
    for (const node of stars) {
      const box = node.getBoundingClientRect(), look = node.look;
      if (!box.width || box.bottom < 0 || box.top > h) continue;
      const shape = mesh(look), born = arrived.get(look.id);
      const grown = born && !still.matches ? 1 - (1 - Math.min((now - born) / 700, 1)) ** 3 : 1;
      gl.bindBuffer(gl.ARRAY_BUFFER, shape.buffer);
      at.forEach((place, i) => { if (place >= 0) { gl.enableVertexAttribArray(place); gl.vertexAttribPointer(place, 3, gl.FLOAT, false, 36, i * 12); } });
      gl.uniform2f(uniform.at, box.left + box.width / 2, box.top + box.height / 2);
      gl.uniform1f(uniform.size, Math.min(box.width, box.height) * .28 * grown);
      gl.uniform3f(uniform.turn, .5, .62 + look.turn + (still.matches ? 0 : now / 9000), .16);
      gl.uniform1f(uniform.wire, look.wire ? .85 : 0);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      gl.drawArrays(look.wire ? gl.LINES : gl.TRIANGLES, 0, shape.count);
    }
    copy.clearRect(0, 0, shown.width, shown.height);
    copy.drawImage(canvas, 0, 0);
  }

  function frame(now) {
    // About 30 pictures a second, and only 4 on a PC that struggles. One is enough while the player is in their game.
    const pause = now < lively ? 30 : still.matches || !document.hasFocus() ? 1000 : slow > 10 ? 250 : 30;
    if (gl && !document.hidden && now - last >= pause) {
      const began = performance.now();
      draw(now);
      slow = Math.max(0, slow + (performance.now() - began > 25 || now - last > 90 && last && pause === 30 && was === 30 ? 1 : -1));
      if (slow > 10) slow = 60;
      last = now; was = pause;
    }
    requestAnimationFrame(frame);
  }

  setUp(); paintSky();
  addEventListener("resize", paintSky);
  canvas.addEventListener("webglcontextlost", e => { e.preventDefault(); gl = null; });
  canvas.addEventListener("webglcontextrestored", setUp);
  requestAnimationFrame(frame);

  return {
    /** Something just happened, so draw smoothly for a moment, even next to a game. */
    wake() { lively = performance.now() + 2500; },
    /** A place on the page for a star. One with an `id` grows in when that id is first seen filled in. */
    star(look, className = "") {
      const node = document.createElement("div");
      node.className = `star ${className}`;
      node.setAttribute("aria-hidden", "true");
      node.look = { depth: 3, core: WHITE, turn: 0, ...look };
      if (look.wire) arrived.delete(look.id);
      else if (look.id && !arrived.has(look.id)) arrived.set(look.id, performance.now());
      node.style.setProperty("--glow", look.glow || look.core || "#7a9ae8");
      return node;
    },
  };
})();
