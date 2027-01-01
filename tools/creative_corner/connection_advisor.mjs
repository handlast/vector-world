// Pillar A (VW-174/175/176/179/457/460/462/464/633/636/637/638):
// Real-geometry topology analysis, exact oriented-footprint host checks (fixing
// rotated AABB empty-corner & forged-host bugs), smart connection suggestions
// (continuation, L-corner, T-junction) with hysteresis, and scoped dependency lookup.
// Advisory only: never mutates board, never forces material/thickness/layout.
import { suggestPlacement } from './placement_suggestion.mjs';
import { manualTiltFrame } from './manual_tilt.mjs';

const EPS = 1e-7;
const HALF_PI = Math.PI / 2;
const MAX_ANGLE = Math.PI / 12; // 15 deg suggestion cone
const HYSTERESIS_DIST_M = 0.06;
const HYSTERESIS_SCORE_MARGIN = 0.12;
const CONTACT_TOL_M = 0.035;

const finite = x => typeof x === 'number' && Number.isFinite(x);
const equal = (a, b, tol = EPS) => finite(a) && finite(b) && Math.abs(a - b) <= tol;
const vec2 = p => Array.isArray(p) && p.length === 2 && p.every(finite);
const dot2 = (a, b) => a[0] * b[0] + a[1] * b[1];
const cross2 = (a, b) => a[0] * b[1] - a[1] * b[0];
const sub2 = (a, b) => [a[0] - b[0], a[1] - b[1]];
const add2 = (a, b) => [a[0] + b[0], a[1] + b[1]];
const mul2 = (a, s) => [a[0] * s, a[1] * s];
const len2 = a => Math.hypot(a[0], a[1]);
const nearY = (a, b) => finite(a) && finite(b) && Math.abs(a - b) <= Math.max(2e-6, Math.abs(b) * 2 ** -22);
const wrapRad = a => ((a + Math.PI) % (Math.PI * 2) + Math.PI * 2) % (Math.PI * 2) - Math.PI;

export function yawAxesXZ(yaw) {
  const c = Math.cos(yaw), s = Math.sin(yaw);
  // Matches bake.mjs exactly: world(x,y,z) = [ox + c*x + s*z, y, oz - s*x + c*z]
  return [[c, -s], [s, c]];
}

function toLocalXZ(point, center, axes) {
  const d = sub2(point, center);
  return [dot2(d, axes[0]), dot2(d, axes[1])];
}

function toWorldXZ(localPt, center, axes) {
  return [
    center[0] + axes[0][0] * localPt[0] + axes[1][0] * localPt[1],
    center[1] + axes[0][1] * localPt[0] + axes[1][1] * localPt[1],
  ];
}

function snapYawRightAngle(yaw, ref) {
  const delta = wrapRad(ref + Math.round(wrapRad(yaw - ref) / HALF_PI) * HALF_PI - yaw);
  return Math.abs(delta) <= MAX_ANGLE + EPS ? yaw + delta : null;
}

/**
 * Extract the TRUE oriented 2D world XZ footprint and elevation span directly
 * from a canonical board record (supports local offsets from min-anchored resize
 * AND non-zero local tilt via manualTiltFrame). Never trusts nominal centered metadata.
 */
