// Unified parametric modern Tokyo building grammar.
// Generates 5 distinct urban archetypes (office, curtain_wall, mansion, shopfront, department)
// strictly from real 3D vector members, lot dimensions, and deterministic seeds — zero per-building
// special cases and zero texture-faked windows/doors.
import { hash32, mulberry32 } from '../finish/rng.mjs';
import { TOKYO_PALETTES, TOKYO_SIGN_ACCENTS } from './palette.mjs';

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const pick = (arr, rnd) => arr[Math.floor(rnd() * arr.length)];
const range = (lo, hi, rnd) => lo + (hi - lo) * rnd();
const rint = (lo, hi, rnd) => lo + Math.floor(rnd() * (hi - lo + 1));

// Transform a point from building-local space (lx, ly, lz) to world space.
// Matches bake.mjs convention: local +lz = [sin(yaw), 0, cos(yaw)], local +lx = [cos(yaw), 0, -sin(yaw)].
export function localToWorld(origin, yaw, lx, ly, lz) {
  const co = Math.cos(yaw), si = Math.sin(yaw);
  return [origin[0] + co * lx + si * lz, ly, origin[1] - si * lx + co * lz];
}

// Compute building-local box part in building's coordinate frame.
function makeLocalBox(origin, yaw, id, role, color, x0, x1, y0, y1, z0, z1, lod = 'macro', meta = null) {
  if (x1 - x0 < 1e-4 || y1 - y0 < 1e-4 || z1 - z0 < 1e-4) return null;
  return {
    id,
    role,
    color,
    origin,
    yaw,
    poly: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]],
    z: [z0, z1],
    lod,
    emis: meta?.emis ?? 0,
    room: meta?.room ?? 0,
    seedVal: meta?.seedVal ?? null,
  };
}

// Compute an oriented face-local box on any of the 4 vertical faces of a building volume.
// face: 'front' (+Z), 'back' (-Z), 'right' (+X), 'left' (-X)
// u0..u1: horizontal span along face (centered at 0), y0..y1: world height, d0..d1: outward offset from face surface
function makeFaceBox(origin, buildingYaw, halfW, halfD, face, id, role, color, u0, u1, y0, y1, d0, d1, lod = 'macro', meta = null) {
  let x0, x1, z0, z1;
  if (face === 'front') {
    x0 = u0; x1 = u1; z0 = halfD + d0; z1 = halfD + d1;
  } else if (face === 'back') {
    x0 = -u1; x1 = -u0; z0 = -halfD - d1; z1 = -halfD - d0;
  } else if (face === 'right') {
    x0 = halfW + d0; x1 = halfW + d1; z0 = -u1; z1 = -u0;
  } else { // 'left'
    x0 = -halfW - d1; x1 = -halfW - d0; z0 = u0; z1 = u1;
  }
  return makeLocalBox(origin, buildingYaw, id, role, color, x0, x1, y0, y1, z0, z1, lod, meta);
}

// Determine which local side face ('right' = +lx, 'left' = -lx) faces the secondary street on a corner lot.
function cornerSideFace(frontYaw, cornerYaw) {
  if (cornerYaw === null || cornerYaw === undefined) return null;
  const s = Math.sin(cornerYaw - frontYaw);
  if (s > 0.5) return 'right';
  if (s < -0.5) return 'left';
  return null;
}

