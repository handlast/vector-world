// Scalable Tokyo urban district renderer reusing ../finish/ material, lighting & volume conventions.
// Architecture:
//   - 4 frustum-cullable spatial block batches (NW, NE, SW, SE) with independent near/far LOD index toggling
//   - 1 static unified streetscape batch
//   - Shared instanced prop batches (streetlights, signals, vehicles, vending, bollards, tree trunks/canopies,
//     building AC units, rooftop HVAC units, aviation beacons)
//   - 1 shared district sun shadow map (from lightweight massing occluders) + 1 coarse 3D urban AO volume
//     + 1 HDR 2D urban light field + top-16 local lights
//   - 1 shared sky dome
import * as THREE from 'three';
import { planDistrict } from './district.mjs';
import { generateBuilding } from './grammar.mjs';
import { buildStreetscape } from './streetscape.mjs';
import { bakeSector, buildInstancedPropGeometry, PROP_TEMPLATES } from './bake.mjs';
import { bakeDistrictSunDepth, bakeDistrictAO, bakeUrbanLightField, selectLocalLights, MAX_CITY_LOCAL_LIGHTS } from './volumes.mjs';
import { previewPreset } from './preview.mjs';
import { applyPresetAtomic } from './preset-tx.mjs';
import { CITY_PRESETS } from './light.mjs';
import { CITY_VS, CITY_INST_VS, CITY_FS, CANOPY_VS, CANOPY_FS, CITY_SKY_VS, CITY_SKY_FS } from './shaders.mjs';

export function createCityUniforms(){
  const V3=(x=0,y=0,z=0)=>new THREE.Vector3(x,y,z), V4=(x=0,y=0,z=0,w=0)=>new THREE.Vector4(x,y,z,w);
  return {
    uCam: { value: V3() }, uTime: { value: 0 },
    uSunDir: { value: V3(0, 1, 0) }, uSunCol: { value: V3() }, uSkyCol: { value: V3() }, uHorCol: { value: V3() },
    uGndCol: { value: V3() }, uFogCol: { value: V3() }, uUrbanGlow: { value: V3() },
    uSharedSky: { value: 0 },
    uFogDen: { value: 0 }, uExposure: { value: 1 }, uNight: { value: 1 }, uAmbI: { value: 1 },
    uLampOn: { value: 1 }, uSignOn: { value: 1 }, uWetness: { value: 0.4 }, uMoon: { value: 1 },
    uFa: { value: V4(1, 1, 1, 1) }, uFb: { value: V4(1, 1, 1, 1) }, uFc: { value: V4(1, 1, 1, 2) },
    uAblate: { value: V4(0.35, 0.10, 1.0, 1.0) },
    uProcTex: { value: 1.0 },
    uCreativePaint: { value: 0 },
    uCreativeCraft: { value: 0 },
    uHandcraftB: { value: 0 },
    uWoodlandShadowMode: { value: 0 }, uShadow: { value: null }, uShU: { value: V3() }, uShV: { value: V3() }, uShMin: { value: V3() }, uShScale: { value: V3(1, 1, 1) }, uShTexel: { value: 0.15 },
    uAO: { value: null }, uAOMin: { value: V3() }, uAOInv: { value: V3(1, 1, 1) },
    uLightField: { value: null }, uLFRect: { value: V4() },
    uLCount: { value: 0 },
    uLP: { value: Array.from({ length: MAX_CITY_LOCAL_LIGHTS }, () => V4()) },
    uLC: { value: Array.from({ length: MAX_CITY_LOCAL_LIGHTS }, () => V4()) },
    uCamR: { value: V3() }, uCamU: { value: V3() }, uCamF: { value: V3() }, uTan: { value: new THREE.Vector2(1, 1) },
  };
}

export const CITY_RENDER_PROFILES = Object.freeze({
  LEGACY_CITY: 'legacy-city',
  CREATIVE: 'creative',
});

const CEL_MODE_CODES = Object.freeze({ realistic: 0, cel_soft: 1, cel_crisp: 2 });

