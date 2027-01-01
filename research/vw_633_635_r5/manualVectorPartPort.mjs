// VW-633 (PREP_REVIEWED 16:00): shared world-baked Float32 validation helper reused by 634-R4 & 635-R4.
import { CITY_ROLE_SEM } from '../../web/tw-buildings/city/palette.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';

export const VW633_PORT_VERSION = 'vw-633-r3-shared';
export const MAX_ABS_COORD_M = 1e4;
export const MAX_DIM_M = 1e3;
export const ALLOWED_LODS = new Set(['macro', 'detail']);

function assertFiniteNum(val, label) {
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    throw new Error(`NON_FINITE_INPUT:${label}=${String(val)}`);
  }
}

export function makeRectPoly(widthM, baseY, height) {
  assertFiniteNum(widthM, 'widthM');
  assertFiniteNum(baseY, 'baseY');
  assertFiniteNum(height, 'height');
  if (Math.abs(baseY) > MAX_ABS_COORD_M) throw new Error(`BASE_Y_OUT_OF_RANGE:${baseY}`);
  if (height <= 0 || height > MAX_DIM_M) throw new Error(`INVALID_HEIGHT:${height}`);
  if (widthM <= 0 || widthM > MAX_DIM_M) throw new Error(`INVALID_DIMS:widthM=${widthM}`);
  const hw = widthM * 0.5;
  const y0 = baseY;
  const y1 = baseY + height;
  if (!(Math.fround(y1) > Math.fround(y0))) {
    throw new Error(`FLOAT32_HEIGHT_COLLAPSE:baseY=${baseY},height=${height}`);
  }
  return [[-hw, y0], [hw, y0], [hw, y1], [-hw, y1]];
}

export function validateBakedWorldGeometry(baked, label) {
  const pos = baked.geometry.getAttribute('position');
  const nor = baked.geometry.getAttribute('normal');
  const col = baked.geometry.getAttribute('aCol');
  const uv = baked.geometry.getAttribute('aUv');
  const sem = baked.geometry.getAttribute('aSem');
  const idx = baked.geometry.getIndex();
  if (!pos || !idx || idx.count < 3) {
    throw new Error(`INVALID_BAKED_GEOMETRY:${label}`);
  }
  for (const [name, attr] of [['position', pos], ['normal', nor], ['aCol', col], ['aUv', uv], ['aSem', sem]]) {
    if (!attr) throw new Error(`MISSING_ATTR:${name}`);
    const arr = attr.array;
    for (let i = 0; i < arr.length; i++) {
      if (!Number.isFinite(arr[i])) {
        throw new Error(`NON_FINITE_BAKED_BUFFER:${name}[${i}]=${arr[i]}`);
      }
    }
  }
  const arr = pos.array;
  let minX = Infinity, maxX = -Infinity;
  let minY = Infinity, maxY = -Infinity;
  let minZ = Infinity, maxZ = -Infinity;
  for (let i = 0; i < arr.length; i += 3) {
    const x = arr[i], y = arr[i + 1], z = arr[i + 2];
    if (x < minX) minX = x; if (x > maxX) maxX = x;
    if (y < minY) minY = y; if (y > maxY) maxY = y;
    if (z < minZ) minZ = z; if (z > maxZ) maxZ = z;
  }
  if (!(maxX > minX) || !(maxY > minY) || !(maxZ > minZ)) {
    throw new Error(`FLOAT32_WORLD_COLLAPSE:${label} dx=${maxX - minX} dy=${maxY - minY} dz=${maxZ - minZ}`);
  }
  const iarr = idx.array;
  let nonZeroTris = 0;
  for (let t = 0; t < iarr.length; t += 3) {
    const i0 = iarr[t] * 3, i1 = iarr[t + 1] * 3, i2 = iarr[t + 2] * 3;
    const ux = arr[i1] - arr[i0], uy = arr[i1 + 1] - arr[i0 + 1], uz = arr[i1 + 2] - arr[i0 + 2];
    const vx = arr[i2] - arr[i0], vy = arr[i2 + 1] - arr[i0 + 1], vz = arr[i2 + 2] - arr[i0 + 2];
    const area2 = Math.hypot(uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx);
    if (area2 > 0) nonZeroTris++;
  }
  if (nonZeroTris < 12) {
    throw new Error(`FLOAT32_DEGENERATE_TRIANGLES:${label} nonZeroTris=${nonZeroTris}/${iarr.length / 3}`);
  }
  return { dx: maxX - minX, dy: maxY - minY, dz: maxZ - minZ, tris: iarr.length / 3, nonZeroTris };
}

export function createManualVectorPart({
  id = 'manual/part_0',
  role = 'concrete',
  color = 0x9aa2aa,
  origin = [0, 0],
  widthM = 2.0,
  depthM = 0.3,
  baseY = 0,
  height = 3.0,
  yawRad = 0,
  lod = 'detail',
  seedVal = 0.1,
} = {}) {
  if (typeof id !== 'string' || !id.trim()) throw new Error('INVALID_ID');
  if (!Object.prototype.hasOwnProperty.call(CITY_ROLE_SEM, role)) {
    throw new Error(`UNKNOWN_ROLE:${String(role)}`);
  }
  if (!ALLOWED_LODS.has(lod)) throw new Error(`UNKNOWN_LOD:${String(lod)}`);
  assertFiniteNum(color, 'color');
  assertFiniteNum(baseY, 'baseY');
  assertFiniteNum(height, 'height');
  assertFiniteNum(seedVal, 'seedVal');
  if (!Array.isArray(origin) || origin.length !== 2) throw new Error('INVALID_ORIGIN');
  assertFiniteNum(origin[0], 'origin[0]');
  assertFiniteNum(origin[1], 'origin[1]');
  assertFiniteNum(yawRad, 'yawRad');
  assertFiniteNum(depthM, 'depthM');
  if (Math.abs(origin[0]) > MAX_ABS_COORD_M || Math.abs(origin[1]) > MAX_ABS_COORD_M) {
    throw new Error(`WORLD_COORD_OUT_OF_RANGE:origin=[${origin[0]},${origin[1]}]`);
  }
  if (depthM <= 0 || depthM > MAX_DIM_M) throw new Error(`INVALID_DIMS:depthM=${depthM}`);
  const poly = makeRectPoly(widthM, baseY, height);
  const hd = depthM * 0.5;
  const part = {
    id, role, color, poly, z: [-hd, hd],
    origin: [origin[0], origin[1]], yaw: yawRad, lod, seedVal,
    meta: { yawRad, widthM, depthM, height, baseY, origin: [origin[0], origin[1]] },
  };
  const probe = bakeSector([part], { owner: 'vw633_probe' });
  try {
    return { part, worldStats: validateBakedWorldGeometry(probe, id) };
  } finally {
    probe.geometry.dispose();
  }
}

// Only share snapshots constructed here. A caller's Object.freeze may be shallow.
const snapshots = new WeakSet();
export function deepFreezeClone(obj) {
  if (obj === null || typeof obj !== 'object' || snapshots.has(obj)) return obj;
  const out = Array.isArray(obj) ? obj.map(deepFreezeClone)
    : Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, deepFreezeClone(v)]));
  snapshots.add(out);
  return Object.freeze(out);
}