export function extractPartFootprint(record) {
  if (!record || typeof record !== 'object') return null;
  const p = record.part;
  if (!p || typeof record.id !== 'string' || !record.id || record.id !== p.id) return null;
  if (!Number.isInteger(record.version) || record.version < 1 || !Number.isInteger(record.generation) || record.generation < 1) return null;
  if (!vec2(p.origin) || !finite(p.yaw) || !vec2(p.z) || !(p.z[1] > p.z[0])) return null;
  let frame;
  try {
    frame = manualTiltFrame(p);
  } catch {
    return null;
  }
  const axes = yawAxesXZ(p.yaw);
  // Project all 8 true world corners into the part's horizontal XZ frame to get
  // exact oriented footprint bounds even under arbitrary local tilt or offset.
  let minU = Infinity, maxU = -Infinity, minV = Infinity, maxV = -Infinity;
  let minX = Infinity, maxX = -Infinity, minZ = Infinity, maxZ = -Infinity;
  for (const c of frame.corners) {
    const xz = [c[0], c[2]];
    if (xz[0] < minX) minX = xz[0];
    if (xz[0] > maxX) maxX = xz[0];
    if (xz[1] < minZ) minZ = xz[1];
    if (xz[1] > maxZ) maxZ = xz[1];
    const [lu, lv] = toLocalXZ(xz, p.origin, axes);
    if (lu < minU) minU = lu;
    if (lu > maxU) maxU = lu;
    if (lv < minV) minV = lv;
    if (lv > maxV) maxV = lv;
  }
  const widthM = maxU - minU;
  const depthM = maxV - minV;
  if (!(widthM > EPS && depthM > EPS) || widthM > 500 + EPS || depthM > 500 + EPS) return null;
  const localCenter = [(minU + maxU) * 0.5, (minV + maxV) * 0.5];
  const center = toWorldXZ(localCenter, p.origin, axes);
  const half = [widthM * 0.5, depthM * 0.5];
  // CCW corners in XZ (with +u = right, +v = front; note cross(u,v) = c*c - (-s)*s = +1)
  const corners = [
    toWorldXZ([-half[0], -half[1]], center, axes),
    toWorldXZ([half[0], -half[1]], center, axes),
    toWorldXZ([half[0], half[1]], center, axes),
    toWorldXZ([-half[0], half[1]], center, axes),
  ];
  const longAxisIdx = widthM >= depthM ? 0 : 1;
  const shortAxisIdx = 1 - longAxisIdx;
  const endA = toWorldXZ(longAxisIdx === 0 ? [-half[0], 0] : [0, -half[1]], center, axes);
  const endB = toWorldXZ(longAxisIdx === 0 ? [half[0], 0] : [0, half[1]], center, axes);
  return Object.freeze({
    id: record.id,
    sourceId: record.sourceId ?? record.id,
    version: record.version,
    generation: record.generation,
    role: p.role,
    yaw: p.yaw,
    tiltRad: frame.angleRad,
    center: Object.freeze(center),
    half: Object.freeze(half),
    widthM,
    depthM,
    height: frame.topY - frame.lowestY,
    baseY: frame.lowestY,
    topY: frame.topY,
    axes: Object.freeze([Object.freeze(axes[0]), Object.freeze(axes[1])]),
    corners: Object.freeze(corners.map(c => Object.freeze(c))),
    aabb: Object.freeze({ minX, maxX, minZ, maxZ }),
    longAxisIdx,
    shortAxisIdx,
    endpoints: Object.freeze([Object.freeze(endA), Object.freeze(endB)]),
    openings: Array.isArray(p.meta?.openings) ? p.meta.openings : [],
    isRoof: Boolean(p.meta?.roof),
  });
}

/**
 * Exact 2D oriented footprint containment.
 * Uses AABB strictly as broad-phase reject, then tests true rotated local coordinates.
 * Fixes historical 45° 4x2m slab AABB empty-corner false hit at (2, 2).
 */
export function pointInOrientedFootprint(pointXZ, fp, tol = EPS) {
  if (!vec2(pointXZ) || !fp || !fp.aabb) return false;
  const [x, z] = pointXZ;
  // Broad-phase AABB cull only
  if (x < fp.aabb.minX - tol || x > fp.aabb.maxX + tol || z < fp.aabb.minZ - tol || z > fp.aabb.maxZ + tol) {
    return false;
  }
  // Exact oriented rectangle test
  const [lu, lv] = toLocalXZ(pointXZ, fp.center, fp.axes);
  return Math.abs(lu) <= fp.half[0] + tol && Math.abs(lv) <= fp.half[1] + tol;
}

/**
 * Authenticated board surface support query (fixes VW-633/636 B2/E historical failures):
 * - Rejects NaN/Inf/±1e308 overflow coordinates
 * - Rejects forged or absent hostId, stale revision/version/generation
 * - Rejects vertical faces (faceNormalY < 1 - 1e-6)
 * - Uses AABB only for broad-phase, then exact oriented footprint check (rejects 45° empty corners)
 */
