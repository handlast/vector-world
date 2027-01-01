// RINGS-01: Dual-ring 3D projection from real manualTiltFrame geometry.
// Pure, deterministic, zero DOM/Three.js side-effects.

export const MIN_WORLD_RADIUS = 0.25;
export const MAX_WORLD_RADIUS = 12.0;
export const DEFAULT_SEGMENTS = 64;
export const MIN_SEGMENTS = 16;
export const MAX_SEGMENTS = 128;
export const MIN_SCREEN_RADIUS_PX = 18;
export const MAX_SCREEN_RADIUS_PX = 260;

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

function cross3(a, b) {
  return {
    x: a.y * b.z - a.z * b.y,
    y: a.z * b.x - a.x * b.z,
    z: a.x * b.y - a.y * b.x,
  };
}

function sub3(a, b) {
  return { x: a.x - b.x, y: a.y - b.y, z: a.z - b.z };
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

function deepFreeze(obj) {
  if (obj === null || typeof obj !== 'object' || Object.isFrozen(obj)) {
    return obj;
  }
  Object.freeze(obj);
  for (const key of Object.keys(obj)) {
    deepFreeze(obj[key]);
  }
  return obj;
}

export function validateManualTiltFrame(frame) {
  if (!frame || typeof frame !== 'object') {
    throw new Error('INVALID_FRAME: expected object');
  }
  if (!isValidVec3(frame.center)) {
    throw new Error('INVALID_FRAME: center must be finite vec3');
  }
  if (!Array.isArray(frame.corners) || frame.corners.length !== 8) {
    throw new Error('INVALID_FRAME: corners must contain exactly 8 points');
  }
  for (let i = 0; i < 8; i += 1) {
    if (!isValidVec3(frame.corners[i])) {
      throw new Error(`INVALID_FRAME: corner[${i}] must be finite vec3`);
    }
  }
  if (!frame.axes || typeof frame.axes !== 'object') {
    throw new Error('INVALID_FRAME: axes required');
  }
  const localX = normalize3(frame.axes.x, 'AXIS_X');
  const localY = normalize3(frame.axes.y, 'AXIS_Y');
  const localZ = normalize3(frame.axes.z, 'AXIS_Z');

  // Verify near-orthogonality of local axes.
  if (
    Math.abs(dot3(localX, localY)) > 1e-2 ||
    Math.abs(dot3(localY, localZ)) > 1e-2 ||
    Math.abs(dot3(localZ, localX)) > 1e-2
  ) {
    throw new Error('INVALID_FRAME: local axes must be orthogonal');
  }
  if (!isFiniteNumber(frame.yaw) || !isFiniteNumber(frame.tilt)) {
    throw new Error('INVALID_FRAME: yaw and tilt must be finite numbers');
  }

  let maxCornerDist = 0;
  let minWorldY = Infinity;
  for (const c of frame.corners) {
    const d = len3(sub3(c, frame.center));
    if (d > maxCornerDist) maxCornerDist = d;
    if (c.y < minWorldY) minWorldY = c.y;
  }
  if (maxCornerDist < EPS) {
    throw new Error('INVALID_FRAME: degenerate zero-extent corners');
  }

  return {
    center: { x: frame.center.x, y: frame.center.y, z: frame.center.z },
    axes: { x: localX, y: localY, z: localZ },
    yaw: frame.yaw,
    tilt: frame.tilt,
    maxCornerDist,
    minWorldY,
  };
}

export function validateCamera(camera) {
  if (!camera || typeof camera !== 'object') {
    throw new Error('INVALID_CAMERA: expected object');
  }
  if (!isValidVec3(camera.position) || !isValidVec3(camera.target)) {
    throw new Error('INVALID_CAMERA: position and target must be finite vec3');
  }
  const up = isValidVec3(camera.up) ? camera.up : { x: 0, y: 1, z: 0 };
  const forward = normalize3(sub3(camera.target, camera.position), 'CAMERA_FORWARD');
  const rightRaw = cross3(forward, up);
  if (len3(rightRaw) < EPS) {
    throw new Error('INVALID_CAMERA: forward parallel to up vector');
  }
  const right = normalize3(rightRaw, 'CAMERA_RIGHT');
  const camUp = normalize3(cross3(right, forward), 'CAMERA_UP');

  if (!isFiniteNumber(camera.fovDeg) || camera.fovDeg <= 5 || camera.fovDeg >= 170) {
    throw new Error('INVALID_CAMERA: fovDeg out of range (5, 170)');
  }
  if (!isFiniteNumber(camera.near) || camera.near <= 0) {
    throw new Error('INVALID_CAMERA: near must be > 0');
  }
  if (!isFiniteNumber(camera.far) || camera.far <= camera.near) {
    throw new Error('INVALID_CAMERA: far must be > near');
  }
  if (
    !isFiniteNumber(camera.width) ||
    !isFiniteNumber(camera.height) ||
    camera.width < 32 ||
    camera.height < 32
  ) {
    throw new Error('INVALID_CAMERA: viewport width/height must be >= 32');
  }

  return {
    position: { ...camera.position },
    forward,
    right,
    up: camUp,
    fovRad: (camera.fovDeg * Math.PI) / 180,
    near: camera.near,
    far: camera.far,
    width: camera.width,
    height: camera.height,
  };
}

export function projectPoint(worldPt, cam) {
  const rel = sub3(worldPt, cam.position);
  const depth = dot3(rel, cam.forward);
  if (depth <= cam.near || depth >= cam.far) {
    return { visible: false, depth, x: NaN, y: NaN, reason: depth <= cam.near ? 'NEAR_CLIP' : 'FAR_CLIP' };
  }
  const xCam = dot3(rel, cam.right);
  const yCam = dot3(rel, cam.up);
  const f = 1 / Math.tan(cam.fovRad * 0.5);
  const aspect = cam.width / cam.height;
  const ndcX = (xCam * f) / (aspect * depth);
  const ndcY = (yCam * f) / depth;
  const screenX = (ndcX * 0.5 + 0.5) * cam.width;
  const screenY = (0.5 - ndcY * 0.5) * cam.height;
  return { visible: true, depth, x: screenX, y: screenY, ndcX, ndcY };
}

function buildRingBasis(axisNormal, refHint) {
  const n = normalize3(axisNormal, 'RING_NORMAL');
  let ref = refHint;
  if (!ref || Math.abs(dot3(n, ref)) > 0.92) {
    ref = Math.abs(n.x) < 0.8 ? { x: 1, y: 0, z: 0 } : { x: 0, y: 0, z: 1 };
  }
  const u = normalize3(cross3(ref, n), 'RING_U');
  const v = normalize3(cross3(n, u), 'RING_V');
  return { n, u, v };
}

function buildProjectedRing({
  id,
  axisKind,
  normal,
  refHint,
  center,
  radiusWorld,
  cam,
  segments,
}) {
  const { n, u, v } = buildRingBasis(normal, refHint);
  const points = [];
  const screenSegments = [];
  let visibleCount = 0;

  for (let i = 0; i <= segments; i += 1) {
    const theta = (i / segments) * Math.PI * 2;
    const ct = Math.cos(theta);
    const st = Math.sin(theta);
    const world = {
      x: center.x + (u.x * ct + v.x * st) * radiusWorld,
      y: center.y + (u.y * ct + v.y * st) * radiusWorld,
      z: center.z + (u.z * ct + v.z * st) * radiusWorld,
    };
    const p = projectPoint(world, cam);
    if (p.visible) visibleCount += 1;
    points.push({ theta, world, ...p });
  }

  for (let i = 0; i < segments; i += 1) {
    const a = points[i];
    const b = points[i + 1];
    if (a.visible && b.visible) {
      screenSegments.push({
        index: i,
        ax: a.x,
        ay: a.y,
        bx: b.x,
        by: b.y,
        avgDepth: (a.depth + b.depth) * 0.5,
      });
    }
  }

  const centerProj = projectPoint(center, cam);
  const visible = centerProj.visible && visibleCount >= 2 && screenSegments.length >= 1;

  return {
    id,
    axisKind,
    normal: n,
    u,
    v,
    center,
    radiusWorld,
    visible,
    visiblePointCount: visibleCount,
    segments: screenSegments,
    points,
  };
}

export function projectDualRings(rawFrame, rawCamera, options = {}) {
  const frame = validateManualTiltFrame(rawFrame);
  const cam = validateCamera(rawCamera);

  const segments = options.segments ?? DEFAULT_SEGMENTS;
  if (!Number.isInteger(segments) || segments < MIN_SEGMENTS || segments > MAX_SEGMENTS) {
    throw new Error(`INVALID_SEGMENTS: must be integer in [${MIN_SEGMENTS}, ${MAX_SEGMENTS}]`);
  }

  const paddingScale = options.paddingScale ?? 1.18;
  if (!isFiniteNumber(paddingScale) || paddingScale < 1.0 || paddingScale > 2.5) {
    throw new Error('INVALID_PADDING_SCALE: must be in [1.0, 2.5]');
  }

  const centerProj = projectPoint(frame.center, cam);
  if (!centerProj.visible) {
    return deepFreeze({
      visible: false,
      reason: centerProj.reason,
      radiusWorld: 0,
      centerScreen: null,
      frozenCenter: frame.center,
      minWorldY: frame.minWorldY,
      rings: [],
    });
  }

  const minRadius = options.minWorldRadius ?? MIN_WORLD_RADIUS;
  const maxRadius = options.maxWorldRadius ?? MAX_WORLD_RADIUS;
  if (!isFiniteNumber(minRadius) || !isFiniteNumber(maxRadius) || minRadius <= 0 || maxRadius <= minRadius) {
    throw new Error('INVALID_RADIUS_BOUNDS');
  }

  // Raw bounded world radius derived from real 8 corners.
  let radiusWorld = Math.min(maxRadius, Math.max(minRadius, frame.maxCornerDist * paddingScale));

  // Clamp world radius so projected screen radius stays usable (no giant/tiny fake rings).
  const f = 1 / Math.tan(cam.fovRad * 0.5);
  const pxPerMeter = (f * cam.height * 0.5) / centerProj.depth;
  const estScreenPx = radiusWorld * pxPerMeter;
  if (estScreenPx < MIN_SCREEN_RADIUS_PX) {
    radiusWorld = Math.min(maxRadius, MIN_SCREEN_RADIUS_PX / pxPerMeter);
  } else if (estScreenPx > MAX_SCREEN_RADIUS_PX) {
    radiusWorld = Math.max(minRadius, MAX_SCREEN_RADIUS_PX / pxPerMeter);
  }

  const finalScreenPx = radiusWorld * pxPerMeter;
  if (finalScreenPx < MIN_SCREEN_RADIUS_PX * 0.5 || finalScreenPx > Math.max(cam.width, cam.height) * 1.5) {
    return deepFreeze({
      visible: false,
      reason: 'OUT_OF_SCREEN_BOUNDS',
      radiusWorld,
      centerScreen: { x: centerProj.x, y: centerProj.y },
      frozenCenter: frame.center,
      minWorldY: frame.minWorldY,
      rings: [],
    });
  }

  const yawRing = buildProjectedRing({
    id: 'yaw_ring',
    axisKind: 'yaw_world_y',
    normal: { x: 0, y: 1, z: 0 },
    refHint: frame.axes.x,
    center: frame.center,
    radiusWorld,
    cam,
    segments,
  });

  const tiltRing = buildProjectedRing({
    id: 'tilt_ring',
    axisKind: 'tilt_local_z',
    normal: frame.axes.z,
    refHint: frame.axes.x,
    center: frame.center,
    radiusWorld,
    cam,
    segments,
  });

  const visibleRings = [yawRing, tiltRing].filter((r) => r.visible);
  return deepFreeze({
    visible: visibleRings.length > 0,
    reason: visibleRings.length > 0 ? 'OK' : 'NO_VISIBLE_RING_SEGMENTS',
    radiusWorld,
    estimatedScreenRadiusPx: finalScreenPx,
    centerScreen: { x: centerProj.x, y: centerProj.y, depth: centerProj.depth },
    frozenCenter: frame.center,
    minWorldY: frame.minWorldY,
    rings: visibleRings,
  });
}
