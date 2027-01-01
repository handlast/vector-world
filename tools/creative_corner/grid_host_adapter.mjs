import * as THREE from 'three';

/**
 * G01 (I03/I04/I11, VW-600/633): Real Host Support & Orthonormal Local Grid Frame Adapter.
 *
 * Consumes real Step 14 host meshes (platform box or baked manual mesh) and the real
 * ManualPartTransactionPort revision/historyHead without any fake fixture stubs.
 * Produces strictly orthonormal local basis (u, v, n) in the ACTUAL hit surface plane:
 * - Horizontal floor/tabletop/slab (|n.y| > 0.9): U/V span the horizontal XZ plane.
 * - Vertical or angled wall (|n.y| <= 0.9): U is horizontal tangent along the wall,
 *   V is orthogonal up-plane axis (NOT horizontal XZ).
 * - Exits/cancels/invalid support cleanly return active:false, grid:null.
 * - Grid visual helper lives on a dedicated non-pickable layer with no-op raycast().
 */

export const GRID_VISUAL_LAYER = 3;
export const DEFAULT_GRID_STEP_M = 0.5;
export const DEFAULT_GRID_HALF_EXTENT_M = 2.0;

const EPS = 1e-6;
const WORLD_UP = new THREE.Vector3(0, 1, 0);
const WORLD_X = new THREE.Vector3(1, 0, 0);

function isFiniteVec3(v) {
  return Array.isArray(v) && v.length === 3 && v.every((n) => typeof n === 'number' && Number.isFinite(n));
}

function toVec3(v) {
  return isFiniteVec3(v) ? new THREE.Vector3(v[0], v[1], v[2]) : null;
}

function isValidRev(v) {
  return (typeof v === 'number' && Number.isInteger(v) && v >= 0) || (typeof v === 'string' && v.length > 0);
}

/**
 * Strictly validate an orthonormal right-handed frame (u, v, n).
 */
export function validateOrthonormalBasis(uArr, vArr, nArr, tol = 1e-5) {
  const u = toVec3(uArr);
  const v = toVec3(vArr);
  const n = toVec3(nArr);
  if (!u || !v || !n) {
    return { ok: false, reason: 'non_finite_basis' };
  }
  const lu = u.length();
  const lv = v.length();
  const ln = n.length();
  if (Math.abs(lu - 1) > tol || Math.abs(lv - 1) > tol || Math.abs(ln - 1) > tol) {
    return { ok: false, reason: 'non_unit_basis', lengths: [lu, lv, ln] };
  }
  const uv = Math.abs(u.dot(v));
  const un = Math.abs(u.dot(n));
  const vn = Math.abs(v.dot(n));
  if (uv > tol || un > tol || vn > tol) {
    return { ok: false, reason: 'non_orthogonal_basis', dots: { uv, un, vn } };
  }
  const handedness = new THREE.Vector3().crossVectors(u, v).dot(n);
  if (Math.abs(handedness - 1) > tol) {
    return { ok: false, reason: 'invalid_handedness', handedness };
  }
  return { ok: true };
}

/**
 * Check that every point in `samplePoints` lies on the plane (origin, normal).
 */
export function validateCoplanarPoints(samplePoints, originArr, normalArr, tol = 1e-4) {
  if (!Array.isArray(samplePoints) || samplePoints.length === 0) {
    return { ok: false, reason: 'missing_sample_points' };
  }
  const origin = toVec3(originArr);
  const normal = toVec3(normalArr);
  if (!origin || !normal || Math.abs(normal.length() - 1) > 1e-4) {
    return { ok: false, reason: 'invalid_plane_frame' };
  }
  let maxDist = 0;
  for (const ptArr of samplePoints) {
    const pt = toVec3(ptArr);
    if (!pt) return { ok: false, reason: 'non_finite_sample_point' };
    const dist = Math.abs(pt.sub(origin).dot(normal));
    if (dist > maxDist) maxDist = dist;
    if (dist > tol) {
      return { ok: false, reason: 'non_coplanar_points', maxDist, tol };
    }
  }
  return { ok: true, maxDist };
}