export function testBoardSurfaceSupport(board, {
  hostId,
  expectedVersion,
  expectedGeneration,
  expectedRevision,
  pointXZ,
  y,
  faceNormalY = 1,
} = {}) {
  if (!board || typeof board.get !== 'function' || typeof board.has !== 'function') {
    return Object.freeze({ hit: false, reason: 'INVALID_BOARD' });
  }
  if (!vec2(pointXZ) || !finite(y) || !finite(faceNormalY)) {
    return Object.freeze({ hit: false, reason: 'NON_FINITE_INPUT' });
  }
  if (Math.abs(pointXZ[0]) > 1e4 || Math.abs(pointXZ[1]) > 1e4 || Math.abs(y) > 1e4) {
    return Object.freeze({ hit: false, reason: 'COORD_OUT_OF_RANGE' });
  }
  if (expectedRevision !== undefined && board.revision !== expectedRevision) {
    return Object.freeze({ hit: false, reason: 'STALE_REVISION' });
  }
  if (typeof hostId !== 'string' || !hostId.trim() || !board.has(hostId)) {
    return Object.freeze({ hit: false, reason: 'UNKNOWN_OR_FORGED_HOST' });
  }
  if (faceNormalY < 1 - 1e-6) {
    return Object.freeze({ hit: false, reason: 'NON_HORIZONTAL_FACE' });
  }
  const rec = board.get(hostId);
  if (expectedVersion !== undefined && rec.version !== expectedVersion) {
    return Object.freeze({ hit: false, reason: 'STALE_HOST_VERSION' });
  }
  if (expectedGeneration !== undefined && rec.generation !== expectedGeneration) {
    return Object.freeze({ hit: false, reason: 'STALE_HOST_GENERATION' });
  }
  const fp = extractPartFootprint(rec);
  if (!fp) {
    return Object.freeze({ hit: false, reason: 'INVALID_HOST_GEOMETRY' });
  }
  if (!nearY(y, fp.topY)) {
    return Object.freeze({ hit: false, reason: 'ELEVATION_MISMATCH' });
  }
  // Broad-phase AABB then exact OBB check
  if (pointXZ[0] < fp.aabb.minX - EPS || pointXZ[0] > fp.aabb.maxX + EPS ||
      pointXZ[1] < fp.aabb.minZ - EPS || pointXZ[1] > fp.aabb.maxZ + EPS) {
    return Object.freeze({ hit: false, reason: 'OUTSIDE_AABB' });
  }
  if (!pointInOrientedFootprint(pointXZ, fp, EPS)) {
    return Object.freeze({ hit: false, reason: 'OUTSIDE_ORIENTED_FOOTPRINT' });
  }
  return Object.freeze({
    hit: true,
    reason: 'OK',
    hostId: rec.id,
    version: rec.version,
    generation: rec.generation,
    revision: board.revision,
    topY: fp.topY,
  });
}

// Exact 2D convex polygon intersection (Sutherland-Hodgman) for oriented XZ footprints.
export function intersectConvexPolygons2D(subject, clip) {
  let output = subject.map(p => [p[0], p[1]]);
  for (let i = 0; i < clip.length; i++) {
    const a = clip[i], b = clip[(i + 1) % clip.length];
    const edge = sub2(b, a);
    const input = output;
    output = [];
    if (!input.length) break;
    const inside = p => cross2(edge, sub2(p, a)) >= -1e-9;
    const intersect = (s, e) => {
      const ds = sub2(e, s);
      const denom = cross2(edge, ds);
      if (Math.abs(denom) <= 1e-12) return e;
      const t = cross2(sub2(a, s), edge) / (-denom);
      return [s[0] + ds[0] * t, s[1] + ds[1] * t];
    };
    let s = input[input.length - 1];
    for (const e of input) {
      if (inside(e)) {
        if (!inside(s)) output.push(intersect(s, e));
        output.push(e);
      } else if (inside(s)) {
        output.push(intersect(s, e));
      }
      s = e;
    }
  }
  return output;
}

export function polygonArea2D(poly) {
  if (!Array.isArray(poly) || poly.length < 3) return 0;
  let sum = 0;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    sum += a[0] * b[1] - b[0] * a[1];
  }
  return Math.abs(sum) * 0.5;
}

