import * as THREE from 'three';

/**
 * VW-593: Unified finite canvas-coordinate -> NDC -> real Three.js camera ray entry.
 * Extracted from the inline dblclick math in web/tw-buildings/city/app.mjs (lines 241-243)
 * and resize/DPR tracking (lines 71, 119-135) without creating a new renderer.
 */

const EPS = 1e-9;

export function createViewportState({ width, height, left = 0, top = 0, dpr = 1, revision = 1 } = {}) {
  return {
    left,
    top,
    width,
    height,
    dpr,
    revision,
    aspect: (Number.isFinite(width) && Number.isFinite(height) && height > 0) ? width / height : NaN,
  };
}

function isFiniteNumber(v) {
  return typeof v === 'number' && Number.isFinite(v);
}

function isValidRevision(v) {
  return (typeof v === 'number' && Number.isInteger(v)) || (typeof v === 'string' && v.length > 0);
}

export function validateViewport(rect) {
  if (!rect || typeof rect !== 'object') {
    return { ok: false, reason: 'missing_rect' };
  }
  const { left, top, width, height } = rect;
  if (!isFiniteNumber(left) || !isFiniteNumber(top) || !isFiniteNumber(width) || !isFiniteNumber(height)) {
    return { ok: false, reason: 'non_finite_rect' };
  }
  if (width <= 0 || height <= 0) {
    return { ok: false, reason: 'empty_rect' };
  }
  if (rect.dpr !== undefined && (!isFiniteNumber(rect.dpr) || rect.dpr <= 0)) {
    return { ok: false, reason: 'invalid_dpr' };
  }
  return { ok: true, aspect: width / height };
}

export function clientToNdc(clientX, clientY, rect, { requireInside = true } = {}) {
  if (!isFiniteNumber(clientX) || !isFiniteNumber(clientY)) {
    return { ok: false, reason: 'non_finite_pointer' };
  }
  const vp = validateViewport(rect);
  if (!vp.ok) return vp;

  const localX = clientX - rect.left;
  const localY = clientY - rect.top;
  if (requireInside && (localX < 0 || localX > rect.width || localY < 0 || localY > rect.height)) {
    return {
      ok: false,
      reason: 'outside_canvas',
      localX,
      localY,
    };
  }

  const ndcX = (localX / rect.width) * 2 - 1;
  const ndcY = 1 - (localY / rect.height) * 2;
  if (!Number.isFinite(ndcX) || !Number.isFinite(ndcY)) {
    return { ok: false, reason: 'non_finite_ndc' };
  }
  return { ok: true, ndc: { x: ndcX, y: ndcY }, localX, localY, aspect: vp.aspect };
}

export function pointerToCameraRay({
  clientX,
  clientY,
  rect,
  camera,
  expectedRevision = null,
  viewportRevision = null,
  requireInside = true,
  aspectTolerance = 1e-3,
} = {}) {
  if (!camera || !camera.isCamera) {
    return { ok: false, reason: 'invalid_camera' };
  }
  const vp = validateViewport(rect);
  if (!vp.ok) return vp;

  const hasRectRev = rect.revision !== undefined && rect.revision !== null;
  const hasViewportRev = viewportRevision !== null && viewportRevision !== undefined;

  if (expectedRevision !== null && expectedRevision !== undefined) {
    if (!isValidRevision(expectedRevision)) {
      return { ok: false, reason: 'invalid_expected_revision', expectedRevision };
    }
    if (!hasViewportRev) {
      return {
        ok: false,
        reason: 'missing_viewport_revision',
        expectedRevision,
        rectRevision: hasRectRev ? rect.revision : null,
      };
    }
    if (!isValidRevision(viewportRevision)) {
      return { ok: false, reason: 'invalid_viewport_revision', viewportRevision };
    }
    if (hasRectRev && rect.revision !== viewportRevision) {
      return {
        ok: false,
        reason: 'rect_revision_mismatch',
        viewportRevision,
        rectRevision: rect.revision,
      };
    }
    if (expectedRevision !== viewportRevision) {
      return { ok: false, reason: 'stale_viewport_revision', expectedRevision, viewportRevision };
    }
  } else if (hasViewportRev && hasRectRev && rect.revision !== viewportRevision) {
    return {
      ok: false,
      reason: 'rect_revision_mismatch',
      viewportRevision,
      rectRevision: rect.revision,
    };
  }

  const effectiveRevision = hasViewportRev ? viewportRevision : (hasRectRev ? rect.revision : null);

  if (camera.isPerspectiveCamera) {
    if (!isFiniteNumber(camera.aspect) || camera.aspect <= 0) {
      return { ok: false, reason: 'invalid_camera_aspect' };
    }
    if (Math.abs(camera.aspect - vp.aspect) > Math.max(EPS, aspectTolerance)) {
      return {
        ok: false,
        reason: 'camera_aspect_mismatch',
        cameraAspect: camera.aspect,
        viewportAspect: vp.aspect,
      };
    }
  }

  const conv = clientToNdc(clientX, clientY, rect, { requireInside });
  if (!conv.ok) return conv;

  camera.updateMatrixWorld();
  const raycaster = new THREE.Raycaster();
  raycaster.setFromCamera(conv.ndc, camera);

  const o = raycaster.ray.origin;
  const d = raycaster.ray.direction;
  if (![o.x, o.y, o.z, d.x, d.y, d.z].every(Number.isFinite) || d.lengthSq() <= EPS) {
    return { ok: false, reason: 'degenerate_ray' };
  }

  return {
    ok: true,
    ndc: conv.ndc,
    localX: conv.localX,
    localY: conv.localY,
    dpr: rect.dpr ?? 1,
    aspect: vp.aspect,
    viewportRevision: effectiveRevision,
    raycaster,
    origin: [o.x, o.y, o.z],
    direction: [d.x, d.y, d.z],
  };
}
