// VW-621: Layered inner/outer/top display finish splitting for a single finite wall panel.
// Reuses real CITY_ROLE_SEM & urbanAlbedoFor from city/palette.mjs and stock bakeSector.
// Produces volume-disjoint closed prism layers (overlapVolume = 0) with explicit
// shared internal coplanar boundary metadata (sharedInterfaces). Does NOT claim
// zero-coincident-face between abutting closed prisms, and does NOT mutate source.
import { CITY_ROLE_SEM, urbanAlbedoFor, buildingKey } from '../palette.mjs';
import { bakeSector } from '../bake.mjs';

const EPS = 1e-7;

function requireValidRole(role, label) {
  if (typeof role !== 'string' || CITY_ROLE_SEM[role] === undefined) {
    throw new Error(`VW-621 unknown or invalid ${label} role "${role}"`);
  }
}

function assertFiniteBakedBuffers(baked) {
  const geo = baked?.geometry;
  if (!geo || typeof geo.getAttribute !== 'function') {
    throw new Error('VW-621 baked geometry missing');
  }
  for (const name of ['position', 'normal']) {
    const attr = geo.getAttribute(name);
    if (!attr || !attr.array) continue;
    for (let i = 0; i < attr.array.length; i++) {
      if (!Number.isFinite(attr.array[i])) {
        throw new Error(`VW-621 baked geometry contains non-finite ${name} at index ${i}`);
      }
    }
  }
}