function pointToSegmentDist2D(p, a, b) {
  const ab = sub2(b, a);
  const d2 = dot2(ab, ab);
  if (d2 <= 1e-12) return len2(sub2(p, a));
  const t = Math.max(0, Math.min(1, dot2(sub2(p, a), ab) / d2));
  return len2(sub2(p, add2(a, mul2(ab, t))));
}

function segmentToSegmentDist2D(a1, a2, b1, b2) {
  // Check intersection first
  const d1 = sub2(a2, a1), d2 = sub2(b2, b1);
  const denom = cross2(d1, d2);
  if (Math.abs(denom) > 1e-12) {
    const qp = sub2(b1, a1);
    const t = cross2(qp, d2) / denom;
    const u = cross2(qp, d1) / denom;
    if (t >= -1e-9 && t <= 1 + 1e-9 && u >= -1e-9 && u <= 1 + 1e-9) return 0;
  }
  return Math.min(
    pointToSegmentDist2D(a1, b1, b2),
    pointToSegmentDist2D(a2, b1, b2),
    pointToSegmentDist2D(b1, a1, a2),
    pointToSegmentDist2D(b2, a1, a2),
  );
}

function footprintMinGap2D(a, b) {
  // If they overlap, gap is 0.
  const inter = intersectConvexPolygons2D(a.corners, b.corners);
  if (polygonArea2D(inter) > 1e-9) return 0;
  let best = Infinity;
  for (let i = 0; i < 4; i++) {
    const a1 = a.corners[i], a2 = a.corners[(i + 1) % 4];
    for (let j = 0; j < 4; j++) {
      const b1 = b.corners[j], b2 = b.corners[(j + 1) % 4];
      const d = segmentToSegmentDist2D(a1, a2, b1, b2);
      if (d < best) best = d;
    }
  }
  return best;
}

/**
 * Classify true geometric relationship between two oriented footprints.
 * Never uses AABB overlap alone as proof of intersection.
 */
