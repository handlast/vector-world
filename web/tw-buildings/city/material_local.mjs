// Shared pure local-anchor UV basis, deterministic sub-part identity hashing,
// and 5-material surface-finish code packing for Vector World creative materials.
// Zero DOM / WebGL dependencies; legacy city parts without part.meta are untouched.

export const CREATIVE_ROLES = Object.freeze(['wood', 'tile', 'concrete', 'metal', 'glass', 'stone']);
export const CREATIVE_ROLE_SET = new Set(CREATIVE_ROLES);

export const SURFACE_FINISH_CATALOG = Object.freeze({
  wood: Object.freeze({
    natural_grain: Object.freeze({ idx: 0, label: '自然顺纹' }),
    planed_varnish: Object.freeze({ idx: 1, label: '刨光清漆' }),
    planed: Object.freeze({ idx: 2, label: '刨光原木' }),
  }),
  tile: Object.freeze({
    kiln_clay: Object.freeze({ idx: 0, label: '窑变粗陶' }),
    glazed_ceramic: Object.freeze({ idx: 1, label: '细釉陶面' }),
  }),
  stone: Object.freeze({
    rough_quarried: Object.freeze({ idx: 0, label: '天然粗凿石' }),
    dressed_stone: Object.freeze({ idx: 1, label: '整面砌石' }),
    fieldstone: Object.freeze({ idx: 2, label: '天然乱砌石（实体）' }),
  }),
  concrete: Object.freeze({
    raw_sand_pores: Object.freeze({ idx: 0, label: '砂粒微孔' }),
    precast_formwork: Object.freeze({ idx: 1, label: '预制清水' }),
    trowel_plaster: Object.freeze({ idx: 2, label: '平整抹面' }),
    paint_matte: Object.freeze({ idx: 3, label: '哑光漆面' }),
    paint_satin: Object.freeze({ idx: 4, label: '缎光漆面' }),
    paint_gloss: Object.freeze({ idx: 5, label: '半光漆面' }),
  }),
  metal: Object.freeze({
    brushed: Object.freeze({ idx: 0, label: '顺向拉丝' }),
    bead_blasted: Object.freeze({ idx: 1, label: '喷砂哑光' }),
    polished: Object.freeze({ idx: 2, label: '抛光镜面' }),
    mill_rolled: Object.freeze({ idx: 3, label: '轧制工业' }),
  }),
  glass: Object.freeze({
    clear_arch: Object.freeze({ idx: 0, label: '清透建筑玻璃' }),
    tinted_solar: Object.freeze({ idx: 1, label: '茶灰隔热玻璃' }),
    low_iron: Object.freeze({ idx: 2, label: '低铁超白玻璃' }),
  }),
});

export function defaultSurfaceFinish(role, construction = 'solid') {
  if (role === 'concrete') return construction === 'precast' ? 'precast_formwork' : 'raw_sand_pores';
  if (role === 'wood') return 'natural_grain';
  if (role === 'tile') return 'kiln_clay';
  if (role === 'stone') return 'rough_quarried';
  if (role === 'metal') return 'brushed';
  if (role === 'glass') return 'clear_arch';
  return null;
}

export function isTrueSubpartChild(part) {
  if (!part || typeof part !== 'object') return false;
  if (part.meta?.isSubpart === true) return true;
  return typeof part.id === 'string' && part.id.includes('/derived/');
}

export function surfaceFinishOf(part) {
  const role = part?.role;
  const table = SURFACE_FINISH_CATALOG[role];
  if (!table) return null;
  const raw = part.meta?.surfaceFinish;
  if (raw === undefined || raw === null) {
    return defaultSurfaceFinish(role, part.meta?.construction ?? 'solid');
  }
  if (typeof raw !== 'string' || !Object.hasOwn(table, raw)) {
    throw new Error(`UNKNOWN_SURFACE_FINISH:${role}:${String(raw)}`);
  }
  return raw;
}

// Length-prefixed FNV-1a 32-bit hash prevents separator collisions such as
// ("a","b|c") vs ("a|b","c"). Deterministic across moves, rotations, and undo.
export function stableSubpartSeed(sourceId, childId, role = '') {
  if (typeof sourceId !== 'string' || !sourceId) throw new Error('INVALID_SEED_SOURCE_ID');
  if (typeof childId !== 'string' || !childId) throw new Error('INVALID_SEED_CHILD_ID');
  const fields = [sourceId, childId, String(role)];
  let h = 0x811c9dc5;
  for (const field of fields) {
    const token = `${field.length}:${field};`;
    for (let i = 0; i < token.length; i++) {
      h ^= token.charCodeAt(i);
      h = Math.imul(h, 0x01000193) >>> 0;
    }
  }
  // Final avalanche mix so adjacent child IDs (r0c0 vs r0c1) spread evenly in (0, 1).
  h ^= h >>> 16;
  h = Math.imul(h, 0x85ebca6b) >>> 0;
  h ^= h >>> 13;
  h = Math.imul(h, 0xc2b2ae35) >>> 0;
  h ^= h >>> 16;
  return ((h >>> 0) + 0.5) / 4294967296;
}

