// RINGS-03: Plane-intersection signed atan2 continuous angle unwrap for dual-ring drag.
// Pure, deterministic, zero DOM/Three.js side-effects. Uses frozen rotation plane.

export const DEFAULT_EDGE_ON_DOT_THRESHOLD = 0.08;
export const DEFAULT_MAX_STEP_RAD = Math.PI * 0.95; // sanity cap per sample

const EPS = 1e-6;

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

function isValidVec3(v) {
  return (
    v !== null &&
    typeof v === 'object' &&
    isFiniteNumber(v.x) &&
    isFiniteNumber(v.y) &&
    isFiniteNumber(v.z)
  );
}

function dot3(a, b) {
  return a.x * b.x + a.y * b.y + a.z * b.z;
}

function sub3(a, b) {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
}

function cross3(a, b) {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x,
  };
}

function len3(v) {
  return Math.hypot(v.x, v.y, v.z);
}

function normalize3(v, label) {
  const l = len3(v);
  if (!Number.isFinite(l) || l < EPS) {
    throw new Error(`INVALID_${label}: zero-length vector`);
  }
  return { x: v.x / l, y: v.y / l, z: v.z / l };
}

export function wrapAngleRad(angle) {
  if (!isFiniteNumber(angle)) {
    throw new Error('INVALID_ANGLE: must be finite number');
  }
  let a = (angle + Math.PI) % (Math.PI * 2);
  if (a < 0) a += Math.PI * 2;
  return a - Math.PI;
}

export function unwrapDeltaRad(prevWrapped, currWrapped) {
  if (!isFiniteNumber(prevWrapped) || !isFiniteNumber(currWrapped)) {
    throw new Error('INVALID_ANGLE: prev/curr must be finite numbers');
  }
  return wrapAngleRad(currWrapped - prevWrapped);
}

function intersectRayPlane(rayOrigin, rayDir, planePoint, planeNormal, edgeOnDotThreshold) {
  const denom = dot3(rayDir, planeNormal);
  if (Math.abs(denom) < edgeOnDotThreshold) {
    return { hit: false, reason: 'EDGE_ON', denom };
  }
  const t = dot3(sub3(planePoint, rayOrigin), planeNormal) / denom;
  if (!Number.isFinite(t) || t <= EPS) {
    return { hit: false, reason: 'BEHIND_ORIGIN', denom, t };
  }
  return {
    hit: true,
    t,
    denom,
    point: {
      x: rayOrigin.x + rayDir.x * t,
      y: rayOrigin.y + rayDir.y * t,
      z: rayOrigin.z + rayDir.z * t,
    },
  };
}

function buildPlaneBasis(normal) {
  const n = normalize3(normal, 'PLANE_NORMAL');
  const hint = Math.abs(n.x) < 0.8 ? { x: 1, y: 0, z: 0 } : { x: 0, y: 0, z: 1 };
  const u = normalize3(cross3(hint, n), 'PLANE_U');
  const v = normalize3(cross3(n, u), 'PLANE_V');
  return { n, u, v };
}

function signedAngleInBasis(pt, center, u, v) {
  const r = sub3(pt, center);
  const ru = dot3(r, u);
  const rv = dot3(r, v);
  if (Math.hypot(ru, rv) < EPS) {
    return null;
  }
  return Math.atan2(rv, ru);
}

export function createRingDragSession({
  axisKind,
  frozenCenter,
  planeNormal,
  startAngleRad = 0,
  startRay,
  startPointer = null,
  tangentScreenVec = null,
  screenPxPerRad = 120,
  edgeOnDotThreshold = DEFAULT_EDGE_ON_DOT_THRESHOLD,
}) {
  if (axisKind !== 'yaw_world_y' && axisKind !== 'tilt_local_z') {
    throw new Error(`INVALID_AXIS_KIND: ${String(axisKind)}`);
  }
  if (!isValidVec3(frozenCenter)) {
    throw new Error('INVALID_FROZEN_CENTER');
  }
  if (!isValidVec3(planeNormal)) {
    throw new Error('INVALID_PLANE_NORMAL');
  }
  if (!isFiniteNumber(startAngleRad)) {
    throw new Error('INVALID_START_ANGLE');
  }
  if (!startRay || !isValidVec3(startRay.origin) || !isValidVec3(startRay.dir)) {
    throw new Error('INVALID_START_RAY');
  }
  if (!isFiniteNumber(edgeOnDotThreshold) || edgeOnDotThreshold <= 0 || edgeOnDotThreshold >= 0.9) {
    throw new Error('INVALID_EDGE_ON_THRESHOLD');
  }
  if (!isFiniteNumber(screenPxPerRad) || screenPxPerRad <= 10) {
    throw new Error('INVALID_SCREEN_PX_PER_RAD');
  }

  const basis = buildPlaneBasis(planeNormal);
  const rayDir = normalize3(startRay.dir, 'RAY_DIR');
  const hit = intersectRayPlane(startRay.origin, rayDir, frozenCenter, basis.n, edgeOnDotThreshold);

  let mode = 'plane_ray';
  let lastWrapped = null;
  let tangent = null;

  if (hit.hit) {
    const a = signedAngleInBasis(hit.point, frozenCenter, basis.u, basis.v);
    if (a === null) {
      return Object.freeze({
        active: false,
        available: false,
        reason: 'DEGENERATE_START_POINT',
        axisKind,
      });
    }
    lastWrapped = a;
  } else if (hit.reason === 'EDGE_ON') {
    if (
      !startPointer ||
      !isFiniteNumber(startPointer.x) ||
      !isFiniteNumber(startPointer.y) ||
      !tangentScreenVec ||
      !isFiniteNumber(tangentScreenVec.x) ||
      !isFiniteNumber(tangentScreenVec.y)
    ) {
      return Object.freeze({
        active: false,
        available: false,
        reason: 'EDGE_ON_UNAVAILABLE',
        axisKind,
      });
    }
    const tLen = Math.hypot(tangentScreenVec.x, tangentScreenVec.y);
    if (tLen < EPS) {
      return Object.freeze({
        active: false,
        available: false,
        reason: 'EDGE_ON_UNAVAILABLE',
        axisKind,
      });
    }
    mode = 'screen_tangent_fallback';
    tangent = { x: tangentScreenVec.x / tLen, y: tangentScreenVec.y / tLen };
  } else {
    return Object.freeze({
      active: false,
      available: false,
      reason: hit.reason,
      axisKind,
    });
  }

  return Object.freeze({
    active: true,
    available: true,
    reason: 'OK',
    mode,
    axisKind,
    frozenCenter: Object.freeze({ ...frozenCenter }),
    planeNormal: Object.freeze({ ...basis.n }),
    basisU: Object.freeze({ ...basis.u }),
    basisV: Object.freeze({ ...basis.v }),
    startAngleRad,
    currentAngleRad: startAngleRad,
    totalDeltaRad: 0,
    lastWrapped,
    startPointer: startPointer ? Object.freeze({ x: startPointer.x, y: startPointer.y }) : null,
    lastPointer: startPointer ? Object.freeze({ x: startPointer.x, y: startPointer.y }) : null,
    tangent: tangent ? Object.freeze(tangent) : null,
    screenPxPerRad,
    edgeOnDotThreshold,
    sampleCount: 0,
  });
}

