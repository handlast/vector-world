// VW-617: Partition a single metric wall panel minus arbitrary rectangular openings
// (edge-touching doors or interior windows) into non-overlapping convex rectangular
// parts directly consumable by stock city/bake.mjs (bakeSector).
import { bakeSector } from '../bake.mjs';
import { CITY_ROLE_SEM } from '../palette.mjs';

const EPS = 1e-7;

function checkFinite(v, name) {
  if (typeof v !== 'number' || !Number.isFinite(v)) {
    throw new Error(`VW-617 invalid non-finite number for ${name}`);
  }
}

function rectsOverlapArea(a, b) {
  const ox = Math.min(a.u1, b.u1) - Math.max(a.u0, b.u0);
  const oy = Math.min(a.v1, b.v1) - Math.max(a.v0, b.v0);
  return (ox > EPS && oy > EPS) ? ox * oy : 0;
}

function assertFiniteBakedBuffers(baked) {
  const geo = baked?.geometry;
  if (!geo || typeof geo.getAttribute !== 'function') {
    throw new Error('VW-617 baked geometry missing');
  }
  for (const name of ['position', 'normal']) {
    const attr = geo.getAttribute(name);
    if (!attr || !attr.array) continue;
    for (let i = 0; i < attr.array.length; i++) {
      if (!Number.isFinite(attr.array[i])) {
        throw new Error(`VW-617 baked geometry contains non-finite ${name} at index ${i}`);
      }
    }
  }
}

