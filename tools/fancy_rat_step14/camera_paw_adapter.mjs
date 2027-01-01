import * as THREE from 'three';

/**
 * Group R (R01/a, R01/b) — Step 14 camera-adaptive paw anchor solver
 * (fedffe2 rework: strict finite option validation + clipped-triangle screen coverage).
 *
 * Designed strictly for the real Step 14 camera contract (tools/creative_corner/app.mjs):
 *   camera = new THREE.PerspectiveCamera(52, aspect, 0.045, 480)
 *   camera.fov = camera.aspect < 0.8 ? 72 : 52
 */

export const STEP14_VIEWPORTS = Object.freeze([
  Object.freeze({ id: '360x800', width: 360, height: 800, orientation: 'portrait' }),
  Object.freeze({ id: '393x852', width: 393, height: 852, orientation: 'portrait' }),
  Object.freeze({ id: '430x900', width: 430, height: 900, orientation: 'portrait' }),
  Object.freeze({ id: '1280x800', width: 1280, height: 800, orientation: 'landscape' }),
  Object.freeze({ id: '1920x1080', width: 1920, height: 1080, orientation: 'landscape' }),
  Object.freeze({ id: '800x360', width: 800, height: 360, orientation: 'landscape' }),
]);

export const RETICLE_SAFE_ZONE_NDC = Object.freeze({
  minX: -0.20,
  maxX: 0.20,
  minY: -0.15,
  maxY: 0.25,
});

export const ANCHOR_OPTION_BOUNDS = Object.freeze({
  targetNdcX: Object.freeze([0.25, 0.92]),
  targetNdcY: Object.freeze([-0.92, -0.25]),
  pitchX: Object.freeze([-0.6, 1.1]),
  yawIn: Object.freeze([-0.9, 0.9]),
  rollZ: Object.freeze([-0.8, 0.8]),
  depthScale: Object.freeze([0.7, 1.8]),
});

function validateBoundedFinite(name, value) {
  if (value === undefined) return undefined;
  const [lo, hi] = ANCHOR_OPTION_BOUNDS[name];
  if (typeof value !== 'number' || !Number.isFinite(value) || value < lo || value > hi) {
    throw new RangeError(`INVALID_ANCHOR_OPTION_${name.toUpperCase()}:${String(value)}`);
  }
  return value;
}

export function createStep14Camera(width, height) {
  if (!Number.isFinite(width) || !Number.isFinite(height) || width <= 0 || height <= 0) {
    throw new RangeError(`INVALID_VIEWPORT:${width}x${height}`);
  }
  const aspect = width / height;
  const fov = aspect < 0.8 ? 72 : 52;
  const cam = new THREE.PerspectiveCamera(fov, aspect, 0.045, 480);
  cam.position.set(2.6, 1.62, 4.45);
  cam.rotation.order = 'YXZ';
  cam.rotation.set(-0.27, 0.38, 0);
  cam.updateMatrixWorld(true);
  cam.updateProjectionMatrix();
  return cam;
}

/**
 * Reproduces the legacy fixed ±0.24 m offset placement used before adaptive anchoring
 * so tests can verify the exact Step 14 portrait off-screen regression quantitatively.
 */
export function computeLegacyFixedPawAnchors() {
  return {
    left: { position: [-0.24, -0.22, -0.34], rotation: [0.22, 0.20, -0.10] },
    right: { position: [0.24, -0.22, -0.34], rotation: [0.22, -0.20, 0.10] },
    depthM: 0.34,
    mode: 'legacy_fixed',
  };
}

/**
 * Computes camera-local wrist/paw anchors mathematically from the real camera's
 * fov, aspect, and near clip plane. Strictly validates ALL options and rejects
 * non-finite or out-of-domain values without mutating camera state.
 */