// Derive unified parametric architectural DNA for any lot + archetype + seed.
export function deriveBuildingSpec(lot, seed) {
  const rnd = mulberry32(hash32(`spec:${seed}:${lot.id}:${lot.archetype}`));
  const arch = lot.archetype;
  const pal = pick(TOKYO_PALETTES[arch], rnd);
  const w = lot.frontageW;
  const d = lot.lotDepth;
  const isCorner = lot.cornerYaw !== null;

  let floors, groundH, floorH, bayW, pierFrac, spandrelFrac, recessD, hasBalcony, balconyD;
  let mullionDivs, finDepth, verticalBlades, fasciaSign, cornerMedia, roofBillboard, setbackFloors;
  let wallRole, lobbyRole, baseLitProb, warmBias;

  if (arch === 'office') {
    floors = lot.zone === 'corner' || lot.zone === 'avenue' ? rint(8, 13, rnd) : rint(6, 10, rnd);
    groundH = range(4.3, 5.0, rnd);
    floorH = range(3.45, 3.75, rnd);
    bayW = range(3.0, 3.8, rnd);
    pierFrac = range(0.20, 0.28, rnd);
    spandrelFrac = range(0.30, 0.38, rnd);
    recessD = range(0.24, 0.36, rnd);
    hasBalcony = false; balconyD = 0;
    mullionDivs = rint(2, 3, rnd);
    finDepth = range(0.10, 0.18, rnd);
    verticalBlades = rnd() < 0.35 ? rint(1, 2, rnd) : 0;
    fasciaSign = true;
    cornerMedia = false;
    roofBillboard = isCorner && rnd() < 0.45;
    setbackFloors = floors >= 9 ? rint(1, 2, rnd) : 0;
    wallRole = rnd() < 0.5 ? 'precast' : 'cladding';
    lobbyRole = 'stone';
    baseLitProb = 0.56;
    warmBias = 0.32;
  } else if (arch === 'curtain_wall') {
    floors = lot.zone === 'corner' || lot.zone === 'avenue' ? rint(10, 16, rnd) : rint(8, 12, rnd);
    groundH = range(4.8, 5.6, rnd);
    floorH = range(3.6, 3.9, rnd);
    bayW = range(2.8, 3.6, rnd);
    pierFrac = range(0.08, 0.13, rnd);
    spandrelFrac = range(0.22, 0.28, rnd);
    recessD = range(0.16, 0.24, rnd);
    hasBalcony = false; balconyD = 0;
    mullionDivs = rint(2, 3, rnd);
    finDepth = range(0.18, 0.32, rnd);
    verticalBlades = 0;
    fasciaSign = false;
    cornerMedia = isCorner && rnd() < 0.40;
    roofBillboard = false;
    setbackFloors = floors >= 11 ? rint(1, 3, rnd) : 0;
    wallRole = 'metal';
    lobbyRole = 'metal';
    baseLitProb = 0.52;
    warmBias = 0.26;
  } else if (arch === 'mansion') {
    floors = rint(6, 10, rnd);
    groundH = range(3.5, 4.1, rnd);
    floorH = range(2.95, 3.20, rnd);
    bayW = range(3.1, 3.9, rnd);
    pierFrac = range(0.18, 0.24, rnd);
    spandrelFrac = range(0.26, 0.32, rnd);
    recessD = range(0.28, 0.42, rnd);
    hasBalcony = true; balconyD = range(0.95, 1.35, rnd);
    mullionDivs = 2;
    finDepth = 0.08;
    verticalBlades = 0;
    fasciaSign = false;
    cornerMedia = false;
    roofBillboard = false;
    setbackFloors = floors >= 8 && rnd() < 0.55 ? 1 : 0;
    wallRole = 'tile';
    lobbyRole = 'stone';
    baseLitProb = 0.38;
    warmBias = 0.86;
  } else if (arch === 'shopfront') {
    floors = rint(3, 5, rnd);
    groundH = range(3.9, 4.5, rnd);
    floorH = range(3.05, 3.35, rnd);
    bayW = range(2.5, 3.3, rnd);
    pierFrac = range(0.16, 0.24, rnd);
    spandrelFrac = range(0.28, 0.36, rnd);
    recessD = range(0.22, 0.34, rnd);
    hasBalcony = rnd() < 0.35; balconyD = hasBalcony ? 0.65 : 0;
    mullionDivs = 2;
    finDepth = 0.08;
    verticalBlades = rint(2, Math.min(4, floors), rnd);
    fasciaSign = true;
    cornerMedia = false;
    roofBillboard = rnd() < 0.55;
    setbackFloors = 0;
    wallRole = rnd() < 0.5 ? 'tile' : 'concrete';
    lobbyRole = 'concrete';
    baseLitProb = 0.62;
    warmBias = 0.72;
  } else { // 'department'
    floors = rint(5, 8, rnd);
    groundH = range(4.8, 5.5, rnd);
    floorH = range(3.7, 4.1, rnd);
    bayW = range(3.4, 4.3, rnd);
    pierFrac = range(0.20, 0.26, rnd);
    spandrelFrac = range(0.32, 0.40, rnd);
    recessD = range(0.30, 0.44, rnd);
    hasBalcony = false; balconyD = 0;
    mullionDivs = 3;
    finDepth = range(0.16, 0.26, rnd);
    verticalBlades = rint(1, 3, rnd);
    fasciaSign = true;
    cornerMedia = true;
    roofBillboard = true;
    setbackFloors = floors >= 6 ? 1 : 0;
    wallRole = 'cladding';
    lobbyRole = 'stone';
    baseLitProb = 0.74;
    warmBias = 0.62;
  }

  const parapetH = range(0.95, 1.45, rnd);
  const totalH = groundH + (floors - 1) * floorH;
  const signColors = [
    pal.sign,
    pick(TOKYO_SIGN_ACCENTS, rnd),
    pick(TOKYO_SIGN_ACCENTS, rnd),
  ];

  return {
    archetype: arch,
    floors,
    groundH,
    floorH,
    totalH,
    parapetH,
    w,
    d,
    bayW,
    pierFrac,
    spandrelFrac,
    recessD,
    hasBalcony,
    balconyD,
    mullionDivs,
    finDepth,
    verticalBlades,
    fasciaSign,
    cornerMedia,
    roofBillboard,
    setbackFloors,
    setbackInset: setbackFloors > 0 ? range(1.3, 2.2, rnd) : 0,
    wallRole,
    lobbyRole,
    pal,
    signColors,
    baseLitProb,
    warmBias,
    hasCrownGlow: arch === 'curtain_wall' || (arch === 'department' && rnd() < 0.7),
    hasBeacon: totalH >= 32.0,
    hasWaterTank: arch === 'mansion' || arch === 'shopfront' || rnd() < 0.35,
    coolingCount: arch === 'office' || arch === 'curtain_wall' || arch === 'department' ? rint(1, 2, rnd) : 0,
    awningColor: pal.awning ?? pick([0x8c2e28, 0x244c63, 0x32523d, 0x5c4232], rnd),
  };
}

const _ALLOWED_SPEC_OVERRIDE_KEYS = new Set(['floors', 'groundH', 'floorH', 'totalH', 'setbackFloors', 'hasBeacon']);

function checkOptions(value, keys, label) {
  if (!value || typeof value !== 'object' || Object.getPrototypeOf(value) !== Object.prototype) {
    throw new TypeError(`generateBuilding: ${label} must be a plain object`);
  }
  for (const key of Reflect.ownKeys(value)) {
    if (!keys.has(key)) throw new TypeError(`generateBuilding: unsupported option ${String(key)} in ${label}`);
    const d = Object.getOwnPropertyDescriptor(value, key);
    if (!d.enumerable || !Object.hasOwn(d, 'value') || d.value === undefined) {
      throw new TypeError(`generateBuilding: invalid ${label} field ${key}`);
    }
  }
}

function applyOptions(baseSpec, options) {
  checkOptions(options, new Set(['specOverride', 'onPartTag']), 'options');
  const hook = Object.hasOwn(options, 'onPartTag') ? options.onPartTag : null;
  if (Object.hasOwn(options, 'onPartTag') && typeof hook !== 'function') {
    throw new TypeError('generateBuilding: onPartTag must be a function');
  }
  if (!Object.hasOwn(options, 'specOverride') || options.specOverride === null) return hook;
  const ov = options.specOverride;
  checkOptions(ov, _ALLOWED_SPEC_OVERRIDE_KEYS, 'specOverride');
  if (!['floors', 'groundH', 'floorH'].some(k => Object.hasOwn(ov, k))) {
    throw new RangeError('generateBuilding: missing height edit');
  }
  const floors = ov.floors !== undefined ? ov.floors : baseSpec.floors;
  const groundH = ov.groundH !== undefined ? ov.groundH : baseSpec.groundH;
  const floorH = ov.floorH !== undefined ? ov.floorH : baseSpec.floorH;
  if (typeof floors !== 'number' || !Number.isSafeInteger(floors) || floors < 1 || floors > 60) {
    throw new RangeError(`generateBuilding: floors must be a safe integer in [1, 60], got ${String(floors)}`);
  }
  if (typeof groundH !== 'number' || !Number.isFinite(groundH) || groundH < 2.8 || groundH > 10.0) {
    throw new RangeError(`generateBuilding: groundH must be a finite number in [2.8, 10], got ${String(groundH)}`);
  }
  if (typeof floorH !== 'number' || !Number.isFinite(floorH) || floorH < 2.4 || floorH > 8.0) {
    throw new RangeError(`generateBuilding: floorH must be a finite number in [2.4, 8], got ${String(floorH)}`);
  }
  const computedTotalH = groundH + (floors - 1) * floorH;
  if (ov.totalH !== undefined) {
    if (typeof ov.totalH !== 'number' || !Number.isFinite(ov.totalH) || Math.abs(ov.totalH - computedTotalH) > 1e-4) {
      throw new RangeError(`generateBuilding: totalH (${String(ov.totalH)}) disagrees with derived massing totalH (${computedTotalH.toFixed(6)})`);
    }
  }
  const setbackFloors = Math.min(baseSpec.setbackFloors, Math.max(0, floors - 2));
  if (ov.setbackFloors !== undefined && ov.setbackFloors !== setbackFloors) {
    throw new RangeError('generateBuilding: setbackFloors disagrees with derived value');
  }
  const expectedBeacon = computedTotalH >= 32.0;
  const hasBeacon = ov.hasBeacon !== undefined ? ov.hasBeacon : expectedBeacon;
  if (typeof hasBeacon !== 'boolean' || hasBeacon !== expectedBeacon) {
    throw new RangeError(`generateBuilding: hasBeacon (${String(hasBeacon)}) disagrees with totalH >= 32.0 (${expectedBeacon})`);
  }
  baseSpec.floors = floors;
  baseSpec.groundH = groundH;
  baseSpec.floorH = floorH;
  baseSpec.totalH = computedTotalH;
  baseSpec.setbackFloors = setbackFloors;
  baseSpec.hasBeacon = hasBeacon;
  return hook;
}