export function computeFootprintRelation(a, b, { contactTolM = CONTACT_TOL_M } = {}) {
  const aabbDisjoint =
    a.aabb.maxX < b.aabb.minX - contactTolM ||
    b.aabb.maxX < a.aabb.minX - contactTolM ||
    a.aabb.maxZ < b.aabb.minZ - contactTolM ||
    b.aabb.maxZ < a.aabb.minZ - contactTolM;
  if (aabbDisjoint) {
    return Object.freeze({ kind: 'separated', overlapAreaM2: 0, gapM: Infinity, angleDeg: 0 });
  }
  const inter = intersectConvexPolygons2D(a.corners, b.corners);
  const overlapAreaM2 = polygonArea2D(inter);
  const areaA = a.widthM * a.depthM, areaB = b.widthM * b.depthM;
  const minArea = Math.min(areaA, areaB);

  const yOverlap = Math.min(a.topY, b.topY) - Math.max(a.baseY, b.baseY);
  const stacked = (nearY(a.baseY, b.topY) || nearY(b.baseY, a.topY)) && overlapAreaM2 > 1e-5;
  if (stacked) {
    const hostId = nearY(a.baseY, b.topY) ? b.id : a.id;
    const supportedId = hostId === b.id ? a.id : b.id;
    return Object.freeze({ kind: 'stack_support', hostId, supportedId, overlapAreaM2, gapM: 0, angleDeg: 0 });
  }
  if (yOverlap <= EPS) {
    return Object.freeze({ kind: 'separated', overlapAreaM2, gapM: Math.abs(yOverlap), angleDeg: 0 });
  }

  // Coplanar duplicate check
  if (nearY(a.baseY, b.baseY) && nearY(a.topY, b.topY) && overlapAreaM2 > 0.95 * Math.max(areaA, areaB)) {
    return Object.freeze({ kind: 'coplanar_duplicate', overlapAreaM2, gapM: 0, angleDeg: 0 });
  }

  const axisA = a.axes[a.longAxisIdx];
  const axisB = b.axes[b.longAxisIdx];
  const cosAng = Math.min(1, Math.abs(dot2(axisA, axisB)));
  const angleRad = Math.acos(cosAng);
  const angleDeg = Number((angleRad * 180 / Math.PI).toFixed(2));
  const gapM = overlapAreaM2 > 1e-9 ? 0 : footprintMinGap2D(a, b);

  // Check intentional significant body overlap vs flush/corner/T contact.
  // Corner overlaps of two intersecting wall ends have area <= maxDepth^2 * 1.15.
  const thinA = a.half[a.shortAxisIdx] * 2;
  const thinB = b.half[b.shortAxisIdx] * 2;
  const cornerOverlapBound = thinA * thinB * 1.25 + 1e-4;

  // Check collinear continuation (parallel axes, ends touching, lateral offset small)
  if (angleRad <= 0.035 && gapM <= contactTolM) {
    const dCenter = sub2(b.center, a.center);
    const latOffset = Math.abs(dot2(dCenter, a.axes[a.shortAxisIdx]));
    const maxLat = Math.abs(thinA - thinB) * 0.5 + contactTolM;
    if (latOffset <= maxLat && overlapAreaM2 <= Math.max(1e-4, Math.min(areaA, areaB) * 0.05)) {
      return Object.freeze({ kind: 'collinear_continuation', overlapAreaM2, gapM, angleDeg });
    }
  }

  // Check endpoint-to-endpoint corner join (works for 90 deg and oblique angles like 30/45/60 deg!)
  if (angleRad > 0.035 && gapM <= contactTolM) {
    const endDistTol = (thinA + thinB) * 0.65 + contactTolM;
    let bestEndDist = Infinity;
    for (const ea of a.endpoints) {
      for (const eb of b.endpoints) {
        const d = len2(sub2(ea, eb));
        if (d < bestEndDist) bestEndDist = d;
      }
    }
    if (bestEndDist <= endDistTol && overlapAreaM2 <= cornerOverlapBound) {
      return Object.freeze({ kind: 'corner_join', overlapAreaM2, gapM, angleDeg, endpointDistM: bestEndDist });
    }
    // Check T-junction: one endpoint near interior of the other's centerline/face
    const endNearInterior = (src, target) => {
      const [t0, t1] = target.endpoints;
      const seg = sub2(t1, t0);
      const segLen = len2(seg);
      if (segLen <= EPS) return false;
      const targetThick = target.half[target.shortAxisIdx] * 2;
      const srcThick = src.half[src.shortAxisIdx] * 2;
      for (const ep of src.endpoints) {
        const t = dot2(sub2(ep, t0), seg) / (segLen * segLen);
        if (t > 0.08 && t < 0.92) {
          const d = pointToSegmentDist2D(ep, t0, t1);
          if (d <= targetThick * 0.5 + srcThick * 0.5 + contactTolM) return true;
        }
      }
      return false;
    };
    if ((endNearInterior(a, b) || endNearInterior(b, a)) && overlapAreaM2 <= cornerOverlapBound) {
      return Object.freeze({ kind: 't_junction', overlapAreaM2, gapM, angleDeg });
    }
  }

  if (overlapAreaM2 > 1e-5) {
    return Object.freeze({
      kind: 'intentional_overlap',
      overlapAreaM2,
      overlapRatio: overlapAreaM2 / Math.max(minArea, 1e-9),
      gapM: 0,
      angleDeg,
    });
  }

  return Object.freeze({ kind: 'separated', overlapAreaM2: 0, gapM, angleDeg });
}

/**
 * A1: Build real authoritative topology graph from current board records.
 */