export function computeAdaptivePawAnchors(camera, options = {}) {
  if (!camera || typeof camera.fov !== 'number' || typeof camera.aspect !== 'number' || typeof camera.near !== 'number') {
    throw new TypeError('INVALID_CAMERA');
  }
  if (!Number.isFinite(camera.fov) || camera.fov <= 10 || camera.fov >= 140) {
    throw new RangeError(`INVALID_CAMERA_FOV:${camera.fov}`);
  }
  if (!Number.isFinite(camera.aspect) || camera.aspect <= 0.1 || camera.aspect > 10) {
    throw new RangeError(`INVALID_CAMERA_ASPECT:${camera.aspect}`);
  }
  if (!Number.isFinite(camera.near) || camera.near <= 0) {
    throw new RangeError(`INVALID_CAMERA_NEAR:${camera.near}`);
  }
  if (options === null || typeof options !== 'object') {
    throw new TypeError('INVALID_ANCHOR_OPTIONS');
  }

  const optNdcX = validateBoundedFinite('targetNdcX', options.targetNdcX);
  const optNdcY = validateBoundedFinite('targetNdcY', options.targetNdcY);
  const optPitchX = validateBoundedFinite('pitchX', options.pitchX);
  const optYawIn = validateBoundedFinite('yawIn', options.yawIn);
  const optRollZ = validateBoundedFinite('rollZ', options.rollZ);
  const optDepthScale = validateBoundedFinite('depthScale', options.depthScale) ?? 1.0;

  const isPortrait = camera.aspect < 0.8;
  const isUltraWide = camera.aspect > 2.0;

  // Slightly deeper view-space placement with slimmer rodent paws keeps per-side
  // pixel coverage cleanly inside 0.5% - 4% across both portrait and desktop.
  const depthM = Math.max(0.36, camera.near * 6.5) * optDepthScale;
  const halfH = depthM * Math.tan(THREE.MathUtils.degToRad(camera.fov) * 0.5);
  const halfW = halfH * camera.aspect;

  const targetNdcX = optNdcX ?? (isPortrait ? 0.56 : isUltraWide ? 0.44 : 0.54);
  const targetNdcY = optNdcY ?? (isPortrait ? -0.62 : -0.60);

  const wristX = Math.max(halfW * 0.30, targetNdcX * halfW);
  const wristY = targetNdcY * halfH;

  const pitchX = optPitchX ?? (isPortrait ? 0.36 : 0.30);
  const yawIn = optYawIn ?? (isPortrait ? 0.32 : 0.28);
  const rollZ = optRollZ ?? 0.08;

  return {
    left: {
      position: [-wristX, wristY, -depthM],
      rotation: [pitchX, -yawIn, rollZ],
    },
    right: {
      position: [wristX, wristY, -depthM],
      rotation: [pitchX, yawIn, -rollZ],
    },
    depthM,
    halfW,
    halfH,
    targetNdcX,
    targetNdcY,
    isPortrait,
    mode: 'adaptive_ndc',
  };
}

/**
 * Sutherland-Hodgman polygon clipping against the 2D NDC box [-1, 1] x [-1, 1].
 */
function clipPolygonToNdc(poly) {
  const edges = [
    { inside: p => p[0] >= -1, intersect: (a, b) => lerpEdge(a, b, (-1 - a[0]) / (b[0] - a[0])) },
    { inside: p => p[0] <= 1, intersect: (a, b) => lerpEdge(a, b, (1 - a[0]) / (b[0] - a[0])) },
    { inside: p => p[1] >= -1, intersect: (a, b) => lerpEdge(a, b, (-1 - a[1]) / (b[1] - a[1])) },
    { inside: p => p[1] <= 1, intersect: (a, b) => lerpEdge(a, b, (1 - a[1]) / (b[1] - a[1])) },
  ];
  let out = poly;
  for (const edge of edges) {
    if (out.length === 0) return [];
    const input = out;
    out = [];
    let s = input[input.length - 1];
    for (const e of input) {
      if (edge.inside(e)) {
        if (!edge.inside(s)) out.push(edge.intersect(s, e));
        out.push(e);
      } else if (edge.inside(s)) {
        out.push(edge.intersect(s, e));
      }
      s = e;
    }
  }
  return out;
}

function lerpEdge(a, b, t) {
  const tc = Math.max(0, Math.min(1, t));
  return [a[0] + (b[0] - a[0]) * tc, a[1] + (b[1] - a[1]) * tc];
}

function polygonArea2D(poly) {
  let a = 0;
  for (let i = 0; i < poly.length; i++) {
    const p = poly[i];
    const q = poly[(i + 1) % poly.length];
    a += p[0] * q[1] - q[0] * p[1];
  }
  return Math.abs(a) * 0.5;
}

/**
 * Estimates true clipped screen-space triangle coverage on a deterministic NDC
 * occupancy grid (fixes fedffe2 issue where vertex-only convex hull ignored
 * triangles extending past the frustum edge).
 */
