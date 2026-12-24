// Finish renderer: builds the 4-draw-call scene (sky, building+props mesh, grass, blobs) for ONE composed sample.
// It never touches the shared production renderer; it reuses three.js ShaderMaterial + instanced buffers only.
import * as THREE from 'three';
import { bakeFinish } from './bake.mjs';
import { bakeSunDepth, bakeAO, landTexture, proxyTriangles, flatTris } from './volumes.mjs';
import { BUILDING_VS, BUILDING_FS, GRASS_VS, GRASS_FS, BLOB_VS, BLOB_FS, SKY_VS, SKY_FS } from './shaders.mjs';
import { PRESETS, buildLights, MAX_LIGHTS } from './light.mjs';
import { rooms } from './geometry.mjs';
import { mulberry32 } from './rng.mjs';

function tuftGeometry() {
  const rnd = mulberry32(90210), pos = [], nrm = [], idx = [], B = 9;
  for (let b = 0; b < B; b++) {
    const a = rnd() * 6.2832, r = rnd() * .045, ox = Math.cos(a) * r, oz = Math.sin(a) * r;
    const bw = .020 + .010 * rnd(), hgt = .60 + .40 * rnd(), lean = .05 + .13 * rnd(), da = rnd() * 6.2832;
    const lx = Math.cos(da), lz = Math.sin(da), kx = Math.cos(a), kz = Math.sin(a);
    const base = pos.length / 3;
    for (const [x, y] of [[-.5, 0], [.5, 0], [-.36, .5], [.36, .5], [0, 1]]) {
      pos.push(ox + lx * x * bw * 2 + kx * lean * y * y, y * hgt, oz + lz * x * bw * 2 + kz * lean * y * y);
      const n = [-lz, .35 + lean, lx], l = Math.hypot(...n); nrm.push(n[0] / l, n[1] / l, n[2] / l);
    }
    idx.push(base, base + 1, base + 2, base + 1, base + 3, base + 2, base + 2, base + 3, base + 4);
  }
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('aNrm', new THREE.Float32BufferAttribute(nrm, 3));
  g.setIndex(idx);
  return g;
}
function blobGeometry() {
  const src = new THREE.IcosahedronGeometry(1, 2), g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', src.attributes.position); g.setAttribute('normal', src.attributes.normal);
  return g;
}
function instanced(base, array, stride, attrs) {
  const buf = new THREE.InstancedInterleavedBuffer(array, stride, 1);
  attrs.forEach((name, i) => base.setAttribute(name, new THREE.InterleavedBufferAttribute(buf, 4, i * 4)));
  base.instanceCount = array.length / stride;
  return base;
}

