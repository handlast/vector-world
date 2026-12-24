import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { VectorArenaRenderer } from '../../vector_renderer.js';
import { installSurface, surfaceData } from '../surface-preview.js';
import { compose } from '../form/layout.mjs';
import { bake as bakeB0, memberOnHit } from '../form/mesh.mjs';
import { frameCamera } from '../form/camera.mjs';
import { deriveOpenings, finishMembers } from './geometry.mjs';
import { buildEnv } from './env.mjs';
import { createFinish } from './render.mjs';
import { PRESETS, PRESET_KEYS } from './light.mjs';
import { FEATURES, parseOff, flagString } from './flags.mjs';
import { UploadMeter, FramePerf } from './perf.mjs';
import { sha256Hex } from './rng.mjs';

const meter = new UploadMeter().install();       // must precede context creation
const el = (id) => document.getElementById(id), params = new URLSearchParams(location.search);
async function request(url, type) { const r = await fetch(url); if (!r.ok) throw Error(url + ' ' + r.status); return r[type](); }
const num = (v, d) => { const n = Number(v); return Number.isFinite(n) ? n : d; };

async function start() {
  const [items, manifest, roles] = await Promise.all([request('../form/sources.json', 'json'), request('../manifest.json', 'json'), request('../surface-roles.json', 'json')]);
  const canvas = document.querySelector('canvas');
  // Same constructor options as the published /form/ page so the B baseline is pixel-comparable.
  const gpu = new THREE.WebGLRenderer({ canvas, antialias: true }), scene = new THREE.Scene();
  const cam = new THREE.PerspectiveCamera(45, 1, .02, 800), orb = new OrbitControls(cam, canvas);
  scene.background = new THREE.Color(0x182838);
  const world = new VectorArenaRenderer(scene), layer = world.envLayer;
  for (const m of [layer.fillMaterial, layer.outlineMaterial]) m.uniforms.uFlattenGround.value = 0;
  const perf = new FramePerf(gpu);

  const S = {
    sample: params.get('sample') ?? 'gable_inn_2f', seed: Number.isSafeInteger(Number(params.get('seed') ?? 11)) ? Number(params.get('seed') ?? 11) : 11,
    view: ['A', 'B', 'F'].includes(params.get('view')) ? params.get('view') : 'F', preset: PRESET_KEYS.includes(params.get('preset')) ? params.get('preset') : 'day',
    on: parseOff(location.search), animate: params.get('animate') !== '0', frozenT: params.has('t') ? num(params.get('t'), 0) : null,
  };
  if (!items.some(x => x.id === S.sample)) S.sample = items[0].id;
  const R = { src: null, composed: null, b0: null, fin: null, surface: null, openings: null, voxels: [], log: {}, token: 0 };
  let dirty = true, benching = false, size = [1, 1];

  // ---------- DOM ----------
  const choice = el('sample'), viewSel = el('view'), presetSel = el('preset'), camSel = el('cam');
  for (const i of items) choice.add(new Option(i.layers.length + ' 层 · ' + i.id, i.id));
  choice.value = S.sample; viewSel.value = S.view;
  for (const k of PRESET_KEYS) presetSel.add(new Option(PRESETS[k].label, k)); presetSel.value = S.preset;
  const featBox = el('features');
  for (const [k, label, tip] of FEATURES) {
    const l = document.createElement('label'); l.title = tip;
    l.innerHTML = '<input type="checkbox" data-k="' + k + '"> ' + label; const c = l.querySelector('input'); c.checked = S.on[k];
    c.onchange = () => { S.on[k] = c.checked; applyFlags(); }; featBox.append(l);
  }
  const say = (m) => { el('status').textContent = m; };

  // ---------- sizing ----------
  function resize() {
    let w, h;
    const fixed = /^(\d+)x(\d+)$/.exec(params.get('fixed') ?? '');
    if (fixed) { w = +fixed[1]; h = +fixed[2]; canvas.style.width = w + 'px'; canvas.style.height = h + 'px'; canvas.style.position = 'fixed'; canvas.style.left = canvas.style.top = '0'; }
    else { w = Math.max(1, canvas.clientWidth); h = Math.max(1, canvas.clientHeight); }
    size = [w, h]; gpu.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); dirty = true;
  }

  // ---------- build ----------
  function semanticVoxels(id, sha) {
    const rec = roles.samples[id]; if (rec.sha256 !== sha) return [];
    const lab = Uint8Array.from(atob(rec.labels), c => c.charCodeAt(0)), out = [];
    for (let i = 0; i < lab.length; i++) {
      const r = roles.roles[lab[i]];
      if (r === 'fence' || r === 'vine' || r === 'flower') out.push({ role: r, x: layer.posArray[3 * i], y: layer.posArray[3 * i + 1], z: layer.posArray[3 * i + 2], rgb: [layer.colorArray[4 * i], layer.colorArray[4 * i + 1], layer.colorArray[4 * i + 2]] });
    }
    return out;
  }
  function buildScene() {
    const t0 = performance.now(), L = R.log;
    if (R.b0) { scene.remove(R.b0); R.b0.geometry.dispose(); R.b0.material.dispose(); }
    if (R.fin) { scene.remove(R.fin.group); R.fin.dispose(); }
    meter.mark();
    R.composed = compose(R.src, S.seed); L.compose_ms = performance.now() - t0;
    let t = performance.now(); R.b0 = bakeB0(R.composed.parts); scene.add(R.b0); L.baseline_bake_ms = performance.now() - t;
    t = performance.now();
    R.openings = deriveOpenings(R.composed.parts, R.src);
    const fin = finishMembers(R.src, R.composed, R.openings); L.finish_members_ms = performance.now() - t;
    t = performance.now(); const env = buildEnv({ src: R.src, composed: R.composed, openings: R.openings, fin, voxels: R.voxels, seed: S.seed }); L.env_ms = performance.now() - t;
    t = performance.now();
    R.finMembers = fin; R.env = env;
    R.fin = createFinish({ src: R.src, composed: R.composed, openings: R.openings, fin, env, on: S.on, presetKey: S.preset });
    scene.add(R.fin.group); L.finish_build_ms = performance.now() - t; L.total_ms = performance.now() - t0;
    L.upload = meter.mark();   // everything pushed to GL while building (VBO/IBO/textures; GPU upload happens on first draw)
    setVisibility();
  }
  function setVisibility() { world.root.visible = S.view === 'A'; R.b0.visible = S.view === 'B'; R.fin.group.visible = S.view === 'F'; dirty = true; }
  function applyFlags() { if (R.fin) R.fin.setFlags(S.on); dirty = true; updateStatus(); }
  async function load() {
    const id = ++R.token, item = items.find(x => x.id === S.sample), m = manifest.find(x => x.id === item.id);
    const raw = await request('../' + item.id + '.vec1', 'arrayBuffer'), hex = await sha256Hex(raw);
    if (id !== R.token) return;
    if (hex !== item.packet || m.source !== item.source) throw Error('原建筑版本不一致');
    R.surface?.dispose();
    meter.mark();
    if (!world.applyBinaryFrame(raw, 'tw-building-preview') || world.stats.envTotal !== m.voxels) throw Error('VEC1 数量不符');
    R.surface = installSurface(layer, m, surfaceData(layer, m, roles, hex), Math.max(...manifest.map(x => x.voxels))); R.surface.set(true);
    R.log.vec1_bytes = raw.byteLength; R.log.vec1_sha256 = hex; R.log.vec1_upload = meter.mark();
    R.src = item; R.voxels = semanticVoxels(item.id, hex);
    buildScene(); frame(); updateStatus();
  }
  function updateStatus() {
    const g = R.composed, i = R.fin?.info();
    say('种子 ' + S.seed + ' · ' + g.parts.length + ' 原构件' + (S.view === 'F' ? ' + ' + (R.finMembers.geo.length + R.finMembers.props.length + R.env.propParts.length) + ' 精修构件 · 光源 ' + i.lights.length + ' · 草 ' + i.instances.grass + ' / 体块 ' + i.instances.blobs : '') + ' · 开口 ' + R.openings.length + '（来源 ' + R.openings.filter(o => o.source).length + '）· 预览渲染，不代表可走/可破坏。');
  }

  // ---------- cameras ----------
  const DIR = new THREE.Vector3(-.85, .55, -1.5).normalize();
  function camFor(name) {
    const tmp = new THREE.PerspectiveCamera(45, cam.aspect, .02, 800), tgt = frameCamera(tmp, R.src), D0 = tmp.position.distanceTo(tgt);
    const at = (target, dist, dir = DIR) => ({ pos: target.clone().add(dir.clone().normalize().multiplyScalar(dist)), target });
    const lo = new THREE.Vector3(...R.src.bounds.min), hi = new THREE.Vector3(...R.src.bounds.max), top = R.src.layers.at(-1), fy = top.hi + .5;
    const ground = R.src.layers[0], face = new THREE.Vector3((ground.bounds[0] + ground.bounds[1]) / 2, 2.3, ground.bounds[2] - .35);
    const door = R.openings.find(o => o.door && o.level === 0), win = R.openings.find(o => !o.door && o.level === 0 && o.source) ?? R.openings.find(o => !o.door);
    const O = (o, d, side = 0, up = 0) => { const out = new THREE.Vector3(...o.out), tan = new THREE.Vector3(out.z, 0, -out.x), c = new THREE.Vector3(...o.center); return { pos: c.clone().addScaledVector(out, d).addScaledVector(tan, side).add(new THREE.Vector3(0, up, 0)), target: c.clone() }; };
    switch (name) {
      case 'far': return at(tgt, D0 * 1.7);
      case 'mid': return at(new THREE.Vector3(tgt.x, tgt.y * .8, tgt.z), D0 * .62);
      case 'near': return at(face.clone(), D0 * .30);
      case 'door': return O(door, 3.3, .9, .4);
      case 'window': return O(win, 2.6, .55, .15);
      case 'roof': { const r = R.composed.parts.find(p => p.id.endsWith('/roof/ridge')), c = r.poly[0], q = new THREE.Vector3(r.origin[0], (r.poly[0][1] + r.poly[2][1]) / 2, r.origin[1] - (r.z[0] + r.z[1]) / 2 * 0); void c; const ridge = new THREE.Vector3(r.origin[0] + (r.z[0] + r.z[1]) / 2, q.y, r.origin[1]); return at(ridge.clone().add(new THREE.Vector3(0, -.9, -.6)), 7.0, new THREE.Vector3(-.45, .5, -.9)); }
      case 'seam': { const o = win, c = new THREE.Vector3(...o.out), tan = new THREE.Vector3(c.z, 0, -c.x), wp = (a, y) => new THREE.Vector3(o.origin[0] + Math.cos(o.yaw) * a, y, o.origin[1] - Math.sin(o.yaw) * a); const t = wp(o.l, (o.y0 + o.b) / 2); void tan; return { pos: t.clone().addScaledVector(c, 2.3), target: t }; }
      default: { const t = frameCamera(tmp, R.src); return { pos: tmp.position.clone(), target: t }; }
    }
  }
  function setCam(name) { const { pos, target } = camFor(name); cam.position.copy(pos); orb.target.copy(target); cam.lookAt(target); orb.update(); cam.updateMatrixWorld(); dirty = true; return { pos: pos.toArray(), target: target.toArray() }; }
  function frame() { orb.target.copy(frameCamera(cam, R.src)); orb.update(); dirty = true; }

  // ---------- drawing ----------
  let tNow = 0;
  function timeOf(now) { return S.frozenT !== null ? S.frozenT : now / 1000; }
  function drawNow(now) {
    if (!R.fin || !R.b0) return;
    perf.beginFrame(now);
    tNow = timeOf(now);
    if (S.view === 'A') { world.prepareView(cam); R.surface?.afterPrepare(); }
    else if (S.view === 'F') R.fin.update(cam, tNow);
    perf.beginRender(); gpu.render(scene, cam); perf.endRender(); perf.endFrame();
    if (perf.cpuRender.length > 1500) perf.reset();
  }
  function loop(now) {
    requestAnimationFrame(loop);
    if (benching || !R.fin || !R.b0) return;
    if (dirty || (S.view === 'F' && S.animate && S.frozenT === null)) { dirty = false; drawNow(now); }
  }
  let lastOverlay = 0;
  function overlay() {
    const o = el('perf'); if (!o) return;
    const r = perf.report();
    const g = (x) => typeof x === 'string' ? x : x.p50;
    const calls = gpu.info.render.calls, tris = gpu.info.render.triangles;
    o.textContent = `帧间隔 p50 ${g(r.frame_interval_ms)} ms · CPU渲染 ${g(r.cpu_render_ms)} ms · GPU ${typeof r.gpu_ms === 'string' ? 'N/A' : g(r.gpu_ms) + ' ms'} · draw ${calls} · tri ${tris} · 上传(累计) ${(meter.bytes / 1024).toFixed(0)} KB`;
  }
  setInterval(() => { if (performance.now() - lastOverlay > 350) { overlay(); lastOverlay = performance.now(); } }, 400);

  // ---------- UI wiring ----------
  choice.onchange = () => { S.sample = choice.value; load().catch(fail); };
  viewSel.onchange = () => { S.view = viewSel.value; setVisibility(); updateStatus(); };
  presetSel.onchange = () => { S.preset = presetSel.value; R.fin.setPreset(S.preset); dirty = true; say('预设 ' + PRESETS[S.preset].label + ' · 日影重烘 ' + R.fin.state.bakes.shadow.at(-1) + ' ms'); };
  camSel.onchange = () => { if (camSel.value) setCam(camSel.value); };
  el('seed').onclick = () => { S.seed = (S.seed + 1) >>> 0; buildScene(); frame(); updateStatus(); };
  el('reset').onclick = () => { camSel.value = ''; frame(); };
  el('anim').onchange = (e) => { S.animate = e.target.checked; dirty = true; };
  orb.addEventListener('change', () => { dirty = true; });
  canvas.ondblclick = (e) => {
    const rect = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
    ray.setFromCamera({ x: (e.clientX - rect.left) / rect.width * 2 - 1, y: 1 - (e.clientY - rect.top) / rect.height * 2 }, cam);
    const target = S.view === 'F' ? R.fin.building : (S.view === 'B' ? R.b0 : null); if (!target) return;
    const hit = ray.intersectObject(target)[0];
    say(hit ? '选中 ' + (S.view === 'F' ? R.fin.bake.memberAt(hit) : memberOnHit(R.b0, hit)) : '未命中');
  };
  new ResizeObserver(resize).observe(canvas.parentElement);
  if (params.get('capture') === '1') document.body.classList.add('capture');
  resize();
  requestAnimationFrame(loop);

  // ---------- test / bench hook ----------
  const nextFrame = () => new Promise(r => requestAnimationFrame(r));
  async function bench({ frames = 240, warm = 45, cam: camName = null, orbitDeg = 0, label = '' } = {}) {
    if (camName) setCam(camName);
    benching = true; await nextFrame();
    const base = cam.position.clone(), tgt = orb.target.clone();
    const step = async (i, rec) => {
      const now = await nextFrame();
      if (orbitDeg) { const a = Math.sin(i * .03) * orbitDeg * Math.PI / 180, v = base.clone().sub(tgt).applyAxisAngle(new THREE.Vector3(0, 1, 0), a); cam.position.copy(tgt).add(v); cam.lookAt(tgt); cam.updateMatrixWorld(); }
      if (!rec) { drawNow(now); return; }
      drawNow(now);
    };
    for (let i = 0; i < warm; i++) await step(i, false);
    perf.reset(); meter.mark(); await nextFrame();
    for (let i = 0; i < frames; i++) await step(i, true);
    for (let i = 0; i < 8; i++) { await nextFrame(); perf.poll(); }
    const out = { label, view: S.view, preset: S.preset, flags_off: flagString(S.on), frames, upload_in_run: meter.mark(), report: perf.report(), raw: perf.raw() };
    cam.position.copy(base); orb.target.copy(tgt); cam.lookAt(tgt); cam.updateMatrixWorld();
    benching = false; dirty = true; return out;
  }
  async function pixelHash() {
    benching = true; await nextFrame();
    drawNow(performance.now());
    const gl = gpu.getContext(), [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight], px = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const hash = await sha256Hex(px.buffer);
    benching = false; return { hash, w, h };
  }
  function dataURL() { drawNow(performance.now()); return canvas.toDataURL('image/png'); }
  const project = (x, y, z) => { const v = new THREE.Vector3(x, y, z).project(cam); return [(v.x * .5 + .5) * size[0], (1 - (v.y * .5 + .5)) * size[1]]; };
  window.__finish = {
    ready: null, S, R, THREE, perf, meter, gpu, cam, orb,
    state: () => ({ sample: S.sample, seed: S.seed, view: S.view, preset: S.preset, off: flagString(S.on), size, camera: cam.position.toArray(), target: orb.target.toArray(), frozenT: S.frozenT }),
    async set(o = {}) {
      if (o.size) { params.set('fixed', o.size[0] + 'x' + o.size[1]); resize(); }
      if (o.frozenT !== undefined) S.frozenT = o.frozenT;
      if (o.animate !== undefined) { S.animate = o.animate; el('anim').checked = o.animate; }
      if (o.sample && o.sample !== S.sample) { S.sample = o.sample; choice.value = o.sample; await load(); }
      if (o.seed !== undefined && o.seed !== S.seed) { S.seed = o.seed; buildScene(); frame(); }
      if (o.preset) { S.preset = o.preset; presetSel.value = o.preset; R.fin.setPreset(o.preset); }
      if (o.off) { for (const k of Object.keys(S.on)) S.on[k] = true; for (const k of o.off) S.on[k] = false; featBox.querySelectorAll('input').forEach(c => c.checked = S.on[c.dataset.k]); applyFlags(); }
      if (o.view) { S.view = o.view; viewSel.value = o.view; setVisibility(); }
      if (o.cam) setCam(o.cam);
      dirty = true; updateStatus(); await nextFrame(); await nextFrame();
      return window.__finish.state();
    },
    setCam, camFor, bench, pixelHash, dataURL, project,
    info: () => ({ log: R.log, finish: R.fin.info(), openings: R.openings, skipped: R.finMembers.skipped, env: R.env.report, lanterns: R.finMembers.lanterns, vec1: { bytes: R.log.vec1_bytes, sha256: R.log.vec1_sha256 } }),
    gl: () => { const g = gpu.getContext(), e = g.getExtension('WEBGL_debug_renderer_info'); return { renderer: e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown', vendor: e ? g.getParameter(e.UNMASKED_VENDOR_WEBGL) : 'unknown', version: g.getParameter(g.VERSION), timer: !!g.getExtension('EXT_disjoint_timer_query_webgl2'), ua: navigator.userAgent, dpr: devicePixelRatio, glsl: g.getParameter(g.SHADING_LANGUAGE_VERSION) }; },
    pick: (px, py) => { const ray = new THREE.Raycaster(); ray.setFromCamera({ x: px / size[0] * 2 - 1, y: 1 - py / size[1] * 2 }, cam); const t = S.view === 'F' ? R.fin.building : R.b0, h = ray.intersectObject(t)[0]; return h ? (S.view === 'F' ? R.fin.bake.memberAt(h) : memberOnHit(R.b0, h)) : null; },
  };
  await load();
  if (params.get('cam')) { camSel.value = params.get('cam'); setCam(params.get('cam')); }
  return true;
}
function fail(e) { el('status').textContent = '预览不可用：' + e.message; console.error(e); window.__finishError = String(e.stack || e); }
window.__finishReady = start().catch(fail);
