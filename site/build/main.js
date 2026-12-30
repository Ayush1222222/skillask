import * as T from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import gsap from 'gsap';
import REC from './recording.js';
import FIXED from './questions.json';

const $ = (s) => document.querySelector(s);
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const ORANGE = 0xff5200, INK = 0x2a0f02;
const clamp = (x) => Math.min(1, Math.max(0, x));
const smooth = (x) => { x = clamp(x); return x * x * (3 - 2 * x); };

gsap.ticker.lagSmoothing(0); // a slow computer skips frames instead of slowing the recording down
function makeRenderer(canvas, max = 1.5) {
  const r = new T.WebGLRenderer({ canvas, antialias: true, alpha: true });
  r.setPixelRatio(Math.min(devicePixelRatio, max));
  r.toneMapping = T.NoToneMapping;
  r.shadowMap.enabled = true;
  r.shadowMap.type = T.PCFShadowMap;
  const pm = new T.PMREMGenerator(r);
  const env = pm.fromScene(new RoomEnvironment(), 0.03).texture;
  return { r, env };
}
// Runs fn on every frame, but only while the element is on screen and the tab is open.
function whileVisible(el, fn) {
  let on = false, id = 0;
  const loop = (now) => { id = requestAnimationFrame(loop); fn(now / 1000); };
  const set = () => { cancelAnimationFrame(id); if (on && !document.hidden) id = requestAnimationFrame(loop); };
  new IntersectionObserver((e) => { on = e.at(-1).isIntersecting; set(); }).observe(el);
  document.addEventListener('visibilitychange', set);
}

/* ---------- the coin ---------- */
function coin() {
  const g = new T.Group();
  const white = new T.MeshPhysicalMaterial({ color: 0xfff6ee, roughness: 0.3, clearcoat: 1, clearcoatRoughness: 0.12 });
  const orange = new T.MeshPhysicalMaterial({ color: 0xff6600, roughness: 0.45, clearcoat: .7, clearcoatRoughness: 0.1 });
  const p = [[0, .15], [1.62, .15], [1.68, .17], [1.72, .25], [1.78, .29], [1.9, .29], [1.97, .25], [2, .18], [2, -.18], [1.97, -.25], [1.9, -.29], [1.78, -.29], [1.72, -.25], [1.68, -.17], [1.62, -.15], [0, -.15]];
  const body = new T.Mesh(new T.LatheGeometry(p.map(([x, y]) => new T.Vector2(x, y)).reverse(), 128), white);
  body.rotation.x = Math.PI / 2;
  g.add(body);
  const ridges = new T.InstancedMesh(new T.CylinderGeometry(.026, .026, .34, 10).rotateX(Math.PI / 2), white, 150), m = new T.Matrix4();
  for (let i = 0; i < 150; i++) { const a = i / 150 * Math.PI * 2; m.makeRotationZ(a); m.setPosition(Math.cos(a) * 1.995, Math.sin(a) * 1.995, 0); ridges.setMatrixAt(i, m); }
  g.add(ridges);
  const K = .0365, v = (x, y) => new T.Vector3((x - 64) * K, (64 - y) * K, 0), curve = new T.CurvePath();
  [[82.5, 48.5, 77, 35, 45.5, 34, 45.5, 50.5], [45.5, 50.5, 45.5, 62, 56, 61.5, 64, 64], [64, 64, 72, 66.5, 82.5, 66, 82.5, 77.5], [82.5, 77.5, 82.5, 94, 51, 93, 45.5, 79.5]]
    .forEach((c) => curve.add(new T.CubicBezierCurve3(v(c[0], c[1]), v(c[2], c[3]), v(c[4], c[5]), v(c[6], c[7]))));
  for (const side of [0, Math.PI]) {
    const s = new T.Group(), rad = 6.4 * K;
    s.add(new T.Mesh(new T.TubeGeometry(curve, 160, rad, 28), orange));
    for (const q of [v(82.5, 48.5), v(45.5, 79.5)]) { const cap = new T.Mesh(new T.SphereGeometry(rad, 28, 20), orange); cap.position.copy(q); s.add(cap); }
    s.scale.z = .62; s.position.z = .15; s.traverse((o) => { o.castShadow = o.receiveShadow = true; });
    const holder = new T.Group(); holder.rotation.y = side; holder.add(s); g.add(holder);
  }
  body.receiveShadow = true;
  return g;
}

