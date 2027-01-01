// VW-636: Immutable same-ID move helper for manual static city parts.
// Supports world XZ displacement (dxM, dzM) and legal base-height change (dyM).
import { CITY_ROLE_SEM } from '../../web/tw-buildings/city/palette.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import {
  ALLOWED_LODS,
  deepFreezeClone,
  validateBakedWorldGeometry,
} from '../vw_633_635_r5/manualVectorPartPort.mjs';

const MAX_ABS_COORD_M = 10000;
const MAX_DIM_M = 500;
const ANGLE_DOT_TOL = 1e-6;
const SIDE_LEN_TOL = 1e-6;
const MOVE_KEYS = new Set(['dxM', 'dzM', 'dyM']);

function assertFiniteNum(val, label) {
  if (typeof val !== 'number' || !Number.isFinite(val)) {
    throw new Error(`NON_FINITE_INPUT:${label}=${String(val)}`);
  }
}

function assertStrictRectPoly(poly) {
  if (!Array.isArray(poly) || poly.length !== 4) throw new Error('INVALID_POLY:must have 4 corners');
  const seen = new Set();
  for (let i = 0; i < 4; i++) {
    const pt = poly[i];
    if (!Array.isArray(pt) || pt.length !== 2) throw new Error(`INVALID_POLY_POINT:${i}`);
    assertFiniteNum(pt[0], `poly[${i}][0]`);
    assertFiniteNum(pt[1], `poly[${i}][1]`);
    if (Math.abs(pt[0]) > MAX_ABS_COORD_M || Math.abs(pt[1]) > MAX_ABS_COORD_M) {
      throw new Error(`POLY_COORD_OUT_OF_RANGE:${i}`);
    }
    const key = `${pt[0]}:${pt[1]}`;
    if (seen.has(key)) throw new Error(`DUPLICATE_POLY_CORNER:${i}`);
    seen.add(key);
  }
  const edges = [];
  const lens = [];
  for (let i = 0; i < 4; i++) {
    const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % 4];
    const ex = x2 - x1, ey = y2 - y1;
    const len = Math.hypot(ex, ey);
    if (!(len > 1e-9)) throw new Error(`DEGENERATE_ZERO_EDGE:${i}`);
    edges.push([ex, ey]);
    lens.push(len);
  }
  for (let i = 0; i < 4; i++) {
    const [ax, ay] = edges[i];
    const [bx, by] = edges[(i + 1) % 4];
    const dot = ax * bx + ay * by;
    if (Math.abs(dot) > ANGLE_DOT_TOL * lens[i] * lens[(i + 1) % 4]) {
      throw new Error(`NON_RECTANGULAR_POLY:corner=${i} dot=${dot}`);
    }
  }
  if (Math.abs(lens[0] - lens[2]) > SIDE_LEN_TOL * Math.max(1, lens[0], lens[2]) ||
      Math.abs(lens[1] - lens[3]) > SIDE_LEN_TOL * Math.max(1, lens[1], lens[3])) {
    throw new Error('NON_RECTANGULAR_POLY:opposite_sides_unequal');
  }
  let area2 = 0;
  for (let i = 0; i < 4; i++) {
    const [x1, y1] = poly[i], [x2, y2] = poly[(i + 1) % 4];
    area2 += x1 * y2 - x2 * y1;
  }
  if (Math.abs(area2) <= 1e-12) throw new Error('DEGENERATE_ZERO_AREA_POLY');
  if (area2 < 0) throw new Error('CLOCKWISE_POLY');
  return { lens };
}

export function validateManualPartState(part, { owner = 'vw636_probe', keyColors = null } = {}) {
  if (!part || typeof part !== 'object') throw new Error('INVALID_PART');
  if (typeof part.id !== 'string' || !part.id.trim()) throw new Error('INVALID_PART_ID');
  if (!Object.prototype.hasOwnProperty.call(CITY_ROLE_SEM, part.role)) {
    throw new Error(`UNKNOWN_ROLE:${String(part.role)}`);
  }
  if (!ALLOWED_LODS.has(part.lod)) throw new Error(`UNKNOWN_LOD:${String(part.lod)}`);
  assertFiniteNum(part.seedVal, 'part.seedVal');
  assertFiniteNum(part.color, 'color');
  assertFiniteNum(part.yaw, 'yaw');
  if (!Array.isArray(part.origin) || part.origin.length !== 2) throw new Error('INVALID_ORIGIN');
  assertFiniteNum(part.origin[0], 'origin[0]');
  assertFiniteNum(part.origin[1], 'origin[1]');
  if (Math.abs(part.origin[0]) > MAX_ABS_COORD_M || Math.abs(part.origin[1]) > MAX_ABS_COORD_M) {
    throw new Error(`WORLD_COORD_OUT_OF_RANGE:origin=[${part.origin[0]},${part.origin[1]}]`);
  }
  if (!Array.isArray(part.z) || part.z.length !== 2) throw new Error('INVALID_Z_SPAN');
  assertFiniteNum(part.z[0], 'z[0]');
  assertFiniteNum(part.z[1], 'z[1]');
  if (!(part.z[1] > part.z[0])) throw new Error('INVALID_Z_SPAN');
  const depthM = part.z[1] - part.z[0];
  if (depthM > MAX_DIM_M + 1e-10) throw new Error(`INVALID_DIMS:depthM=${depthM}`);
  const { lens } = assertStrictRectPoly(part.poly);
  if (lens[0] > MAX_DIM_M + 1e-10 || lens[1] > MAX_DIM_M + 1e-10) {
    throw new Error('INVALID_SOURCE_SPAN');
  }
  const baked = bakeSector([part], { keyColors, owner });
  try {
    validateBakedWorldGeometry(baked, part.id);
    return deepFreezeClone(part);
  } finally {
    baked.geometry.dispose();
  }
}

export function moveManualMember(part, moveSpec = {}) {
  if (!moveSpec || typeof moveSpec !== 'object' || Array.isArray(moveSpec)) {
    throw new Error('INVALID_MOVE_SPEC');
  }
  for (const key of Object.keys(moveSpec)) {
    if (!MOVE_KEYS.has(key)) throw new Error(`UNKNOWN_FIELD:${key}`);
  }
  const { dxM = 0, dzM = 0, dyM = 0 } = moveSpec;
  assertFiniteNum(dxM, 'dxM');
  assertFiniteNum(dzM, 'dzM');
  assertFiniteNum(dyM, 'dyM');

  // Validate source part strictly before applying displacement.
  validateManualPartState(part, { owner: 'vw636_move_src' });

  const origin = [part.origin[0] + dxM, part.origin[1] + dzM];
  assertFiniteNum(origin[0], 'origin[0]');
  assertFiniteNum(origin[1], 'origin[1]');
  if (Math.abs(origin[0]) > MAX_ABS_COORD_M || Math.abs(origin[1]) > MAX_ABS_COORD_M) {
    throw new Error(`WORLD_COORD_OUT_OF_RANGE:origin=[${origin[0]},${origin[1]}]`);
  }

  const poly = part.poly.map(([x, y]) => [x, y + dyM]);
  const { lens: [widthM, height] } = assertStrictRectPoly(poly);
  const z = [part.z[0], part.z[1]];
  const depthM = z[1] - z[0];
  const meta = {
    ...part.meta,
    widthM,
    height,
    depthM,
    baseY: poly[0][1],
    yawRad: part.yaw,
    origin: [...origin],
  };
  const next = { ...part, origin, poly, z, meta };
  return validateManualPartState(next, { owner: 'vw636_move_dst' });
}
