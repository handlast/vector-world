// WALL-OPENING-1. Offline display only. Local +z points from inner to outer.
import { bakeSector } from '../bake.mjs';
import { MAX_BUILDINGS, planDistrict } from '../district.mjs';
import { generateBuilding, localToWorld } from '../grammar.mjs';
import { CITY_ROLE_SEM } from '../palette.mjs';
import { partitionWallRectOpenings } from './wallRectOpeningPartition.mjs';
import { buildWallFinishLayers } from './wallFinishLayers.mjs';

const EPS = 1e-7; // 617 cut merge tolerance, 621 core threshold
function requireWall(ok, why) {
  if (!ok) throw new Error('WALL-OPENING-1: ' + why);
}

function fields(obj, keys, label) {
  requireWall(obj && typeof obj === 'object' && !Array.isArray(obj) &&
    [Object.prototype, null].includes(Object.getPrototypeOf(obj)), 'invalid ' + label);
  for (const k of Object.keys(obj)) requireWall(keys.includes(k), 'unsupported ' + label + '.' + k);
}

// Rebuild the named ground-floor rear member. Its poly x and z both run
// opposite the outward-facing panel frame. Never treat a side box as a rear wall.
function panelFor(source, hostId, thickness) {
  requireWall(typeof hostId === 'string' && hostId.trim(), 'missing hostId');
  if (source?.kind === 'panel') {
    fields(source, ['kind','hostId','width','height','origin','yaw','baseY','lod'], 'panel');
    requireWall(source.hostId === hostId, 'panel source mismatch');
    return { ...source, thickness };
  }
  fields(source, ['kind','seed','count','lotId','member'], 'source');
  const { kind, seed, count, lotId, member } = source;
  requireWall(kind === 'city' && Number.isSafeInteger(seed) && Number.isInteger(count) &&
    count >= 1 && count <= MAX_BUILDINGS, 'invalid city source');
  const lot = planDistrict(seed, count).lots.find(l => l.id === lotId);
  requireWall(lot && member?.id === hostId && hostId.startsWith(lotId + '/') &&
    /\/gf\/back\/wall\d+$/.test(hostId), 'wrong source or unsupported city host');
  const matches = generateBuilding(lot, seed).parts.filter(p => p.id === hostId);
  requireWall(matches.length === 1, 'missing or ambiguous source');
  const p = matches[0];
  fields(member, Object.keys(p), 'member');
  const same = (a, b) => Array.isArray(a)
    ? Array.isArray(b) && a.length === b.length && a.every((v,i) => same(v, b[i]))
    : a === b;
  requireWall(Object.keys(p).every(k => Object.hasOwn(member, k) && same(p[k], member[k])),
    'stale or mismatched source member');
  const [[left, baseY], [right], [, top]] = p.poly;
  const [x,,z] = localToWorld(p.origin, p.yaw, (left + right) / 2, baseY, p.z[1]);
  return { hostId, width: right - left, height: top - baseY, origin: [x,z],
    yaw: p.yaw + Math.PI, baseY, lod: p.lod, thickness };
}

function checkCuts(panel, openings) {
  requireWall(Array.isArray(openings), 'openings array required');
  const { width, height } = panel;
  requireWall(Number.isFinite(width) && Number.isFinite(height), 'non-finite wall dimensions');
  const us = [0, width], vs = [0, height];
  for (const [i,o] of openings.entries()) {
    fields(o, ['id','u0','u1','v0','v1'], 'opening');
    const { u0,u1,v0,v1 } = o;
    requireWall([u0,u1,v0,v1].every(Number.isFinite), 'non-finite opening');
    requireWall(u0 >= 0 && v0 >= 0 && u1 <= width && v1 <= height, 'opening out of bounds');
    for (let j = 0; j < i; j++) {
      const q = openings[j];
      requireWall(u0 >= q.u1 || q.u0 >= u1 || v0 >= q.v1 || q.v0 >= v1, 'openings overlap');
    }
    us.push(u0,u1);
    vs.push(v0,v1);
  }
  // 617 accepts very near cuts by merging them. Never silently resize this edit.
  for (const cuts of [us,vs]) {
    const sorted = [...new Set(cuts)].sort((a,b) => a-b);
    for (let i = 1; i < sorted.length; i++) {
      requireWall(sorted[i] - sorted[i-1] > EPS, 'degenerate wall or opening cut');
    }
  }
}

function finishes({ inner, outer, core, thickness }) {
  requireWall(Number.isFinite(thickness) && thickness > EPS, 'invalid total thickness');
  for (const [name, conf] of Object.entries({ inner, outer, core })) {
    if (name === 'core' && conf === undefined) continue;
    fields(conf, name === 'core' ? ['role','color'] : ['role','color','side','thickness'], name);
    requireWall(typeof conf.role === 'string' && Object.hasOwn(CITY_ROLE_SEM, conf.role), 'unknown ' + name + ' role');
    if (conf.color !== undefined) requireWall(Number.isInteger(conf.color) &&
      conf.color >= 0 && conf.color <= 0xffffff, 'invalid ' + name + ' color');
  }
  const layer = conf => ({ ...conf, thickness: conf.thickness === undefined ? thickness / 8 : conf.thickness });
  const layers = { inner: layer(inner), outer: layer(outer), core };
  for (const s of [layers.inner, layers.outer]) {
    requireWall(Number.isFinite(s.thickness) && s.thickness > EPS, 'invalid finish thickness');
  }
  const remaining = thickness - (layers.inner.thickness + layers.outer.thickness);
  requireWall(remaining >= 0, 'finish budget exceeds total thickness');
  requireWall(remaining > EPS || (remaining === 0 && !core), 'no room for core or degenerate remainder');
  return layers;
}