// Exact integer packing stored in aSem.w (flat varying float32; 0 = legacy city default).
// Bit layout (all exact integers in [1, 1023]):
//   bit 0:     1 (creative local-anchored material active)
//   bits 1..4: finishIdx (0..15)
//   bit 5:     worldAnchor (1 when explicit uvAnchorMode === 'world')
//   bit 6:     isEndGrain (1 when local face normal is parallel to grainAxis)
//   bit 7:     isSubpart (1 = true independent sub-part; FORBIDS solid-panel fake seams)
//   bit 8:     solidPattern (1 = legal panel-level texture on solid panel)
//   bit 9:     creative-only stone; legacy city sem=1 unchanged.
export function isEndGrainFace(faceKind, grainAxis = 'x') {
  if (grainAxis === 'y') return faceKind === 'horiz';
  return faceKind === 'vert';
}

export function encodeSurfaceMode({ role, finish = null, isSubpart = false, worldAnchor = false, isEndGrain = false, construction = 'solid' }) {
  const table = SURFACE_FINISH_CATALOG[role];
  if (!table) return 0;
  const fName = finish ?? defaultSurfaceFinish(role, construction);
  if (!Object.hasOwn(table, fName)) {
    throw new Error(`UNKNOWN_SURFACE_FINISH:${role}:${String(fName)}`);
  }
  const finishIdx = table[fName].idx;
  const endGrainBit = role === 'wood' && isEndGrain ? 64 : 0;
  const subBit = isSubpart ? 128 : 0;
  const worldBit = worldAnchor ? 32 : 0;
  const solidPatternBit = !isSubpart && construction === 'solid' ? 256 : 0;
  return 1 + (finishIdx << 1) + worldBit + endGrainBit + subBit + solidPatternBit + (role==='stone'?512:0);
}

export function decodeSurfaceMode(code) {
  if (typeof code !== 'number' || !Number.isFinite(code) || code < 0.5) {
    return { active: false, finishIdx: 0, worldAnchor: false, isEndGrain: false, isSubpart: false, solidPattern: false };
  }
  const c = Math.round(code);
  return {
    active: (c & 1) === 1,
    finishIdx: (c >> 1) & 15,
    worldAnchor: ((c >> 5) & 1) === 1,
    isEndGrain: ((c >> 6) & 1) === 1,
    isSubpart: ((c >> 7) & 1) === 1,
    solidPattern: ((c >> 8) & 1) === 1,
    ...((c & 512)?{stone:true}:{}),
  };
}

export function isCanonicalManualPart(part) {
  return Boolean(
    part &&
    typeof part === 'object' &&
    part.meta &&
    typeof part.meta === 'object' &&
    typeof part.meta.widthM === 'number' &&
    Number.isFinite(part.meta.widthM) &&
    Array.isArray(part.poly) &&
    part.poly.length >= 3 &&
    Array.isArray(part.z) &&
    part.z.length === 2 &&
    Array.isArray(part.origin) &&
    part.origin.length === 2
  );
}

export function resolveAnchorMode(part) {
  if (!isCanonicalManualPart(part)) return 'world';
  const mode = part.meta?.uvAnchorMode;
  if (mode === undefined || mode === 'local') return 'local';
  if (mode === 'world') return 'world';
  throw new Error(`UNKNOWN_UV_ANCHOR_MODE:${String(mode)}`);
}

export function defaultGrainAxis(part, isSubpart = false) {
  const explicit = part?.meta?.grainAxis;
  if (explicit !== undefined) {
    if (explicit !== 'x' && explicit !== 'y') {
      throw new Error(`UNKNOWN_GRAIN_AXIS:${String(explicit)}`);
    }
    return explicit;
  }
  // Vertical independent wood slats / thin ribs run along their local height (y) axis
  // by construction grammar, NEVER by an unstable 1.05 aspect-ratio flip.
  const cons = part?.meta?.construction;
  if (isSubpart && (cons === 'slats' || cons === 'thinRibs')) return 'y';
  if (isSubpart && typeof part?.id === 'string' && /\/framed\/.*\/(left|right)$/.test(part.id)) return 'y';
  return 'x';
}

// Max-abs safe normalization avoids float64 overflow on extreme inputs (e.g. 1.7e308).
export function safeNormalize3(v) {
  if (!Array.isArray(v) || v.length !== 3) throw new Error('INVALID_VECTOR3');
  const [x, y, z] = v;
  if (!Number.isFinite(x) || !Number.isFinite(y) || !Number.isFinite(z)) {
    throw new Error('NON_FINITE_VECTOR3');
  }
  const m = Math.max(Math.abs(x), Math.abs(y), Math.abs(z));
  if (m === 0) throw new Error('ZERO_VECTOR3');
  const sx = x / m, sy = y / m, sz = z / m;
  const len = Math.hypot(sx, sy, sz);
  if (!Number.isFinite(len) || len === 0) throw new Error('ZERO_VECTOR3');
  return [sx / len, sy / len, sz / len];
}

const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross3 = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];