function buildCanopyGeometry(canopies) {
  const ico = new THREE.IcosahedronGeometry(1, 1); // lean 80-tri canopy sphere
  const g = new THREE.InstancedBufferGeometry();
  g.setAttribute('position', ico.attributes.position);
  g.setAttribute('normal', ico.attributes.normal);
  const n = canopies.length;
  const data = new Float32Array(n * 12);
  for (let i = 0; i < n; i++) {
    const c = canopies[i], o = i * 12;
    data[o] = c.pos[0]; data[o + 1] = c.pos[1]; data[o + 2] = c.pos[2]; data[o + 3] = c.radius;
    data[o + 4] = c.scale[0]; data[o + 5] = c.scale[1]; data[o + 6] = c.scale[2]; data[o + 7] = c.yaw;
    data[o + 8] = c.color[0]; data[o + 9] = c.color[1]; data[o + 10] = c.color[2]; data[o + 11] = 0;
  }
  const buf = new THREE.InstancedInterleavedBuffer(data, 12, 1);
  g.setAttribute('iA', new THREE.InterleavedBufferAttribute(buf, 4, 0));
  g.setAttribute('iB', new THREE.InterleavedBufferAttribute(buf, 4, 4));
  g.setAttribute('iC', new THREE.InterleavedBufferAttribute(buf, 4, 8));
  g.instanceCount = n;
  const bytes = ico.attributes.position.array.byteLength + ico.attributes.normal.array.byteLength + data.byteLength;
  const trisPerInstance = ico.attributes.position.count / 3;
  ico.dispose();
  return { geometry: g, instanceCount: n, trisPerInstance, bytes };
}

// Existing callers retain stock preset selection and fallback behaviour.
export function createCity(options = {}) { return buildCity({renderProfile: CITY_RENDER_PROFILES.LEGACY_CITY, ...options}, false); }
export function createPreviewCity(options) { return buildCity(options, true); }