export function buildWallFinishLayers(panel, layers, { keyColors = null } = {}) {
  if (!panel || typeof panel !== 'object') throw new Error('VW-621 panel object required');
  const {
    hostId,
    width,
    height,
    thickness,
    origin = [0, 0],
    yaw = 0,
    baseY = 0,
    lod = 'macro',
  } = panel;

  if (typeof hostId !== 'string' || !hostId.trim()) throw new Error('VW-621 non-empty hostId required');
  if (lod !== 'macro' && lod !== 'detail') throw new Error(`VW-621 invalid lod "${lod}"`);
  if (!Array.isArray(origin) || origin.length !== 2 ||
      typeof origin[0] !== 'number' || !Number.isFinite(origin[0]) ||
      typeof origin[1] !== 'number' || !Number.isFinite(origin[1])) {
    throw new Error('VW-621 origin must be a finite [x, z] pair');
  }
  for (const [k, v] of [['width', width], ['height', height], ['thickness', thickness], ['yaw', yaw], ['baseY', baseY]]) {
    if (typeof v !== 'number' || !Number.isFinite(v)) throw new Error(`VW-621 non-finite ${k}`);
  }
  if (width <= EPS || height <= EPS || thickness <= EPS) {
    throw new Error('VW-621 panel dimensions must be positive');
  }
  if (!layers || typeof layers !== 'object') throw new Error('VW-621 layers config required');

  const { outer, inner, top = null } = layers;
  if (!outer || !inner) throw new Error('VW-621 both outer and inner layer configs required');
  requireValidRole(outer.role, 'outer');
  requireValidRole(inner.role, 'inner');
  if (top) requireValidRole(top.role, 'top');

  if (outer.color !== undefined && (typeof outer.color !== 'number' || !Number.isFinite(outer.color))) {
    throw new Error('VW-621 outer.color must be a finite number');
  }
  if (inner.color !== undefined && (typeof inner.color !== 'number' || !Number.isFinite(inner.color))) {
    throw new Error('VW-621 inner.color must be a finite number');
  }
  if (top && top.color !== undefined && (typeof top.color !== 'number' || !Number.isFinite(top.color))) {
    throw new Error('VW-621 top.color must be a finite number');
  }

  const tOut = outer.thickness;
  const tIn = inner.thickness;
  const tTop = top ? top.thickness : 0;
  for (const [k, v] of [['outer.thickness', tOut], ['inner.thickness', tIn], ['top.thickness', tTop]]) {
    if (typeof v !== 'number' || !Number.isFinite(v)) throw new Error(`VW-621 non-finite ${k}`);
  }
  if (tOut <= EPS || tIn <= EPS) throw new Error('VW-621 outer and inner thickness must be positive');
  if (top && tTop <= EPS) throw new Error('VW-621 top cap thickness must be positive');
  if (tOut + tIn > thickness + EPS) {
    throw new Error(`VW-621 layer thickness sum (${tOut} + ${tIn}) exceeds total wall thickness (${thickness})`);
  }
  if (tTop >= height - EPS) {
    throw new Error(`VW-621 top cap thickness (${tTop}) must be less than wall height (${height})`);
  }

  // Enforce non-reversed z order: inner occupies [0, tIn], optional core [tIn, thickness-tOut], outer [thickness-tOut, thickness].
  if (outer.side !== undefined && outer.side !== 'outer') {
    throw new Error(`VW-621 swapped side for outer layer: got "${outer.side}"`);
  }
  if (inner.side !== undefined && inner.side !== 'inner') {
    throw new Error(`VW-621 swapped side for inner layer: got "${inner.side}"`);
  }

  const key = keyColors ? buildingKey(keyColors) : [1, 1, 1];
  const halfW = width * 0.5;
  const bodyH = height - tTop;
  const bodyTopY = baseY + bodyH;
  const makePart = (suffix, role, color, y0, y1, z0, z1) => ({
    id: `${hostId}__layer_${suffix}`,
    role,
    color,
    lod,
    origin: [origin[0], origin[1]],
    yaw,
    z: [z0, z1],
    poly: [
      [-halfW, y0],
      [halfW, y0],
      [halfW, y1],
      [-halfW, y1],
    ],
  });

  const parts = [];
  const sharedInterfaces = [];
  const innerPart = makePart('inner', inner.role, inner.color ?? 0xd6cfc2, baseY, bodyTopY, 0, tIn);
  parts.push(innerPart);

  const coreT = thickness - tIn - tOut;
  let corePart = null;
  if (coreT > EPS) {
    const coreRole = layers.core?.role ?? inner.role;
    requireValidRole(coreRole, 'core');
    if (layers.core?.color !== undefined && (typeof layers.core.color !== 'number' || !Number.isFinite(layers.core.color))) {
      throw new Error('VW-621 core.color must be a finite number');
    }
    corePart = makePart('core', coreRole, layers.core?.color ?? 0x77736d, baseY, bodyTopY, tIn, thickness - tOut);
    parts.push(corePart);
    sharedInterfaces.push({
      between: [innerPart.id, corePart.id],
      axis: 'z',
      coord: tIn,
      area: width * bodyH,
      kind: 'internal_coplanar_shared_face',
    });
  }

  const outerPart = makePart('outer', outer.role, outer.color ?? 0x8f8a82, baseY, bodyTopY, thickness - tOut, thickness);
  parts.push(outerPart);
  if (corePart) {
    sharedInterfaces.push({
      between: [corePart.id, outerPart.id],
      axis: 'z',
      coord: thickness - tOut,
      area: width * bodyH,
      kind: 'internal_coplanar_shared_face',
    });
  } else {
    sharedInterfaces.push({
      between: [innerPart.id, outerPart.id],
      axis: 'z',
      coord: tIn,
      area: width * bodyH,
      kind: 'internal_coplanar_shared_face',
    });
  }

  let topPart = null;
  if (top) {
    topPart = makePart('top', top.role, top.color ?? 0x5c5b57, bodyTopY, baseY + height, 0, thickness);
    parts.push(topPart);
    sharedInterfaces.push({
      between: [innerPart.id, topPart.id],
      axis: 'y',
      coord: bodyTopY,
      area: width * tIn,
      kind: 'internal_coplanar_shared_face',
    });
    if (corePart) {
      sharedInterfaces.push({
        between: [corePart.id, topPart.id],
        axis: 'y',
        coord: bodyTopY,
        area: width * coreT,
        kind: 'internal_coplanar_shared_face',
      });
    }
    sharedInterfaces.push({
      between: [outerPart.id, topPart.id],
      axis: 'y',
      coord: bodyTopY,
      area: width * tOut,
      kind: 'internal_coplanar_shared_face',
    });
  }

  const expectedAlbedos = {
    inner: urbanAlbedoFor(innerPart.role, innerPart.color, key),
    outer: urbanAlbedoFor(outerPart.role, outerPart.color, key),
    ...(topPart ? { top: urbanAlbedoFor(topPart.role, topPart.color, key) } : {}),
  };

  const committedIds = new Set(parts.map(p => p.id));
  if (committedIds.size !== parts.length) {
    throw new Error('VW-621 duplicate layer ID detected');
  }

  return {
    hostId,
    totalThickness: thickness,
    totalHeight: height,
    parts,
    sharedInterfaces,
    volumeDisjoint: true,
    zeroCoincidentFaces: false,
    expectedAlbedos,
    expectedSems: {
      inner: CITY_ROLE_SEM[innerPart.role],
      outer: CITY_ROLE_SEM[outerPart.role],
      ...(topPart ? { top: CITY_ROLE_SEM[topPart.role] } : {}),
    },
    layerOrder: parts.map(p => p.id),
    hasCore: corePart !== null,
    bake: (bakeOptions = {}) => {
      const baked = bakeSector(parts, { keyColors, ...bakeOptions });
      assertFiniteBakedBuffers(baked);
      return baked;
    },
    rollback: () => [{
      id: hostId,
      role: panel.role ?? outer.role,
      color: panel.color ?? outer.color ?? 0x8f8a82,
      lod,
      origin: [origin[0], origin[1]],
      yaw,
      z: [0, thickness],
      poly: [
        [-halfW, baseY],
        [halfW, baseY],
        [halfW, baseY + height],
        [-halfW, baseY + height],
      ],
    }],
  };
}