// Extract the canonical right-handed local frame of a manual extruded polygon part
// in world coordinates. Invariant under world translation, yaw, and local-plane tilt.
export function resolvePartLocalFrame(part) {
  if(part?.meta?.uvFrameSource)return resolvePartLocalFrame(part.meta.uvFrameSource);
  if (!isCanonicalManualPart(part)) throw new Error('INVALID_LOCAL_ANCHOR_PART');
  const { poly, z, origin, yaw } = part;
  if (!Number.isFinite(yaw) || !Number.isFinite(origin[0]) || !Number.isFinite(origin[1]) ||
      !Number.isFinite(z[0]) || !Number.isFinite(z[1]) || z[1] <= z[0]) {
    throw new Error('INVALID_PART_TRANSFORM');
  }
  const p0 = poly[0], p1 = poly[1], pLast = poly[poly.length - 1];
  if (!p0 || !p1 || !pLast) throw new Error('DEGENERATE_POLY');
  const ex = p1[0] - p0[0], ey = p1[1] - p0[1];
  const eMax = Math.max(Math.abs(ex), Math.abs(ey));
  if (!Number.isFinite(eMax) || eMax < 1e-12) throw new Error('DEGENERATE_LOCAL_U_AXIS');
  const ux2 = ex / eMax, uy2 = ey / eMax;
  const uLen2 = Math.hypot(ux2, uy2);
  const u2 = [ux2 / uLen2, uy2 / uLen2];
  // Orthogonal 2D v-axis (CCW 90 deg from u2, oriented toward pLast - p0)
  let v2 = [-u2[1], u2[0]];
  const vx = pLast[0] - p0[0], vy = pLast[1] - p0[1];
  if (vx * v2[0] + vy * v2[1] < 0) v2 = [-v2[0], -v2[1]];

  const co = Math.cos(yaw), si = Math.sin(yaw);
  const Lx = safeNormalize3([co * u2[0], u2[1], -si * u2[0]]);
  const Ly = safeNormalize3([co * v2[0], v2[1], -si * v2[0]]);
  const Lz = safeNormalize3([si, 0, co]);
  const originW = [
    origin[0] + co * p0[0] + si * z[0],
    p0[1],
    origin[1] - si * p0[0] + co * z[0],
  ];
  if (!originW.every(Number.isFinite)) throw new Error('NON_FINITE_LOCAL_ORIGIN');
  return Object.freeze({ originW, Lx, Ly, Lz, u2, v2, p0: [p0[0], p0[1]], z0: z[0] });
}

// Snap sub-picometer numerical noise and -0.0 to +0.0 for deterministic Float32 buffers.
const cleanZero = (x) => (Math.abs(x) < 1e-12 ? 0 : x);

// Project a local-space prism vertex (lx, ly, lz) onto exact local metric UV coordinates
// without touching world origin or yaw (zero float cancellation even at large coordinates).
export function localVertexUV(lx, ly, lz, faceKind, frame, { grainAxis = 'x' } = {}) {
  const dx = lx - frame.p0[0];
  const dy = ly - frame.p0[1];
  const dz = lz - frame.z0;
  const lu = dx * frame.u2[0] + dy * frame.u2[1];
  const lv = dx * frame.v2[0] + dy * frame.v2[1];
  const lw = dz;
  let u, v;
  if (faceKind === 'cap') {
    u = lu;
    v = lv;
  } else if (faceKind === 'horiz') {
    u = lu;
    v = lw;
  } else {
    u = lw;
    v = lv;
  }
  if (grainAxis === 'y') {
    return [cleanZero(v), cleanZero(-u)];
  }
  return [cleanZero(u), cleanZero(v)];
}

// Compute local metric (U, V) tangent basis for a face with outward unit normal nv.
// NEVER swaps U/V based on face aspect ratio (eliminates the 0850 silent 90-deg flip).
export function localFaceBasis(nv, frame, { grainAxis = 'x' } = {}) {
  const n = safeNormalize3(nv);
  const az = Math.abs(dot3(n, frame.Lz));
  const ay = Math.abs(dot3(n, frame.Ly));
  let U, V;
  if (az >= 0.85) {
    // Front or back face: U along member width (Lx), V along member height (Ly).
    U = frame.Lx;
    V = frame.Ly;
  } else if (ay >= 0.85) {
    // Top or bottom face: U along member width (Lx), V along extrusion thickness (Lz).
    U = frame.Lx;
    V = frame.Lz;
  } else {
    // Left, right, or oblique side edge face: U along thickness (Lz), V along edge height.
    U = frame.Lz;
    const edgeV = cross3(n, U);
    const m = Math.max(Math.abs(edgeV[0]), Math.abs(edgeV[1]), Math.abs(edgeV[2]));
    V = m > 1e-8 ? safeNormalize3(edgeV) : frame.Ly;
    if (dot3(V, frame.Ly) < 0) V = [-V[0], -V[1], -V[2]];
  }
  if (grainAxis === 'y') {
    return [V, [-U[0], -U[1], -U[2]]];
  }
  return [U, V];
}