function rasterizeClippedTriangles(clippedTris, gridW = 96, gridH = 96) {
  const mask = new Uint8Array(gridW * gridH);
  let covered = 0;
  for (const tri of clippedTris) {
    let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
    for (const p of tri) {
      if (p[0] < minX) minX = p[0];
      if (p[0] > maxX) maxX = p[0];
      if (p[1] < minY) minY = p[1];
      if (p[1] > maxY) maxY = p[1];
    }
    const x0 = Math.max(0, Math.floor((minX + 1) * 0.5 * gridW));
    const x1 = Math.min(gridW - 1, Math.ceil((maxX + 1) * 0.5 * gridW));
    const y0 = Math.max(0, Math.floor((minY + 1) * 0.5 * gridH));
    const y1 = Math.min(gridH - 1, Math.ceil((maxY + 1) * 0.5 * gridH));

    // Fan triangulate clipped polygon (always convex since NDC box is convex)
    const a = tri[0];
    for (let k = 1; k + 1 < tri.length; k++) {
      const b = tri[k];
      const c = tri[k + 1];
      const denom = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]);
      if (Math.abs(denom) < 1e-10) continue;
      for (let gy = y0; gy <= y1; gy++) {
        const py = ((gy + 0.5) / gridH) * 2 - 1;
        for (let gx = x0; gx <= x1; gx++) {
          const idx = gy * gridW + gx;
          if (mask[idx]) continue;
          const px = ((gx + 0.5) / gridW) * 2 - 1;
          const w1 = ((b[1] - c[1]) * (px - c[0]) + (c[0] - b[0]) * (py - c[1])) / denom;
          const w2 = ((c[1] - a[1]) * (px - c[0]) + (a[0] - c[0]) * (py - c[1])) / denom;
          const w3 = 1 - w1 - w2;
          if (w1 >= -1e-6 && w2 >= -1e-6 && w3 >= -1e-6) {
            mask[idx] = 1;
            covered++;
          }
        }
      }
    }
  }
  return covered / (gridW * gridH);
}

/**
 * Projects EVERY real mesh vertex AND clips EVERY real triangle of one paw side
 * ('left' | 'right') through the camera's actual projection matrix.
 */
export function projectPawSideVertices(pawAssemblyGroup, camera, options = {}) {
  const safeZone = options.safeZone ?? RETICLE_SAFE_ZONE_NDC;
  camera.updateProjectionMatrix();
  pawAssemblyGroup.updateMatrixWorld(true);

  const projMatrix = camera.projectionMatrix;
  const tmp = new THREE.Vector3();
  const a = new THREE.Vector3();
  const b = new THREE.Vector3();
  const c = new THREE.Vector3();
  const clippedPolys = [];
  let totalVertices = 0;
  let inFrustumVertices = 0;
  let nearClippedVertices = 0;
  let reticleViolations = 0;
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;

  pawAssemblyGroup.traverse(obj => {
    if (!obj.isMesh || !obj.geometry?.attributes?.position) return;
    const pos = obj.geometry.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      tmp.fromBufferAttribute(pos, i).applyMatrix4(obj.matrixWorld);
      totalVertices++;
      const viewZ = tmp.z;
      if (viewZ > -camera.near) nearClippedVertices++;
      tmp.applyMatrix4(projMatrix);
      const nx = tmp.x;
      const ny = tmp.y;
      const nz = tmp.z;
      const inside = nx >= -1 && nx <= 1 && ny >= -1 && ny <= 1 && nz >= -1 && nz <= 1 && viewZ <= -camera.near;
      if (inside) {
        inFrustumVertices++;
        minX = Math.min(minX, nx);
        maxX = Math.max(maxX, nx);
        minY = Math.min(minY, ny);
        maxY = Math.max(maxY, ny);
        if (nx >= safeZone.minX && nx <= safeZone.maxX && ny >= safeZone.minY && ny <= safeZone.maxY) {
          reticleViolations++;
        }
      }
    }

    // Collect & clip real triangles (indexed or non-indexed)
    const index = obj.geometry.index;
    const triCount = index ? index.count / 3 : pos.count / 3;
    for (let t = 0; t < triCount; t++) {
      const i0 = index ? index.getX(t * 3) : t * 3;
      const i1 = index ? index.getX(t * 3 + 1) : t * 3 + 1;
      const i2 = index ? index.getX(t * 3 + 2) : t * 3 + 2;
      a.fromBufferAttribute(pos, i0).applyMatrix4(obj.matrixWorld);
      b.fromBufferAttribute(pos, i1).applyMatrix4(obj.matrixWorld);
      c.fromBufferAttribute(pos, i2).applyMatrix4(obj.matrixWorld);
      if (a.z > -camera.near || b.z > -camera.near || c.z > -camera.near) continue;
      a.applyMatrix4(projMatrix);
      b.applyMatrix4(projMatrix);
      c.applyMatrix4(projMatrix);
      const clipped = clipPolygonToNdc([[a.x, a.y], [b.x, b.y], [c.x, c.y]]);
      if (clipped.length >= 3 && polygonArea2D(clipped) > 1e-7) {
        clippedPolys.push(clipped);
      }
    }
  });

  const screenAreaFraction = rasterizeClippedTriangles(clippedPolys, 96, 96);

  return {
    totalVertices,
    inFrustumVertices,
    inFrustumRatio: totalVertices > 0 ? inFrustumVertices / totalVertices : 0,
    nearClippedVertices,
    reticleViolations,
    screenAreaFraction,
    clippedTriangleCount: clippedPolys.length,
    ndcBounds: inFrustumVertices > 0 ? { minX, maxX, minY, maxY } : null,
  };
}