export function createFinish({ src, composed, openings, fin, env, on, presetKey = 'day', cell = .2, shadowSize = 1024 }) {
  const V3 = (x = 0, y = 0, z = 0) => new THREE.Vector3(x, y, z), V4 = (x = 0, y = 0, z = 0, w = 0) => new THREE.Vector4(x, y, z, w);
  const parts = [
    ...composed.parts.map(p => ({ ...p, cat: 'base' })),
    ...fin.geo.map(p => ({ ...p, cat: 'geo' })),
    ...[...fin.props, ...env.propParts].map(p => ({ ...p, cat: 'props' })),
  ];
  const t0 = performance.now();
  const bk = bakeFinish(parts, { owner: composed.owner });
  const bakeMs = performance.now() - t0;
  const U = {
    uCam: { value: V3() }, uTime: { value: 0 },
    uSunDir: { value: V3(0, 1, 0) }, uSunCol: { value: V3() }, uSkyCol: { value: V3() }, uHorCol: { value: V3() }, uGndCol: { value: V3() }, uFogCol: { value: V3() },
    uFogDen: { value: 0 }, uExposure: { value: 1 }, uNight: { value: 0 }, uAmbI: { value: 1 }, uLampOn: { value: 0 }, uWindowDay: { value: 1 }, uMoon: { value: 0 },
    uFa: { value: V4() }, uFb: { value: V4() }, uFc: { value: V4() },
    uShadow: { value: null }, uShU: { value: V3() }, uShV: { value: V3() }, uShMin: { value: V3() }, uShScale: { value: V3(1, 1, 1) }, uShTexel: { value: .02 },
    uAO: { value: null }, uAOMin: { value: V3() }, uAOInv: { value: V3(1, 1, 1) },
    uLand: { value: landTexture(env.landTex) }, uLandRect: { value: V4(env.landTex.minX, env.landTex.minZ, env.landTex.w, env.landTex.h) },
    uLCount: { value: 0 }, uLP: { value: Array.from({ length: MAX_LIGHTS }, () => V4()) }, uLN: { value: Array.from({ length: MAX_LIGHTS }, () => V4()) },
    uRoomN: { value: 0 }, uRoomMin: { value: [V3(), V3(), V3()] }, uRoomMax: { value: [V3(), V3(), V3()] },
    uCamR: { value: V3() }, uCamU: { value: V3() }, uCamF: { value: V3() }, uTan: { value: new THREE.Vector2(1, 1) },
  };
  // semantic lights (real openings + door lanterns) and room volumes (real layer bounds)
  const lights = buildLights(openings, fin.lanterns);
  lights.forEach((l, i) => { U.uLP.value[i].set(...l.pos, l.size); U.uLN.value[i].set(...l.out, l.kind); });
  U.uLCount.value = lights.length;
  const rms = rooms(src); U.uRoomN.value = rms.length;
  rms.slice(0, 3).forEach((r, i) => { U.uRoomMin.value[i].set(...r.min); U.uRoomMax.value[i].set(...r.max); });

  const mat = (vs, fs, extra = {}) => new THREE.ShaderMaterial({ uniforms: U, vertexShader: vs, fragmentShader: fs, ...extra });
  const building = new THREE.Mesh(bk.geometry, mat(BUILDING_VS, BUILDING_FS));
  building.name = 'finish-building';
  const grass = new THREE.Mesh(instanced(tuftGeometry(), env.grass, 8, ['iA', 'iB']), mat(GRASS_VS, GRASS_FS, { side: THREE.DoubleSide }));
  const blobs = new THREE.Mesh(instanced(blobGeometry(), env.blobs, 12, ['iA', 'iB', 'iC']), mat(BLOB_VS, BLOB_FS));
  const skyGeo = new THREE.BufferGeometry(); skyGeo.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  const sky = new THREE.Mesh(skyGeo, mat(SKY_VS, SKY_FS, { depthWrite: false, depthTest: true, depthFunc: THREE.LessEqualDepth, side: THREE.DoubleSide }));
  for (const m of [grass, blobs, sky]) m.frustumCulled = false;
  sky.renderOrder = 999;
  const group = new THREE.Group(); group.name = 'finish'; group.add(building, grass, blobs, sky);
  const center = bk.aabb.lo.map((v, i) => (v + bk.aabb.hi[i]) / 2);

  const S = { on: { ...on }, preset: presetKey, sun: null, ao: null, bakes: { shadow: [], ao: [], bake_ms: bakeMs }, lodFar: false };
  const bounds = () => {
    const lo = [...bk.aabb.lo], hi = [...bk.aabb.hi];
    if (on.props) for (const c of env.casters) for (let i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], c.c[i] - c.r * c.s[i]); hi[i] = Math.max(hi[i], c.c[i] + c.r * c.s[i]); }
    return { lo, hi };
  };
  function casterTris(withProxy = true) {
    const cats = ['base', ...(S.on.geo ? ['geo'] : []), ...(S.on.props ? ['props'] : [])];
    const n = cats.reduce((s, c) => s + bk.lists[c].length, 0), idx = new Uint32Array(n);
    let o = 0; for (const c of cats) { idx.set(bk.lists[c], o); o += bk.lists[c].length; }
    const tri = flatTris(bk.pos, idx);
    if (!withProxy || !S.on.props || !env.casters.length) return tri;
    const prox = proxyTriangles(env.casters), all = new Float32Array(tri.length + prox.length); all.set(tri); all.set(prox, tri.length); return all;
  }
  function rebakeShadow() {
    const P = PRESETS[S.preset], tris = casterTris();
    const old = S.sun; S.sun = bakeSunDepth(tris, P.sunDir, shadowSize); old?.tex.dispose();
    U.uShadow.value = S.sun.tex; U.uShU.value.copy(S.sun.U); U.uShV.value.copy(S.sun.V); U.uShMin.value.copy(S.sun.min); U.uShScale.value.copy(S.sun.scale); U.uShTexel.value = S.sun.texelWorld;
    S.bakes.shadow.push(Math.round(S.sun.ms * 10) / 10);
  }
  function rebakeAO() {
    const tris = casterTris(false), b = bounds(), old = S.ao;
    S.ao = bakeAO(tris, S.on.props ? env.casters : [], b, cell); old?.tex.dispose();
    U.uAO.value = S.ao.tex; U.uAOMin.value.copy(S.ao.min); U.uAOInv.value.copy(S.ao.inv);
    S.bakes.ao.push(Math.round(S.ao.ms * 10) / 10);
  }
  function setPreset(key) {
    const P = PRESETS[key]; S.preset = key;
    U.uSunDir.value.set(...P.sunDir); U.uSunCol.value.set(...P.sunCol); U.uSkyCol.value.set(...P.skyCol); U.uHorCol.value.set(...P.horCol);
    U.uGndCol.value.set(...P.gndCol); U.uFogCol.value.set(...P.fogCol); U.uFogDen.value = P.fogDen; U.uExposure.value = P.exposure; U.uNight.value = P.night;
    U.uAmbI.value = P.ambI; U.uLampOn.value = P.lampOn; U.uWindowDay.value = P.windowDay; U.uMoon.value = P.moon;
    rebakeShadow();
  }
  function applyIndex() { bk.apply({ base: true, geo: S.on.geo && !S.lodFar, props: S.on.props }); }
  function setFlags(next) {
    const prev = S.on; S.on = { ...next };
    const o = S.on;
    U.uFa.value.set(+o.mat, +o.detail, +o.lod, +o.sun); U.uFb.value.set(+o.shadow, +o.ao, +o.lights, +o.interior); U.uFc.value.set(+o.land, +o.water, +o.sky, 0);
    grass.visible = blobs.visible = o.props; sky.visible = o.sky;
    applyIndex();
    if (prev.geo !== o.geo || prev.props !== o.props) { rebakeAO(); rebakeShadow(); }
  }
  // Bounded geometry LOD: past 52 m the tile-course relief is sub-pixel moire bait, so only those triangles drop (hysteresis 4 m).
  function update(cam, time) {
    U.uCam.value.copy(cam.position); U.uTime.value = time;
    const e = cam.matrixWorld.elements;
    U.uCamR.value.set(e[0], e[1], e[2]); U.uCamU.value.set(e[4], e[5], e[6]); U.uCamF.value.set(-e[8], -e[9], -e[10]);
    const ty = Math.tan(THREE.MathUtils.degToRad(cam.fov) / 2); U.uTan.value.set(ty * cam.aspect, ty);
    const d = Math.hypot(cam.position.x - center[0], cam.position.y - center[1], cam.position.z - center[2]);
    const far = S.lodFar ? d > 48 : d > 52;
    if (S.on.lod && far !== S.lodFar) { S.lodFar = far; applyIndex(); }
    else if (!S.on.lod && S.lodFar) { S.lodFar = false; applyIndex(); }
  }
  rebakeAO();
  setFlags(on); setPreset(presetKey);
  function dispose() {
    for (const m of [building, grass, blobs, sky]) { m.geometry.dispose(); m.material.dispose(); }
    S.sun?.tex.dispose(); S.ao?.tex.dispose(); U.uLand.value.dispose();
  }
  const info = () => ({
    lights: lights.map(l => ({ id: l.id, kind: l.kind })), rooms: rms.length,
    tris: { base: bk.lists.base.length / 3, geo: bk.lists.geo.length / 3, props: bk.lists.props.length / 3 },
    bytes: { vertex: bk.vertexBytes, index: bk.indexBytes, grass: env.grass.byteLength, blobs: env.blobs.byteLength, shadow: S.sun.bytes, ao: S.ao.bytes, land: env.landTex.data.byteLength },
    instances: { grass: env.grass.length / 8, blobs: env.blobs.length / 12 }, bakes: S.bakes, aoDim: S.ao.dim, shadowSize,
    aabb: bk.aabb,
  });
  return { group, building, grass, blobs, sky, uniforms: U, bake: bk, setPreset, setFlags, update, dispose, info, center, state: S, lights };
}