function hero() {
  const box = $('.hero'), canvas = $('#coin'), { r, env } = makeRenderer(canvas);
  const scene = new T.Scene(); scene.environment = env; scene.environmentIntensity = .5;
  const cam = new T.PerspectiveCamera(28, 1, .1, 60); cam.position.z = 13;
  const sun = new T.DirectionalLight(0xffffff, 1.9); sun.position.set(-4, 5, 6); sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); sun.shadow.radius = 6; Object.assign(sun.shadow.camera, { left: -3, right: 3, top: 3, bottom: -3 });
  const rim = new T.DirectionalLight(0xff8a3c, 3); rim.position.set(5, -3, -2);
  const c = coin(), pose = new T.Group(); pose.add(c); scene.add(sun, rim, pose);
  const s = { spin: 0, vel: 0, tx: 0, ty: 0, x: 0, y: 0, lift: 0 };
  const size = () => {
    const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return;
    r.setSize(w, h, false); cam.aspect = w / h; cam.position.z = 13 * Math.max(1, .92 / cam.aspect); cam.updateProjectionMatrix(); draw();
  };
  const draw = () => {
    pose.rotation.set(-.1 + s.y * .35, -.5 + s.x * .5, .1); c.rotation.y = s.spin; pose.position.y = s.lift; r.render(scene, cam);
  };
  new ResizeObserver(size).observe(canvas);
  if (still) return size();
  addEventListener('pointermove', (e) => { s.tx = e.clientX / innerWidth * 2 - 1; s.ty = e.clientY / innerHeight * 2 - 1; }, { passive: true });
  let drag = null;
  canvas.addEventListener('pointerdown', (e) => { drag = e.clientX; canvas.setPointerCapture(e.pointerId); });
  canvas.addEventListener('pointermove', (e) => { if (drag !== null) { s.vel = (e.clientX - drag) * .009; s.spin += s.vel; drag = e.clientX; } });
  for (const n of ['pointerup', 'pointercancel']) canvas.addEventListener(n, () => { drag = null; });
  gsap.from(s, { spin: -Math.PI * 4, duration: 2.6, ease: 'power3.out' });
  gsap.from(s, { lift: 5, duration: 1.5, ease: 'bounce.out' });
  let last = 0;
  whileVisible(box, (now) => {
    const dt = Math.min(.05, now - last); last = now;
    s.x += (s.tx - s.x) * dt * 4; s.y += (s.ty - s.y) * dt * 4;
    if (drag === null && !gsap.isTweening(s)) {
      s.spin += s.vel; s.vel *= Math.exp(-dt * 1.6);
      if (Math.abs(s.vel) < .02) { const home = Math.round(s.spin / Math.PI) * Math.PI; s.spin += (home - s.spin) * dt * 2.5; }
    }
    draw();
  });
}

/* ---------- the shop, twice ---------- */
const T0 = .335, T1 = .835, SLOW = 40, RISE = .014, FLY = .02;
const X = [-4.25, -2.25, 2.25, 4.25], Z = [.9, -.1, -.1, .9], TZ = -.3;
const APPLE = new T.LatheGeometry([[0, -.2], [.07, -.235], [.15, -.22], [.235, -.11], [.265, .03], [.235, .15], [.15, .215], [.07, .2], [0, .13]].map((q) => new T.Vector2(...q)), 28);
const LEAF = new T.SphereGeometry(.09, 12, 8); LEAF.scale(1, .22, .5);