export function analyzeBuildingTopology(records, { revision, expectedRevision, contactTolM = CONTACT_TOL_M } = {}) {
  if (!Number.isInteger(revision) || revision < 0 || revision !== expectedRevision) {
    throw new Error('TOPOLOGY_STALE_REVISION');
  }
  if (!Array.isArray(records)) throw new Error('TOPOLOGY_INVALID_RECORDS');
  const footprints = [];
  const seen = new Set();
  for (const rec of records) {
    const fp = extractPartFootprint(rec);
    if (!fp) throw new Error(`TOPOLOGY_INVALID_RECORD:${String(rec?.id)}`);
    if (seen.has(fp.id)) throw new Error(`TOPOLOGY_DUPLICATE_ID:${fp.id}`);
    seen.add(fp.id);
    footprints.push(fp);
  }
  const edges = [];
  const neighbors = new Map(footprints.map(fp => [fp.id, []]));
  for (let i = 0; i < footprints.length; i++) {
    for (let j = i + 1; j < footprints.length; j++) {
      const a = footprints[i], b = footprints[j];
      const rel = computeFootprintRelation(a, b, { contactTolM });
      if (rel.kind !== 'separated') {
        const edge = Object.freeze({ aId: a.id, aVersion: a.version, bId: b.id, bVersion: b.version, ...rel });
        edges.push(edge);
        neighbors.get(a.id).push(edge);
        neighbors.get(b.id).push(edge);
      }
    }
  }
  return Object.freeze({
    revision,
    footprints: Object.freeze(footprints),
    edges: Object.freeze(edges),
    neighborsOf(id) {
      return Object.freeze([...(neighbors.get(id) ?? [])]);
    },
  });
}

/**
 * A2: Smart connection suggestion engine with continuation, L-corner, T-junction,
 * optional dimension hints, and anti-jitter hysteresis.
 * Wraps existing verified placement_suggestion.mjs and adds architectural joints
 * without ever forcing material, thickness, or layout.
 */