export function stepRingDragSession(session, sample) {
  if (!session || typeof session !== 'object' || !session.active) {
    throw new Error('INACTIVE_DRAG_SESSION');
  }
  if (!sample || typeof sample !== 'object') {
    throw new Error('INVALID_DRAG_SAMPLE');
  }

  let stepDelta = 0;
  let nextWrapped = session.lastWrapped;
  let nextLastPointer = session.lastPointer;

  if (session.mode === 'plane_ray') {
    if (!sample.ray || !isValidVec3(sample.ray.origin) || !isValidVec3(sample.ray.dir)) {
      throw new Error('INVALID_SAMPLE_RAY');
    }
    const rayDir = normalize3(sample.ray.dir, 'RAY_DIR');
    const hit = intersectRayPlane(
      sample.ray.origin,
      rayDir,
      session.frozenCenter,
      session.planeNormal,
      session.edgeOnDotThreshold
    );
    if (!hit.hit) {
      return Object.freeze({
        session,
        applied: false,
        reason: hit.reason,
        stepDeltaRad: 0,
        totalDeltaRad: session.totalDeltaRad,
        currentAngleRad: session.currentAngleRad,
      });
    }
    const currWrapped = signedAngleInBasis(hit.point, session.frozenCenter, session.basisU, session.basisV);
    if (currWrapped === null) {
      return Object.freeze({
        session,
        applied: false,
        reason: 'DEGENERATE_HIT_POINT',
        stepDeltaRad: 0,
        totalDeltaRad: session.totalDeltaRad,
        currentAngleRad: session.currentAngleRad,
      });
    }
    stepDelta = unwrapDeltaRad(session.lastWrapped, currWrapped);
    nextWrapped = currWrapped;
  } else {
    if (!sample.pointer || !isFiniteNumber(sample.pointer.x) || !isFiniteNumber(sample.pointer.y)) {
      throw new Error('INVALID_SAMPLE_POINTER');
    }
    const dx = sample.pointer.x - session.lastPointer.x;
    const dy = sample.pointer.y - session.lastPointer.y;
    const proj = dx * session.tangent.x + dy * session.tangent.y;
    stepDelta = proj / session.screenPxPerRad;
    nextLastPointer = Object.freeze({ x: sample.pointer.x, y: sample.pointer.y });
  }

  const nextTotal = session.totalDeltaRad + stepDelta;
  const nextAngle = session.startAngleRad + nextTotal;
  const nextSession = Object.freeze({
    ...session,
    lastWrapped: nextWrapped,
    lastPointer: nextLastPointer,
    totalDeltaRad: nextTotal,
    currentAngleRad: nextAngle,
    sampleCount: session.sampleCount + 1,
  });

  return Object.freeze({
    session: nextSession,
    applied: true,
    reason: 'OK',
    stepDeltaRad: stepDelta,
    totalDeltaRad: nextTotal,
    currentAngleRad: nextAngle,
  });
}

export function endRingDragSession(session, options = {}) {
  if (!session || typeof session !== 'object') {
    throw new Error('INVALID_DRAG_SESSION');
  }
  const cancelled = Boolean(options.cancelled);
  if (cancelled || !session.active) {
    return Object.freeze({
      committed: false,
      cancelled: true,
      finalAngleRad: session.startAngleRad ?? 0,
      totalDeltaRad: 0,
      sampleCount: session.sampleCount ?? 0,
    });
  }
  return Object.freeze({
    committed: true,
    cancelled: false,
    finalAngleRad: session.currentAngleRad,
    totalDeltaRad: session.totalDeltaRad,
    sampleCount: session.sampleCount,
  });
}
