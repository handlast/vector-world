import * as THREE from 'three';

/**
 * VW-596: 2D constraint-plane drag coordinate calculator.
 * Computes pointer ray intersection with a ground or member-local plane while preserving
 * the initial click offset. Returns candidate coordinates only (no geometry mutation).
 */

const EPS = 1e-6;
const BOUND_AXES = [
  ['minX', 'maxX'],
  ['minY', 'maxY'],
  ['minZ', 'maxZ'],
];

function toVec3(a) {
  if (!Array.isArray(a) || a.length !== 3 || !a.every(v => typeof v === 'number' && Number.isFinite(v))) {
    return null;
  }
  return new THREE.Vector3(a[0], a[1], a[2]);
}

function validateAndFreezeBounds(bounds) {
  if (bounds === null || bounds === undefined) {
    return { ok: true, bounds: null };
  }
  if (typeof bounds !== 'object' || Array.isArray(bounds)) {
    return { ok: false, reason: 'invalid_bounds' };
  }
  const snapshot = {};
  for (const [minKey, maxKey] of BOUND_AXES) {
    const hasMin = bounds[minKey] !== undefined;
    const hasMax = bounds[maxKey] !== undefined;
    if (hasMin) {
      if (typeof bounds[minKey] !== 'number' || !Number.isFinite(bounds[minKey])) {
        return { ok: false, reason: 'non_finite_bounds', field: minKey };
      }
      snapshot[minKey] = bounds[minKey];
    }
    if (hasMax) {
      if (typeof bounds[maxKey] !== 'number' || !Number.isFinite(bounds[maxKey])) {
        return { ok: false, reason: 'non_finite_bounds', field: maxKey };
      }
      snapshot[maxKey] = bounds[maxKey];
    }
    if (hasMin && hasMax && bounds[minKey] > bounds[maxKey]) {
      return { ok: false, reason: 'inverted_bounds', axis: `${minKey}/${maxKey}` };
    }
  }
  return { ok: true, bounds: Object.freeze(snapshot) };
}

function intersectRayPlane(planePoint, planeNormal, rayOrigin, rayDir, parallelAbsDot = 0.05) {
  const denom = planeNormal.dot(rayDir);
  if (!Number.isFinite(denom) || Math.abs(denom) < parallelAbsDot) {
    return { ok: false, reason: 'ray_parallel_to_plane', absDot: Math.abs(denom) };
  }
  const diff = new THREE.Vector3().subVectors(planePoint, rayOrigin);
  const t = diff.dot(planeNormal) / denom;
  if (!Number.isFinite(t)) {
    return { ok: false, reason: 'non_finite_intersection' };
  }
  if (t < 0) {
    return { ok: false, reason: 'plane_behind_camera', t };
  }
  const hit = new THREE.Vector3().copy(rayOrigin).addScaledVector(rayDir, t);
  if (![hit.x, hit.y, hit.z].every(Number.isFinite)) {
    return { ok: false, reason: 'non_finite_hit' };
  }
  return { ok: true, t, hit };
}

export function createPlaneDragSession({
  objectOrigin,
  planePoint,
  planeNormal,
  startRay,
  bounds = null,
  parallelAbsDot = 0.05,
} = {}) {
  const bCheck = validateAndFreezeBounds(bounds);
  if (!bCheck.ok) return bCheck;
  if (typeof parallelAbsDot !== 'number' || !Number.isFinite(parallelAbsDot) || parallelAbsDot <= 0 || parallelAbsDot >= 1) {
    return { ok: false, reason: 'invalid_parallel_threshold' };
  }

  const objP = toVec3(objectOrigin);
  const pp = toVec3(planePoint);
  const pnRaw = toVec3(planeNormal);
  if (!objP || !pp || !pnRaw) return { ok: false, reason: 'invalid_plane_input' };
  const nLen = pnRaw.length();
  if (!Number.isFinite(nLen) || nLen < EPS) return { ok: false, reason: 'zero_plane_normal' };
  const pn = pnRaw.clone().divideScalar(nLen);

  const ro = toVec3(startRay?.origin);
  const rdRaw = toVec3(startRay?.direction);
  if (!ro || !rdRaw || rdRaw.length() < EPS) return { ok: false, reason: 'invalid_start_ray' };
  const rd = rdRaw.clone().normalize();

  const res = intersectRayPlane(pp, pn, ro, rd, parallelAbsDot);
  if (!res.ok) return res;

  // Offset from initial pointer hit on plane to object origin
  const grabOffset = new THREE.Vector3().subVectors(objP, res.hit);
  return {
    ok: true,
    session: {
      objectOrigin: [objP.x, objP.y, objP.z],
      planePoint: [pp.x, pp.y, pp.z],
      planeNormal: [pn.x, pn.y, pn.z],
      startHit: [res.hit.x, res.hit.y, res.hit.z],
      grabOffset: [grabOffset.x, grabOffset.y, grabOffset.z],
      bounds: bCheck.bounds,
      parallelAbsDot,
      unit: 'meters',
    },
  };
}

export function updatePlaneDragMetric(session, ray) {
  if (!session || typeof session !== 'object') {
    return { ok: false, reason: 'invalid_session' };
  }
  const bCheck = validateAndFreezeBounds(session.bounds);
  if (!bCheck.ok) return bCheck;

  const pp = toVec3(session.planePoint);
  const pn = toVec3(session.planeNormal);
  const startHit = toVec3(session.startHit);
  const grabOffset = toVec3(session.grabOffset);
  const ro = toVec3(ray?.origin);
  const rdRaw = toVec3(ray?.direction);
  if (!pp || !pn || !startHit || !grabOffset || !ro || !rdRaw || rdRaw.length() < EPS) {
    return { ok: false, reason: 'invalid_ray' };
  }
  const rd = rdRaw.clone().normalize();
  const res = intersectRayPlane(pp, pn, ro, rd, session.parallelAbsDot ?? 0.05);
  if (!res.ok) return res;

  const candidatePos = new THREE.Vector3().copy(res.hit).add(grabOffset);
  const delta = new THREE.Vector3().subVectors(res.hit, startHit);

  if (bCheck.bounds) {
    const b = bCheck.bounds;
    if (
      (b.minX !== undefined && candidatePos.x < b.minX) ||
      (b.maxX !== undefined && candidatePos.x > b.maxX) ||
      (b.minY !== undefined && candidatePos.y < b.minY) ||
      (b.maxY !== undefined && candidatePos.y > b.maxY) ||
      (b.minZ !== undefined && candidatePos.z < b.minZ) ||
      (b.maxZ !== undefined && candidatePos.z > b.maxZ)
    ) {
      return {
        ok: false,
        reason: 'out_of_host_bounds',
        candidatePosition: [candidatePos.x, candidatePos.y, candidatePos.z],
      };
    }
  }

  return {
    ok: true,
    hit: [res.hit.x, res.hit.y, res.hit.z],
    deltaMeters: [delta.x, delta.y, delta.z],
    candidatePosition: [candidatePos.x, candidatePos.y, candidatePos.z],
    unit: 'meters',
  };
}