/**
 * Derive orthonormal local tangent basis (u, v, n) directly from a world-space surface normal.
 * For walls / slopes (|n.y| <= 0.9), U is strictly horizontal along the wall plane and V points
 * up along the wall face (so neither U nor V collapses onto horizontal XZ).
 */
export function computeSurfaceBasis(normalInput, { preferAxisU = null } = {}) {
  const nRaw = toVec3(normalInput);
  if (!nRaw) return { ok: false, reason: 'non_finite_normal' };
  const nLen = nRaw.length();
  if (!Number.isFinite(nLen) || nLen < EPS) {
    return { ok: false, reason: 'zero_normal' };
  }
  const n = nRaw.clone().divideScalar(nLen);
  const isHorizontal = Math.abs(n.y) > 0.9;

  let u = null;
  if (preferAxisU !== null) {
    const pref = toVec3(preferAxisU);
    if (!pref) return { ok: false, reason: 'non_finite_preferred_u' };
    // Project preferred U onto the surface plane
    const proj = pref.clone().addScaledVector(n, -pref.dot(n));
    if (proj.length() < EPS) {
      return { ok: false, reason: 'preferred_u_parallel_to_normal' };
    }
    u = proj.normalize();
  } else if (isHorizontal) {
    const proj = WORLD_X.clone().addScaledVector(n, -WORLD_X.dot(n));
    u = proj.normalize();
  } else {
    // Wall or steep slope: horizontal tangent along the surface plane
    u = new THREE.Vector3().crossVectors(WORLD_UP, n);
    if (u.length() < EPS) {
      u = new THREE.Vector3().crossVectors(WORLD_X, n);
    }
    u.normalize();
  }

  // Right-handed: u × v = n  =>  v = n × u
  const v = new THREE.Vector3().crossVectors(n, u).normalize();

  const uArr = [u.x, u.y, u.z];
  const vArr = [v.x, v.y, v.z];
  const nArr = [n.x, n.y, n.z];
  const check = validateOrthonormalBasis(uArr, vArr, nArr);
  if (!check.ok) return check;

  return {
    ok: true,
    surfaceKind: isHorizontal ? 'horizontal' : (Math.abs(n.y) < 0.05 ? 'wall' : 'slope'),
    u: uArr,
    v: vArr,
    n: nArr,
  };
}

/**
 * Create a real Three.js platform mesh matching Step 14 creative_corner/app.mjs defaults.
 */
export function createPlatformHostMesh({ width = 10, floorY = 0.18, depth = 10, id = 'platform/ground' } = {}) {
  const geom = new THREE.BoxGeometry(width, floorY, depth);
  const mat = new THREE.MeshStandardMaterial({ color: 0xe9e3d2 });
  const mesh = new THREE.Mesh(geom, mat);
  mesh.name = id;
  mesh.position.set(0, floorY / 2, 0);
  mesh.userData = { hostId: id, hostKind: 'platform', floorY };
  mesh.updateMatrixWorld(true);
  return mesh;
}

/**
 * Build bounded local grid line segments in world space strictly on the host plane (origin, u, v, n).
 */
