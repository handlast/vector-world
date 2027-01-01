import { CITY_ROLE_SEM } from '../../web/tw-buildings/city/palette.mjs';
import { bakeSector } from '../../web/tw-buildings/city/bake.mjs';
import { deepFreezeClone, ALLOWED_LODS, validateBakedWorldGeometry } from './manualVectorPartPort.mjs';

const MAX_ABS_COORD_M = 10000;
const MAX_DIM_M = 500;
const ANGLE_DOT_TOL = 1e-6;
const SIDE_LEN_TOL = 1e-6;

function assertFiniteNum(val, label) {
  if (typeof val !== 'number' || !Number.isFinite(val)) throw new Error(`NON_FINITE_INPUT:${label}=${String(val)}`);
}

function assertStrictRectPoly(poly) {
  if (!Array.isArray(poly) || poly.length !== 4) throw new Error('INVALID_POLY:must have 4 corners');
  const seen = new Set();
  for (let i = 0; i < 4; i++) {
    const pt = poly[i];
    if (!Array.isArray(pt) || pt.length !== 2) throw new Error(`INVALID_POLY_POINT:${i}`);
    assertFiniteNum(pt[0], `poly[${i}][0]`);
    assertFiniteNum(pt[1], `poly[${i}][1]`);
    if (Math.abs(pt[0]) > MAX_ABS_COORD_M || Math.abs(pt[1]) > MAX_ABS_COORD_M) throw new Error(`POLY_COORD_OUT_OF_RANGE:${i}`);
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
  // VW-635-R5: strictly require 4 right angles (reject skewed quadrilaterals like [[0,0],[2,0],[1.5,3],[0,3]])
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
  return { edges, lens };
}

// Re-evaluate from a fixed local basis, so opposite movements cancel before
// coordinates are rounded. Imported or copied parts start their own frame.
// Only our immutable outputs are keys. No old geometry buffers are retained.
const frames = new WeakMap();

export function resizeManualMemberAxis(part, { axis = 'y', deltaM = 0, anchor = 'min' } = {}) {
  if (!part || typeof part !== 'object') throw new Error('INVALID_PART');
  if (typeof part.id !== 'string' || !part.id.trim()) throw new Error('INVALID_PART_ID');
  if (!Object.prototype.hasOwnProperty.call(CITY_ROLE_SEM, part.role)) throw new Error(`UNKNOWN_ROLE:${String(part.role)}`);
  if (!ALLOWED_LODS.has(part.lod)) throw new Error(`UNKNOWN_LOD:${String(part.lod)}`);
  assertFiniteNum(part.seedVal, 'part.seedVal');
  const { edges, lens } = assertStrictRectPoly(part.poly);
  assertFiniteNum(part.color, 'color');
  if (!Array.isArray(part.origin) || part.origin.length !== 2) throw new Error('INVALID_ORIGIN');
  assertFiniteNum(part.origin[0], 'origin[0]');
  assertFiniteNum(part.origin[1], 'origin[1]');
  if (Math.abs(part.origin[0]) > MAX_ABS_COORD_M || Math.abs(part.origin[1]) > MAX_ABS_COORD_M) {
    throw new Error(`WORLD_COORD_OUT_OF_RANGE:origin=[${part.origin[0]},${part.origin[1]}]`);
  }
  assertFiniteNum(part.yaw, 'yaw');
  if (!Array.isArray(part.z) || part.z.length !== 2) throw new Error('INVALID_Z_SPAN');
  assertFiniteNum(part.z[0], 'z[0]');
  assertFiniteNum(part.z[1], 'z[1]');
  if (!(part.z[1] > part.z[0])) throw new Error('INVALID_Z_SPAN');
  assertFiniteNum(deltaM, 'deltaM');
  if (!['x', 'y', 'z'].includes(axis)) throw new Error(`INVALID_AXIS:${axis}`);
  if (!['min', 'center'].includes(anchor)) throw new Error(`INVALID_ANCHOR:${anchor}`);

  // VW-633 emits CCW corners. Local x is 0→1, y is 1→2, z is extrusion.
  // A min anchor holds the low edge fixed even when that edge is tilted.
  const i = ['x', 'y', 'z'].indexOf(axis);
  const spans = [lens[0], lens[1], part.z[1] - part.z[0]];
  if (spans.some(n => n > MAX_DIM_M + 1e-10)) throw new Error('INVALID_SOURCE_SPAN');
  const target = spans[i] + deltaM;
  if (!(target > 0 && target <= MAX_DIM_M + 1e-10)) throw new Error(`INVALID_RESIZED_SPAN:${target}`);
  const low = anchor === 'center' ? -deltaM / 2 : 0;
  const high = anchor === 'center' ? deltaM / 2 : deltaM;
  const frame = frames.get(part) ?? {
    corners: part.poly.map(p => [...p]), ends: [...part.z],
    axes: edges.slice(0, 2).map((edge, k) => edge.map(v => v / lens[k])),
    shifts: [[0, 0], [0, 0], [0, 0]],
  };
  const shifts = frame.shifts.map(pair => [...pair]);
  shifts[i][0] += low;
  shifts[i][1] += high;
  const z = frame.ends.map((v, k) => v + shifts[2][k]);
  const [u, v] = frame.axes;
  const poly = frame.corners.map(([x, y], k) => {
    const dx = shifts[0][k === 1 || k === 2 ? 1 : 0];
    const dy = shifts[1][k >= 2 ? 1 : 0];
    return [x + u[0] * dx + v[0] * dy, y + u[1] * dx + v[1] * dy];
  });
  const { lens: [widthM, height] } = assertStrictRectPoly(poly);
  const depthM = z[1] - z[0];
  if (!(depthM > 0)) throw new Error('INVALID_Z_SPAN');
  const meta = { ...part.meta, widthM, height, depthM, baseY: poly[0][1],
    yawRad: part.yaw, origin: [...part.origin] };
  const next = { ...part, poly, z, meta, origin: [...part.origin] };
  const baked = bakeSector([next], { owner: 'vw635_r5' });
  try {
    validateBakedWorldGeometry(baked, next.id);
    const result = deepFreezeClone(next);
    frames.set(result, { ...frame, shifts });
    return result;
  } finally {
    baked.geometry.dispose();
  }
}