function till(glow) {
  const g = new T.Group(), shell = new T.MeshStandardMaterial({ color: 0xffffff, roughness: .4 }), dark = new T.MeshStandardMaterial({ color: INK, roughness: .5 });
  const screen = new T.MeshStandardMaterial({ color: 0x140600, emissive: glow, emissiveIntensity: .9, roughness: .3 });
  const add = (w, h, d, mat, x, y, z, rx = 0, rad = .06) => { const m = new T.Mesh(new RoundedBoxGeometry(w, h, d, 3, Math.min(rad, h / 2.1, d / 2.1)), mat); m.position.set(x, y, z); m.rotation.x = rx; m.castShadow = m.receiveShadow = true; g.add(m); return m; };
  add(1.5, .42, 1.15, shell, 0, .21, 0, 0, .1); add(1.3, .26, .05, shell, 0, .21, .59); add(.36, .05, .05, dark, 0, .22, .63, 0, .02);
  add(1.36, .2, .8, shell, 0, .54, .06, .3, .09); add(.14, .5, .14, shell, 0, .85, -.36);
  add(1.12, .68, .13, shell, 0, 1.22, -.3, -.16, .06); add(.96, .52, .03, screen, 0, 1.23, -.225, -.16, .015);
  const keys = new T.InstancedMesh(new RoundedBoxGeometry(.15, .07, .11, 2, .02), dark, 15), m = new T.Matrix4(), q = new T.Quaternion().setFromEuler(new T.Euler(.3, 0, 0)), one = new T.Vector3(1, 1, 1);
  for (let i = 0; i < 15; i++) { const row = i / 5 | 0; m.compose(new T.Vector3((i % 5 - 2) * .23, .69 - row * .057, -.12 + row * .19), q, one); keys.setMatrixAt(i, m); }
  g.add(keys);
  return { g, screen };
}

function shop(sales, env, orange) {
  const scene = new T.Scene(); scene.environment = env; scene.environmentIntensity = .55;
  const sun = new T.DirectionalLight(0xffffff, 1.7); sun.position.set(-3, 9, 6); sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024); sun.shadow.radius = 5; sun.shadow.bias = -.0006; Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 6, bottom: -5 });
  const floor = new T.Mesh(new T.PlaneGeometry(40, 40), new T.ShadowMaterial({ color: orange ? 0x8a2400 : 0x7a3a12, opacity: orange ? .45 : .28 })); floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true;
  const white = new T.MeshStandardMaterial({ color: 0xffffff, roughness: .4 });
  const table = new T.Mesh(new T.CylinderGeometry(1.25, 1.3, .5, 64), white); table.position.set(0, .25, TZ); table.castShadow = table.receiveShadow = true;
  const lockMat = new T.MeshStandardMaterial({ color: INK, roughness: .3 });
  const lock = new T.Mesh(new T.TorusGeometry(1.27, .07, 16, 80), lockMat); lock.rotation.x = Math.PI / 2; lock.position.set(0, .5, TZ); lock.visible = orange;
  scene.add(sun, floor, table, lock);
  const tills = X.map((x, i) => {
    const t = till(orange ? 0xa82a00 : ORANGE); t.g.position.set(x, 0, Z[i]); t.g.rotation.y = -x * .07; scene.add(t.g);
    const tray = new T.Mesh(new RoundedBoxGeometry(1.7, .1, .62, 3, .05), white); tray.position.set(x, .05, Z[i] + 1.15); tray.receiveShadow = tray.castShadow = true; scene.add(tray); return t;
  });
  const seen = [0, 0, 0, 0, 0];
  const apples = sales.map((s, i) => {
    const mat = new T.MeshStandardMaterial({ color: 0xe42a00, roughness: .22 }), g = new T.Group();
    const a = new T.Mesh(APPLE, mat), leaf = new T.Mesh(LEAF, lockMat); leaf.position.set(.07, .25, 0); leaf.rotation.z = .5; a.castShadow = leaf.castShadow = true; g.add(a, leaf); scene.add(g);
    const ring = i < 7 ? [Math.cos(i / 7 * 6.283) * .74, .74, Math.sin(i / 7 * 6.283) * .74] : i < 11 ? [Math.cos(i * 1.571 + .5) * .37, 1.1, Math.sin(i * 1.571 + .5) * .37] : [0, 1.48, 0];
    const n = seen[s.till]++, t = s.till - 1, w = i / 12 * 6.283;
    return { g, mat, s, home: new T.Vector3(ring[0], ring[1], ring[2] + TZ), wait: new T.Vector3(Math.cos(w) * 1.5, 2.55 + (i % 3) * .3, TZ + Math.sin(w) * .6), tray: new T.Vector3(X[t] + (n - 1) * .54, .34, Z[t] + 1.15) };
  });
  const cam = new T.PerspectiveCamera(30, 1, .1, 80), red = new T.Color(0xe42a00), dead = new T.Color(0x3a2418), v = new T.Vector3();
  const pose = (t, now) => {
    for (const a of apples) {
      const up = smooth((t - a.s.ask) / RISE), go = smooth((t - a.s.act) / FLY);
      v.lerpVectors(a.home, a.wait, up); if (!still && up > 0 && go < 1) v.y += Math.sin(now * 3 + a.wait.x * 2) * .07 * up;
      a.g.position.copy(v).lerp(a.s.ok ? a.tray : a.home, go); if (a.s.ok) a.g.position.y += Math.sin(go * Math.PI) * 1.1;
      a.g.rotation.set(0, go * 5 + a.wait.x, 0);
      a.mat.color.copy(red).lerp(dead, a.s.ok && !a.s.counted ? smooth((t - a.s.act - FLY) / .008) : 0);
      a.mat.roughness = a.s.counted || t < a.s.act ? .22 : .8;
    }
    tills.forEach((x, i) => {
      const bad = sales.filter((s) => s.till === i + 1 && !s.ok && t >= s.act), hit = bad.length ? t - bad.at(-1).act : 1, busy = sales.some((s) => s.till === i + 1 && t >= s.ask && t < s.act);
      x.g.rotation.z = hit < .03 ? Math.sin(hit * 900) * .09 * (1 - hit / .03) : 0;
      x.screen.emissiveIntensity = bad.length ? 0 : busy ? 1.5 : .75;
    });
    const held = sales.some((s) => t >= s.go && t < s.act); lock.scale.setScalar(held ? 1 : 1.12); lockMat.color.set(INK);
  };
  return { scene, cam, pose, sales, sun };
}