export function buildLocalGridLines({
  origin,
  u,
  v,
  n,
  stepM = DEFAULT_GRID_STEP_M,
  halfExtentM = DEFAULT_GRID_HALF_EXTENT_M,
  normalOffsetM = 0.002,
} = {}) {
  if (!Number.isFinite(stepM) || stepM <= 0) {
    return { ok: false, reason: 'invalid_grid_step' };
  }
  if (!Number.isFinite(halfExtentM) || halfExtentM <= 0 || halfExtentM < stepM) {
    return { ok: false, reason: 'invalid_grid_extent' };
  }
  if (!Number.isFinite(normalOffsetM) || normalOffsetM < 0) {
    return { ok: false, reason: 'invalid_normal_offset' };
  }
  const basisCheck = validateOrthonormalBasis(u, v, n);
  if (!basisCheck.ok) return basisCheck;
  const o = toVec3(origin);
  if (!o) return { ok: false, reason: 'non_finite_origin' };

  const uV = toVec3(u);
  const vV = toVec3(v);
  const nV = toVec3(n);
  const liftedOrigin = o.clone().addScaledVector(nV, normalOffsetM);

  const count = Math.floor(halfExtentM / stepM);
  const extent = count * stepM;
  const segments = [];
  const samplePoints = [];

  for (let i = -count; i <= count; i++) {
    const offset = i * stepM;
    // Lines parallel to V
    const a1 = liftedOrigin.clone().addScaledVector(uV, offset).addScaledVector(vV, -extent);
    const b1 = liftedOrigin.clone().addScaledVector(uV, offset).addScaledVector(vV, extent);
    segments.push([[a1.x, a1.y, a1.z], [b1.x, b1.y, b1.z]]);
    // Lines parallel to U
    const a2 = liftedOrigin.clone().addScaledVector(vV, offset).addScaledVector(uV, -extent);
    const b2 = liftedOrigin.clone().addScaledVector(vV, offset).addScaledVector(uV, extent);
    segments.push([[a2.x, a2.y, a2.z], [b2.x, b2.y, b2.z]]);
    if (i === -count || i === 0 || i === count) {
      samplePoints.push([a1.x, a1.y, a1.z], [b1.x, b1.y, b1.z]);
    }
  }

  return {
    ok: true,
    stepM,
    halfExtentM: extent,
    lineCount: segments.length,
    segments,
    samplePoints,
    planeOrigin: [liftedOrigin.x, liftedOrigin.y, liftedOrigin.z],
  };
}

/**
 * Create a lightweight, strictly non-pickable Three.js LineSegments visual for the local grid.
 * Placed on GRID_VISUAL_LAYER (layer 3) with a no-op raycast() so it can NEVER intercept picks or handles.
 */
export function createNonPickableGridVisual(gridSpec, { color = 0x79918b, opacity = 0.28 } = {}) {
  if (!gridSpec || !gridSpec.ok || !Array.isArray(gridSpec.segments) || gridSpec.segments.length === 0) {
    return null;
  }
  const positions = new Float32Array(gridSpec.segments.length * 6);
  let k = 0;
  for (const [a, b] of gridSpec.segments) {
    positions[k++] = a[0]; positions[k++] = a[1]; positions[k++] = a[2];
    positions[k++] = b[0]; positions[k++] = b[1]; positions[k++] = b[2];
  }
  const geom = new THREE.BufferGeometry();
  geom.setAttribute('position', new THREE.BufferAttribute(positions, 3));
  const mat = new THREE.LineBasicMaterial({
    color,
    transparent: true,
    opacity: Math.max(0.05, Math.min(0.45, opacity)),
    depthWrite: false,
  });
  const lines = new THREE.LineSegments(geom, mat);
  lines.name = 'g01_local_support_grid';
  lines.layers.set(GRID_VISUAL_LAYER);
  lines.raycast = () => {};
  lines.userData = { pickable: false, blocksHandles: false, layer: GRID_VISUAL_LAYER };
  return lines;
}

/**
 * Real raycast host resolver against actual Step 14 Three.js meshes (platform + baked manual mesh).
 * Never synthesizes fake host hits; returns active:false / grid:null on miss, exit, cancel, or stale revision.
 */