export function partitionWallRectOpenings(panel, openings = []) {
  if (!panel || typeof panel !== 'object') throw new Error('VW-617 panel object required');
  if (!Array.isArray(openings)) throw new Error('VW-617 openings must be an array');
  const {
    hostId,
    width,
    height,
    thickness,
    role = 'concrete',
    color = 0x8f8a82,
    lod = 'macro',
    origin = [0, 0],
    yaw = 0,
    baseY = 0,
  } = panel;

  if (typeof hostId !== 'string' || !hostId.trim()) throw new Error('VW-617 non-empty hostId required');
  if (typeof role !== 'string' || CITY_ROLE_SEM[role] === undefined) {
    throw new Error(`VW-617 invalid or unknown role "${role}"`);
  }
  if (typeof color !== 'number' || !Number.isFinite(color)) {
    throw new Error(`VW-617 color must be a finite number`);
  }
  if (lod !== 'macro' && lod !== 'detail') {
    throw new Error(`VW-617 invalid lod "${lod}"`);
  }
  if (!Array.isArray(origin) || origin.length !== 2) {
    throw new Error('VW-617 origin must be a [x, z] pair');
  }
  checkFinite(origin[0], 'origin[0]');
  checkFinite(origin[1], 'origin[1]');
  checkFinite(width, 'width');
  checkFinite(height, 'height');
  checkFinite(thickness, 'thickness');
  checkFinite(yaw, 'yaw');
  checkFinite(baseY, 'baseY');
  if (width <= EPS || height <= EPS || thickness <= EPS) {
    throw new Error('VW-617 panel width, height, and thickness must be positive');
  }

  const seenIds = new Set();
  const validOpenings = [];
  for (const op of openings) {
    if (!op || typeof op.id !== 'string' || !op.id.trim()) {
      throw new Error('VW-617 opening requires non-empty id');
    }
    if (seenIds.has(op.id)) {
      throw new Error(`VW-617 duplicate opening id "${op.id}"`);
    }
    seenIds.add(op.id);
    checkFinite(op.u0, `${op.id}.u0`);
    checkFinite(op.u1, `${op.id}.u1`);
    checkFinite(op.v0, `${op.id}.v0`);
    checkFinite(op.v1, `${op.id}.v1`);
    if (op.u1 - op.u0 <= EPS || op.v1 - op.v0 <= EPS) {
      throw new Error(`VW-617 opening "${op.id}" has zero or negative area`);
    }
    if (op.u0 < -EPS || op.v0 < -EPS || op.u1 > width + EPS || op.v1 > height + EPS) {
      throw new Error(`VW-617 opening "${op.id}" exceeds wall bounds [0,${width}]x[0,${height}]`);
    }
    const norm = {
      id: op.id,
      u0: Math.max(0, op.u0),
      u1: Math.min(width, op.u1),
      v0: Math.max(0, op.v0),
      v1: Math.min(height, op.v1),
    };
    for (const prev of validOpenings) {
      if (rectsOverlapArea(prev, norm) > 0) {
        throw new Error(`VW-617 openings "${prev.id}" and "${norm.id}" overlap`);
      }
    }
    validOpenings.push(norm);
  }

  // Coordinate-line grid decomposition with unique sorted cuts.
  const uniq = (arr) => {
    const s = [...arr].sort((a, b) => a - b);
    const out = [s[0]];
    for (let i = 1; i < s.length; i++) {
      if (s[i] - out[out.length - 1] > EPS) out.push(s[i]);
    }
    return out;
  };
  const xs = uniq([0, width, ...validOpenings.flatMap(o => [o.u0, o.u1])]);
  const ys = uniq([0, height, ...validOpenings.flatMap(o => [o.v0, o.v1])]);

  const nx = xs.length - 1;
  const ny = ys.length - 1;
  const solid = Array.from({ length: ny }, () => new Array(nx).fill(true));
  for (let iy = 0; iy < ny; iy++) {
    const cy = 0.5 * (ys[iy] + ys[iy + 1]);
    for (let ix = 0; ix < nx; ix++) {
      const cx = 0.5 * (xs[ix] + xs[ix + 1]);
      for (const o of validOpenings) {
        if (cx > o.u0 && cx < o.u1 && cy > o.v0 && cy < o.v1) {
          solid[iy][ix] = false;
          break;
        }
      }
    }
  }

  // Merge adjacent solid cells horizontally, then vertically across matching spans.
  const strips = [];
  for (let iy = 0; iy < ny; iy++) {
    let ix = 0;
    while (ix < nx) {
      if (!solid[iy][ix]) { ix++; continue; }
      const startX = ix;
      while (ix < nx && solid[iy][ix]) ix++;
      strips.push({ u0: xs[startX], u1: xs[ix], v0: ys[iy], v1: ys[iy + 1] });
    }
  }

  const rects = [];
  for (const st of strips) {
    const match = rects.find(r =>
      Math.abs(r.u0 - st.u0) <= EPS &&
      Math.abs(r.u1 - st.u1) <= EPS &&
      Math.abs(r.v1 - st.v0) <= EPS
    );
    if (match) match.v1 = st.v1;
    else rects.push({ ...st });
  }

  const wallArea = width * height;
  const openingArea = validOpenings.reduce((acc, o) => acc + (o.u1 - o.u0) * (o.v1 - o.v0), 0);
  const solidArea = rects.reduce((acc, r) => acc + (r.u1 - r.u0) * (r.v1 - r.v0), 0);
  const expectedSolidArea = wallArea - openingArea;

  // Center u around 0 so panel lies in local [-width/2, +width/2], y in [baseY, baseY+height], z in [0, thickness].
  const halfW = width * 0.5;
  const parts = rects.map((r, i) => ({
    id: `${hostId}__wall_p${i}`,
    role,
    color,
    lod,
    origin: [origin[0], origin[1]],
    yaw,
    z: [0, thickness],
    poly: [
      [r.u0 - halfW, baseY + r.v0],
      [r.u1 - halfW, baseY + r.v0],
      [r.u1 - halfW, baseY + r.v1],
      [r.u0 - halfW, baseY + r.v1],
    ],
  }));

  return {
    hostId,
    rects,
    parts,
    openings: validOpenings,
    wallArea,
    openingArea,
    solidArea,
    expectedSolidArea,
    areaDelta: Math.abs(solidArea - expectedSolidArea),
    solidVolume: solidArea * thickness,
  };
}

export function bakeWallWithOpenings(panel, openings = [], bakeOptions = {}) {
  const partitioned = partitionWallRectOpenings(panel, openings);
  const baked = bakeSector(partitioned.parts, bakeOptions);
  assertFiniteBakedBuffers(baked);
  return { ...partitioned, baked };
}