function stage() {
  const root = $('#stage'), canvas = $('#shop'), slider = $('#time'), play = $('#play');
  let gl = null; try { gl = makeRenderer(canvas, 1.25); } catch { root.classList.add('flat'); }
  if (gl) gl.r.setScissorTest(true);
  const sides = ['without', 'with'].map((k) => {
    const el = $('#' + k), s = REC[k];
    return { el, view: el.querySelector('.view'), s, shop: gl && shop(s, gl.env, k === 'with'), out: [...el.querySelectorAll('.till')], file: el.querySelector('.file b'), n: Object.fromEntries(['counted', 'lost', 'crashed'].map((c) => [c, el.querySelector(`[data-n=${c}]`)])) };
  });
  const st = { t: T1 }; let shown = -1;
  const put = (e, x) => { x = String(x); if (e.textContent !== x) e.textContent = x; };
  const words = () => {
    for (const d of sides) {
      const done = d.s.filter((x) => st.t >= x.act + FLY * .6);
      put(d.file, done.length ? done.at(-1).left : 500);
      put(d.n.counted, done.filter((x) => x.counted).length); put(d.n.lost, done.filter((x) => x.ok && !x.counted).length); put(d.n.crashed, done.filter((x) => !x.ok).length);
      d.out.forEach((o, i) => {
        const mine = done.filter((x) => x.till === i + 1).at(-1), waits = d.s.some((x) => x.till === i + 1 && st.t >= x.ask && st.t < x.act);
        put(o, mine ? (mine.ok ? mine.out : 'Error') : waits ? 'wait' : 'ready'); o.classList.toggle('bad', !!mine && (!mine.ok || !mine.counted));
      });
    }
    slider.value = (st.t - T0) / (T1 - T0) * 1000;
    put($('#clock'), Math.max(0, (st.t - T0)).toFixed(2) + ' s');
  };
  const p = new T.Vector3();
  const draw = (now) => {
    if (st.t !== shown) { words(); shown = st.t; }
    if (!gl) return;
    const c = canvas.getBoundingClientRect(), w = Math.round(c.width), h = Math.round(c.height);
    if (canvas._w !== w || canvas._h !== h) { gl.r.setSize(w, h, false); canvas._w = w; canvas._h = h; }
    for (const d of sides) {
      const b = d.view.getBoundingClientRect(), { cam, scene, pose } = d.shop, asp = b.width / b.height;
      const far = 14.4 * Math.max(1, 1.72 / asp), sway = still ? 0 : Math.sin(now * .25) * .05;
      cam.aspect = asp; cam.position.set(Math.sin(sway) * far, far * .56, far * .83); cam.lookAt(0, .95, .3); cam.updateProjectionMatrix();
      pose(st.t, now);
      const x = b.left - c.left, y = c.bottom - b.bottom; gl.r.setViewport(x, y, b.width, b.height); gl.r.setScissor(x, y, b.width, b.height); gl.r.render(scene, cam);
      d.out.forEach((o, i) => { p.set(X[i], 1.95, Z[i] - .3).project(cam); o.style.transform = `translate(${(p.x * .5 + .5) * b.width}px, ${(-p.y * .5 + .5) * b.height}px) translate(-50%, -50%)`; });
    }
  };
  let tw = null, playing = false;
  const label = (on) => { playing = on; play.textContent = on ? 'Pause' : tw && st.t < T1 ? 'Continue' : 'Play again'; };
  const run = () => { tw?.kill(); st.t = T0; tw = gsap.to(st, { t: T1, duration: (T1 - T0) * SLOW, ease: 'none', onComplete: () => label(false) }); label(true); };
  play.addEventListener('click', () => { if (playing) { tw.pause(); label(false); } else if (tw && st.t < T1) { tw.play(); label(true); } else run(); });
  slider.addEventListener('input', () => { tw?.kill(); st.t = T0 + slider.value / 1000 * (T1 - T0); tw = gsap.to(st, { t: T1, duration: (T1 - st.t) * SLOW, ease: 'none', paused: true, onComplete: () => label(false) }); label(false); });
  const seek = new URLSearchParams(location.search).get('t');
  if (seek !== null) { st.t = T0 + clamp(+seek) * (T1 - T0); draw(0); }
  new ResizeObserver(() => draw(performance.now() / 1000)).observe(root);
  whileVisible(root, draw);
  if (!still && seek === null) {
    st.t = T0; let go = new IntersectionObserver((e) => { if (e.at(-1).isIntersecting) { go.disconnect(); run(); } }, { threshold: .55 }); go.observe($('#without .view'));
  }
}