export function resolveGridHostFromRay({
  raycaster,
  hostMeshes,
  baked = null,
  board = null,
  expectedRevision = null,
  expectedHead = undefined,
  active = true,
  cancelled = false,
  stepM = DEFAULT_GRID_STEP_M,
  halfExtentM = DEFAULT_GRID_HALF_EXTENT_M,
  preferAxisU = null,
  normalOffsetM = 0.002,
  maxDistanceM = 120,
} = {}) {
  if (!active || cancelled) {
    return { ok: true, active: false, reason: cancelled ? 'cancelled' : 'inactive', grid: null };
  }
  if (!raycaster || typeof raycaster.intersectObjects !== 'function' || !raycaster.ray) {
    return { ok: false, active: false, reason: 'invalid_raycaster', grid: null };
  }
  if (!Array.isArray(hostMeshes) || hostMeshes.length === 0) {
    return { ok: false, active: false, reason: 'no_host_meshes', grid: null };
  }
  if (board !== null) {
    const rev = board.revision;
    if (expectedRevision !== null && expectedRevision !== undefined) {
      if (!isValidRev(expectedRevision) || rev !== expectedRevision) {
        return { ok: false, active: false, reason: 'host_revision_mismatch', expectedRevision, actualRevision: rev, grid: null };
      }
    }
    if (expectedHead !== undefined && board.historyHead !== expectedHead) {
      return { ok: false, active: false, reason: 'host_head_mismatch', grid: null };
    }
  } else if (expectedRevision !== null && expectedRevision !== undefined) {
    return { ok: false, active: false, reason: 'missing_board_for_revision_check', grid: null };
  }

  for (const m of hostMeshes) {
    if (!m || !m.isObject3D) {
      return { ok: false, active: false, reason: 'invalid_host_mesh', grid: null };
    }
    m.updateMatrixWorld(true);
  }

  const hits = raycaster.intersectObjects(hostMeshes, false);
  const validHit = hits.find((h) => h && h.face && Number.isFinite(h.distance) && h.distance >= 0 && h.distance <= maxDistanceM);
  if (!validHit) {
    return { ok: true, active: false, reason: 'no_host_hit', grid: null };
  }

  const hitObj = validHit.object;
  const normalMatrix = new THREE.Matrix3().getNormalMatrix(hitObj.matrixWorld);
  const worldNormal = validHit.face.normal.clone().applyMatrix3(normalMatrix).normalize();
  const worldNormalArr = [worldNormal.x, worldNormal.y, worldNormal.z];
  const hitPointArr = [validHit.point.x, validHit.point.y, validHit.point.z];

  // Resolve real authoritative host ID
  let hostId = hitObj.userData?.hostId ?? hitObj.name ?? null;
  let hostKind = hitObj.userData?.hostKind ?? 'mesh';
  if (baked && typeof baked.memberAt === 'function' && hitObj.userData?.isManualBaked) {
    const memberId = baked.memberAt(validHit);
    if (!memberId) {
      return { ok: false, active: false, reason: 'unowned_baked_face', grid: null };
    }
    if (board && typeof board.get === 'function' && !board.get(memberId)) {
      return { ok: false, active: false, reason: 'stale_baked_owner', hostId: memberId, grid: null };
    }
    hostId = memberId;
    hostKind = 'part';
  }

  if (!hostId) {
    return { ok: false, active: false, reason: 'missing_host_id', grid: null };
  }

  const basis = computeSurfaceBasis(worldNormalArr, { preferAxisU });
  if (!basis.ok) {
    return { ok: false, active: false, reason: basis.reason, grid: null };
  }

  const gridLines = buildLocalGridLines({
    origin: hitPointArr,
    u: basis.u,
    v: basis.v,
    n: basis.n,
    stepM,
    halfExtentM,
    normalOffsetM,
  });
  if (!gridLines.ok) {
    return { ok: false, active: false, reason: gridLines.reason, grid: null };
  }

  const coplanar = validateCoplanarPoints(gridLines.samplePoints, gridLines.planeOrigin, basis.n);
  if (!coplanar.ok) {
    return { ok: false, active: false, reason: coplanar.reason, grid: null };
  }

  return {
    ok: true,
    active: true,
    reason: 'host_resolved',
    hostId,
    hostKind,
    hostRevision: board ? board.revision : null,
    distanceM: validHit.distance,
    surfaceKind: basis.surfaceKind,
    hitPoint: hitPointArr,
    u: basis.u,
    v: basis.v,
    n: basis.n,
    grid: gridLines,
  };
}