function buildCity({ seed = 11, count = 30, on, presetKey = 'night', shadowSize = 1024, aoCell = 1.6, lightFieldSize = 128,
  renderProfile = CITY_RENDER_PROFILES.CREATIVE } = {}, preview) {
  const legacyCity = renderProfile === CITY_RENDER_PROFILES.LEGACY_CITY;
  if ((!legacyCity && renderProfile !== CITY_RENDER_PROFILES.CREATIVE) || (preview && legacyCity)) {
    throw new RangeError('UNKNOWN_CITY_RENDER_PROFILE');
  }
  const initialCelMode = legacyCity ? 'realistic' : 'cel_crisp';
  if (preview) previewPreset(presetKey);
  const tStart = performance.now();

  // 1. District lot plan
  let t0 = performance.now();
  const district = planDistrict(seed, count);
  const districtMs = performance.now() - t0;

  // 2. Parametric building generation (zero single-building special cases)
  t0 = performance.now();
  const buildings = district.lots.map(lot => generateBuilding(lot, seed));
  const buildingsMs = performance.now() - t0;

  // 3. Unified streetscape
  t0 = performance.now();
  const street = buildStreetscape(district, seed);
  const streetMs = performance.now() - t0;

  // Collect block-partitioned parts, shared building instances, occluders, and semantic emitters
  const blockParts = { NW: [], NE: [], SW: [], SE: [] };
  const blockKeyColors = { NW: [], NE: [], SW: [], SE: [] };
  const occluders = [];
  const allEmitters = [...street.emitters];
  const acInstances = [], hvacInstances = [], beaconInstances = [];

  for (const b of buildings) {
    blockParts[b.block].push(...b.parts);
    blockKeyColors[b.block].push(...b.paletteColors);
    occluders.push(...b.occluders);
    allEmitters.push(...b.emitters);
    acInstances.push(...b.instances.acUnits);
    hvacInstances.push(...b.instances.hvacUnits);
    beaconInstances.push(...b.instances.beacons);
  }

  // 4. Spatial block batching + streetscape batching + shared instanced props
  t0 = performance.now();
  const blockBatches = [];
  for (const bid of district.blockIds) {
    if (blockParts[bid].length === 0) continue;
    const baked = bakeSector(blockParts[bid], { keyColors: blockKeyColors[bid], owner: `block-${bid}` });
    blockBatches.push({ id: bid, baked, lodFar: false });
  }
  const streetBaked = bakeSector(street.parts, { owner: 'streetscape' });

  const instSpecs = [
    { key: 'streetlights', tpl: PROP_TEMPLATES.streetlight, list: street.instances.streetlights, cat: 'props' },
    { key: 'signals', tpl: PROP_TEMPLATES.signal, list: street.instances.signals, cat: 'props' },
    { key: 'vehicles', tpl: PROP_TEMPLATES.vehicle, list: street.instances.vehicles, cat: 'props' },
    { key: 'vending', tpl: PROP_TEMPLATES.vending, list: street.instances.vending, cat: 'props' },
    { key: 'bollards', tpl: PROP_TEMPLATES.bollard, list: street.instances.bollards, cat: 'props' },
    { key: 'treeTrunks', tpl: PROP_TEMPLATES.treeTrunk, list: street.instances.trees, cat: 'props' },
    { key: 'acUnits', tpl: PROP_TEMPLATES.acUnit, list: acInstances, cat: 'geo' },
    { key: 'hvacUnits', tpl: PROP_TEMPLATES.hvacUnit, list: hvacInstances, cat: 'geo' },
    { key: 'beacons', tpl: PROP_TEMPLATES.beacon, list: beaconInstances, cat: 'geo' },
  ];
  const instBuilt = [];
  for (const sp of instSpecs) {
    if (!sp.list.length) continue;
    const built = buildInstancedPropGeometry(sp.tpl, sp.list);
    instBuilt.push({ key: sp.key, cat: sp.cat, ...built });
  }
  const canopyBuilt = street.instances.treeCanopies.length ? buildCanopyGeometry(street.instances.treeCanopies) : null;
  const bakeMs = performance.now() - t0;

  // 5. Shared uniform dictionary across all city shaders
  const U = createCityUniforms();
  U.uFc.value.w = CEL_MODE_CODES[initialCelMode];
  // The old irradiance is compiled only for the stand-alone city entry.
  const urbanShader = legacyCity ? { defines: { LEGACY_CITY_IRRADIANCE: 1 } } : {};

  // Shared materials (only 4 ShaderMaterial programs for the entire 30-building city!)
  const staticMat = new THREE.ShaderMaterial({ ...urbanShader, uniforms: U, vertexShader: CITY_VS, fragmentShader: CITY_FS });
  const instMat = new THREE.ShaderMaterial({ ...urbanShader, uniforms: U, vertexShader: CITY_INST_VS, fragmentShader: CITY_FS });
  const canopyMat = new THREE.ShaderMaterial({ ...urbanShader, uniforms: U, vertexShader: CANOPY_VS, fragmentShader: CANOPY_FS });
  const skyMat = new THREE.ShaderMaterial({
    uniforms: U, vertexShader: CITY_SKY_VS, fragmentShader: CITY_SKY_FS,
    depthWrite: false, depthTest: true, depthFunc: THREE.LessEqualDepth, side: THREE.DoubleSide,
  });

  const group = new THREE.Group();
  group.name = 'tokyo-city';

  const blockMeshes = [];
  for (const bb of blockBatches) {
    const mesh = new THREE.Mesh(bb.baked.geometry, staticMat);
    mesh.name = `city-block-${bb.id}`;
    mesh.frustumCulled = true;
    bb.mesh = mesh;
    blockMeshes.push(mesh);
    group.add(mesh);
  }

  const streetMesh = new THREE.Mesh(streetBaked.geometry, staticMat);
  streetMesh.name = 'city-streetscape';
  streetMesh.frustumCulled = false;
  group.add(streetMesh);

  const propMeshes = [];
  for (const ib of instBuilt) {
    const mesh = new THREE.Mesh(ib.geometry, instMat);
    mesh.name = `city-inst-${ib.key}`;
    mesh.frustumCulled = false;
    ib.mesh = mesh;
    propMeshes.push(mesh);
    group.add(mesh);
  }

  let canopyMesh = null;
  if (canopyBuilt) {
    canopyMesh = new THREE.Mesh(canopyBuilt.geometry, canopyMat);
    canopyMesh.name = 'city-tree-canopies';
    canopyMesh.frustumCulled = false;
    group.add(canopyMesh);
  }

  const skyGeo = new THREE.BufferGeometry();
  skyGeo.setAttribute('position', new THREE.Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3));
  const skyMesh = new THREE.Mesh(skyGeo, skyMat);
  skyMesh.name = 'city-sky';
  skyMesh.frustumCulled = false;
  skyMesh.renderOrder = 999;
  group.add(skyMesh);

  // 6. Scalable district volume bakes (shadow from massing hulls + coarse 3D AO + 2D urban light field)
  const aoBake = bakeDistrictAO(occluders, district.bounds, aoCell);
  U.uAO.value = aoBake.tex;
  U.uAOMin.value.copy(aoBake.min);
  U.uAOInv.value.copy(aoBake.inv);

  const lightFieldBake = bakeUrbanLightField(allEmitters, district.bounds, lightFieldSize);
  U.uLightField.value = lightFieldBake.tex;
  U.uLFRect.value.copy(lightFieldBake.rect);

  const localLights = selectLocalLights(allEmitters, [0, 0, 0]);
  U.uLCount.value = localLights.length;
  localLights.forEach((l, i) => {
    U.uLP.value[i].set(l.pos[0], l.pos[1], l.pos[2], l.intensity);
    U.uLC.value[i].set(l.rgb[0], l.rgb[1], l.rgb[2], l.kind);
  });

  const S = {
    on: { ...on },
    preset: presetKey,
    celMode: initialCelMode,
    ablation: { hSuppress: 0.35, albFlatten: 0.10, macroBands: true, softSpec: true, procTex: true },
    sun: null,
    bakes: {
      district_ms: Math.round(districtMs * 100) / 100,
      buildings_ms: Math.round(buildingsMs * 100) / 100,
      street_ms: Math.round(streetMs * 100) / 100,
      bake_ms: Math.round(bakeMs * 100) / 100,
      ao_ms: Math.round(aoBake.ms * 100) / 100,
      lightfield_ms: Math.round(lightFieldBake.ms * 100) / 100,
      shadow_ms: [],
    },
  };

  function rebakeShadow() {
    const P = CITY_PRESETS[S.preset];
    const old = S.sun;
    S.sun = bakeDistrictSunDepth(occluders, P.sunDir, shadowSize);
    old?.tex.dispose();
    U.uShadow.value = S.sun.tex;
    U.uShU.value.copy(S.sun.U);
    U.uShV.value.copy(S.sun.V);
    U.uShMin.value.copy(S.sun.min);
    U.uShScale.value.copy(S.sun.scale);
    U.uShTexel.value = S.sun.texelWorld;
    S.bakes.shadow_ms.push(Math.round(S.sun.ms * 100) / 100);
  }

  function applyBlockIndices() {
    for (const bb of blockBatches) {
      const showDetail = S.on.geo && (!S.on.lod || !bb.lodFar);
      bb.baked.apply({ macro: true, detail: showDetail });
    }
    streetBaked.apply({ macro: true, detail: S.on.geo });
  }

  function setPreset(key) {
    if (preview) return applyPresetAtomic({ state: S, uniforms: U, buildings }, key, { occluders, shadowSize });
    const P = CITY_PRESETS[key] ?? CITY_PRESETS.night;
    S.preset = CITY_PRESETS[key] ? key : 'night';
    U.uSunDir.value.set(...P.sunDir);
    U.uSunCol.value.set(...P.sunCol);
    U.uSkyCol.value.set(...P.skyCol);
    U.uHorCol.value.set(...P.horCol);
    U.uGndCol.value.set(...P.gndCol);
    U.uFogCol.value.set(...P.fogCol);
    U.uUrbanGlow.value.set(...P.urbanGlow);
    U.uFogDen.value = P.fogDen;
    U.uExposure.value = P.exposure;
    U.uNight.value = P.night;
    U.uAmbI.value = P.ambI;
    U.uLampOn.value = P.lampOn;
    U.uSignOn.value = P.signOn;
    U.uWetness.value = P.wetness;
    U.uMoon.value = P.moon;
    rebakeShadow();
  }

  // The same shader programs serve all three modes. A mode change is not
  // evidence of compilation. Only the caller with a live renderer can check it.
  function setCelMode(mode, redraw) {
    if (typeof mode !== 'string' || !Object.hasOwn(CEL_MODE_CODES, mode)) {
      throw new RangeError('UNKNOWN_CEL_MODE');
    }
    if (legacyCity && mode !== initialCelMode) throw new RangeError('LEGACY_CITY_REQUIRES_REALISTIC');
    const previous = S.celMode;
    S.celMode = mode;
    U.uFc.value.w = CEL_MODE_CODES[mode];
    try {
      redraw?.();
    } catch (err) {
      S.celMode = previous;
      U.uFc.value.w = CEL_MODE_CODES[previous];
      throw err;
    }
  }

  function setCelAblation(patch = {}) {
    const next = { ...S.ablation, ...patch };
    for (const k of ['hSuppress', 'albFlatten']) {
      if (typeof next[k] !== 'number' || !Number.isFinite(next[k]) || next[k] < 0 || next[k] > 1) {
        throw new RangeError(`INVALID_ABLATION_${k}`);
      }
    }
    for (const k of ['macroBands', 'softSpec', 'procTex']) {
      if (typeof next[k] !== 'boolean') throw new RangeError(`INVALID_ABLATION_${k}`);
    }
    S.ablation = next;
    U.uAblate.value.set(next.hSuppress, next.albFlatten, +next.macroBands, +next.softSpec);
    U.uProcTex.value = +next.procTex;
    return { ...S.ablation };
  }

  function setFlags(next) {
    S.on = { ...next };
    const o = S.on;
    U.uFa.value.set(+o.mat, +o.detail, +o.lod, +o.sun);
    U.uFb.value.set(+o.shadow, +o.ao, +o.lights, +o.interior);
    U.uFc.value.set(+o.street, +o.props, +o.sky, CEL_MODE_CODES[S.celMode]);
    streetMesh.visible = o.street;
    for (const ib of instBuilt) {
      ib.mesh.visible = ib.cat === 'props' ? o.props : o.geo;
    }
    if (canopyMesh) canopyMesh.visible = o.props;
    skyMesh.visible = o.sky;
    applyBlockIndices();
  }

  // Per-block bounded geometry LOD with hysteresis (76m / 84m) — zero vertex re-upload!
  function update(cam, time) {
    U.uCam.value.copy(cam.position);
    U.uTime.value = time;
    const e = cam.matrixWorld.elements;
    U.uCamR.value.set(e[0], e[1], e[2]);
    U.uCamU.value.set(e[4], e[5], e[6]);
    U.uCamF.value.set(-e[8], -e[9], -e[10]);
    const ty = Math.tan(THREE.MathUtils.degToRad(cam.fov) / 2);
    U.uTan.value.set(ty * cam.aspect, ty);

    let lodChanged = false;
    for (const bb of blockBatches) {
      const c = bb.baked.center;
      const dist = Math.hypot(cam.position.x - c[0], cam.position.y - c[1], cam.position.z - c[2]);
      const far = bb.lodFar ? dist > 76 : dist > 84;
      if (S.on.lod && far !== bb.lodFar) { bb.lodFar = far; lodChanged = true; }
      else if (!S.on.lod && bb.lodFar) { bb.lodFar = false; lodChanged = true; }
    }
    if (lodChanged) applyBlockIndices();
  }

  setFlags(on);
  try { setPreset(presetKey); }
  catch (error) { dispose(); throw error; }
  S.bakes.total_build_ms = Math.round((performance.now() - tStart) * 100) / 100;

  function pickMember(raycaster) {
    const hits = raycaster.intersectObjects([...blockMeshes, streetMesh].filter(mesh => mesh.visible), false);
    if (!hits.length) return null;
    const hit = hits[0];
    if (hit.object === streetMesh) return streetBaked.memberAt(hit);
    const bb = blockBatches.find(b => b.mesh === hit.object);
    return bb ? bb.baked.memberAt(hit) : null;
  }

  function dispose() {
    for (const bb of blockBatches) bb.baked.geometry.dispose();
    streetBaked.geometry.dispose();
    for (const ib of instBuilt) ib.geometry.dispose();
    canopyBuilt?.geometry.dispose();
    skyGeo.dispose();
    staticMat.dispose();
    instMat.dispose();
    canopyMat.dispose();
    skyMat.dispose();
    S.sun?.tex.dispose();
    aoBake.tex.dispose();
    lightFieldBake.tex.dispose();
  }

  function info() {
    let bldVertexBytes = 0, bldIndexBytes = 0, bldMacroTris = 0, bldDetailTris = 0;
    for (const bb of blockBatches) {
      bldVertexBytes += bb.baked.vertexBytes;
      bldIndexBytes += bb.baked.indexBytes;
      bldMacroTris += bb.baked.lists.macro.length / 3;
      bldDetailTris += bb.baked.lists.detail.length / 3;
    }
    let instBytes = 0, instTris = 0;
    const instCounts = {};
    for (const ib of instBuilt) {
      instBytes += ib.bytes;
      instTris += ib.instanceCount * ib.trisPerInstance;
      instCounts[ib.key] = ib.instanceCount;
    }
    if (canopyBuilt) {
      instBytes += canopyBuilt.bytes;
      instTris += canopyBuilt.instanceCount * canopyBuilt.trisPerInstance;
      instCounts.treeCanopies = canopyBuilt.instanceCount;
    }
    const totalGpuBytes =
      bldVertexBytes + bldIndexBytes +
      streetBaked.vertexBytes + streetBaked.indexBytes +
      instBytes + S.sun.bytes + aoBake.bytes + lightFieldBake.bytes;

    return {
      seed,
      count: district.count,
      archetypeCounts: district.archetypeCounts,
      blocksBuilt: blockBatches.length,
      buildingsParts: buildings.reduce((s, b) => s + b.parts.length, 0),
      streetParts: street.parts.length,
      occluderBoxes: occluders.length,
      emittersTotal: allEmitters.length,
      localLights: localLights.length,
      tris: {
        buildings_macro: bldMacroTris,
        buildings_detail: bldDetailTris,
        street_macro: streetBaked.lists.macro.length / 3,
        street_detail: streetBaked.lists.detail.length / 3,
        instanced_total: Math.round(instTris),
      },
      bytes: {
        buildings_vertex: bldVertexBytes,
        buildings_index: bldIndexBytes,
        street_vertex: streetBaked.vertexBytes,
        street_index: streetBaked.indexBytes,
        instanced: instBytes,
        shadow: S.sun.bytes,
        ao: aoBake.bytes,
        lightfield: lightFieldBake.bytes,
        total_cpu_to_gpu: totalGpuBytes,
      },
      instances: instCounts,
      bakes: S.bakes,
      aoDim: aoBake.dim,
      shadowSize: S.sun.S,
      lightFieldSize: lightFieldBake.size,
      lodFarBlocks: blockBatches.filter(b => b.lodFar).map(b => b.id),
    };
  }

  return {
    group,
    district,
    buildings,
    street,
    blockBatches,
    uniforms: U,
    setPreset,
    setCelMode, setCelAblation,
    setFlags,
    update,
    pickMember,
    dispose,
    info,
    state: S,
    renderProfile,
  };
}