for (const f of [hero, stage]) try { f(); } catch (e) { console.warn('3D is off:', e.message); }

function copies(button, source) {
  button.addEventListener('click', async () => {
    try { await navigator.clipboard.writeText(source.textContent); button.textContent = 'Copied'; }
    catch { getSelection().selectAllChildren(source); button.textContent = 'Press Ctrl+C'; }
    setTimeout(() => { button.textContent = 'Copy'; }, 1800);
  });
}
for (const b of document.querySelectorAll('.copy')) { b.setAttribute('aria-live', 'polite'); copies(b, b.parentElement.querySelector('code')); }

const bar = $('nav.site'), stuck = () => bar.classList.toggle('stuck', scrollY > 24);
addEventListener('scroll', stuck, { passive: true }); stuck();

/* ---------- try it: the fixed questions run in the page, a model behind `skillask serve` writes its own ---------- */
// Everything a person or a model wrote goes through textContent, never through HTML.
function make(tag, props = {}, ...inside) { const e = Object.assign(document.createElement(tag), props); e.append(...inside); return e; }

function tryIt() {
  const state = $('#try-state'), hint = $('#try-hint'), panel = $('#answer'), form = $('#try-form'), text = $('#try-text'), out = $('#try-out'), go = form.querySelector('button');
  let answers = [], round = 0, call = null, model = false;
  const place = (m) => m.local ? 'on this computer' : `at ${m.label}, outside this computer`;

  // Only the site on a person's own computer can have a model behind it.
  async function look() {
    if (!['localhost', '127.0.0.1'].includes(location.hostname)) return;
    let got;
    try {
      const reply = await fetch('/api/models');
      got = reply.ok && await reply.json();
    } catch { /* there is no server behind this page */ }
    if (!got || typeof got.ready !== 'boolean') return;
    const live = $('link[rel=canonical]').href; // this server has no gains page
    for (const a of document.querySelectorAll('a[href^="gains/"]')) a.href = live + a.getAttribute('href');
    model = got.ready;
    hint.textContent = !got.ready ? `The fixed questions run in this page. For questions made for your request, SkillAsk needs a model: ${got.message}`
      : got.chosen.local ? `${got.chosen.model} will ask. It runs on this computer, and what you type stays here.` : `${got.chosen.model} will ask. What you type goes to ${got.chosen.label}, outside this computer.`;
  }

  function wait(on) {
    go.disabled = text.readOnly = on;
    if (!on) { clearInterval(wait.clock); return; }
    const since = Date.now(), stop = make('button', { className: 'btn', type: 'button', textContent: 'Stop', onclick: () => call.abort() });
    const time = make('span', { textContent: '0 seconds' }); // outside the status line, so a screen reader doesn't count along
    state.textContent = 'Thinking about what to ask. A small computer can take a minute or more.';
    out.replaceChildren(make('p', { className: 'state' }, time), stop);
    if (round) stop.focus();
    wait.clock = setInterval(() => { time.textContent = `${Math.round((Date.now() - since) / 1000)} seconds`; }, 1000);
  }

  async function send() {
    call = new AbortController(); wait(true);
    let got, problem = '';
    try {
      const reply = await fetch('/api/think', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ request: text.value, answers, round }), signal: call.signal });
      got = await reply.json();
      if (!reply.ok) problem = got.error || 'The server refused it.';
    } catch (e) { problem = e.name === 'AbortError' ? 'Stopped.' : 'SkillAsk no longer answers. Start it again with: skillask serve'; }
    wait(false);
    if (problem) {
      state.textContent = problem;
      out.replaceChildren(make('button', { className: 'btn', type: 'button', textContent: 'Try again', onclick: send }), over());
      out.firstChild.focus();
    } else { round = got.round; (got.step === 'ask' ? questions : result)(got); }
  }

  function over() {
    return make('button', { className: 'plain', type: 'button', textContent: 'Start over', onclick: () => { answers = []; round = 0; panel.hidden = true; out.replaceChildren(); text.focus(); } });
  }
  const by = (got) => make('p', { className: 'by', textContent: `Answered by ${got.model.model} ${place(got.model)}${got.seconds ? `, in ${Math.round(got.seconds)} seconds` : ''}.` });
  function show(title, ...inside) { const h = make('h3', { tabIndex: -1, textContent: title }); out.replaceChildren(h, ...inside); panel.scrollIntoView({ behavior: 'instant' }); h.focus({ preventScroll: true }); }

  // The form fields for a list of questions, and what reads the answers.
  function fields(list) {
    const sets = [], read = list.map((q, n) => {
      const picks = q.options.map((o) => make('input', { type: q.several ? 'checkbox' : 'radio', name: `q${n}`, value: o }));
      const own = make('input', { type: 'text', maxLength: 500, autocomplete: 'off' });
      if (!q.several) own.addEventListener('input', () => { if (own.value.trim()) picks.forEach((p) => { p.checked = false; }); });
      if (!q.several) picks.forEach((p) => p.addEventListener('change', () => { own.value = ''; }));
      sets.push(make('fieldset', {}, make('legend', { textContent: q.question + (q.several ? ' (pick any that fit)' : '') }),
        make('div', {}, ...picks.map((p) => make('label', { className: 'pick' }, p, make('span', { textContent: p.value }))), make('label', { className: 'own' }, 'Or in your own words', own))));
      return () => ({ question: q.question, answer: [...picks.filter((p) => p.checked).map((p) => p.value), own.value.trim()].filter(Boolean).join('; ').slice(0, 1000) || 'You decide' });
    });
    return { sets, answers: () => read.map((r) => r()) };
  }

  function questions(got) {
    state.textContent = got.questions.length === 1 ? 'One question.' : `${got.questions.length} questions.`;
    const f = fields(got.questions), sheet = make('form', {}, ...f.sets, make('button', { className: 'btn', type: 'submit', textContent: 'Send my answers' }), over());
    sheet.addEventListener('submit', (e) => { e.preventDefault(); answers.push(...f.answers()); send(); });
    show('Skip what doesn’t matter to you', sheet, by(got));
  }

  // No model: the questions SkillAsk always asks, from must_ask.py.
  function fixed() {
    const request = text.value.trim(), visual = new RegExp(FIXED.visual, 'i').test(request);
    const guess = /\b(fix|change|update|refactor|rename|remove|improve|migrate|upgrade|speed up|clean up)\b/i.test(request) ? 'change' : 'build';
    let f;
    const box = make('div'), draw = (kind) => {
      f = fields(FIXED[kind].concat(kind === 'build' && visual ? FIXED.look : []));
      box.replaceChildren(...f.sets);
      state.textContent = `Your request: ${request.length > 90 ? request.slice(0, 90) + '…' : request}`;
    };
    const kinds = [['build', 'Something new'], ['change', 'A change to something I have']].map(([value, label]) => {
      const pick = make('input', { type: 'radio', name: 'kind', value, checked: value === guess });
      pick.addEventListener('change', () => draw(value));
      return make('label', { className: 'pick' }, pick, make('span', { textContent: label }));
    });
    const sheet = make('form', {}, make('fieldset', {}, make('legend', { textContent: 'Is this new, or a change?' }), make('div', {}, ...kinds)), box,
      make('button', { className: 'btn', type: 'submit', textContent: 'Make my message' }), over());
    sheet.addEventListener('submit', (e) => { e.preventDefault(); finished(request, f.answers().filter((a) => a.answer !== 'You decide')); });
    draw(guess);
    show('Skip what doesn’t matter to you', sheet);
  }

  function finished(request, said) { // the same message as brain.for_claude
    const message = make('pre', { tabIndex: 0, textContent: request + (said.length ? '\n\nMore about what I need:\n' + said.map((a) => `- ${a.question} ${a.answer}`).join('\n') : '') });
    const copy = make('button', { className: 'btn', type: 'button', textContent: 'Copy' });
    message.setAttribute('aria-label', 'Your message'); copy.setAttribute('aria-live', 'polite'); copies(copy, message);
    state.textContent = said.length ? 'Done.' : 'You skipped every question, so this is your request as you wrote it.';
    show('Give your coding agent this', message, copy, over(),
      make('p', { className: 'by' }, 'These were the fixed questions. Installed, SkillAsk also has your agent ask questions made for your request, and looks for a skill that fits. ', make('a', { href: '#install', textContent: 'Install SkillAsk' })));
  }

  function result(got) {
    const asked = got.step === 'go', message = make('pre', { tabIndex: 0, textContent: got.message }), copy = make('button', { className: 'btn', type: 'button', textContent: 'Copy' });
    message.setAttribute('aria-label', 'Your message'); copy.setAttribute('aria-live', 'polite'); copies(copy, message);
    state.textContent = asked ? (answers.length ? 'Done.' : 'The model had no questions.') : `Not asked${round ? ' again' : ''}, because ${got.reason}`;
    const rest = [];
    if (asked) {
      if (got.assumptions.length) rest.push(make('p', { className: 'by', textContent: 'Still open. The agent will decide these, so add a line if one matters to you:' }), make('ul', { className: 'open' }, ...got.assumptions.map((a) => make('li', { textContent: a }))));
      rest.push(make('p', { className: 'by', textContent: got.skill === 'none' ? 'Skill: none fits.' : `Skill it picked: ${got.skill}. ${got.skill_reason}` }), by(got));
    }
    show(asked ? 'Give your coding agent this' : answers.length ? 'Your request, with the answers you gave' : 'Your request, unchanged', message, copy, over(), ...rest);
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    if (!text.value.trim() || go.disabled) return;
    answers = []; round = 0; panel.hidden = false;
    if (model) { send(); panel.scrollIntoView({ behavior: 'instant' }); } else fixed();
  });
  text.addEventListener('keydown', (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } });
  look();
}
tryIt();