// A hole itself has no triangles to check. Ensure its opposite edges
// still separate along the local axes after rounding at every layer.
function checkGaps(panel, openings, depths) {
  const { origin = [0,0], baseY = 0, yaw = 0, width } = panel;
  const co = Math.cos(yaw), si = Math.sin(yaw);
  const project = (u,d) => {
    const [x,,z] = localToWorld(origin, yaw, u - width/2, 0, d);
    return (Math.fround(x)-origin[0])*co - (Math.fround(z)-origin[1])*si;
  };
  for (const o of openings) {
    requireWall(Math.fround(baseY+o.v1) > Math.fround(baseY+o.v0) &&
      Math.min(...depths.map(d => project(o.u1,d))) > Math.max(...depths.map(d => project(o.u0,d))),
      'degenerate Float32 opening');
  }
}

// Count each pairwise contact once, including partial strip edges at T junctions.
function interfaces(parts) {
  const result = [];
  const bounds = parts.map(p => [[p.poly[0][0], p.poly[1][0]], [p.poly[0][1], p.poly[2][1]], p.z]);
  for (const [i,a] of bounds.entries()) {
    for (let j = 0; j < i; j++) {
      const b = bounds[j];
      const span = a.map(([lo,hi],k) => Math.min(hi,b[k][1]) - Math.max(lo,b[k][0]));
      if (span.some(d => d < 0)) continue;
      const k = span.indexOf(0);
      requireWall(k >= 0, 'overlapping prisms');
      const area = span[(k+1)%3] * span[(k+2)%3];
      if (area > 0) result.push({ kind: 'internal_coplanar_shared_face',
        between: [parts[j].id, parts[i].id], axis: 'xyz'[k], coord: Math.max(a[k][0],b[k][0]), area });
    }
  }
  return result;
}

function checkBake({ geometry, ranges }) {
  for (const attr of Object.values(geometry.attributes)) {
    requireWall(attr.array.every(Number.isFinite), 'non-finite Float32 attribute');
  }
  requireWall(ranges.every(r => r.end - r.start === 36), 'degenerate prism dropped faces');
  const { position, normal } = geometry.attributes;
  const { array: index } = geometry.index;
  for (let i = 0; i < index.length; i += 3) {
    const a = index[i], b = index[i+1], c = index[i+2];
    const edge = v => [position.getX(v)-position.getX(a), position.getY(v)-position.getY(a),
      position.getZ(v)-position.getZ(a)];
    const [x,y,z] = edge(b), [u,v,w] = edge(c);
    const area2 = (y*w-z*v)*normal.getX(a) + (z*u-x*w)*normal.getY(a) + (x*v-y*u)*normal.getZ(a);
    requireWall(area2 > 0, 'degenerate or reversed Float32 triangle');
  }
}

export function bakeLayeredWall(input) {
  fields(input, ['source','hostId','thickness','openings','inner','outer','core'], 'input');
  const { source, hostId, thickness, openings } = input;
  const layers = finishes(input);
  const panel = panelFor(source, hostId, thickness);
  checkCuts(panel, openings);
  const cut = partitionWallRectOpenings(panel, openings);
  requireWall(cut.parts.length && Number.isFinite(cut.solidVolume) &&
    cut.areaDelta <= 1e-10 * cut.wallArea, 'empty wall or invalid area/volume');

  // The 617 ordinal can point to a different rectangle after an edit.
  // Scope identity to the source frame and actual UV extent. Thickness
  // and appearance are editable values, not part of the piece key.
  const frame = source.kind === 'city'
    ? ['city', source.seed, source.count, source.lotId, hostId]
    : ['panel', hostId, panel.origin ?? [0,0], panel.yaw ?? 0, panel.baseY ?? 0];
  const parts = [];
  for (const [i,piece] of cut.parts.entries()) {
    const r = cut.rects[i];
    const pieceId = JSON.stringify([...frame, panel.width, panel.height, r.u0, r.v0, r.u1, r.v1]);
    const split = buildWallFinishLayers({ ...panel, hostId: pieceId,
      width: r.u1-r.u0, height: r.v1-r.v0, baseY: piece.poly[0][1] }, layers);
    // 621 centers each rectangle. Use 617's original corners to preserve
    // identical shared boundaries without recomputing a world translation.
    let start = 0;
    for (const part of split.parts) {
      const end = part.z[1];
      requireWall(end - start > EPS, 'degenerate layer');
      parts.push({ ...part, poly: piece.poly.map(pt => [...pt]), z: [start,end],
        hostId, pieceId, partitionIndex: i, layer: part.id.slice((pieceId + '__layer_').length) });
      start = end;
    }
    requireWall(start === thickness, 'incomplete layer budget');
  }
  checkGaps(panel, openings, [0, ...parts.filter(p => p.pieceId === parts[0].pieceId).map(p => p.z[1])]);
  const sharedInterfaces = interfaces(parts);
  const baked = bakeSector(parts, { owner: hostId });
  try {
    checkBake(baked);
  } catch (err) {
    baked.geometry.dispose();
    throw err;
  }
  return { ...cut, panel, parts, sharedInterfaces, zeroCoincidentFaces: false, baked };
}
