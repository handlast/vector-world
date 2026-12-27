// Standalone /tw-buildings/city/ preview entry point.
// Reuses UploadMeter and specializes FramePerf from ../finish/perf.mjs and sha256Hex from ../finish/rng.mjs.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { UploadMeter } from '../finish/perf.mjs';
import { CityFramePerf } from './perf.mjs';
import { sha256Hex } from '../finish/rng.mjs';
import { FEATURES, parseOff, flagString, parseDistrictParams } from './flags.mjs';
import { CITY_PRESETS, CITY_PRESET_KEYS } from './light.mjs';
import { checkDistrictArt } from './district.mjs';
import { createCity } from './render.mjs';

// Install WebGL2 upload meter + GL object lifecycle tracker BEFORE creating the WebGL context.
const meter = new UploadMeter().install();

class ResourceMeter {
  constructor() {
    this.created = { buffers: 0, textures: 0, programs: 0, vaos: 0 };
    this.deleted = { buffers: 0, textures: 0, programs: 0, vaos: 0 };
  }
  install() {
    const P = WebGL2RenderingContext.prototype, self = this;
    if (P.__resMeterInstalled) return P.__resMeter;
    const hook = (createName, delName, key) => {
      const oc = P[createName], od = P[delName];
      if (oc) P[createName] = function (...a) { const r = oc.apply(this, a); if (r) self.created[key]++; return r; };
      if (od) P[delName] = function (...a) { if (a[0]) self.deleted[key]++; return od.apply(this, a); };
    };
    hook('createBuffer', 'deleteBuffer', 'buffers');
    hook('createTexture', 'deleteTexture', 'textures');
    hook('createProgram', 'deleteProgram', 'programs');
    hook('createVertexArray', 'deleteVertexArray', 'vaos');
    P.__resMeterInstalled = true; P.__resMeter = this;
    return this;
  }
  live() {
    return {
      buffers: this.created.buffers - this.deleted.buffers,
      textures: this.created.textures - this.deleted.textures,
      programs: this.created.programs - this.deleted.programs,
      vaos: this.created.vaos - this.deleted.vaos,
    };
  }
  snapshot() {
    return { created: { ...this.created }, deleted: { ...this.deleted }, live: this.live() };
  }
}
const resMeter = new ResourceMeter().install();

const el = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const num = (v, d) => { const n = Number(v); return Number.isFinite(n) ? n : d; };

// Named deterministic camera presets in unified district coordinates.
// `hero` frames the central NW corner flagship + intersection crosswalks + avenue corridor so
// count=1 / 10 / 30 from the EXACT SAME camera cleanly shows 1 -> 10 -> 30 scaling!
export const CAM_PRESETS = {
  // Unobstructed elevated avenue view over the central 14m roadway: guaranteed clear for count=1, 10, AND 30!
  hero: { pos: [5.4, 13.5, 43.0], target: [-6.5, 13.5, -15.0] },
  avenue: { pos: [2.2, 5.4, 44.0], target: [-1.5, 13.5, -22.0] },
  aerial: { pos: [78.0, 58.0, 78.0], target: [0.0, 10.0, -4.0] },
  corner: { pos: [7.5, 2.4, 9.5], target: [-15.0, 14.0, -14.0] },
  closeup_office: { pos: [6.0, 14.0, -25.0], target: [-14.0, 15.5, -31.0] },
  closeup_mansion: { pos: [-34.0, 11.5, 7.5], target: [-44.0, 13.0, -14.0] },
  closeup_shop: { pos: [-26.0, 4.6, 5.0], target: [-33.0, 6.0, -11.5] },
  rooftop: { pos: [12.0, 44.0, 14.0], target: [-19.0, 26.0, -19.0] },
};