export function suggestSmartConnection({
  records,
  revision,
  expectedRevision,
  spec,
  support,
  isAnchorLegal,
  previousSuggestion = null,
  enabled = true,
} = {}) {
  if (!enabled) return null;
  if (!Number.isInteger(revision) || revision < 0 || revision !== expectedRevision) return null;
  if (!Array.isArray(records) || !spec || !vec2(spec.origin) || !finite(spec.baseY) || !finite(spec.yawRad)) return null;
  if (![spec.widthM, spec.height, spec.depthM].every(v => finite(v) && v > 0 && v <= 500)) return null;
  if (!support || typeof isAnchorLegal !== 'function' || !finite(support.topY) || !nearY(spec.baseY, support.topY)) return null;
  if (!['platform', 'member'].includes(support.kind) || typeof support.id !== 'string') return null;
  if (support.kind === 'platform' && support.id !== 'platform') return null;

  const fps = [];
  const seen = new Set();
  for (const rec of records) {
    const fp = extractPartFootprint(rec);
    if (!fp) continue;
    if (seen.has(fp.id)) return null;
    seen.add(fp.id);
    fps.push(fp);
  }
  const host = support.kind === 'member' ? fps.find(f => f.id === support.id) : null;
  if (support.kind === 'member') {
    if (!host || host.version !== support.version || host.generation !== support.generation ||
        !nearY(host.topY, support.topY) || !pointInOrientedFootprint(spec.origin, host)) {
      return null;
    }
  }

  const baseRadius = Math.min(0.45, Math.max(0.16, Math.min(spec.widthM, spec.depthM) * 0.22));
  const hysteresisActive = Boolean(
    previousSuggestion &&
    previousSuggestion.revision === revision &&
    typeof previousSuggestion.sourceId === 'string' &&
    fps.some(f => f.id === previousSuggestion.sourceId && f.version === previousSuggestion.sourceVersion && f.generation === previousSuggestion.sourceGeneration)
  );
  const searchRadius = hysteresisActive ? baseRadius + HYSTERESIS_DIST_M : baseRadius;
  const candidates = [];

  function pushCandidate(r, localPt, yaw, reason, rank, dimensionHint = null) {
    const origin = toWorldXZ(localPt, r.center, r.axes);
    const distance = len2(sub2(origin, spec.origin));
    const turn = Math.abs(wrapRad(yaw - spec.yawRad));
    if (!finite(distance) || distance > searchRadius + EPS) return;
    if (distance < EPS && turn < EPS) return;
    if (host && !pointInOrientedFootprint(origin, host)) return;

    // Anti-jitter: candidates outside baseRadius are ONLY allowed if they match previousSuggestion
    const matchesPrev = hysteresisActive &&
      previousSuggestion.sourceId === r.id &&
      previousSuggestion.reason === reason &&
      len2(sub2(origin, previousSuggestion.spec.origin)) <= 0.025 &&
      Math.abs(wrapRad(yaw - previousSuggestion.spec.yawRad)) <= 0.02;
    if (distance > baseRadius + EPS && !matchesPrev) return;

    let score = distance / baseRadius + 0.25 * (turn / MAX_ANGLE) + rank;
    if (matchesPrev) score -= HYSTERESIS_SCORE_MARGIN;
    candidates.push({
      spec: { ...spec, origin, yawRad: yaw },
      reason,
      score,
      sourceId: r.id,
      sourceVersion: r.version,
      sourceGeneration: r.generation,
      revision,
      distanceM: distance,
      angleDeltaRad: wrapRad(yaw - spec.yawRad),
      hysteresisHeld: matchesPrev,
      dimensionHint: dimensionHint ? Object.freeze(dimensionHint) : null,
    });
  }

  for (const r of fps) {
    if (r.isRoof) continue;
    const isHost = host?.id === r.id;
    if (!isHost && !nearY(r.baseY, spec.baseY)) continue;

    const snappedYaw = snapYawRightAngle(spec.yawRad, r.yaw);
    if (snappedYaw === null) continue;

    const candAxes = yawAxesXZ(snappedYaw);
    const halfSpec = [spec.widthM * 0.5, spec.depthM * 0.5];
    const q = toLocalXZ(spec.origin, r.center, r.axes);
    // Projected half-extents of candidate in r's local frame
    const proj = [
      Math.abs(dot2(candAxes[0], r.axes[0])) * halfSpec[0] + Math.abs(dot2(candAxes[1], r.axes[0])) * halfSpec[1],
      Math.abs(dot2(candAxes[0], r.axes[1])) * halfSpec[0] + Math.abs(dot2(candAxes[1], r.axes[1])) * halfSpec[1],
    ];
    const parallel = Math.abs(dot2(candAxes[0], r.axes[0])) > 0.99;
    const dimHint = Math.abs(r.height - spec.height) > 0.01 ? { matchHeightM: r.height, sourceId: r.id } : null;

    if (isHost) {
      const edges = [[-r.half[0] + proj[0], r.half[0] - proj[0]], [-r.half[1] + proj[1], r.half[1] - proj[1]]];
      for (let i = 0; i < 2; i++) {
        for (const v of edges[i]) {
          if (proj[i] > r.half[i] + EPS || Math.abs(q[1 - i]) > r.half[1 - i] + EPS) continue;
          const p = q.slice();
          p[i] = v;
          pushCandidate(r, p, snappedYaw, 'HOST_EDGE_ALIGNMENT', 0.08, null);
        }
      }
      if (proj[0] <= r.half[0] + EPS && proj[1] <= r.half[1] + EPS) {
        for (const x of edges[0]) {
          for (const z of edges[1]) {
            pushCandidate(r, [x, z], snappedYaw, 'HOST_CORNER_ALIGNMENT', 0.02, null);
          }
        }
      }
    } else {
      // 1) Wall continuation (parallel end-to-end flush alignment along r's long axis)
      if (parallel) {
        const li = r.longAxisIdx, si = r.shortAxisIdx;
        for (const side of [-1, 1]) {
          // Centerline-aligned continuation (works cleanly across differing thicknesses)
          const pCenter = [0, 0];
          pCenter[li] = side * (r.half[li] + proj[li]);
          pCenter[si] = 0;
          pushCandidate(r, pCenter, snappedYaw, 'WALL_CONTINUATION', 0.02, dimHint);
          // Outer-face flush continuation when thicknesses differ
          if (Math.abs(r.half[si] - proj[si]) > 1e-4) {
            for (const fSide of [-1, 1]) {
              const pFlush = [0, 0];
              pFlush[li] = side * (r.half[li] + proj[li]);
              pFlush[si] = fSide * (r.half[si] - proj[si]);
              pushCandidate(r, pFlush, snappedYaw, 'WALL_CONTINUATION', 0.04, dimHint);
            }
          }
        }
      }

      // 2) Corner join (perpendicular flush outer-corner join at neighbor's ends)
      if (!parallel) {
        const li = r.longAxisIdx, si = r.shortAxisIdx;
        for (const endSide of [-1, 1]) {
          for (const outSide of [-1, 1]) {
            // Outer-face flush L-corner: candidate butts cleanly against r's side face
            // with candidate's outer edge flush with r's end face!
            const pCorner = [0, 0];
            pCorner[li] = endSide * (r.half[li] - proj[li]);
            pCorner[si] = outSide * (r.half[si] + proj[si]);
            pushCandidate(r, pCorner, snappedYaw, 'WALL_CORNER_JOIN', 0.025, dimHint);
            // Also allow classic end-to-corner continuation flush outside r's end
            const pExt = [0, 0];
            pExt[li] = endSide * (r.half[li] + proj[li]);
            pExt[si] = outSide * (r.half[si] - proj[si]);
            pushCandidate(r, pExt, snappedYaw, 'WALL_CORNER_JOIN', 0.04, dimHint);
          }
        }
      }

      // 3) T-junction (perpendicular abutment onto interior of neighbor's side face)
      if (!parallel) {
        const li = r.longAxisIdx, si = r.shortAxisIdx;
        const innerSpan = r.half[li] - proj[li];
        if (innerSpan > 0.05 && Math.abs(q[li]) < innerSpan) {
          for (const faceSide of [-1, 1]) {
            const pT = [0, 0];
            pT[li] = q[li];
            pT[si] = faceSide * (r.half[si] + proj[si]);
            pushCandidate(r, pT, snappedYaw, 'WALL_T_JUNCTION', 0.14, dimHint);
          }
        }
      }

      // 4) General neighbor edge & endpoint alignment (preserves full existing behavior)
      for (let i = 0; i < 2; i++) {
        const j = 1 - i, limit = r.half[j] + proj[j];
        for (const side of [-1, 1]) {
          const p = q.slice();
          p[i] = side * (r.half[i] + proj[i]);
          if (Math.abs(q[j]) <= limit + EPS) {
            pushCandidate(r, p, snappedYaw, 'NEIGHBOR_EDGE_ALIGNMENT', 0.28, dimHint);
          }
        }
      }
    }
  }

  candidates.sort((a, b) =>
    a.score - b.score ||
    a.sourceId.localeCompare(b.sourceId) ||
    a.reason.localeCompare(b.reason) ||
    a.spec.origin[0] - b.spec.origin[0] ||
    a.spec.origin[1] - b.spec.origin[1]
  );

  for (const item of candidates.slice(0, 6)) {
    try {
      if (isAnchorLegal(item.spec, support) === true) {
        return Object.freeze({
          ...item,
          spec: Object.freeze({ ...item.spec, origin: Object.freeze([...item.spec.origin]) }),
        });
      }
    } catch {
      return null;
    }
  }

  // Fallback to verified baseline suggestPlacement if nothing else matched
  return suggestPlacement({ records, revision, expectedRevision, spec, support, isAnchorLegal });
}

/**
 * A3: Identify ONLY parts explicitly dependent on `changedId` (e.g., roofs bound to
 * that wall loop or explicit connection links). Never touches unrelated parts.
 */
export function findDependentParts(records, changedId) {
  if (!Array.isArray(records) || typeof changedId !== 'string' || !changedId) return Object.freeze([]);
  const deps = [];
  for (const rec of records) {
    if (!rec?.part || rec.id === changedId) continue;
    const roof = rec.part.meta?.roof;
    if (roof && Array.isArray(roof.wallIds) && roof.wallIds.includes(changedId)) {
      deps.push(Object.freeze({ id: rec.id, version: rec.version, kind: 'roof_bound_to_wall', autoFollow: roof.autoFollow !== false }));
      continue;
    }
    const conns = rec.part.meta?.connections;
    if (Array.isArray(conns) && conns.some(c => c && c.targetId === changedId)) {
      deps.push(Object.freeze({ id: rec.id, version: rec.version, kind: 'explicit_connection', autoFollow: true }));
    }
  }
  return Object.freeze(deps);
}