// Generate all real 3D vector parts, shared instance anchors, massing occluders, and semantic light emitters for ONE building.
export function generateBuilding(lot, seed, options = null) {
  // Preserve the legacy two-argument path, including omitted seed.
  if (options !== null && (!Number.isSafeInteger(seed) ||
      ![lot.cx, lot.cz, lot.frontYaw, lot.baseY, lot.frontageW, lot.lotDepth].every(Number.isFinite) ||
      (lot.cornerYaw != null && !Number.isFinite(lot.cornerYaw)) ||
      !(lot.frontageW > 0 && lot.lotDepth > 0))) {
    throw new TypeError('generateBuilding: invalid lot or seed');
  }
  const spec = deriveBuildingSpec(lot, seed);
  const rnd = mulberry32(hash32(`bld:${seed}:${lot.id}:${spec.archetype}`));
  const origin = [lot.cx, lot.cz];
  const yaw = lot.frontYaw;
  const baseY = lot.baseY;
  const parts = [];
  const instances = { acUnits: [], hvacUnits: [], beacons: [] };
  const emitters = [];
  const occluders = [];
  const onPartTag = options === null ? null : applyOptions(spec, options);
  let currentTag;
  const push = (p) => {
    if (!p) return;
    parts.push(p);
    if (onPartTag) onPartTag({ owner: lot.id, memberId: p.id, role: p.role, lod: p.lod, ...currentTag });
  };

  const sideCorner = cornerSideFace(yaw, lot.cornerYaw);
  const halfW = spec.w * 0.5;
  const halfD = spec.d * 0.5;

  // Floor height helper
  const floorY0 = (f) => (f === 0 ? baseY : baseY + spec.groundH + (f - 1) * spec.floorH);
  const floorHOf = (f) => (f === 0 ? spec.groundH : spec.floorH);
  const hasSetback = spec.setbackFloors > 0 && (halfW - spec.setbackInset > 2.4) && (halfD - spec.setbackInset > 2.4);
  const mainFloors = hasSetback ? spec.floors - spec.setbackFloors : spec.floors;
  const mainTopY = floorY0(mainFloors);
  const roofY = floorY0(spec.floors);

  // Building-wide solid interior core recessed behind the window planes so openings have real depth
  // and zero see-through gaps from any angle.
  const coreInset = Math.max(spec.recessD + 0.14, 0.42);
  if (onPartTag) currentTag = { tier: 'main', floorScope: 'multi', floorIndex: null, facadeScope: 'NOT_APPLICABLE', facadeName: null };
  push(makeLocalBox(
    origin, yaw,
    `${lot.id}/core/main`, spec.wallRole, spec.pal.wall,
    -(halfW - coreInset), (halfW - coreInset),
    baseY, mainTopY,
    -(halfD - coreInset), (halfD - coreInset),
    'macro'
  ));
  if (hasSetback) {
    const sw = halfW - spec.setbackInset;
    const sd = halfD - spec.setbackInset;
    if (onPartTag) currentTag = { tier: 'setback', floorScope: 'multi', floorIndex: null, facadeScope: 'NOT_APPLICABLE', facadeName: null };
    push(makeLocalBox(
      origin, yaw,
      `${lot.id}/core/setback`, spec.wallRole, spec.pal.wall,
      -(sw - coreInset), (sw - coreInset),
      mainTopY, roofY,
      -(sd - coreInset), (sd - coreInset),
      'macro'
    ));
  }

  // Massing occluder boxes (for ultra-fast district shadow & 3D urban-canyon AO)
  const addOccluder = (lx0, lx1, y0, y1, lz0, lz1) => {
    const corners = [
      localToWorld(origin, yaw, lx0, y0, lz0),
      localToWorld(origin, yaw, lx1, y0, lz0),
      localToWorld(origin, yaw, lx1, y0, lz1),
      localToWorld(origin, yaw, lx0, y0, lz1),
    ];
    let minX = 1e9, maxX = -1e9, minZ = 1e9, maxZ = -1e9;
    for (const c of corners) {
      minX = Math.min(minX, c[0]); maxX = Math.max(maxX, c[0]);
      minZ = Math.min(minZ, c[2]); maxZ = Math.max(maxZ, c[2]);
    }
    occluders.push({ id: lot.id, min: [minX, y0, minZ], max: [maxX, y1, maxZ] });
  };
  addOccluder(-halfW, halfW, baseY, mainTopY + spec.parapetH * 0.5, -halfD, halfD);
  if (hasSetback) {
    const sw = halfW - spec.setbackInset;
    const sd = halfD - spec.setbackInset;
    addOccluder(-sw, sw, mainTopY, roofY + spec.parapetH, -sd, sd);
  }

  // Precompute per-floor office/apartment occupancy bias (makes realistic lit floor clusters!)
  const floorActivity = [];
  for (let f = 0; f < spec.floors; f++) {
    const isActiveFloor = rnd() < (spec.archetype === 'office' || spec.archetype === 'curtain_wall' ? 0.65 : 0.78);
    floorActivity.push(isActiveFloor ? range(0.75, 1.35, rnd) : range(0.08, 0.35, rnd));
  }

  // Helper to emit a semantic light emitter in world space on a given face
  const emitFaceLight = (face, hw, hd, u, y, outOffset, colorHex, intensity, radius, kind = 0) => {
    let lx, lz, nLx = 0, nLz = 0;
    if (face === 'front') { lx = u; lz = hd + outOffset; nLz = 1; }
    else if (face === 'back') { lx = -u; lz = -hd - outOffset; nLz = -1; }
    else if (face === 'right') { lx = hw + outOffset; lz = -u; nLx = 1; }
    else { lx = -hw - outOffset; lz = u; nLx = -1; }
    const pos = localToWorld(origin, yaw, lx, y, lz);
    const p2 = localToWorld(origin, yaw, lx + nLx, y, lz + nLz);
    const out = [p2[0] - pos[0], 0, p2[2] - pos[2]];
    emitters.push({ id: `${lot.id}/emit/${face}/${emitters.length}`, pos, out, color: colorHex, intensity, radius, kind });
  };

  // Helper to add an instanced AC unit on a face
  const addAC = (face, hw, hd, u, y, outOffset) => {
    let lx, lz, instYaw = yaw;
    if (face === 'front') { lx = u; lz = hd + outOffset; instYaw = yaw; }
    else if (face === 'back') { lx = -u; lz = -hd - outOffset; instYaw = yaw + Math.PI; }
    else if (face === 'right') { lx = hw + outOffset; lz = -u; instYaw = yaw + Math.PI * 0.5; }
    else { lx = -hw - outOffset; lz = u; instYaw = yaw - Math.PI * 0.5; }
    const pos = localToWorld(origin, yaw, lx, y, lz);
    instances.acUnits.push({ pos, yaw: instYaw, scale: [1, 1, 1], seed: rnd() });
  };

  // Build one vertical facade for a given tier (either main tier or setback tier)
  const buildFacade = (face, hw, hd, fStart, fEnd, tierName) => {
    const isPrimary = face === 'front' || face === sideCorner;
    const isRear = face === 'back';
    const span = (face === 'front' || face === 'back') ? hw * 2 : hd * 2;
    const cornerPierW = Math.max(0.42, Math.min(0.85, span * 0.055));
    const innerSpan = Math.max(1.2, span - cornerPierW * 2);
    const bayTarget = isPrimary ? spec.bayW : spec.bayW * 1.25;
    const nBays = Math.max(isPrimary ? 2 : 1, Math.round(innerSpan / bayTarget));
    const bayStep = innerSpan / nBays;
    const pierW = clamp(bayStep * spec.pierFrac, 0.24, 0.95);
    const tierY0 = floorY0(fStart);
    const tierY1 = floorY0(fEnd);

    // Solid corner pilasters spanning the full tier height (clean sealed building corners)
    const cpRole = spec.archetype === 'curtain_wall' ? 'metal' : spec.wallRole;
    const cpCol = spec.archetype === 'curtain_wall' ? spec.pal.metal : spec.pal.wall;
    if (onPartTag) currentTag = { tier: tierName, floorScope: 'multi', floorIndex: null, facadeScope: 'single', facadeName: face };
    push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/${face}/cornerL`, cpRole, cpCol,
      -span * 0.5, -span * 0.5 + cornerPierW, tierY0, tierY1, -coreInset, 0, 'macro'));
    push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/${face}/cornerR`, cpRole, cpCol,
      span * 0.5 - cornerPierW, span * 0.5, tierY0, tierY1, -coreInset, 0, 'macro'));

    for (let f = fStart; f < fEnd; f++) {
      if (onPartTag) currentTag = { tier: tierName, floorScope: 'single', floorIndex: f, facadeScope: 'single', facadeName: face };
      const y0 = floorY0(f);
      const fh = floorHOf(f);
      const y1 = y0 + fh;

      if (f === 0 && tierName === 'main') {
        // ---- GROUND FLOOR: real recessed storefront / lobby / residential vestibule ----
        const gfRecess = isPrimary ? Math.min(coreInset - 0.06, Math.max(0.32, spec.recessD * 1.25)) : 0.24;
        const lintelH = clamp(fh * 0.20, 0.65, 1.05);
        const plinthH = spec.archetype === 'shopfront' || spec.archetype === 'department' ? 0.24 : 0.45;

        // Ground-floor lintel / header beam
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/lintel`, spec.lobbyRole, spec.pal.lobby,
          -innerSpan * 0.5, innerSpan * 0.5, y1 - lintelH, y1, -coreInset, 0.02, 'macro'));

        // Base plinth
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/plinth`, 'stone', spec.pal.lobby,
          -innerSpan * 0.5, innerSpan * 0.5, y0, y0 + plinthH, -gfRecess - 0.04, 0.0, 'macro'));

        // Entrance bay selection (center bay on front, or near-corner bay)
        const doorBay = isPrimary ? Math.floor(nBays * 0.5) : -1;

        for (let b = 0; b < nBays; b++) {
          const uL = -innerSpan * 0.5 + b * bayStep;
          const uR = uL + bayStep;
          const uC = (uL + uR) * 0.5;
          const colW = Math.max(0.28, pierW * 0.92);

          // Structural ground-floor column between bays
          if (b > 0) {
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/col${b}`, spec.lobbyRole, spec.pal.lobby,
              uL - colW * 0.5, uL + colW * 0.5, y0, y1 - lintelH, -coreInset, 0.02, 'macro'));
          }

          const gL = uL + (b === 0 ? 0.04 : colW * 0.5);
          const gR = uR - (b === nBays - 1 ? 0.04 : colW * 0.5);
          if (gR - gL < 0.5) continue;

          if (isPrimary) {
            const isDoor = b === doorBay;
            const winRecess = isDoor ? Math.min(coreInset - 0.02, gfRecess + 0.14) : gfRecess;
            const gfY0 = isDoor ? y0 : y0 + plinthH;
            const gfY1 = y1 - lintelH;
            const litVal = spec.archetype === 'mansion' ? (isDoor ? 0.85 : 0.42) : range(0.75, 1.0, rnd);
            const warmFlag = (spec.archetype === 'curtain_wall' && !isDoor) ? 0.35 : 0.85;
            const roomCode = litVal * 0.5 + warmFlag * 0.5; // packed into aSem.z/w via meta

            // Real recessed storefront / lobby glazing
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/glass${b}`, 'storefront', spec.pal.glass,
              gL, gR, gfY0, gfY1, -winRecess - 0.06, -winRecess, 'macro',
              { emis: litVal, room: warmFlag, seedVal: hash32(`${lot.id}:gf:${face}:${b}`) / 4294967296 }));

            // Top & side metal storefront frames (real 3D detail)
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/frameT${b}`, 'frame', spec.pal.metal,
              gL, gR, gfY1 - 0.09, gfY1, -winRecess - 0.02, -winRecess + 0.07, 'detail'));
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/frameL${b}`, 'frame', spec.pal.metal,
              gL, gL + 0.08, gfY0, gfY1, -winRecess - 0.02, -winRecess + 0.07, 'detail'));
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/frameR${b}`, 'frame', spec.pal.metal,
              gR - 0.08, gR, gfY0, gfY1, -winRecess - 0.02, -winRecess + 0.07, 'detail'));

            if (isDoor) {
              // Real recessed double entrance door transom + center meeting stile + wood/metal lobby surround
              const doorH = Math.min(2.55, gfY1 - gfY0 - 0.35);
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/doorTransom`, 'frame', spec.pal.metal,
                gL, gR, gfY0 + doorH, gfY0 + doorH + 0.08, -winRecess - 0.01, -winRecess + 0.08, 'detail'));
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/doorStile`, 'frame', spec.pal.metal,
                uC - 0.04, uC + 0.04, gfY0, gfY0 + doorH, -winRecess - 0.01, -winRecess + 0.09, 'detail'));

              // Modern Japanese entrance canopy projecting cleanly over entrance
              const canopyD = spec.archetype === 'department' || spec.archetype === 'curtain_wall' ? 1.45 : 1.05;
              const canopyY = y1 - lintelH + 0.05;
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/canopy`, 'metal', spec.pal.metal,
                Math.max(-innerSpan * 0.5, gL - 0.35), Math.min(innerSpan * 0.5, gR + 0.35),
                canopyY, canopyY + 0.16, -0.05, canopyD, 'macro'));

              // Warm cedar wood soffit underside for mansion / department / boutique entries
              if (spec.archetype === 'mansion' || spec.archetype === 'department') {
                push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/canopyWood`, 'wood', 0x9b6b43,
                  Math.max(-innerSpan * 0.5, gL - 0.28), Math.min(innerSpan * 0.5, gR + 0.28),
                  canopyY - 0.04, canopyY, 0.02, canopyD - 0.08, 'detail'));
              }

              // Downward canopy soffit lamp strip
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/canopyLamp`, 'lamp', 0xffe0ad,
                gL + 0.15, gR - 0.15, canopyY - 0.03, canopyY + 0.01, 0.25, Math.min(0.65, canopyD - 0.25), 'detail',
                { emis: 1.0 }));
              emitFaceLight(face, hw, hd, uC, canopyY - 0.15, 0.65, 0xffd79e, 1.35, 11.5, 1);
            } else {
              // Storefront vertical mullion
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/mul${b}`, 'mullion', spec.pal.metal,
                uC - 0.035, uC + 0.035, gfY0, gfY1, -winRecess - 0.01, -winRecess + 0.06, 'detail'));

              // Shopfront awning over non-door commercial bays
              if (spec.archetype === 'shopfront') {
                const awnY = y1 - lintelH - 0.06;
                push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/awning${b}`, 'awning', spec.awningColor,
                  gL - 0.05, gR + 0.05, awnY - 0.22, awnY + 0.08, -0.05, 0.92, 'detail'));
              }
              if (b % 2 === 0 && (spec.archetype === 'shopfront' || spec.archetype === 'department')) {
                emitFaceLight(face, hw, hd, uC, y0 + fh * 0.52, 0.55, 0xffd29a, 1.05, 10.5, 0);
              }
            }
          } else {
            // Side / rear service ground floor: solid wall with small service door or vent louver
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/wall${b}`, spec.wallRole, spec.pal.wall,
              gL, gR, y0 + plinthH, y1 - lintelH, -coreInset, 0, 'macro'));
          }
        }

        // Illuminated horizontal fascia signboard above ground floor on commercial/office facades
        if (isPrimary && spec.fasciaSign) {
          const signH = spec.archetype === 'department' ? 0.72 : 0.52;
          const signW = Math.min(innerSpan * 0.86, Math.max(2.6, innerSpan - 0.8));
          const signCol = spec.signColors[0];
          const sY0 = y1 - lintelH + 0.14;
          const sY1 = Math.min(y1 + 0.18, sY0 + signH);
          // Real 3D dark metal signboard housing + recessed emissive sign face
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/signBox`, 'frame', 0x262b32,
            -signW * 0.5, signW * 0.5, sY0 - 0.04, sY1 + 0.04, -0.02, 0.18, 'macro'));
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/gf/${face}/signFace`, 'sign', signCol,
            -signW * 0.5 + 0.06, signW * 0.5 - 0.06, sY0, sY1, 0.16, 0.22, 'macro', { emis: 1.0 }));
          emitFaceLight(face, hw, hd, 0, (sY0 + sY1) * 0.5, 0.45, signCol, 0.95, 11.0, 2);
        }
        continue;
      }

      // ---- UPPER FLOORS (f >= 1) ----
      const spandrelH = clamp(fh * spec.spandrelFrac, 0.65, 1.45);
      const sillH = spandrelH * 0.48;
      const headH = spandrelH - sillH;
      const winY0 = y0 + sillH;
      const winY1 = y1 - headH;

      const spRole = spec.archetype === 'curtain_wall' ? 'spandrel' : spec.wallRole;
      const spCol = spec.archetype === 'curtain_wall' ? spec.pal.spandrel : spec.pal.wall;

      // Continuous horizontal spandrel bands (bottom sill band + top lintel band)
      push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/spB`, spRole, spCol,
        -innerSpan * 0.5, innerSpan * 0.5, y0, winY0, -coreInset, 0, 'macro'));
      push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/spT`, spRole, spCol,
        -innerSpan * 0.5, innerSpan * 0.5, winY1, y1, -coreInset, 0, 'macro'));

      // Horizontal projecting slab eyebrow / transom band on curtain_wall & department
      if (isPrimary && (spec.archetype === 'curtain_wall' || spec.archetype === 'department')) {
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/band`, 'metal', spec.pal.metal,
          -span * 0.5, span * 0.5, y0 - 0.06, y0 + 0.14, -0.02, spec.finDepth * 0.72, 'detail'));
      }

      // Per-bay real recessed openings, piers, mullions, and balconies
      const floorAct = floorActivity[f] ?? 0.6;
      for (let b = 0; b < nBays; b++) {
        const uL = -innerSpan * 0.5 + b * bayStep;
        const uR = uL + bayStep;
        const uC = (uL + uR) * 0.5;

        // Vertical pier between bays
        if (b > 0) {
          const pRole = spec.archetype === 'curtain_wall' ? 'metal' : spec.wallRole;
          const pCol = spec.archetype === 'curtain_wall' ? spec.pal.metal : spec.pal.wall;
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/pier${b}`, pRole, pCol,
            uL - pierW * 0.5, uL + pierW * 0.5, winY0, winY1, -coreInset, 0, 'macro'));
        }

        const wL = uL + (b === 0 ? 0.04 : pierW * 0.5);
        const wR = uR - (b === nBays - 1 ? 0.04 : pierW * 0.5);
        if (wR - wL < 0.45) continue;

        // Rear non-street faces have fewer, smaller service windows (authentic urban infill!)
        if (isRear && ((b + f) % 2 === 1)) {
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/solid${b}`, spec.wallRole, spec.pal.wall,
            wL, wR, winY0, winY1, -coreInset, 0, 'macro'));
          continue;
        }

        // Deterministic per-window room occupancy & warm/cool temperature
        const cellHash = hash32(`${seed}:${lot.id}:${face}:${f}:${b}`) / 4294967296;
        const cellHash2 = hash32(`${seed}:${lot.id}:${face}:${f}:${b}:t`) / 4294967296;
        const litProb = clamp(spec.baseLitProb * floorAct * (isPrimary ? 1.0 : 0.55), 0.05, 0.92);
        const isLit = cellHash < litProb;
        const litIntensity = isLit ? (0.45 + 0.55 * cellHash2) : 0.0;
        const warmFactor = clamp(spec.warmBias + (cellHash2 - 0.5) * 0.35, 0.05, 0.98);

        const rec = isPrimary ? spec.recessD : Math.min(0.20, spec.recessD);

        // Real recessed window glazing pane
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/win${b}`, 'glass', spec.pal.glass,
          wL, wR, winY0, winY1, -rec - 0.05, -rec, 'macro',
          { emis: litIntensity, room: warmFactor, seedVal: cellHash }));

        // Real 3D window frame & mullions (detail tier — cleanly drops on distant blocks!)
        if (isPrimary) {
          // Sill & head frame members
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/sill${b}`, 'frame', spec.pal.metal,
            wL - 0.02, wR + 0.02, winY0 - 0.02, winY0 + 0.06, -rec, 0.05, 'detail'));
          push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/head${b}`, 'frame', spec.pal.metal,
            wL, wR, winY1 - 0.06, winY1 + 0.01, -rec, 0.02, 'detail'));

          // Vertical mullions dividing the bay
          for (let m = 1; m < spec.mullionDivs; m++) {
            const um = wL + (wR - wL) * (m / spec.mullionDivs);
            const mOut = spec.archetype === 'curtain_wall' ? spec.finDepth : -rec + 0.08;
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/vmul${b}_${m}`, 'mullion', spec.pal.metal,
              um - 0.035, um + 0.035, winY0, winY1, -rec, mOut, 'detail'));
          }

          // Projecting anodized vertical architectural fin on curtain_wall & office
          if ((spec.archetype === 'curtain_wall' || spec.archetype === 'office') && b > 0) {
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/fin${b}`, 'metal', spec.pal.metal,
              uL - 0.05, uL + 0.05, y0, y1, -0.02, spec.finDepth, 'detail'));
          }

          // Real 3D cantilevered balcony for residential mansion & select mixed shopfronts
          if (spec.hasBalcony && (!isRear) && (spec.archetype === 'mansion' || (f >= 2 && b % 2 === 0))) {
            const bD = spec.balconyD;
            const bL = wL - 0.06;
            const bR = wR + 0.06;
            const railH = 1.02;
            // Balcony floor slab
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/balSlab${b}`, 'concrete', spec.pal.spandrel,
              bL, bR, y0 - 0.04, y0 + 0.14, -0.04, bD, 'macro'));
            // Balcony front lower solid/frosted guard + top metal handrail
            const guardRole = spec.archetype === 'mansion' ? 'spandrel' : 'railing';
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/balGuard${b}`, guardRole, spec.pal.spandrel,
              bL + 0.05, bR - 0.05, y0 + 0.14, y0 + railH - 0.14, bD - 0.08, bD, 'detail'));
            push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/balRail${b}`, 'railing', spec.pal.metal,
              bL, bR, y0 + railH - 0.06, y0 + railH + 0.02, bD - 0.07, bD + 0.02, 'detail'));
            // Side privacy partition between apartment balconies
            if (b > 0) {
              push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/${tierName}/f${f}/${face}/balDiv${b}`, 'concrete', spec.pal.wall,
                uL - 0.05, uL + 0.05, y0 + 0.14, y0 + Math.min(fh - 0.35, 2.05), 0.0, bD - 0.06, 'detail'));
            }
            // Instanced AC outdoor unit sitting on balcony floor (Tokyo signature detail!)
            if (hash32(`${seed}:${lot.id}:ac:${face}:${f}:${b}`) % 3 !== 0) {
              addAC(face, hw, hd, bR - 0.42, y0 + 0.14, bD * 0.48);
            }
          }
        }
      }
    }

    // ---- VERTICAL PROJECTING TOKYO BLADE SIGNS (袖看板) on shopfront / department / select office ----
    if (isPrimary && tierName === 'main' && spec.verticalBlades > 0 && mainFloors >= 3) {
      const bladeCount = Math.min(spec.verticalBlades, mainFloors - 1);
      const bladeSide = (face === 'front') ? (sideCorner === 'left' ? -1 : 1) : 1;
      const bladeU = bladeSide * (span * 0.5 - 0.32);
      for (let i = 0; i < bladeCount; i++) {
        const bf = 1 + i;
        if (bf >= mainFloors) break;
        const by0 = floorY0(bf) + 0.25;
        const by1 = by0 + Math.min(2.6, floorHOf(bf) * 0.85);
        const proj = range(0.75, 1.15, rnd);
        const sCol = spec.signColors[(i + 1) % spec.signColors.length];
        // Mounting steel brackets
        if (onPartTag) currentTag = { tier: tierName, floorScope: 'multi', floorIndex: null, facadeScope: 'single', facadeName: face };
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/blade/${face}/${i}/brT`, 'metal', 0x2a3038,
          bladeU - 0.05, bladeU + 0.05, by1 - 0.22, by1 - 0.14, 0.0, 0.26, 'detail'));
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/blade/${face}/${i}/brB`, 'metal', 0x2a3038,
          bladeU - 0.05, bladeU + 0.05, by0 + 0.14, by0 + 0.22, 0.0, 0.26, 'detail'));
        // Vertical blade sign housing & luminous faces
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/blade/${face}/${i}/box`, 'frame', 0x22272e,
          bladeU - 0.12, bladeU + 0.12, by0 - 0.04, by1 + 0.04, 0.22, 0.22 + proj, 'detail'));
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/blade/${face}/${i}/face`, 'sign', sCol,
          bladeU - 0.14, bladeU + 0.14, by0, by1, 0.26, 0.18 + proj, 'detail', { emis: 1.0 }));
        if (i === 0) emitFaceLight(face, hw, hd, bladeU, (by0 + by1) * 0.5, 0.75, sCol, 0.85, 12.0, 2);
      }
    }

    // ---- LARGE ILLUMINATED FACADE MEDIA BOARD on department / flagship corners ----
    if (isPrimary && tierName === 'main' && spec.cornerMedia && mainFloors >= 4) {
      const mW = Math.min(innerSpan * 0.58, 6.2);
      const mY0 = floorY0(1) + 0.45;
      const mY1 = floorY0(Math.min(mainFloors - 1, 3)) + 1.4;
      if (mY1 - mY0 >= 2.4 && mW >= 2.8) {
        const mCol = spec.signColors[face === 'front' ? 0 : 1];
        const mU = face === 'front' && sideCorner ? (sideCorner === 'right' ? innerSpan * 0.18 : -innerSpan * 0.18) : 0;
        if (onPartTag) currentTag = { tier: tierName, floorScope: 'multi', floorIndex: null, facadeScope: 'single', facadeName: face };
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/media/${face}/frame`, 'frame', 0x20262e,
          mU - mW * 0.5 - 0.14, mU + mW * 0.5 + 0.14, mY0 - 0.14, mY1 + 0.14, -0.02, 0.26, 'macro'));
        push(makeFaceBox(origin, yaw, hw, hd, face, `${lot.id}/media/${face}/panel`, 'sign', mCol,
          mU - mW * 0.5, mU + mW * 0.5, mY0, mY1, 0.22, 0.30, 'macro', { emis: 1.0 }));
        emitFaceLight(face, hw, hd, mU, (mY0 + mY1) * 0.5, 0.8, mCol, 1.45, 16.0, 2);
      }
    }
  };

  // Build all 4 faces of main tier
  for (const face of ['front', 'right', 'left', 'back']) {
    buildFacade(face, halfW, halfD, 0, mainFloors, 'main');
  }

  // Build setback tier if present + terrace parapet on main roof
  let topHW = halfW, topHD = halfD;
  if (hasSetback) {
    topHW = halfW - spec.setbackInset;
    topHD = halfD - spec.setbackInset;
    // Main roof terrace deck & perimeter parapet
    if (onPartTag) currentTag = { tier: 'terrace', floorScope: 'NOT_APPLICABLE', floorIndex: null, facadeScope: 'NOT_APPLICABLE', facadeName: null };
    push(makeLocalBox(origin, yaw, `${lot.id}/terrace/deck`, 'roof', spec.pal.roof,
      -halfW + 0.15, halfW - 0.15, mainTopY - 0.12, mainTopY + 0.04, -halfD + 0.15, halfD - 0.15, 'macro'));
    const pt = 0.26, ph = 0.85;
    push(makeLocalBox(origin, yaw, `${lot.id}/terrace/pF`, 'parapet', spec.pal.wall, -halfW, halfW, mainTopY, mainTopY + ph, halfD - pt, halfD, 'macro'));
    push(makeLocalBox(origin, yaw, `${lot.id}/terrace/pB`, 'parapet', spec.pal.wall, -halfW, halfW, mainTopY, mainTopY + ph, -halfD, -halfD + pt, 'macro'));
    push(makeLocalBox(origin, yaw, `${lot.id}/terrace/pL`, 'parapet', spec.pal.wall, -halfW, -halfW + pt, mainTopY, mainTopY + ph, -halfD + pt, halfD - pt, 'macro'));
    push(makeLocalBox(origin, yaw, `${lot.id}/terrace/pR`, 'parapet', spec.pal.wall, halfW - pt, halfW, mainTopY, mainTopY + ph, -halfD + pt, halfD - pt, 'macro'));

    for (const face of ['front', 'right', 'left', 'back']) {
      buildFacade(face, topHW, topHD, mainFloors, spec.floors, 'setback');
    }
  }

  // ---- TOP ROOF DECK, PARAPET, ARCHITECTURAL CROWN & ROOFTOP EQUIPMENT ----
  if (onPartTag) currentTag = { tier: 'roof', floorScope: 'NOT_APPLICABLE', floorIndex: null, facadeScope: 'NOT_APPLICABLE', facadeName: null };
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/deck`, 'roof', spec.pal.roof,
    -topHW + 0.15, topHW - 0.15, roofY - 0.15, roofY + 0.05, -topHD + 0.15, topHD - 0.15, 'macro'));

  const pt = 0.28;
  const pH = spec.parapetH;
  const pRole = spec.archetype === 'curtain_wall' ? 'metal' : 'parapet';
  const pCol = spec.archetype === 'curtain_wall' ? spec.pal.metal : spec.pal.wall;
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/parF`, pRole, pCol, -topHW, topHW, roofY, roofY + pH, topHD - pt, topHD, 'macro'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/parB`, pRole, pCol, -topHW, topHW, roofY, roofY + pH, -topHD, -topHD + pt, 'macro'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/parL`, pRole, pCol, -topHW, -topHW + pt, roofY, roofY + pH, -topHD + pt, topHD - pt, 'macro'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/parR`, pRole, pCol, topHW - pt, topHW, roofY, roofY + pH, -topHD + pt, topHD - pt, 'macro'));

  // Metal coping cap around top parapet
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/capF`, 'metal', spec.pal.metal, -topHW - 0.04, topHW + 0.04, roofY + pH, roofY + pH + 0.09, topHD - pt - 0.04, topHD + 0.04, 'detail'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/capB`, 'metal', spec.pal.metal, -topHW - 0.04, topHW + 0.04, roofY + pH, roofY + pH + 0.09, -topHD - 0.04, -topHD + pt + 0.04, 'detail'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/capL`, 'metal', spec.pal.metal, -topHW - 0.04, -topHW + pt + 0.04, roofY + pH, roofY + pH + 0.09, -topHD + pt, topHD - pt, 'detail'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/capR`, 'metal', spec.pal.metal, topHW - pt - 0.04, topHW + 0.04, roofY + pH, roofY + pH + 0.09, -topHD + pt, topHD - pt, 'detail'));

  // Subtle linear crown accent glow on curtain_wall / department towers (iconic Tokyo skyline rim!)
  if (spec.hasCrownGlow) {
    const cCol = spec.signColors[0];
    const cy0 = roofY + pH - 0.24, cy1 = roofY + pH - 0.06;
    push(makeLocalBox(origin, yaw, `${lot.id}/roof/crownF`, 'sign', cCol, -topHW + 0.2, topHW - 0.2, cy0, cy1, topHD - 0.01, topHD + 0.06, 'macro', { emis: 0.72 }));
    if (sideCorner === 'right') {
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/crownR`, 'sign', cCol, topHW - 0.01, topHW + 0.06, cy0, cy1, -topHD + 0.2, topHD - 0.2, 'macro', { emis: 0.72 }));
    } else if (sideCorner === 'left') {
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/crownL`, 'sign', cCol, -topHW - 0.06, -topHW + 0.01, cy0, cy1, -topHD + 0.2, topHD - 0.2, 'macro', { emis: 0.72 }));
    }
  }

  // Elevator penthouse / stair bulkhead (real 3D rooftop architecture)
  const phW = clamp(topHW * range(0.45, 0.72, rnd), 2.0, 5.4);
  const phD = clamp(topHD * range(0.40, 0.65, rnd), 2.0, 4.6);
  const phH = spec.archetype === 'shopfront' ? range(2.0, 2.7, rnd) : range(2.8, 4.2, rnd);
  const phX = range(-topHW * 0.25, topHW * 0.25, rnd);
  const phZ = range(-topHD * 0.30, 0.0, rnd);
  const phX0 = clamp(phX - phW * 0.5, -topHW + 0.8, topHW - 0.8 - phW);
  const phZ0 = clamp(phZ - phD * 0.5, -topHD + 0.8, topHD - 0.8 - phD);
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/penthouse`, 'concrete', spec.pal.wall,
    phX0, phX0 + phW, roofY, roofY + phH, phZ0, phZ0 + phD, 'macro'));
  push(makeLocalBox(origin, yaw, `${lot.id}/roof/phCap`, 'metal', spec.pal.metal,
    phX0 - 0.06, phX0 + phW + 0.06, roofY + phH, roofY + phH + 0.14, phZ0 - 0.06, phZ0 + phD + 0.06, 'detail'));
  addOccluder(phX0, phX0 + phW, roofY, roofY + phH, phZ0, phZ0 + phD);

  // Rooftop mechanical screen / cooling towers for commercial & office towers
  if (spec.coolingCount > 0 && topHW > 3.6 && topHD > 3.4) {
    const ctX = phX0 > 0 ? -topHW + 1.6 : topHW - 3.6;
    const ctZ = -topHD + 1.4;
    for (let i = 0; i < spec.coolingCount; i++) {
      const cx0 = ctX;
      const cz0 = clamp(ctZ + i * 2.4, -topHD + 1.0, topHD - 3.2);
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/cooler${i}`, 'hvac', 0x7b838a,
        cx0, cx0 + 2.0, roofY, roofY + 1.85, cz0, cz0 + 1.75, 'detail'));
      // Fan shroud cylinder cap (octagonal/square hood)
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/coolerHood${i}`, 'metal', 0x3b4249,
        cx0 + 0.35, cx0 + 1.65, roofY + 1.85, roofY + 2.25, cz0 + 0.25, cz0 + 1.50, 'detail'));
    }
  }

  // Rooftop elevated water tank (classic Tokyo mansion / zakkyo-biru silhouette)
  if (spec.hasWaterTank && topHW > 2.6 && topHD > 2.6) {
    const tx = phX0 > 0 ? -topHW + 1.5 : topHW - 2.9;
    const tz = topHD - 2.9;
    // Support steel legs
    for (const [dx, dz] of [[0.15, 0.15], [1.25, 0.15], [0.15, 1.25], [1.25, 1.25]]) {
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/tankLeg_${dx}_${dz}`, 'metal', 0x454d54,
        tx + dx - 0.07, tx + dx + 0.07, roofY, roofY + 0.85, tz + dz - 0.07, tz + dz + 0.07, 'detail'));
    }
    push(makeLocalBox(origin, yaw, `${lot.id}/roof/waterTank`, 'precast', 0xb6bec4,
      tx, tx + 1.4, roofY + 0.85, roofY + 2.35, tz, tz + 1.4, 'detail'));
  }

  // Rooftop billboard truss + glowing sign (department / flagship shopfront)
  if (spec.roofBillboard && topHW > 3.2) {
    const bw = Math.min(topHW * 1.45, 8.2);
    const bh = spec.archetype === 'department' ? 3.2 : 2.2;
    const bz = topHD - 0.85;
    const bCol = spec.signColors[2];
    for (let s = 0; s < 3; s++) {
      const sx = -bw * 0.42 + s * (bw * 0.42);
      push(makeLocalBox(origin, yaw, `${lot.id}/roof/bbPost${s}`, 'metal', 0x323840,
        sx - 0.08, sx + 0.08, roofY, roofY + pH + bh, bz - 0.18, bz, 'detail'));
    }
    push(makeLocalBox(origin, yaw, `${lot.id}/roof/bbFrame`, 'frame', 0x22272e,
      -bw * 0.5, bw * 0.5, roofY + pH + 0.25, roofY + pH + bh, bz - 0.12, bz + 0.16, 'macro'));
    push(makeLocalBox(origin, yaw, `${lot.id}/roof/bbSign`, 'sign', bCol,
      -bw * 0.5 + 0.12, bw * 0.5 - 0.12, roofY + pH + 0.37, roofY + pH + bh - 0.12, bz + 0.14, bz + 0.24, 'macro', { emis: 1.0 }));
  }

  // Instanced rooftop HVAC units (2..4 compact units distributed cleanly inside roof bounds)
  const hvacN = rint(2, 4, rnd);
  for (let i = 0; i < hvacN; i++) {
    const hx = range(-topHW + 1.2, topHW - 1.2, rnd);
    const hz = range(-topHD + 1.2, topHD - 1.2, rnd);
    // Avoid colliding inside penthouse footprint
    if (hx > phX0 - 0.6 && hx < phX0 + phW + 0.6 && hz > phZ0 - 0.6 && hz < phZ0 + phD + 0.6) continue;
    const pos = localToWorld(origin, yaw, hx, roofY, hz);
    instances.hvacUnits.push({ pos, yaw: yaw + (i % 2) * Math.PI * 0.5, scale: [range(0.85, 1.35, rnd), range(0.8, 1.2, rnd), range(0.85, 1.3, rnd)], seed: rnd() });
  }

  // Tall tower mast + red aviation warning beacon (iconic Tokyo night skyline detail!)
  if (spec.hasBeacon) {
    const mx = phX0 + phW * 0.5;
    const mz = phZ0 + phD * 0.5;
    const mastH = range(3.5, 6.0, rnd);
    push(makeLocalBox(origin, yaw, `${lot.id}/roof/mast`, 'metal', 0x626b73,
      mx - 0.06, mx + 0.06, roofY + phH, roofY + phH + mastH, mz - 0.06, mz + 0.06, 'detail'));
    const bPos = localToWorld(origin, yaw, mx, roofY + phH + mastH + 0.16, mz);
    instances.beacons.push({ pos: bPos, yaw: 0, scale: [1, 1, 1], seed: rnd() });
  }

  return {
    id: lot.id,
    block: lot.block,
    archetype: spec.archetype,
    spec,
    parts,
    instances,
    emitters,
    occluders,
    paletteColors: [spec.pal.wall, spec.pal.spandrel, spec.pal.lobby, spec.pal.metal],
  };
}