async function start() {
  const { count: initCount, seed: initSeed } = parseDistrictParams(params);
  const art = params.get('art') ?? 'stock';
  checkDistrictArt(art, initSeed, initCount);
  const canvas = document.querySelector('canvas');
  const gpu = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' });
  gpu.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x0b1220);
  const cam = new THREE.PerspectiveCamera(46, 1, 0.25, 650);
  const orb = new OrbitControls(cam, canvas);
  orb.enableDamping = false;
  const perf = new CityFramePerf(gpu);

  const initPreset = CITY_PRESET_KEYS.includes(params.get('preset')) ? params.get('preset') : 'night';
  const initCam = Object.hasOwn(CAM_PRESETS, params.get('cam')) ? params.get('cam') : 'hero';

  const S = {
    count: initCount,
    seed: initSeed,
    art,
    preset: initPreset,
    camName: initCam,
    on: parseOff(location.search),
    animate: params.get('animate') !== '0',
    frozenT: params.has('t') ? num(params.get('t'), 0) : null,
  };

  let city = null;
  let dirty = true;
  let benching = false;
  let size = [1, 1];
  let coldLog = {};

  // ---- DOM wiring ----
  const countSel = el('count'), presetSel = el('preset'), camSel = el('cam');
  if (![1, 10, 30].includes(S.count)) countSel.add(new Option(`${S.count} 栋`, String(S.count)));
  countSel.value = String(S.count);
  for (const k of CITY_PRESET_KEYS) presetSel.add(new Option(CITY_PRESETS[k].label, k));
  presetSel.value = S.preset;
  camSel.value = S.camName;

  const featBox = el('features');
  for (const [k, label, tip] of FEATURES) {
    const l = document.createElement('label');
    l.title = tip;
    l.innerHTML = `<input type="checkbox" data-k="${k}"> ${label}`;
    const c = l.querySelector('input');
    c.checked = S.on[k];
    c.onchange = () => { S.on[k] = c.checked; applyFlags(); };
    featBox.append(l);
  }
  const say = (m) => { el('status').textContent = m; };

  function resize() {
    let w, h;
    const fixed = /^(\d+)x(\d+)$/.exec(params.get('fixed') ?? '');
    if (fixed && +fixed[1] > 0 && +fixed[2] > 0) {
      w = +fixed[1]; h = +fixed[2];
      canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
      canvas.style.position = 'fixed'; canvas.style.left = canvas.style.top = '0';
      gpu.setPixelRatio(1);
    } else {
      w = Math.max(1, canvas.clientWidth); h = Math.max(1, canvas.clientHeight);
      gpu.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.25));
    }
    size = [w, h];
    gpu.setSize(w, h, false);
    cam.aspect = w / h;
    cam.updateProjectionMatrix();
    dirty = true;
  }

  function setCam(name) {
    S.camName = Object.hasOwn(CAM_PRESETS, name) ? name : 'hero';
    const p = CAM_PRESETS[S.camName];
    camSel.value = S.camName;
    cam.position.set(...p.pos);
    orb.target.set(...p.target);
    cam.lookAt(orb.target);
    orb.update();
    cam.updateMatrixWorld();
    dirty = true;
    return { name: S.camName, pos: cam.position.toArray(), target: orb.target.toArray() };
  }

  function buildCity() {
    const t0 = performance.now();
    if (city) {
      scene.remove(city.group);
      city.dispose();
      city = null;
    }
    meter.mark();
    city = createCity({ art: S.art, seed: S.seed, count: S.count, on: S.on, presetKey: S.preset });
    scene.add(city.group);
    const buildMs = performance.now() - t0;
    // First-draw CPU wall time includes city.update, submission and any synchronous driver work.
    // This does not wait for the GPU and is not isolated upload or shader compilation time.
    const tFirst0 = performance.now();
    city.update(cam, S.frozenT ?? 0);
    gpu.render(scene, cam);
    const firstRenderMs = performance.now() - tFirst0;
    const uploadAfterFirst = meter.mark();

    coldLog = {
      seed: S.seed,
      count: S.count,
      preset: S.preset,
      build_ms: Math.round(buildMs * 100) / 100,
      first_render_cpu_wall_ms: Math.round(firstRenderMs * 100) / 100,
      cold_total_ms: Math.round((buildMs + firstRenderMs) * 100) / 100,
      upload_cold: uploadAfterFirst,
      stages: city.info().bakes,
    };
    dirty = true;
    updateStatus();
    return coldLog;
  }

  function applyFlags() {
    if (city) city.setFlags(S.on);
    dirty = true;
    updateStatus();
  }

  function updateStatus() {
    if (!city) return;
    const i = city.info();
    const ac = i.archetypeCounts;
    const typesStr = `办公${ac.office} 幕墙${ac.curtain_wall} 住宅${ac.mansion} 商铺${ac.shopfront} 商业${ac.department}`;
    say(`种子 ${S.seed} · ${i.count} 栋（${typesStr}）· 街区分批 ${i.blocksBuilt} · 光源场 ${i.emittersTotal}（局部 ${i.localLights}）· 构建＋首帧提交 ${coldLog.cold_total_ms} ms · 独立都市预览，不动 finish / 生产逻辑。`);
  }

  function drawNow(now) {
    if (!city) return;
    perf.beginFrame(now);
    const t = S.frozenT !== null ? S.frozenT : now / 1000;
    city.update(cam, t);
    perf.beginRender();
    gpu.render(scene, cam);
    perf.endRender();
    perf.endFrame();
    if (!benching && perf.cpuRender.length > 1500) perf.reset();
  }

  function loop(now) {
    requestAnimationFrame(loop);
    if (benching || !city) return;
    if (dirty || (S.animate && S.frozenT === null)) {
      dirty = false;
      drawNow(now);
    }
  }

  let lastOverlay = 0;
  function overlay() {
    const o = el('perf');
    if (!o) return;
    const r = perf.report();
    const g = (x) => typeof x === 'string' ? x : x.p50;
    const calls = gpu.info.render.calls, tris = gpu.info.render.triangles;
    o.textContent = `帧间隔 p50 ${g(r.frame_interval_ms)} ms · CPU渲染 ${g(r.cpu_render_ms)} ms · GPU ${typeof r.gpu_ms === 'string' ? 'N/A' : g(r.gpu_ms) + ' ms'} · draw ${calls} · tri ${tris} · mem(geo:${gpu.info.memory.geometries} tex:${gpu.info.memory.textures})`;
  }
  setInterval(() => { if (performance.now() - lastOverlay > 350) { overlay(); lastOverlay = performance.now(); } }, 400);

  // ---- UI handlers ----
  countSel.onchange = () => { S.count = Number(countSel.value); buildCity(); };
  presetSel.onchange = () => { S.preset = presetSel.value; city?.setPreset(S.preset); dirty = true; updateStatus(); };
  camSel.onchange = () => { setCam(camSel.value); };
  el('seedBtn').onclick = () => { S.seed = (S.seed + 12) >>> 0; buildCity(); };
  el('reset').onclick = () => { setCam('hero'); };
  el('anim').onchange = (e) => { S.animate = e.target.checked; dirty = true; };
  orb.addEventListener('change', () => { dirty = true; });
  canvas.ondblclick = (e) => {
    if (!city) return;
    const rect = canvas.getBoundingClientRect(), ray = new THREE.Raycaster();
    ray.setFromCamera({ x: (e.clientX - rect.left) / rect.width * 2 - 1, y: 1 - (e.clientY - rect.top) / rect.height * 2 }, cam);
    const id = city.pickMember(ray);
    say(id ? `选中构件：${id}` : '未命中构件');
  };

  new ResizeObserver(resize).observe(canvas.parentElement);
  if (params.get('capture') === '1') document.body.classList.add('capture');
  resize();
  setCam(S.camName);
  buildCity();
  requestAnimationFrame(loop);

  // ---- Automation / Benchmark Hook ----
  const nextFrame = () => new Promise(r => requestAnimationFrame(r));

  async function bench({ frames = 180, warm = 30, cam: camName = null, orbitDeg = 0, label = '' } = {}) {
    if (camName) setCam(camName);
    benching = true;
    await nextFrame();
    const base = cam.position.clone(), tgt = orb.target.clone();
    const step = async (i) => {
      const now = await nextFrame();
      if (orbitDeg) {
        const a = Math.sin(i * 0.03) * orbitDeg * Math.PI / 180;
        const v = base.clone().sub(tgt).applyAxisAngle(new THREE.Vector3(0, 1, 0), a);
        cam.position.copy(tgt).add(v);
        cam.lookAt(tgt);
        cam.updateMatrixWorld();
      }
      drawNow(now);
    };
    for (let i = 0; i < warm; i++) await step(i);
    perf.reset();
    meter.mark();
    await nextFrame();
    for (let i = 0; i < frames; i++) await step(i);
    for (let i = 0; i < 10; i++) { await nextFrame(); perf.poll(); }
    const out = {
      label,
      count: S.count,
      seed: S.seed,
      preset: S.preset,
      cam: S.camName,
      flags_off: flagString(S.on),
      frames,
      cold: coldLog,
      steady_upload: meter.mark(),
      report: perf.report(),
      raw: perf.raw(),
      memory: { ...gpu.info.memory },
      gl_live: resMeter.live(),
      city_info: city.info(),
    };
    cam.position.copy(base);
    orb.target.copy(tgt);
    cam.lookAt(tgt);
    cam.updateMatrixWorld();
    benching = false;
    dirty = true;
    return out;
  }

  async function runLifecycleTest(cycles = 20, { count = 30, seeds = [11, 23, 47] } = {}) {
    benching = true;
    const records = [];
    const origCount = S.count, origSeed = S.seed;
    for (let i = 0; i < cycles; i++) {
      S.count = count;
      S.seed = seeds[i % seeds.length];
      const cold = buildCity();
      await nextFrame();
      const rec = {
        cycle: i + 1,
        seed: S.seed,
        count: S.count,
        cold_total_ms: cold.cold_total_ms,
        build_ms: cold.build_ms,
        first_render_cpu_wall_ms: cold.first_render_cpu_wall_ms,
        upload_bytes: cold.upload_cold.bytes,
        three_mem: { ...gpu.info.memory },
        gl_live: resMeter.live(),
        js_heap_used_mb: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 104857.6) / 10 : null,
      };
      records.push(rec);
    }
    // Restore original state cleanly
    S.count = origCount;
    S.seed = origSeed;
    buildCity();
    benching = false;
    return {
      cycles,
      records,
      summary: {
        first: records[0],
        last: records[records.length - 1],
        geometries_delta: records[records.length - 1].three_mem.geometries - records[0].three_mem.geometries,
        textures_delta: records[records.length - 1].three_mem.textures - records[0].three_mem.textures,
        gl_buffers_delta: records[records.length - 1].gl_live.buffers - records[0].gl_live.buffers,
        gl_textures_delta: records[records.length - 1].gl_live.textures - records[0].gl_live.textures,
        gl_programs_delta: records[records.length - 1].gl_live.programs - records[0].gl_live.programs,
      },
    };
  }

  async function pixelHash() {
    benching = true;
    await nextFrame();
    drawNow(performance.now());
    const gl = gpu.getContext();
    const w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
    const px = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
    const hash = await sha256Hex(px.buffer);
    benching = false;
    return { hash, w, h };
  }

  window.__city = {
    S, THREE, gpu, cam, orb, perf, meter, resMeter,
    state: () => ({
      art: S.art, count: S.count, seed: S.seed, preset: S.preset, cam: S.camName,
      off: flagString(S.on), size, camera: cam.position.toArray(), target: orb.target.toArray(),
      frozenT: S.frozenT,
    }),
    async set(o = {}) {
      const nextArt = o.art === undefined ? S.art : o.art;
      checkDistrictArt(nextArt, o.seed === undefined ? S.seed : o.seed, o.count === undefined ? S.count : o.count);
      let needRebuild = nextArt !== S.art;
      S.art = nextArt;
      if (o.size) { params.set('fixed', `${o.size[0]}x${o.size[1]}`); resize(); }
      if (o.frozenT !== undefined) S.frozenT = o.frozenT;
      if (o.animate !== undefined) { S.animate = o.animate; el('anim').checked = o.animate; }
      if (o.count !== undefined && o.count !== S.count) {
        S.count = o.count;
        if (![...countSel.options].some(opt => Number(opt.value) === S.count)) {
          countSel.add(new Option(`${S.count} 栋`, String(S.count)));
        }
        countSel.value = String(S.count);
        needRebuild = true;
      }
      if (o.seed !== undefined && o.seed !== S.seed) { S.seed = o.seed; needRebuild = true; }
      if (o.preset && o.preset !== S.preset) { S.preset = o.preset; presetSel.value = S.preset; }
      if (o.off !== undefined) {
        for (const k of Object.keys(S.on)) S.on[k] = true;
        for (const k of o.off) S.on[k] = false;
        featBox.querySelectorAll('input').forEach(c => c.checked = S.on[c.dataset.k]);
      }
      if (o.cam) setCam(o.cam);
      if (needRebuild) buildCity();
      else {
        if (o.preset) city?.setPreset(S.preset);
        if (o.off !== undefined) applyFlags();
      }
      dirty = true;
      await nextFrame();
      drawNow(performance.now());
      await nextFrame();
      return window.__city.state();
    },
    setCam,
    bench,
    runLifecycleTest,
    pixelHash,
    info: () => ({ cold: coldLog, city: city.info(), memory: { ...gpu.info.memory }, gl_live: resMeter.live() }),
    gl: () => {
      const g = gpu.getContext(), e = g.getExtension('WEBGL_debug_renderer_info');
      return {
        renderer: e ? g.getParameter(e.UNMASKED_RENDERER_WEBGL) : 'unknown',
        vendor: e ? g.getParameter(e.UNMASKED_VENDOR_WEBGL) : 'unknown',
        version: g.getParameter(g.VERSION),
        timer: !!g.getExtension('EXT_disjoint_timer_query_webgl2'),
        ua: navigator.userAgent,
        dpr: gpu.getPixelRatio(),
        glsl: g.getParameter(g.SHADING_LANGUAGE_VERSION),
      };
    },
  };
  return true;
}

function fail(e) {
  el('status').textContent = '预览不可用：' + e.message;
  console.error(e);
  window.__cityError = String(e.stack || e);
}

window.__cityReady = start().catch(fail);
